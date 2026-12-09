# Run files

**Eval only.** Normal mode does not read this file; the Modes table in
`SKILL.md` lists every difference between the modes. One `review_run.py
prepare` call creates one run. `run_dir` contains `input/`,
`output/`, `execution/` and `run.json`. `worktree_path` is always under the
private system temp directory. All paths/ref identity are stored in an owner
marker; `finish` refuses traversal, symlinks and mismatched ownership.

Normal mode retains these files only during execution. Eval mode writes to:

```text
~/cr-evals/github.com/<owner>/<repo>/pr-<number>/
  <UTC timestamp>_<host>_<full UUID>/
    README.md                         # human index, relative links
    run.json                          # schema_version: 1
    input/                            # the seven frozen inputs stage2 fetched
    output/findings.json               # Stage 4 atomic findings (finder output)
    output/review-draft.md             # Stage 5 render output, even if rejected
    output/review.md                   # exact intended comment, only if gates pass
    output/validation.json            # original structure validator response
    output/security-gates.json        # both security gate outcomes/evidence
    execution/pr-snapshot.json        # saved by stage2 (gh), also on failure
    execution/review-brief.md          # paths-only brief rendered by review_run.py
    execution/stages.jsonl             # written by review_run.py
    execution/codegraph.log           # if attempted
    execution/host-trace.jsonl         # only when host exports it
    execution/runtime.json            # only known versions/measurements
    skill/                            # actual skill, references and scripts
    assets/codegraph/                 # generated index, if any
```

`review_run.py` writes one JSON line per stage (`prepare`, `stage2`,
`stage3-rule-gate`, `stage4-findings`, `stage5-render`, `stage6-finalize`,
`stage7-publish`): `stage`, `started_at`,
`finished_at` (UTC ISO 8601), `status` and structured `error` when failed.
Its own steps use its clock; agent stages end at the write time of
the file they leave (`security-gates.json`,
`findings.json`, `review-draft.md`) and start where the previous stage
ended. `stage2` saves its response even on failure. Never continue review
with incomplete fetched inputs.

Stage 3 writes the rule gate to `output/security-gates.json` (format in
SKILL.md); `finalize` adds the output gate. Structure status comes from the
validator's unchanged `ok` field. `finish --status completed`
requires all gates passed, a draft, the complete snapshot/seven frozen inputs
and, in normal mode, a posted comment (`post` records the status);
it never labels a rejected draft as `review.md`. A post failure can still
retain a validated `review.md`. `finish` rewrites `review.md` from the draft
when every gate passed and deletes it otherwise, so the archive always
matches the gate record.

`run.json` stores identity, UTC times, mode, host/model/language, full snapshot
SHAs, input fingerprint, versions, gates, terminal status,
failed stage/error, publish status, cleanup outcome and a relative file index
with byte counts/SHA256/purpose. `run.json` and derived `README.md` are not
self-hashed. Missing early snapshots/measurements are explicitly unavailable.
The fingerprint hashes the four commit SHAs plus all seven frozen inputs;
it excludes paths, UUID, host, model and time. Compare equal fingerprints when
evaluating different runs. No shared case index, repo clone or backup is made.

If the host provides measurements, put only known values in
`execution/runtime.json`: `versions` (gh/Codegraph version strings) and
`observability` (`tokens`, `cost`, `model_parameters`, each with
`status: available`, `value` and `source`). Otherwise leave them unavailable.
Do not guess model parameters, token usage/cost, hidden reasoning or a host
trace. Never store credentials, environment dumps or secret-bearing logs.

Failure/cancellation: call `finish` with the real status, failed stage and
error; the publish status is already recorded. Eval keeps every observable file already produced.
Archive failure retains the unarchived worktree and reports its path. Normal
cleans its own run even when review failed. Cleanup outcome is separate from
review outcome; show leftovers, never remove another invocation's directory.

Reproduction requires the original repo and exact SHAs from local Git or the
remote. If a commit is no longer obtainable, report failure rather than use
the latest branch. Reuse the archived context; descriptions, comments and
target-branch rules may have changed since the original run.

## Runtime requirements

Require Git >=2.36 for `worktree list --porcelain -z` (`fetch
--no-write-fetch-head` needs 2.29). It preserves unusual path bytes
without quoting ambiguity; see the [Git 2.36 release notes](https://github.com/git/git/blob/v2.36.0/Documentation/RelNotes/2.36.0.txt).
Python >=3.10 and uv are required. The lifecycle helper uses only the
Python standard library; its commands are specified in the main skill.
