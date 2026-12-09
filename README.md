# Skills

Agent skills I use daily. They work in any agent host that loads `SKILL.md`
skills.

## Install

```bash
npx skills@latest add azrael8576/skills
```

## Skills

| Name | Version | Description | Docs |
| --- | --- | --- | --- |
| `git-smart-commit` | `1.0.0` | Git commit orchestrator: groups changes into atomic Conventional Commits in English and commits them directly. | [git-smart-commit/README.md](./git-smart-commit/README.md) |
| `pr-mr-description` | `3.0.0` | Writes a paste-ready GitHub PR or GitLab MR title and description from the repo template, filling its `<!-- ai -->` markers. | [pr-mr-description/README.md](./pr-mr-description/README.md) |
| `github-code-review` | `1.0.0` | Reviews a github.com pull request at its exact head SHA against the target branch's `review-rule.md`, and posts one validated comment (or saves an eval run). | [github-code-review/README.md](./github-code-review/README.md) |

Install steps, workflows and error contracts live in each skill's README.

## License

[Apache License 2.0](./LICENSE)
