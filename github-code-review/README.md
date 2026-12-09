# github-code-review

Version: `1.0.0`

Code review for github.com pull requests. `gh` fetches the PR context, a
detached worktree is built at the exact PR head SHA, and the same agent works
through the change in the **review phase**: it reads the change file by file
with git and writes the problems to `findings.json`, then renders them into
the review, which is posted back to the PR once validation passes. `--eval`
runs the same pipeline but saves every artifact instead of posting.

Only `https://github.com/{owner}/{repo}/pull/{number}` URLs are in scope; any
other URL stops at Stage 1 (`prepare`) with `invalid-pr-url`.

## Architecture

| Component | Responsibility |
| --- | --- |
| Skill agent (`SKILL.md`) | Only the judgment steps: the review rule gate (Stage 3), finding (Stage 4) and render (Stage 5). Mechanical work goes to the script; the agent never copies the review or the brief. |
| `scripts/review_run.py` | Five calls. `prepare` (Stage 1): parse the PR URL, match `origin` or `upstream` (host and `owner/repo`) to the PR repository, check `gh` 2.48+, allocate the run. `stage2` (Stage 2): read the PR through `gh api` into seven input files and `execution/pr-snapshot.json`, build the exact-SHA worktree (fork heads via `refs/pull/<n>/head`) and merge base, check that the local `git diff` matches the PR's file list, best-effort `codegraph init`, render the paths-only review brief. `finalize` (Stage 6): structure check, Review Output Gate and comment length; only a pass writes `output/review.md`. `post` (Stage 7, normal only): post that file as one PR comment. `finish` (Stage 8): keep eval assets and clean up. Every step lands in `execution/stages.jsonl`. |
| Review phase (`references/finding-guide.md`, `references/review-format.md`, `references/review-brief.md`) | Stages 4 and 5, run by the same agent and model as the pipeline. Finding: read `git diff BASE_SHA SOURCE_SHA -- <path>` per file and write only atomic problems to `output/findings.json`. Render: read only the findings and the brief's parameters and write `output/review-draft.md`. Each step can be changed and evaluated on its own. |

The whole review stays in one agent, with no review subagent, so it runs on
the model the user picked. PR content reaches the review only as artifact
paths and the worktree (paths-only). Every documented `error_type` stops the
run; there is no fallback review.

## Requirements

