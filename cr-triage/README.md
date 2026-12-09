# cr-triage

Version: `2.0.0`

Triages a code review (AI or human) pasted with a GitHub PR or GitLab MR link.
Each finding is verified against the code, the exact rule text, and repo
precedent, then sorted into Real issue / Noise / Author decides. Only real
issues get fixed; noise gets a paste-ready reply.

## Install

```bash
npx skills@latest add azrael8576/skills --skill cr-triage
```

Or copy `skills/cr-triage/` into your agent's skills directory.

## Use

Paste a PR/MR link plus the CR comments and ask your agent to handle them,
e.g. "triage this CR" or "fix the real issues in this review".

The platform comes from the link: GitHub needs `gh`, GitLab needs `glab`. For
other hosts, paste the diff and the agent works from your local checkout.

Replies are written in the language you ask for, else the PR/MR thread's
language, else English. The language you chat in does not change it.

## Output

- Fixed: each real issue with its change and the test or linter run
- Not fixed: each noise finding with the failed claim or the author standard it
  conflicts with, plus a paste-ready reply (a deliberate rule deviation says so)
- Author decides: the question and the options

It never commits, pushes, or posts to the PR/MR.

The author standards that decide noise (high-value tests only, literal rule
reading, UI APIs carry UI parameters only, reuse over new shape) live in
[SKILL.md](./skills/cr-triage/SKILL.md). Edit them to match your team.

## File Layout

```text
cr-triage/
├── README.md
└── skills/cr-triage/
    ├── SKILL.md
    └── evals/evals.json
```
