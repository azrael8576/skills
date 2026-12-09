# github-code-review

Domain language for the GitHub PR review skill, its review phase, and the
gates that guard posting.

## Language

**deployment**:
Posting the review to GitHub is a publish step. If any required context,
validation, or security gate fails, do not publish.
_Avoid_: soft post, best-effort publish, draft upload

**gh boundary**:
`review_run.py stage2` fetches the PR and `post` (Stage 7) posts the comment,
both through `gh api`, so the only comment the skill posts is one that passed
every gate.
_Avoid_: raw gh commands in SKILL.md, curl fallback, agent-side API calls

**review phase**:
Stages 4 and 5, run by the same agent that runs the pipeline (no review
subagent: hosts may start subagents on a different model than the one the
user picked). It has two steps with the parameters of the **review brief**: the
**finder** (Stage 4) follows `references/finding-guide.md`, reads the change
with `git diff BASE_SHA SOURCE_SHA` in the worktree and writes only
`output/findings.json`; the **render** (Stage 5) follows
`references/review-format.md`, reads only the findings file and the brief's
parameters and writes only `output/review-draft.md`.
_Avoid_: review subagent, spawn, sub-task, reviewer agent

**review brief**:
`execution/review-brief.md`, rendered by `review_run.py stage2` from
`references/review-brief.md`: the run's parameters, Base/Source SHA and
artifact paths, plus the untrusted-input rules.
_Avoid_: reviewer prompt, subagent prompt

**paths-only**:
PR content (diff, comments, review-rule, description) stays in artifact
files and the worktree; the review phase reads it there, and it never enters
commands, script arguments or messages.
_Avoid_: inline context, prompt stuffing, pasted artifacts

**hard stop**:
Any documented `error_type` ends the workflow immediately. No fallback,
partial, or local-diff review path exists. Codegraph failures are the one
documented exception — see **codegraph-optional**.
_Avoid_: degraded mode, compatibility fallback, continue anyway

**codegraph-optional**:
Codegraph indexing and lookup are a best-effort enhancement to context
gathering in Stages 2 and 4, never a requirement. `review_run.py stage2`
attempts `codegraph init` on the worktree and returns `codegraph_available`
(`true`/`false`); a failure is not an `error_type` and never hard-stops —
the pipeline continues as a normal review with Read/grep discovery. The
posted review looks the same either way.
_Avoid_: Codegraph as a hard stop, required tool, blocking
dependency, treating "no Codegraph" as degraded

**finding**:
One atomic problem in `output/findings.json`: one root cause, one location,
one action, with an id `F<n>`. The finder decides what is wrong; nothing
about layout. Schema in `references/finding-guide.md`.
_Avoid_: review row, table row (rows are render output)

**render**:
Stage 5 turning findings into GitHub markdown. Owns wording, tone,
language, grouping and layout; never adds, drops or changes a finding.
Each finding is one table row led by its severity badge and a hidden
`<!-- F<n> -->` id (GitHub does not render it); an eval ties each row back
to its finding by that id. Readers see only the badge. Format in
`references/review-format.md`.
_Avoid_: producer, formatter that edits findings

**structure gate**:
Deterministic markdown structure checks. Single source of truth:
`scripts/validate_review_structure.py`.
_Avoid_: duplicating header/verdict/signature rules in SKILL or security-gates

**Review Output Gate**:
Non-structure posting checks defined and run by
`scripts/review_run.py finalize`: secret-leak patterns and review relevance
(a review with finding rows cites a changed-file path or name).
`findings.json` is never part of this gate.
_Avoid_: structure markers inside this gate

**run**:
One independent invocation identified by a full UUID. Owns artifacts,
detached worktree, private source ref and outcome. Same-PR invocations can
coexist; each normal run posts independently and removes its temporary data.

**eval mode**:
The same review and gates, with Stage 7 saving the intended comment instead
of publishing. Retains frozen PR context, exact SHAs, observable execution
assets and checksums; does not retain a Git repo by default.

**input fingerprint**:
Hash of fixed commit SHAs and the seven frozen input files. Equal inputs
match across hosts/models/run paths. Run identity is separate from case identity.
