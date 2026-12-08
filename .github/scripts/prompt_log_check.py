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
    "Links commits to their exported "
    "[git-prompt-log](https://github.com/parasti/git-prompt-log) Markdown log "
    "for review and local re-hydration (`git prompt-log import`)."
)


def run_git(args):
    res = subprocess.run(["git"] + args, capture_output=True, text=True)
    return res.returncode, res.stdout.strip(), res.stderr.strip()


def build_prompt_commit_summary(rels, listed_commits, prompt_files, server_url, repo, p_sha, commit_exists):
    lines = []
    if len(rels) == 1:
        rel = rels[0]
        file_url = f"{server_url}/{repo}/blob/{p_sha}/{rel}"
        lines.append(f"This commit contains a prompt log: **[{rel}]({file_url})**")
    else:
        lines.append("This commit contains prompt logs:")
        for rel in rels:
            file_url = f"{server_url}/{repo}/blob/{p_sha}/{rel}"
            lines.append(f"- **[{rel}]({file_url})**")

    if listed_commits:
        lines.extend(["", "### Listed Commits", ""])
        for c_hash, c_subj in listed_commits:
            subj_suffix = f" {c_subj}" if c_subj else ""
            if c_hash and commit_exists(c_hash):
                commit_url = f"{server_url}/{repo}/commit/{c_hash}"
                lines.append(f"- [`{c_hash[:7]}`]({commit_url}){subj_suffix}")
            elif c_hash:
                lines.append(f"- `{c_hash[:7]}`{subj_suffix}")
            elif c_subj:
                lines.append(f"- {c_subj}")

    lines.append("")
    if len(rels) == 1:
        rel = rels[0]
        import_cmd = prompt_files.get(rel, {}).get("import_command", f"git prompt-log import {rel}")
        lines.append(f"Re-hydrate locally: `{import_cmd}`")
    else:
        lines.append("Re-hydrate locally:")
        for rel in rels:
            import_cmd = prompt_files.get(rel, {}).get("import_command", f"git prompt-log import {rel}")
            lines.append(f"- `{import_cmd}`")

    lines.extend(["", EXPLAINER])
    return "\n".join(lines)


