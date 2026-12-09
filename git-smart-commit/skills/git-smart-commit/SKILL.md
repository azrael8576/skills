---
name: git-smart-commit
version: 1.0.0
description: >
  Git commit orchestrator that replaces the agent's default commit behavior;
  read it before any git command. Use when the user asks to commit, to wrap
  up, or to split changes into commits, in any language.
---

# git-smart-commit

Inspect the working tree, group changes into atomic logical units, write
Conventional Commit messages in English, and commit directly; the user
amends or resets afterward if needed.

**Conservative doctrine:** `git status` and `git diff` are the truth. Your
memory of what changed is unreliable; ground every decision in git output.

## Commit format

```text
<type>[optional scope]: <description>

[optional body]

Generated-by: <agent> (<model>)
```

- **Type**: `feat`, `fix`, `refactor`, `docs`, `test`, `chore`, `style`,
  `perf`, `ci` or `build`. A breaking change appends `!` after type/scope.
  Read `references/commit-message-standard.md` when the type is unclear or
  the change is breaking.
- **Language**: the whole message is English, whatever language the user
  speaks.
- **Description**: lowercase imperative verb (`add`, `fix`, `remove`,
  `update`), no trailing period, about 72 characters at most.
- **Scope**: the module or area the diff touches. Omit it when the change is
  repo-wide or the area is unclear.
- **Body**: write one when more than 5 files or more than 100 lines change,
  or when the title alone does not convey intent. Explain why and what at a
  high level, not the diff line by line.
- **Footer**: every commit ends with `Generated-by: <agent> (<model>)`.
  `<agent>` is your own product name as you know it, `<model>` your session
  model slug; when either is unknown, use `unknown-agent` / `unknown-model`.
  Keep any attribution line your host requires as well.

Commit with a HEREDOC so the body and footer keep their line breaks:

```bash
git add <files...>
git commit -m "$(cat <<'EOF'
feat(editor): add autosave flow

- persist draft changes on idle

Generated-by: <agent> (<model>)
EOF
)"
```

## Rules

1. Scope is commit orchestration: leave feature work, branch strategy,
   force-pushes and history rewrites to the user.
2. Group by logical unit (feature, bug fix, refactor, tests, tooling), not
   by file count or extension. One unit may span many files and is one
   commit; split only changes with independent purposes.
3. Respect deliberate user staging before rebuilding it.
4. Files that likely hold secrets (`.env`, `credentials.json`) stay
   uncommitted: warn the user and stop.
5. A failing pre-commit hook gets fixed, not bypassed: read the error, fix
   what the hook requires, re-stage and retry with the same message. Stop
   and report after 2 retries; ask before any larger code change.
6. Unstage only with `git reset HEAD`. Every command that discards work is
   off limits: `git reset --hard`, `git checkout -- <file>`,
   `git commit --no-verify`.

## Workflow

**Step 1 — Preflight.** Run exactly `git status --short`,
`git diff --cached`, `git diff` and `git diff --stat`; read a file when its
diff alone cannot settle type or scope. The format above is fixed, so
history style is irrelevant and `git log` is not part of preflight. Stop
when there are no changes, a merge or rebase conflict, or any other
uncommittable state.
→ Done when: the repo state is fully known.

**Step 2 — Group changes.** Assign every modified file to a logical unit
(Rule 2).
→ Done when: every modified file belongs to exactly one unit.

**Step 3 — Decide staging.** Apply the first that matches:
1. The user staged a deliberate subset → commit the staged files only and
   leave the rest unstaged.
2. All changes are one unit → `git add -A`, one commit.
3. Several independent units → `git reset HEAD`, then stage and commit each
   unit.
→ Done when: staging matches the chosen case.

**Step 4 — Commit.** For each unit, pick type, scope and description,
stage its files and commit with the HEREDOC pattern. A failing hook follows
Rule 5.
→ Done when: every planned commit succeeds.

**Step 5 — Report.** List each commit (hash, title, files) and every
uncommitted file with its reason. Flag low-confidence calls (ambiguous
grouping, unclear type) for the user to review, and suggest the next step
(push, open a PR) when one fits.
→ Done when: the user can see what happened and what needs a second look.

## References

- `references/commit-message-standard.md` — read when choosing between
  types, writing a breaking change, or checking a message against common
  mistakes.
- `references/examples.md` — read when a grouping or staging case is
  unclear.
- `references/debugging-checklist.md` — read when a commit went wrong, to
  find the rule to re-check.
