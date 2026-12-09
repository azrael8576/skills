# Error Contract

On any documented `error_type`, **hard stop**. Show `error_type`, failed stage,
and direct remediation. Stage 8 cleanup still runs once `prepare` has returned
a `run_dir`.

## GitHub CLI error codes

`gh-unavailable`, `gh-auth-failed`, `gh-permission-denied`,
`gh-diff-fetch-failed`, `gh-comments-fetch-failed`, `gh-post-failed`.

## Local workflow error codes

`invalid-pr-url`, `ambiguous-pr-url`, `workspace-mismatch`,
`review-guide-missing`, `no-review-rule`, `artifact-write-failed`,
`worktree-failed`, `prompt-injection-detected`, `review-validation-failed`.

`ambiguous-pr-url` is raised by the agent before `prepare`; every other code
comes from `review_run.py`.

## Remediation beyond SKILL.md

- `gh-unavailable`: install or upgrade the GitHub CLI to 2.48 or later
  (`gh --version`), then rerun.
- `gh-auth-failed`: run `gh auth login` for github.com. With several accounts,
  `gh auth switch` to one that can read the repository and comment on the PR.
- `gh-permission-denied`: the active `gh` account cannot read the PR, its target
  branch or the repository; switch accounts or request access.
- `gh-diff-fetch-failed`: also missing, invalid or mismatched snapshot SHAs, a
  PR head that moved during the fetch, more than 3000 changed files, or files
  GitHub returned without diff text (too large). Retry with a new invocation
  after the PR data settles.
- `gh-comments-fetch-failed`: the PR's review comments, reviews or
  conversation comments could not be listed. Check the account's access to
  the PR, then retry with a new invocation.
- `invalid-pr-url`: pass one `https://github.com/{owner}/{repo}/pull/{number}`
  URL.
- `ambiguous-pr-url`: the message holds several PR URLs; ask which one to
  review.
- `worktree-failed`: also an unavailable exact source SHA, a HEAD mismatch,
  an unreachable merge base, or a local `git diff` whose changed files differ
  from GitHub's list. Verify commit and remote access; the review runs only
  at the exact SHA, never at the latest branch.
- `artifact-write-failed`: also local run allocation, invalid paths,
  symlink or ownership mismatch, and eval persistence failures. Fix the
  reported path, space or permission issue, and keep any reported unarchived
  directory.
- `gh-post-failed`: `post` already retried once. The validated
  `output/review.md` is kept until Stage 8; check that the active `gh`
  account can comment on the PR, then start a new invocation (a run posts
  at most once).
- `review-validation-failed`: the draft failed the structure check, the
  Review Output Gate or the length limit. Show each failure and the draft;
  nothing was posted.