def build_linked_commit_summary(entries, prompt_files, server_url, repo):
    lines = []
    if len(entries) == 1:
        rel, p_sha = entries[0]
        file_url = f"{server_url}/{repo}/blob/{p_sha}/{rel}"
        commit_url = f"{server_url}/{repo}/commit/{p_sha}"
        import_cmd = prompt_files.get(rel, {}).get("import_command", f"git prompt-log import {rel}")
        lines.append(f"This commit is listed in **[{rel}]({file_url})** on commit [`{p_sha[:7]}`]({commit_url}).")
        lines.extend(["", f"Re-hydrate locally: `{import_cmd}`"])
    else:
        lines.append("This commit is listed in the following prompt logs:")
        for rel, p_sha in entries:
            file_url = f"{server_url}/{repo}/blob/{p_sha}/{rel}"
            commit_url = f"{server_url}/{repo}/commit/{p_sha}"
            import_cmd = prompt_files.get(rel, {}).get("import_command", f"git prompt-log import {rel}")
            lines.append(f"- **[{rel}]({file_url})** on commit [`{p_sha[:7]}`]({commit_url}) (`{import_cmd}`)")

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
                    rels = hash_index.setdefault(chash, [])
                    if rel not in rels:
                        rels.append(rel)
                if csubj:
                    rels = subject_index.setdefault(csubj, [])
                    if rel not in rels:
                        rels.append(rel)

    commit_exists_cache = {}

    def commit_exists(sha):
        if sha not in commit_exists_cache:
            rc, _, _ = run_git(["cat-file", "-e", f"{sha}^{{commit}}"])
            commit_exists_cache[sha] = rc == 0
        return commit_exists_cache[sha]

    commits_in_scope = []
    prompt_commit_files = {}
    touched_prompt_commit = {}
    touched_prompt_files_in_scope = set()

    for sha in shas:
        _, subj, _ = run_git(["log", "-n", "1", "--format=%s", sha])
        _, diff_out, _ = run_git(["diff-tree", "--no-commit-id", "--name-only", "-r", sha])
        touched = sorted({
            f.strip() for f in diff_out.splitlines()
            if f.strip() in prompt_files
        })
        if touched:
            prompt_commit_files[sha] = touched
            for rel in touched:
                touched_prompt_commit[rel] = sha
            touched_prompt_files_in_scope.update(touched)
        commits_in_scope.append({
            "sha": sha,
            "subject": subj.strip(),
        })

    prompt_commit_cache = {}

    def resolve_prompt_commit_sha(rel):
        if rel in touched_prompt_commit:
            return touched_prompt_commit[rel]
        if rel not in prompt_commit_cache:
            rc, out, _ = run_git(["log", "-n", "1", "--format=%H", "--", rel])
            prompt_commit_cache[rel] = out.strip() if rc == 0 and out.strip() else head_sha
        return prompt_commit_cache[rel]

    checks = []

    # 1. Prompt log commits ("contains prompt log")
    for p_sha in shas:
        rels = prompt_commit_files.get(p_sha)
        if not rels:
            continue
        listed_commits = []
        seen_keys = set()
        for rel in rels:
            for c in prompt_files[rel].get("commits", []):
                c_hash = c.get("hash", "").strip()
                c_subj = c.get("subject", "").strip()
                key = c_hash if c_hash else ("", c_subj)
                if key in seen_keys:
                    continue
                seen_keys.add(key)
                listed_commits.append((c_hash, c_subj))

        n = len(listed_commits)
        if n == 1:
            title = "1 commit listed"
        elif n > 1:
            title = f"{n} commits listed"
        else:
            title = "prompt log"

        details_url = f"{server_url}/{repo}/blob/{p_sha}/{rels[0]}"
        summary = build_prompt_commit_summary(
            rels, listed_commits, prompt_files, server_url, repo, p_sha, commit_exists
        )
        checks.append({
            "head_sha": p_sha,
            "name": "contains prompt log",
            "conclusion": "success",
            "title": title,
            "summary": summary,
            "details_url": details_url,
        })

    # 2. Prompt-linked commits ("listed in a prompt log")
    linked_commits = {}

    def add_linked_commit(target_sha, rel, p_sha):
        entries = linked_commits.setdefault(target_sha, [])
        for idx, (existing_rel, _) in enumerate(entries):
            if existing_rel == rel:
                entries[idx] = (rel, p_sha)
                return
        entries.append((rel, p_sha))

    for p_sha in shas:
        for rel in prompt_commit_files.get(p_sha, []):
            for c in prompt_files[rel].get("commits", []):
                c_hash = c.get("hash", "").strip()
                if c_hash and c_hash != p_sha and commit_exists(c_hash):
                    add_linked_commit(c_hash, rel, touched_prompt_commit[rel])

    for c in commits_in_scope:
        sha = c["sha"]
        if sha in prompt_commit_files:
            continue
        subj = c["subject"]
        if sha in hash_index:
            for rel in hash_index[sha]:
                add_linked_commit(sha, rel, resolve_prompt_commit_sha(rel))
        elif subj in subject_index:
            candidates = subject_index[subj]
            preferred = [rel for rel in candidates if rel in touched_prompt_files_in_scope]
            for rel in (preferred or candidates):
                add_linked_commit(sha, rel, resolve_prompt_commit_sha(rel))

    for c_sha, entries in list(linked_commits.items())[-MAX_COMMIT_CHECKS:]:
        primary_rel, primary_prompt_sha = entries[0]
        details_url = f"{server_url}/{repo}/blob/{primary_prompt_sha}/{primary_rel}"
        summary = build_linked_commit_summary(entries, prompt_files, server_url, repo)
        checks.append({
            "head_sha": c_sha,
            "name": "listed in a prompt log",
            "conclusion": "success",
            "title": "linked",
            "summary": summary,
            "details_url": details_url,
        })

    payload = {"checks": checks}
    out_path = Path(os.environ.get("RUNNER_TEMP", "/tmp")) / "prompt_log_check_payload.json"
    out_path.write_text(json.dumps(payload), encoding="utf-8")

    step_summary = os.environ.get("GITHUB_STEP_SUMMARY")
    if step_summary:
        with open(step_summary, "a", encoding="utf-8") as fh:
            if checks:
                for check in checks:
                    fh.write(f"## {check['name']} ({check['head_sha'][:7]}): {check['title']}\n\n{check['summary']}\n\n")
            else:
                fh.write("## No prompt logs\n\nNo prompt logs or prompt-linked commits were found.\n")


if __name__ == "__main__":
    main()
