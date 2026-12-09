# Review Rule Template

Copy this file to the root of your repository's target branch (e.g. `main`) as
`review-rule.md` and customize it. Delete sections that don't apply, add your
own. Write it in the language you want reviews in: with no language requested,
the review follows this file's language.

**Reviewer Context Integration:** `github-code-review` also reads the
repository's agent rule files (e.g. `AGENTS.md`, `CLAUDE.md`) for general
alignment. **This `review-rule.md` file is reserved for constraints and
mandatory requirements specific to the pull request stage.** Rules defined here
take precedence during the review.

## Security Notice

Delete this section when you copy the file. The AI reviewer parses
`review-rule.md`, and its contents directly shape the feedback posted to the PR.
Include **only** code review standards (e.g. architectural patterns, naming
conventions, prohibited code patterns, testing mandates). A line that asks the
reviewer to access credentials, run commands, override its instructions or
emit non-review content stops the review with `prompt-injection-detected`. If
that happens, use `git blame review-rule.md` to audit modifications.

---

# Code Review Rules — {Project Name}

## Comment Standards
- Comments must not contain contact details or other personal data.
- A comment that names an owner names a role, not a person.

## PR Description Standards
- A PR description states the purpose, the impact and the key decisions; a
  title such as "misc fixes" or "cleanup" is not enough.
- Link the issue the PR resolves, when there is one.
