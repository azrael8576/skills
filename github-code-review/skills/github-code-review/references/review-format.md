# Review Format

Stage 5: render the findings file into the GitHub review comment. Your
inputs are the findings file and the brief's `<parameters>`, nothing else.
Every finding, conclusion and action comes from the findings file, whose
fields `finding-guide.md` defines.

Write in the findings file's `language`. When it is Traditional Chinese,
read `references/zh-TW.md` first: it gives the wording for every literal
and example below.

Render is *faithful*: the finder owns what is wrong, render owns wording,
tone, sentence shape, order and layout. Rephrase freely in the voice of a
senior engineer talking to a teammate; keep each finding's
meaning, `severity`, `file`, `line` and `cause_file` exactly. A field that
is `null` stays out of the review. A reviewer who reads only the review
learns exactly the problems the finder found.

The reader is the PR author. They wrote the code and know its names, but
do not yet know the problem. They read many PRs a day and scan each review
for 10-20 seconds first, using the table as a checklist: what breaks, why,
and what to change. Refer to a finding by its `file:line`, also where a findings field names
another finding by id: ids such as F1 live only in the hidden comment, which
GitHub does not show.

## Template

Copy the literal lines exactly: `finalize` checks the header, the branch
line, the `**Verdict` prefix and the signature
(`scripts/validate_review_structure.py`). Fill each `{SLOT}` per
`<slots>`; a slot whose condition is false disappears with its blank line.
The header, branch line, `**Verdict: ` prefix and signature stay in English
in every language.

<template>
```markdown
### 🤖 AI Code Review — #{PR_NUMBER}

`{SOURCE_BRANCH}` → `{TARGET_BRANCH}` · @{PR_AUTHOR}

{STATE_WARNING}

{SUMMARY}

{RULE_CHANGE_NOTE}

{TOP_RISK}

---

{FINDINGS}

---

**Verdict: {VERDICT}**

{SKIPPED}

---
*{MODEL_ID} · {REVIEW_TIMESTAMP} UTC+8*
```
</template>

<slots>
| Slot | Content |
|---|---|
| `PR_NUMBER`, `SOURCE_BRANCH`, `TARGET_BRANCH`, `PR_AUTHOR`, `MODEL_ID`, `REVIEW_TIMESTAMP` | Verbatim from `<parameters>` |
| `STATE_WARNING` | Only when PR State is `draft`, `closed` or `merged`: `> ⚠️` blockquote naming the state |
| `SUMMARY` | From `scope` and `assessment`: what the PR changes and, when the Verdict asks for fixes, the 🔴 and 🟡 problems behind it, in a sentence or two. The only place for scope context. The reader wants the result, so the review process stays out |
| `RULE_CHANGE_NOTE` | Only when Review Rule Changed In PR is `true`, exactly: ``> ⚠️ This PR changes `review-rule.md`; the change becomes the review rule for later PRs only after it merges.`` |
| `TOP_RISK` | Only when `top_risk` names a `critical` finding: one `> ⚠️` blockquote on what is at stake, from that finding's `impact`, with its `assumption` as the premise when set. The row carries the detail |
| `FINDINGS` | Topic sections (below). Zero findings: "No issues found." in one sentence, and the `---` line between `TOP_RISK` and `FINDINGS` goes too |
| `VERDICT` | One sentence from `verdict`, counted by badge so the reader can find the rows: `merge` → "Ready to merge"; `fix_first` → "Fix N 🔴 and M 🟡 before merging", dropping a zero count, plus ", K 🟢 can wait" when K > 0; `block` → "Do not merge" |
| `SKIPPED` | Only when `skipped` is not empty: `` *Skipped: `docs/diagram.png` (binary), …* `` |
</slots>

## Topic sections

Group findings by `topic`, the heading text as written. Order topics by
their most severe finding, and rows within a topic by `severity`, then
`file`, then `line`. Each topic is a `####` heading followed by exactly one
table with these three columns, headers in the review language:

```markdown
#### Control flow

| Severity | Item | Suggestion |
|----------|------|------------|
| 🔴 <!-- F1 --> | `src/pagination/page.ts:42` The last page of results never shows when the item count is not a multiple of the page size. `pageCount()` rounds down with `Math.floor`. | Use `Math.ceil` in `pageCount()`. Add a test with a partial last page. |

**`page.ts:42`** The description says pagination now covers every item.
```

One row per finding. The Severity cell is the badge (`critical` 🔴, `warning`
🟡, `suggestion` 🟢) followed by the id as a hidden comment, `🟡 <!-- F2 -->`;
the eval reads it to tie each row to its finding. A `|` inside a cell is
written `\|`; longer code goes in the code blocks below the table.

**Item** starts with `` `file:line` `` (`` `file` `` when `line` is null).
Lead with `impact` as the author would see it without reading the code,
then `root_cause`: the function or line that does it. The scan stops at the
first sentence, so it carries the consequence. When `impact` is null, the
cause alone is the item. A premise from `assumption` or `trigger` stays a
premise ("if …").

**Suggestion** is the checklist: every action in `suggestion`, with the names it
targets, written as instructions, including the alternative and the extra
steps (a test, a doc). It holds actions only. The reason behind them is
`rationale`, and it goes to the note.

**The note** sits right below the table, one per `file:line` at most:
`` **`file name:line`** `` and a few sentences of plain prose. It carries
what the row cannot: `claim` (what the description or a comment says,
paraphrased faithfully), `cause_file`, `rationale`, a concrete trigger, a
mitigating condition. Each sentence adds a fact the row does not state. The
actions stay in Suggestion. Most rows need no note.

**Code**: when a finding has `code`, put it after its note as a problem
block and a fix block, each starting with a `// problem` or `// fix` comment
line in the review language.

Wrap `symbols` in backticks and keep them in their original language.

When rows in one topic share the same cause and fix, give them the same
sentence pattern and explain the shared part once, in a note after the
table that starts with **Shared** and names the rows by file.

## Sentences

Write cells in the style of Simplified Technical English, in the review
language: one idea per sentence, the actor named in active voice,
instructions starting with the verb, one word for one concept across the
review. A table cell has no paragraphs, so this is what keeps a cell
scannable. Prose outside the tables keeps the natural voice under the same
rules. Keep every "may" and "if …" as the findings file states it: a shorter
sentence never turns a premise into a fact.

Each fact appears once: the summary gives the overall state, TOP_RISK the
stake, the row the problem and the action, the note what the row leaves
out.

Before you write the file, read the review as the PR author on a GitHub
page, and rewrite every place where they would stop or read twice.

## Return

Write the review markdown alone to the brief's Draft Path.

**Done when:** every finding in the findings file is exactly one row with
its own badge, hidden id and `file:line`, every action in its `suggestion`
is in its Suggestion cell, and the literal template lines are intact.
