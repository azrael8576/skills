# git-smart-commit

Version: `1.0.0`

Git commit orchestrator. Replaces the agent's default commit behavior: it
inspects the working tree, groups changes into atomic logical units, writes
Conventional Commit messages in English, and commits without asking for
confirmation. It trusts `git status` / `git diff` over the agent's memory of
what it changed.

Triggers on commit intent in any language, e.g. "commit this", "wrap up",
"split commits".

## Install

```bash
npx skills@latest add azrael8576/skills --skill git-smart-commit
```

## Use

Ask your agent to commit, e.g. "commit this" or "split these into commits".
It runs a fixed preflight, groups the changes, commits each group and
reports the commits plus anything it left uncommitted. It commits without
asking first; amend or reset afterward if a group is wrong.

## Commit Format

```text
<type>[optional scope]: <description>

[optional body]

Generated-by: <agent> (<model>)
```

Types: `feat`, `fix`, `refactor`, `docs`, `test`, `chore`, `style`, `perf`,
`ci`, `build`. Full rules live in
[SKILL.md](./skills/git-smart-commit/SKILL.md).

## File Layout

```text
git-smart-commit/
├── README.md
└── skills/git-smart-commit/
    ├── SKILL.md
    ├── evals/evals.json
    └── references/
        ├── commit-message-standard.md
        ├── debugging-checklist.md
        └── examples.md
```
