#!/usr/bin/env python3
"""Match commits against exported prompts/*.md files for GitHub Check Runs."""

import json
import os
import re
import subprocess
from pathlib import Path

MAX_COMMIT_CHECKS = 50
META_RE = re.compile(r"<!-- (?:git-prompt-log|git-prompt-note):metadata\s*(.*?)\s*-->", re.DOTALL)
EXPLAINER = (
    "This check links commits to their exported "
    "[git-prompt-log](https://github.com/parasti/git-prompt-log) Markdown log, "
    "which records the AI-assisted steering prompts, session/model metadata, "
    "and commit mappings for review and local re-hydration (`git prompt-log import`)."
)


def run_git(args):
    res = subprocess.run(["git"] + args, capture_output=True, text=True)
    return res.returncode, res.stdout.strip(), res.stderr.strip()


def build_matched_summary(linked_files, prompt_files, server_url, repo, head_sha):
    lines = ["### Linked Prompt Log" if len(linked_files) == 1 else "### Linked Prompt Logs", ""]
    for rel in linked_files:
        meta = prompt_files.get(rel, {})
        file_url = f"{server_url}/{repo}/blob/{head_sha}/{rel}"
        exported_at = meta.get("exported_at", "unknown")
        import_cmd = meta.get("import_command", f"git prompt-log import {rel}")
        lines.append(f"- **[{rel}]({file_url})** (exported `{exported_at}`)")
        lines.append(f"  - Re-hydrate locally: `{import_cmd}`")
    lines.extend(["", EXPLAINER])
    return "\n".join(lines)


