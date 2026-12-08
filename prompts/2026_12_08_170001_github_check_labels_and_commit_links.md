# Prompt Log Export 2026-12-08 17:00:01 UTC

- **Generator:** [git-prompt-log](https://github.com/parasti/git-prompt-log)
- **Export command:** `git prompt-log export --range 'HEAD~1..HEAD' --commit --slug github_check_labels_and_commit_links`
- **Import command:** `git prompt-log import prompts/2026_12_08_170001_github_check_labels_and_commit_links.md`

---

- **Session:** `160e48be-9154-4683-95c1-7956f9204285`
- **Harness:** Antigravity CLI 1.5.26
- **Model:** Gemini 4 Neon (High)

## Commits

- `5cc35e82` ci(github): split prompt log checks into 'contains prompt log' and 'listed in a prompt log'

## Steering Prompts

#### [2026-12-08 16:21:19 UTC]

> Tweak the check labels. I've updated my understanding: one check runs on the prompt log commit - that action dispatches checks for the commits associated with the prompt log. Then, for each prompt-linked commit, a check runs that links back to the prompt log commit/file. Correct?

#### [2026-12-08 16:28:33 UTC]

> Oh shit, I guess I didn't fully grasp it. So do any checks even run on the prompt log commit itself if its not the head commit?

#### [2026-12-08 16:31:50 UTC]

> I definitely want checks for all commits listed in the prompt log's metadata. Basically I want a note on the prompt log commit that is something like this commit contains a prompt log and these commits are listed in it, while each commit listed gets a note that is something like this commit was found listed in a prompt log such and such on commit such and such. Make sense?

#### [2026-12-08 16:56:39 UTC]

> check run names: 1) "contains prompt log" - is fine, 2) prompt log found - better use something like "listed in a prompt log", to avoid confusion about what is found. for human commits just skip the check entirely. don't go crazy on the data you include (e.g. subject is useless, it is always something like "prompts: ...").

#### [2026-12-08 16:59:40 UTC]

> Commit atomically, then export and commit the prompt log.

Commits:
- `5cc35e82` ci(github): split prompt log checks into 'contains prompt log' and 'listed in a prompt log'

<!-- git-prompt-log:metadata
{
  "version": 1,
  "exported_at": "2026-12-08 17:00:01 UTC",
  "export_command": "git prompt-log export --range 'HEAD~1..HEAD' --commit --slug github_check_labels_and_commit_links",
  "import_command": "git prompt-log import prompts/2026_12_08_170001_github_check_labels_and_commit_links.md",
  "commits": [
    {
      "hash": "5cc35e82c1e463df9b0c5479d635e9afc8a5dc81",
      "subject": "ci(github): split prompt log checks into 'contains prompt log' and 'listed in a prompt log'",
      "note": "Assistant-Session: 160e48be-9154-4683-95c1-7956f9204285\nAssistant-Harness: Antigravity CLI 1.5.26\nAssistant-Model: Gemini 4 Neon (High)\nAssistant-Recorded: 2026-12-08 16:59:58 UTC\n\nAssistant-Prompts:\n  [2026-12-08 16:59:40 UTC] Commit atomically, then export and commit the prompt log.\n  [2026-12-08 16:56:39 UTC] check run names: 1) \"contains prompt log\" - is fine, 2) prompt log found - better use something like \"listed in a prompt log\", to avoid confusion about what is found. for human commits just skip the check entirely. don't go crazy on the data you include (e.g. subject is useless, it is always something like \"prompts: ...\").\n  [2026-12-08 16:31:50 UTC] I definitely want checks for all commits listed in the prompt log's metadata. Basically I want a note on the prompt log commit that is something like this commit contains a prompt log and these commits are listed in it, while each commit listed gets a note that is something like this commit was found listed in a prompt log such and such on commit such and such. Make sense?\n  [2026-12-08 16:28:33 UTC] Oh shit, I guess I didn't fully grasp it. So do any checks even run on the prompt log commit itself if its not the head commit?\n  [2026-12-08 16:21:19 UTC] Tweak the check labels. I've updated my understanding: one check runs on the prompt log commit - that action dispatches checks for the commits associated with the prompt log. Then, for each prompt-linked commit, a check runs that links back to the prompt log commit/file. Correct?"
    }
  ]
}
-->