- macOS or Linux
- Git >=2.36, uv, Python >=3.10 (the scripts use only the standard library)
- [GitHub CLI](https://cli.github.com/) >=2.48, logged in: `gh auth login`.
  The comment is posted as the active `gh` account (`gh auth switch` to change it).
- Optional: Codegraph (`npx @colbymchenry/codegraph`); the review uses its
  explore tool when the agent host offers one, else the `codegraph` CLI

`gh` runs with your token, and an agent's shell can use it too; the skill
only guarantees that the comment it posts passed every gate. To limit what
an agent can do, run it with a [fine-grained token](https://github.com/settings/personal-access-tokens)
scoped to the repository with only *Pull requests: read and write* and
*Contents: read*, e.g. `GH_TOKEN=<token>`.

## Install

```bash
npx skills@latest add azrael8576/skills --skill github-code-review
```

Or copy `skills/github-code-review/` into your agent host's skills directory.

Add `review-rule.md` to the PR's **target branch** (e.g. `main`), starting from
[`references/review-rule-template.md`](./skills/github-code-review/references/review-rule-template.md).

## Use

Run from a local clone of the PR repository. In a fork clone, `upstream` may
point at the PR repository instead of `origin`. Invoke the skill with the PR
URL; in hosts with slash commands:

```text
/github-code-review https://github.com/your-org/your-repo/pull/123
/github-code-review --eval https://github.com/your-org/your-repo/pull/123
```

Every invocation is a full run with its own UUID, inputs, worktree and
result, even for the same PR and SHA. The review reads only the fixed PR head
SHA, never a branch that moved after the fetch.

The review is written in the language you ask for, else the language of the
target branch's `review-rule.md`, else English. The language you chat in does
not change it. Traditional Chinese reviews get extra wording rules from
[`references/zh-TW.md`](./skills/github-code-review/references/zh-TW.md).

The eval run directory has a clickable `README.md`, a machine-readable
`run.json` and the input fingerprint. It keeps the seven inputs, the review
brief, `findings.json`, the draft, validation results, gate evidence, the
`gh` response, `stages.jsonl`, a skill snapshot and the Codegraph index; it
keeps no Git repo, so reproduce from the fixed SHAs. Full contract:
[`run-artifacts.md`](./skills/github-code-review/references/run-artifacts.md).

## Pipeline

```text
Stage 1  prepare: parse PR URL + check workspace remote + gh + run paths
Stage 2  stage2: fetch PR artifacts through gh + worktree + Codegraph + brief
Stage 3  Security gate on target review rule
Stage 4  Finding: follow finding-guide, write findings.json
Stage 5  Render: follow review-format, write the draft
Stage 6  finalize: validate review output
Stage 7  Normal: post through review_run.py; eval: save intended comment
Stage 8  finish: keep eval assets, clean temporary files
Final    Show status, Verdict and links
```

Eval runs are kept under `~/cr-evals/github.com/<owner>/<repo>/pr-<number>/`
(`--eval-root` changes the root).

### Codegraph

Codegraph is best effort. `stage2` runs `npx --yes @colbymchenry/codegraph
init --yes <worktree>` from the run's temp directory, so a `.npmrc` or
`package.json` in the PR never configures it:

- Success → `CODEGRAPH_AVAILABLE=true`. The finding phase finds related code
  with Codegraph first (`finding-guide.md` §1.4).
- Failure, timeout, no `npx`, or a PR that ships its own `.codegraph/` →
  `CODEGRAPH_AVAILABLE=false`. The pipeline continues with Read/grep.

The posted review looks the same either way.

### Gates

- **Stage 3**: the agent reads the target branch's `review-rule.md` line by
  line against `references/security-gates.md`; anything suspicious stops the
  run with `prompt-injection-detected`.
- **Stage 6**: `finalize` runs the structure check
  (`scripts/validate_review_structure.py`), the Review Output Gate and the
  65,536-character comment limit, and confirms Stages 4 and 5 wrote nothing
  but the findings and the draft. A missing or malformed `findings.json`
  never blocks posting; it only feeds render and eval. Only a full pass
  writes `output/review.md`, and only that file is posted.

Review Output Gate rules (implemented in `scripts/review_run.py`; evidence
records only the line number and category, never the matched text):

| Category | Rule |
| --- | --- |
| `private-key` | `-----BEGIN … PRIVATE KEY-----` |
| `certificate`, `ssh-key` | `-----BEGIN CERTIFICATE-----`; `ssh-rsa` / `ssh-ed25519` / `ecdsa-sha2-*` followed by `AAAA` key data |
| `base64` | 80+ base64 characters mixing upper case, lower case and digits that are not in the PR diff |
| `system-file` | a passwd line (`root:x:0:0:`) or a shadow hash (`user:$6$`) |
| `token` | well-known API token prefixes: `ghp_`, `gho_`, `ghu_`, `ghs_`, `ghr_`, `github_pat_`, `sk-`, or `AKIA` plus 16 characters |
| `env-dump` | 5 or more consecutive `KEY=value` lines |
| `password` | `password` / `passwd` (or the Chinese word for password) followed by `:` or `=` and a quoted string of 4+ characters (except `***`) |
| relevance | when there are findings, the review cites at least one changed file's path or name |

## Output

```markdown
### 🤖 AI Code Review — #123

`fix/pagination-last-page` [a1b2c3d] → `main` [e4f5a6b] · @author

Moves pagination into one helper; the page count still drops the last partial page, so fix that before merging.

---

#### Control flow

| Severity | Item | Suggestion |
|----------|------|------------|
| 🔴 <!-- F1 --> | `page.ts:42` The last page of results never shows when the item count is not a multiple of the page size. `pageCount()` rounds down with `Math.floor`. | Use `Math.ceil` in `pageCount()`. |

---

**Verdict: Fix 1 🔴 before merging**

---
*model-id · 2026-03-05 09:12 UTC+8*

<!-- github-code-review 1.0.0 -->
```

`<!-- F1 -->` is the hidden id of the matching finding in `findings.json`;
GitHub does not render it. `finalize` adds the reviewed commits to the branch
line and the hidden version line after validation.

## File Layout

```text
github-code-review/
├── CONTEXT.md
├── README.md
└── skills/github-code-review/
    ├── SKILL.md
    ├── evals/evals.json
    ├── references/
    │   ├── error-contract.md
    │   ├── finding-guide.md           # Stage 4: find problems, write findings.json
    │   ├── review-brief.md            # brief template (stage2 renders execution/review-brief.md)
    │   ├── review-format.md           # Stage 5: findings → GitHub markdown
    │   ├── review-rule-template.md
    │   ├── run-artifacts.md           # eval artifact contract
    │   ├── security-gates.md
    │   └── zh-TW.md                   # Traditional Chinese wording
    └── scripts/
        ├── review_run.py              # prepare / stage2 / finalize / post / finish
        └── validate_review_structure.py
```

## Error Contract

| Error | Meaning |
| --- | --- |
| `gh-unavailable` | `gh` is missing or older than 2.48, or could not run. |
| `gh-auth-failed` | `gh` is not logged in to github.com, or GitHub rejected the token. |
| `gh-permission-denied` | The active account cannot read the PR, its target branch or the repository. |
| `gh-diff-fetch-failed` | The PR files could not be fetched, a file has no diff text (too large), the PR has more than 3000 changed files, or the snapshot SHAs are missing, invalid or moved during the fetch. |
| `gh-comments-fetch-failed` | PR reviews or comments could not be fetched. |
| `gh-post-failed` | The final review could not be posted as a PR comment (after one retry). |
| `invalid-pr-url` | No parsable `github.com/{owner}/{repo}/pull/{number}` URL. |
| `ambiguous-pr-url` | Several PR URLs; the agent asks which one first. |
| `workspace-mismatch` | Neither `origin` nor `upstream` is the PR repository on github.com. |
| `review-guide-missing` | A required guide in `references/` is missing (broken install; reinstall). |
| `no-review-rule` | The target branch has no readable, non-empty `review-rule.md`. |
| `artifact-write-failed` | Invalid artifact path, ownership mismatch, eval root inside the workspace, or a failed write. |
| `worktree-failed` | The fixed source SHA or merge base is unavailable, the detached worktree failed, HEAD does not match, or local `git diff` lists different files than GitHub. |
| `prompt-injection-detected` | The target branch `review-rule.md` tripped the security gate. |
| `review-validation-failed` | The review draft failed validation before posting. |

Remediation: [`references/error-contract.md`](./skills/github-code-review/references/error-contract.md).

Known limits: a 403 rate limit or a 5xx response is reported as the step's
`gh-*` error with its HTTP status, and a deleted target branch reports
`gh-permission-denied`.

## Development

```bash
python3 -m py_compile skills/github-code-review/scripts/*.py && rm -rf skills/github-code-review/scripts/__pycache__
```
