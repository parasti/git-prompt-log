#!/usr/bin/env python3
"""Analyze commits and exported prompts/*.md files for GitHub Check Runs."""

import json
import os
import re
import subprocess
from pathlib import Path

MAX_SUMMARY_LEN = 60000
MAX_COMMIT_CHECKS = 50
META_RE = re.compile(r"<!-- (?:git-prompt-log|git-prompt-note):metadata\s*(.*?)\s*-->", re.DOTALL)


def run_git(args):
    res = subprocess.run(["git"] + args, capture_output=True, text=True)
    return res.returncode, res.stdout.strip(), res.stderr.strip()


def format_prompt_line(ts, ptext):
    lines = ptext.splitlines() if ptext else ["(empty)"]
    first = f"- `[{ts}]` {lines[0]}"
    if len(lines) == 1:
        return first
    rest = "\n".join(f"  {ln}" if ln else "" for ln in lines[1:])
    return f"{first}\n{rest}"


def parse_note_sessions(note_raw):
    sessions = []
    if not note_raw:
        return sessions
    blocks = re.split(r"\n---\n", note_raw.strip())
    for block in blocks:
        sid = harness = model = recorded = ""
        prompts = []
        in_prompts = False
        cur_ts = ""
        cur_lines = []
        for line in block.splitlines():
            if not in_prompts:
                if line.startswith("Assistant-Session:"):
                    sid = line.split(":", 1)[1].strip()
                elif line.startswith("Assistant-Harness:"):
                    harness = line.split(":", 1)[1].strip()
                elif line.startswith("Assistant-Model:"):
                    model = line.split(":", 1)[1].strip()
                elif line.startswith("Assistant-Recorded:"):
                    recorded = line.split(":", 1)[1].strip()
                elif line.startswith("Assistant-Prompts:"):
                    in_prompts = True
            else:
                m = re.match(r"^\s{2}\[([^\]]+)\]\s*(.*)$", line)
                if m:
                    if cur_ts or cur_lines:
                        prompts.append((cur_ts, "\n".join(cur_lines).strip()))
                    cur_ts = m.group(1).strip()
                    cur_lines = [m.group(2)] if m.group(2) else []
                elif line.startswith("    ") and (cur_ts or cur_lines):
                    cur_lines.append(line[4:])
                elif line.strip():
                    cur_lines.append(line.strip())
        if cur_ts or cur_lines:
            prompts.append((cur_ts, "\n".join(cur_lines).strip()))
        if sid or prompts:
            sessions.append({
                "session_id": sid,
                "harness": harness,
                "model": model,
                "recorded_at": recorded,
                "prompts": prompts,
            })
    return sessions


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
                    hash_index.setdefault(chash, []).append((rel, c))
                if csubj:
                    subject_index.setdefault(csubj, []).append((rel, c))

    matched_files = []
    matched_file_set = set()
    commit_rows = []

    def add_matched_file(rel):
        if rel not in matched_file_set:
            matched_file_set.add(rel)
            matched_files.append(rel)

    for c in commits_in_scope:
        sha = c["sha"]
        subj = c["subject"]
        entry_sessions = []
        linked_files = []

        if sha in hash_index:
            for rel, c_meta in hash_index[sha]:
                add_matched_file(rel)
                if rel not in linked_files:
                    linked_files.append(rel)
                entry_sessions.extend(parse_note_sessions(c_meta.get("note", "")))
        elif c["touched_prompts"]:
            for rel in c["touched_prompts"]:
                add_matched_file(rel)
                if rel not in linked_files:
                    linked_files.append(rel)
        elif subj in subject_index:
            candidates = subject_index[subj]
            preferred = [item for item in candidates if item[0] in touched_prompt_files_in_scope]
            chosen = preferred or candidates
            for rel, c_meta in chosen:
                add_matched_file(rel)
                if rel not in linked_files:
                    linked_files.append(rel)
                entry_sessions.extend(parse_note_sessions(c_meta.get("note", "")))

        commit_rows.append({
            "sha": sha,
            "subject": subj,
            "linked_files": linked_files,
            "sessions": entry_sessions,
        })

    for rel in sorted(touched_prompt_files_in_scope):
        add_matched_file(rel)

    if matched_files:
        primary_file = matched_files[0]
        details_url = f"{server_url}/{repo}/blob/{head_sha}/{primary_file}"
        conclusion = "success"
        if len(matched_files) == 1:
            title = f"Prompt log linked: {primary_file}"
        else:
            title = f"Prompt logs linked ({len(matched_files)} files, {len(commits_in_scope)} commits)"

        lines = ["### Linked Prompt Logs", ""]
        for rel in matched_files:
            meta = prompt_files.get(rel, {})
            file_url = f"{server_url}/{repo}/blob/{head_sha}/{rel}"
            exported_at = meta.get("exported_at", "unknown")
            import_cmd = meta.get("import_command", f"git prompt-log import {rel}")
            lines.append(f"- **[{rel}]({file_url})** (exported `{exported_at}`)")
            lines.append(f"  - Import: `{import_cmd}`")
        lines.extend(["", "### Commits", "", "| Commit | Subject | Session | Model | Prompts | Prompt Log |", "| --- | --- | --- | --- | --- | --- |"])

        for row in commit_rows:
            short_sha = row["sha"][:8]
            commit_url = f"{server_url}/{repo}/commit/{row['sha']}"
            safe_subj = row["subject"].replace("|", "\\|")
            if row["sessions"]:
                sids = ", ".join(dict.fromkeys(f"`{s['session_id'][:8]}`" for s in row["sessions"] if s["session_id"])) or "-"
                models = ", ".join(dict.fromkeys(s["model"] for s in row["sessions"] if s["model"])) or "-"
                p_count = sum(len(s["prompts"]) for s in row["sessions"])
            else:
                sids = "-"
                models = "-"
                p_count = 0
            if row["linked_files"]:
                flinks = ", ".join(f"[{Path(f).name}]({server_url}/{repo}/blob/{head_sha}/{f})" for f in row["linked_files"])
            else:
                flinks = "-"
            lines.append(f"| [`{short_sha}`]({commit_url}) | {safe_subj} | {sids} | {models} | {p_count} | {flinks} |")

        lines.extend(["", "### Steering Prompts", ""])
        for rel in matched_files:
            meta = prompt_files.get(rel, {})
            seen_prompts = set()
            session_headers = []
            prompt_blocks = []
            for c_meta in meta.get("commits", []):
                for s in parse_note_sessions(c_meta.get("note", "")):
                    sh = f"`{s['session_id'][:8]}` ({s['harness']} / {s['model']})"
                    if sh not in session_headers:
                        session_headers.append(sh)
                    for ts, ptext in s["prompts"]:
                        key = (s["session_id"], ts, ptext)
                        if key not in seen_prompts:
                            seen_prompts.add(key)
                            prompt_blocks.append(format_prompt_line(ts, ptext))
            lines.append(f"<details><summary>{Path(rel).name} ({len(prompt_blocks)} prompt(s))</summary>\n")
            if session_headers:
                lines.append("Sessions: " + ", ".join(session_headers) + "\n")
            lines.extend(prompt_blocks or ["_No steering prompts found in metadata._\n"])
            lines.append("</details>\n")

        summary = "\n".join(lines)
    else:
        details_url = ""
        conclusion = "neutral"
        title = "No prompt log recorded for these commits"
        summary = (
            "No matching `prompts/*.md` export was found for the commits in this run.\n\n"
            "If this work was AI-assisted, export and commit the prompt log with:\n"
            "```bash\ngit prompt-log export --commit\n```"
        )

    if len(summary) > MAX_SUMMARY_LEN:
        summary = summary[: MAX_SUMMARY_LEN - 64] + "\n\n_(Summary truncated due to GitHub Check Run size limit.)_"

    commit_checks = []
    earlier_rows = [row for row in commit_rows if row["sha"] != head_sha][-MAX_COMMIT_CHECKS:]
    for row in earlier_rows:
        c_sha = row["sha"]
        c_url = f"{server_url}/{repo}/commit/{c_sha}"
        if row["linked_files"]:
            c_primary = row["linked_files"][0]
            c_details_url = f"{server_url}/{repo}/blob/{head_sha}/{c_primary}"
            c_conclusion = "success"
            c_title = f"Prompt log linked: {c_primary}"
            c_lines = [
                f"**Commit:** [`{c_sha[:8]}`]({c_url}) {row['subject']}",
                "",
                "### Linked Prompt Logs",
                "",
            ]
            for rel in row["linked_files"]:
                meta = prompt_files.get(rel, {})
                file_url = f"{server_url}/{repo}/blob/{head_sha}/{rel}"
                exported_at = meta.get("exported_at", "unknown")
                import_cmd = meta.get("import_command", f"git prompt-log import {rel}")
                c_lines.append(f"- **[{rel}]({file_url})** (exported `{exported_at}`)")
                c_lines.append(f"  - Import: `{import_cmd}`")
            if row["sessions"]:
                c_lines.extend(["", "### Steering Prompts", ""])
                for s in row["sessions"]:
                    c_lines.append(f"- **Session:** `{s['session_id']}` ({s['harness']} / {s['model']})")
                    for ts, ptext in s["prompts"]:
                        c_lines.append(format_prompt_line(ts, ptext))
            c_summary = "\n".join(c_lines)
        else:
            c_details_url = ""
            c_conclusion = "neutral"
            c_title = "No prompt log recorded for this commit"
            c_summary = (
                f"**Commit:** [`{c_sha[:8]}`]({c_url}) {row['subject']}\n\n"
                "No matching `prompts/*.md` export was found for this commit."
            )
        if len(c_summary) > MAX_SUMMARY_LEN:
            c_summary = c_summary[: MAX_SUMMARY_LEN - 64] + "\n\n_(Summary truncated due to GitHub Check Run size limit.)_"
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
