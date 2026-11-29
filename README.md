# git-prompt-log

`git-prompt-log` records prompt timelines on commits via `git notes` to enable clean, deterministic prompt attribution.

---

## Getting Started

### Installation

Clone and run the installer:

```bash
git clone https://github.com/parasti/git-prompt-log.git
cd git-prompt-log
./install.sh
```

`./install.sh` installs the binary into `~/.local/bin/` and prompts before installing the assistant skill globally. Prompt note hooks and rewrite configs are initialized per repository via `git prompt-log init`.

### Quickstart: Try It On This Repo

`git-prompt-log` is built and developed using `git-prompt-log`. Since Git notes are not cloned by default ([and should not be](#why-export-and-import-instead-of-pushing-notes)), initialize the repository and import our exported prompt logs to inspect the real prompts that built this codebase:

```bash
# 1. Enable prompt logging in this repo (installs hooks & notes rewrite config):
git prompt-log init

# 2. Import past prompt notes:
git prompt-log import prompts/*.md

# 3. View the commit history with prompt timelines in rich color:
git prompt-log

# Pass standard git log options (e.g. limit commit count):
git prompt-log -n 5

# View cumulative prompt history per commit:
git prompt-log --prompt-full
```

#### Try Live Prompt Recording

Now that the hooks are installed, see automated prompt tracking in action:

1. Ask your coding assistant (e.g. Google Antigravity, Claude Code, Opencode) to make a change and commit it:
   > *"Add a small doc improvement to the README and commit it"*

2. Look at the log again:
   ```bash
   git prompt-log log -n 1
   ```
   Notice that the newly created commit automatically carries the exact steering prompt you gave your assistant!

If you make commits manually instead of letting the assistant commit, attach the session prompts afterward with `git prompt-log record`:

```bash
git commit -m "refactor: clean up helper functions"
git prompt-log record

# Or retroactively record across multiple branch commits at once
git prompt-log record main..HEAD
```

### The Day-to-Day Workflow

In practice, **you will almost never run `record` yourself**. Once enabled in a repository, `git-prompt-log` works completely automatically in the background:

1. **Prompt and commit naturally:** When your coding assistant (e.g. Google Antigravity, Claude Code, Opencode) authors a commit, the `.git/hooks/post-commit` hook automatically detects the active session, extracts the steering prompt that guided the work, and attaches it as a git note. Regular human commits are unaffected.
2. **Rebasing and squashing just work:** When you rebase, squash, or amend commits, Git invokes the `.git/hooks/post-rewrite` hook, which automatically preserves and merges prompt chains in reverse-chronological order.
3. **Inspect anytime:**
   ```bash
   # View recent commits and their active steering prompts:
   git prompt-log

   # Standard git log also includes prompt notes:
   git log -n 1
   ```

### Inspecting Commits & Prompt History

Invoking `git prompt-log` without arguments defaults to streaming `git log` interleaved with formatted prompt blocks:

```bash
# Stream git log with prompt notes:
git prompt-log

# Forward arbitrary native git log options and revision ranges:
git prompt-log -n 5
git prompt-log -p
git prompt-log --stat
git prompt-log --graph main..HEAD

# View cumulative prompt history instead of only the last 4 prompts:
git prompt-log --prompt-full
# or explicit subcommand:
git prompt-log log --prompt-full

# Inspect a single commit's prompt note in isolation:
git prompt-log show HEAD

# Interleave session prompts and branch commits into a unified chronological timeline:
git prompt-log timeline
git prompt-log timeline main..HEAD
```

#### Pager Control
`git prompt-log` streams output through Git's configured pager (`less -FRX`, `GIT_PAGER`, or `core.pager`). When piping or redirecting output (e.g. `git prompt-log | head`), paging is disabled automatically. To bypass the pager explicitly in interactive terminals, use Git's native flag or environment:
```bash
git --no-pager prompt-log
GIT_PAGER=cat git prompt-log
```
*(No custom `--no-pager` flag is used, ensuring 100% compatibility with native Git arguments.)*

### Pull Requests & Collaboration (Export & Import)

Git notes are not pushed or fetched by default during standard `git push` or GitHub PR workflows (see [Why Export and Import Instead of Pushing Notes?](#why-export-and-import-instead-of-pushing-notes)):

1. **Export for PR Review:** Before opening a PR, package the accumulated prompt notes into a Markdown log on your branch:
   ```bash
   git prompt-log export --commit
   ```
   This writes `prompts/YYYY_MM_DD_HHMMSS_<slug>.md` and commits it to your branch, giving reviewers full visibility into your prompt history alongside code diffs.

   * **Overwrite / Update Existing Export:** If you exported earlier in the session and want to update the log file in-place with cumulative PR work:
     ```bash
     git prompt-log export --overwrite --commit
     ```
   * **Incremental Export:** If you want a separate, non-overlapping prompt log covering only commits made since the previous export:
     ```bash
     git prompt-log export --incremental --commit --slug "<slug>"
     ```

2. **Re-hydrate on Merge (Maintainer):** When the PR merges into `main` (even if squashed or rebased via GitHub's web UI), restore the notes on `main`:
   ```bash
   # Re-hydrate prompt logs (e.g. via shell glob):
   git prompt-log import prompts/*.md

   # Or re-hydrate a specific log file:
   git prompt-log import prompts/YYYY_MM_DD_HHMMSS_<slug>.md

   # Preview imports without modifying git notes:
   git prompt-log import --dry-run prompts/*.md

   # Import from standard input (--stdin or '-'):
   git prompt-log export --stdout | git prompt-log import --stdin
   cat prompt-log.md | git prompt-log import -
   ```
   The tool matches commits by commit subject or hash and re-attaches prompt provenance into `refs/notes/commits`.

### Why Export and Import Instead of Pushing Notes?

Git notes are ideal for local, non-invasive metadata storage, but pushing `refs/notes/*` directly to shared remotes creates several major problems that export and import solve:

1. **Privacy & Preventing Leaks:** Your local `refs/notes/commits` ref is repository-wide. It contains prompt notes for *all* local commits, including unpushed experiments, private feature branches, and sensitive queries you never intended to publish. Pushing the notes ref is an all-or-nothing operation that risks leaking private prompts. Exporting packages only the prompts for the specific branch and PR you intend to share.
2. **PR Workflow Friction:** Pushing notes alongside branches is painful. You have to push both the branch and the notes ref (`git push origin my-branch refs/notes/*`), pull request interfaces have no concept of dual-ref submissions, and concurrent note pushes by teammates cause non-fast-forward rejections that require tedious `git notes merge` steps. With export, prompt history is just a standard file in your branch—one ordinary `git push` handles everything.
3. **Invisibility:** Git notes are completely invisible in GitHub, GitLab, and Bitbucket pull request diffs and web interfaces. Reviewers cannot see the prompts that generated the code or leave comments on them. An exported Markdown file in `prompts/` lives directly in the PR diff alongside the code.
4. **Surviving GitHub Squash & Rebase:** When a pull request is squashed or rebased via GitHub's web UI, GitHub generates brand new commit SHAs on `main`. Remote Git notes attached to your branch commits are left behind and orphaned. Because the exported Markdown log is committed to the repository, maintainers can run `git prompt-log import` on `main` to match commits by subject and re-hydrate prompt notes onto the new commits.

### Enable in Any Repository

To enable prompt logging in any other project:

```bash
cd my-project
git prompt-log init
```

This single command:
1. Installs `.git/hooks/post-commit` to record prompts when an assistant commits (no-op during human commits; skip with `--no-post-commit`).
2. Installs `.git/hooks/post-rewrite` so Git automatically reconciles notes on rebase/squash.
3. Configures repository-scoped Git notes rewriting (`notes.rewrite.rebase = true`, `notes.rewriteRef = refs/notes/commits`).
4. Optionally installs `.github/workflows/prompt-log-check.yml` when `--github-check` is passed (`git prompt-log init --github-check`), adding a **Prompt Log** GitHub Check Run on PRs and pushes to `main`/`master` that links commits to their matching `prompts/*.md` file and displays session/prompt metadata.

---

## Note Schema

```text
Assistant-Session: 9674eda6-390f-4b1d-9910-72bec1843401
Assistant-Harness: Antigravity CLI 1.1.25
Assistant-Model: Gemini 3.8 Flash (High)
Assistant-Recorded: 2026-09-04 01:03:57 UTC

Assistant-Prompts:
  [2026-09-04 01:09:25 UTC] Let's implement this.
  [2026-09-04 01:03:57 UTC] Pivot camera around ball origin
```

When multiple commits are squashed across different sessions, each session is preserved sequentially separated by `---`:

```text
Assistant-Session: 147638d8-6fb3-46df-a685-441b1aec2349
Assistant-Harness: Antigravity CLI 1.1.24
Assistant-Model: Gemini 3.8 Flash (High)
Assistant-Recorded: 2026-09-02 18:30:12 UTC

Assistant-Prompts:
  [2026-09-02 18:25:01 UTC] Refactor camera mapping

---

Assistant-Session: 9674eda6-390f-4b1d-9910-72bec1843401
Assistant-Harness: Antigravity CLI 1.1.25
Assistant-Model: Gemini 3.8 Flash (High)
Assistant-Recorded: 2026-09-04 01:03:57 UTC

Assistant-Prompts:
  [2026-09-04 01:02:10 UTC] Fix pitch clamping
```

---

## Session Prompt Management (Exclusions & Retraction)

You can discover, inspect, exclude, or restore individual prompts from assistant sessions using the `session` subcommand:

```bash
# List candidate agent sessions matching the current repository / worktree (up to 5 most recent)
git prompt-log list-sessions

# List prompts in the active (or latest matching) session with 1-based index numbers
git prompt-log session

# Inspect prompts in a specific session
git prompt-log session --session <session-id>

# View unified chronological timeline interleaving prompts and branch commits
git prompt-log session --commits
git prompt-log session --commits main..HEAD

# Interactively tick off prompts to exclude (arrow keys to move, Space to toggle, Enter to save)
git prompt-log session -i
# or:
git prompt-log session drop -i

# Mark a specific prompt turn (e.g. #2) as excluded from this session
git prompt-log session drop 2

# Exclude prompts matching a specific pattern for this session
git prompt-log session drop "Commit"

# Restore a previously excluded prompt
git prompt-log session undrop 2

# Clear all session-specific exclusions
git prompt-log session clear
```

Session exclusions are persisted in `prompt-log-excludes.json` alongside the session data, and prompt notes across all commits in the session trail are automatically refreshed (or a specific commit/range using `-c`).

### Always-Skip Patterns (Git Config)

By default, `git-prompt-log` automatically skips routine recurring steering and acknowledgment prompts:
- `^[Yy]es\.?$`
- `^[Dd]o it\.?$`
- `^[Oo][Kk]\.?$`
- `^[Rr]esume\.?$`

To permanently and automatically skip additional recurring prompts across all recordings without needing manual session drop commands, configure one or more `prompt-log.exclude` regex patterns:

```bash
# Add an exclusion pattern for the current repository (replaces default patterns)
git config --add prompt-log.exclude "^(?i)commit$"

# Or configure globally across all repositories
git config --global --add prompt-log.exclude "^(?i)commit$"

# Retain default patterns alongside custom patterns
git config prompt-log.defaultExcludes true

# Disable all exclusions (record every prompt)
git config prompt-log.exclude ""
# or:
git config prompt-log.defaultExcludes false
```

Configuring `prompt-log.exclude` overrides and replaces the default patterns unless `prompt-log.defaultExcludes` is explicitly set to `true`. Any prompt matching an active pattern will be automatically omitted by the post-commit hook and `git prompt-log record`.

### Auto-Redaction & Content Sanitization (Git Config)

To automatically replace sensitive strings, personal directory paths, internal hostnames, or credentials with placeholders (e.g. replacing `/Users/username` with `~` or masking API keys) across notes and exports, configure one or more `prompt-log.redact` rules:

```bash
# Replace personal home directory paths with ~ (current repo or globally)
git config --add prompt-log.redact "/Users/username => ~"
git config --global --add prompt-log.redact "/Users/username => ~"

# Replace Linux home directory paths
git config --global --add prompt-log.redact "/home/[^/]+ => ~"

# Mask credentials or tokens (pattern => replacement)
git config --add prompt-log.redact "ghp_[a-zA-Z0-9]{36} => [GITHUB_TOKEN]"
git config --add prompt-log.redact "internal-host\.corp\.net => [INTERNAL_HOST]"

# If replacement is omitted, it defaults to [REDACTED]
git config --add prompt-log.redact "sk-[a-zA-Z0-9]+"

# Clear all configured redactions
git config prompt-log.redact ""
```

Rules support `<pattern> => <replacement>` (or `<pattern> -> <replacement>`), evaluated as regular expressions with automatic fallback to literal string replacement if invalid regex syntax is encountered.

Configured redactions are applied automatically when recording prompt notes (sanitizing notes on disk), when displaying notes in `git prompt-log` / `git prompt-log show`, when inspecting prompts in `git prompt-log session`, and when exporting via `git prompt-log export`.

Ad-hoc redactions can also be passed via the CLI:
```bash
# Redact on record
git prompt-log record -m "Query on internal-host.corp.net" --redact "internal-host.corp.net => [INTERNAL_HOST]"

# Redact during export
git prompt-log export --stdout --redact "/Users/username => ~"
```

### Manual Filtering & Editing

Prompts can also be filtered or modified retroactively via the CLI:

- `git prompt-log record <range>` or `--range <range>`: Record notes across a commit range (e.g. `main..HEAD`), attributing prompts up to each commit's author date. Commits without matching prompts in the session timeline (e.g. human commits made prior to or outside the session) are cleanly skipped and left uncorrupted. Use `--session <uuid>` to target a specific session.
- `git prompt-log record --delete` (or `-d`): Delete prompt notes from a commit or range of commits.
- `git prompt-log delete [target]` (or `rm`): Delete prompt notes off a commit or revision range (defaults to `HEAD`).
- `git prompt-log record --drop "<pattern>"`: Exclude prompts matching a regex pattern (works on existing notes or new recordings).
- `git prompt-log record --drop-last <N>`: Drop the last *N* prompts before recording.
- `git prompt-log record --keep-last <N>`: Retain only the last *N* prompts (passing `0` deletes the prompt note).
- `git prompt-log record --until-prompt <N>`: Include prompts up to 1-based index *N* (e.g. `--until-prompt 10`).
- `git prompt-log record --prompts <spec>`: Select specific prompts by index or range matching `session` output (e.g. `-p 1-10`, `-p 1,3,5`).
- `git prompt-log record --date {author,committer}`: Choose which commit date to filter session prompts by (defaults to author date so rebased or amended commits match original prompts).
- `git prompt-log edit HEAD`: Open the note in `$EDITOR` for manual editing.

Note that modifying a single commit's note this way does not alter the underlying session transcript. Any prompts omitted with `--drop` or removed in an editor will return on subsequent commits made during that same session. To exclude prompts persistently across an entire session, use `git prompt-log session drop` instead.

---

## Supported Harnesses

`git-prompt-log` automatically detects and ingests prompts from supported assistant harnesses or manual human entry:

| Harness | Identifier | Signals & Transcripts |
| :--- | :--- | :--- |
| Google Antigravity | `antigravity` | `$AGY_SESSION_ID`, `$ANTIGRAVITY_CONVERSATION_ID`, `$ANTIGRAVITY_VSCODE_HOST`, CLI & VS Code `brain/` |
| Claude Code | `claude` | `$CLAUDE_SESSION_ID`, `~/.claude/projects/`, `$CLAUDE_TRANSCRIPT_PATH` |
| Opencode | `opencode` | `$OPENCODE`, `$OPENCODE_PID`, `$OPENCODE_SESSION_ID`, `~/.local/share/opencode/opencode.db` |
| Manual Entry | `manual` | `-m / --message "..."` or `--stdin` |

### Configuring Your Assistant Harness

You can explicitly specify which assistant harness to use for this repository or globally without relying on environment variables:

```bash
# Set default harness for current repository
git prompt-log harness antigravity
# or via standard git config:
git config prompt-log.harness antigravity

# Or configure globally across all repositories
git prompt-log harness --global antigravity
# or:
git config --global prompt-log.harness antigravity

# Initialize a repository with an explicit default harness
git prompt-log init --harness antigravity

# Or override via environment variable
export PROMPT_LOG_HARNESS=antigravity

# View current configuration, active session, and supported harnesses
git prompt-log harness
git prompt-log harness --json

# Clear configuration to restore auto-detection
git prompt-log harness clear
```

### Manual Prompt Recording (Human or Scripted)

For commits authored manually by humans, migrating historical logs, or piped from external scripts:

```bash
# Record prompt manually on HEAD
git prompt-log record -m "Implement OAuth authentication flow"

# Attach prompt to a specific past commit (e.g. migrating old logs)
git prompt-log record --commit <hash> -m "Prompt from old log" --harness "Tool" --model "Model"

# Pipe prompt via standard input
echo "Refactor database query batching" | git prompt-log record --stdin
cat prompt.txt | git prompt-log record --commit <hash> --stdin --harness "Tool"

# Specify custom harness and model metadata
git prompt-log record -m "Initial schema proposal" --harness "Human" --model "Manual"
```

---

## Deinitialization & Uninstallation

To remove Git hooks and repository configuration:

```bash
# Remove post-rewrite and post-commit hooks from the current repository
git prompt-log deinit

# Completely remove hooks, unset local git notes config, and delete local skill
git prompt-log deinit --all

# Remove the GitHub Check Run workflow (.github/workflows/prompt-log-check.yml)
git prompt-log deinit --github-check
```

*(Note: `uninstall` is supported as an alias for `deinit`, and `install` is supported as an alias for `init`.)*

To remove the CLI binary from your machine:

```bash
./uninstall.sh
```