def main():
    event_name = os.environ.get("EVENT_NAME", "")
    repo = os.environ.get("GITHUB_REPO", "")
    server_url = os.environ.get("SERVER_URL", "https://github.com").rstrip("/")

    if event_name == "pull_request" and os.environ.get("PR_HEAD_SHA"):
        head_sha = os.environ["PR_HEAD_SHA"]
        base_sha = os.environ.get("PR_BASE_SHA", "")
        rc, out, _ = run_git(["rev-list", "--reverse", f"{base_sha}..{head_sha}"]) if base_sha else (1, "", "")
        shas = [s.strip() for s in out.splitlines() if s.strip()] if rc == 0 and out else [head_sha]
    else:
        head_sha = os.environ.get("PUSH_SHA", "")
        if not head_sha:
            _, head_sha, _ = run_git(["rev-parse", "HEAD"])
        before_sha = os.environ.get("PUSH_BEFORE", "")
        shas = []
        if before_sha and set(before_sha) != {"0"}:
            rc_cat, _, _ = run_git(["cat-file", "-e", f"{before_sha}^{{commit}}"])
            if rc_cat == 0:
                rc, out, _ = run_git(["rev-list", "--reverse", f"{before_sha}..{head_sha}"])
                if rc == 0 and out:
                    shas = [s.strip() for s in out.splitlines() if s.strip()]
        if not shas:
            shas = [head_sha]

    commits_in_scope = []
    touched_prompt_files_in_scope = set()
    for sha in shas:
        _, subj, _ = run_git(["log", "-n", "1", "--format=%s", sha])
        _, diff_out, _ = run_git(["diff-tree", "--no-commit-id", "--name-only", "-r", sha])
        touched = [
            f.strip() for f in diff_out.splitlines()
            if f.strip().startswith("prompts/") and f.strip().endswith(".md") and Path(f.strip()).exists()
        ]
        touched_prompt_files_in_scope.update(touched)
        commits_in_scope.append({
            "sha": sha,
            "subject": subj.strip(),
            "touched_prompts": touched,
        })

    prompt_files = {}
    hash_index = {}
    subject_index = {}
    prompts_dir = Path("prompts")
    if prompts_dir.is_dir():
        for md_path in sorted(prompts_dir.glob("*.md")):
            rel = md_path.as_posix()
            try:
                content = md_path.read_text(encoding="utf-8")
            except Exception:
                continue
            m = META_RE.search(content)
            if not m:
                continue
            try:
                meta = json.loads(m.group(1))
            except Exception:
                continue
            prompt_files[rel] = meta
            for c in meta.get("commits", []):
                chash = c.get("hash", "").strip()
                csubj = c.get("subject", "").strip()
                if chash:
                    hash_index.setdefault(chash, []).append(rel)
                if csubj:
                    subject_index.setdefault(csubj, []).append(rel)

    matched_files = []
    matched_file_set = set()
    commit_links = []

    def add_matched_file(rel):
        if rel not in matched_file_set:
            matched_file_set.add(rel)
            matched_files.append(rel)

    for c in commits_in_scope:
        sha = c["sha"]
        subj = c["subject"]
        linked_files = []

        if sha in hash_index:
            for rel in hash_index[sha]:
                add_matched_file(rel)
                if rel not in linked_files:
                    linked_files.append(rel)
        elif c["touched_prompts"]:
            for rel in c["touched_prompts"]:
                add_matched_file(rel)
                if rel not in linked_files:
                    linked_files.append(rel)
        elif subj in subject_index:
            candidates = subject_index[subj]
            preferred = [rel for rel in candidates if rel in touched_prompt_files_in_scope]
            for rel in (preferred or candidates):
                add_matched_file(rel)
                if rel not in linked_files:
                    linked_files.append(rel)

        commit_links.append({
            "sha": sha,
            "subject": subj,
            "linked_files": linked_files,
        })

    for rel in sorted(touched_prompt_files_in_scope):
        add_matched_file(rel)

    if matched_files:
        primary_file = matched_files[0]
        details_url = f"{server_url}/{repo}/blob/{head_sha}/{primary_file}"
        conclusion = "success"
        title = (
            f"Prompt log linked: {primary_file}"
            if len(matched_files) == 1
            else f"Prompt logs linked ({len(matched_files)} files)"
        )
        summary = build_matched_summary(matched_files, prompt_files, server_url, repo, head_sha)
    else:
        details_url = ""
        conclusion = "neutral"
        title = "No prompt log recorded"
        summary = (
            "No matching `prompts/*.md` export was found for these commits.\n\n"
            f"{EXPLAINER}\n\n"
            "If this work was AI-assisted, export and commit the prompt log with:\n"
            "```bash\ngit prompt-log export --commit\n```"
        )

    commit_checks = []
    for row in [r for r in commit_links if r["sha"] != head_sha][-MAX_COMMIT_CHECKS:]:
        c_sha = row["sha"]
        if row["linked_files"]:
            c_primary = row["linked_files"][0]
            c_details_url = f"{server_url}/{repo}/blob/{head_sha}/{c_primary}"
            c_conclusion = "success"
            c_title = f"Prompt log linked: {c_primary}"
            c_summary = build_matched_summary(row["linked_files"], prompt_files, server_url, repo, head_sha)
        else:
            c_details_url = ""
            c_conclusion = "neutral"
            c_title = "No prompt log recorded"
            c_summary = (
                "No matching `prompts/*.md` export was found for this commit.\n\n"
                f"{EXPLAINER}"
            )
        commit_checks.append({
            "head_sha": c_sha,
            "conclusion": c_conclusion,
            "title": c_title,
            "summary": c_summary,
            "details_url": c_details_url,
        })

    payload = {
        "head_sha": head_sha,
        "conclusion": conclusion,
        "title": title,
        "summary": summary,
        "details_url": details_url,
        "commit_checks": commit_checks,
    }
    out_path = Path(os.environ.get("RUNNER_TEMP", "/tmp")) / "prompt_log_check_payload.json"
    out_path.write_text(json.dumps(payload), encoding="utf-8")

    step_summary = os.environ.get("GITHUB_STEP_SUMMARY")
    if step_summary:
        with open(step_summary, "a", encoding="utf-8") as fh:
            fh.write(f"## {title}\n\n{summary}\n")


if __name__ == "__main__":
    main()
