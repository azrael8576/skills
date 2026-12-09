---
name: pr-mr-description
version: 3.0.0
description: Write a paste-ready GitHub PR or GitLab MR title and description from the repository template, filling its AI markers. Use when asked to write or open a PR or MR, including stacked PRs/MRs, in any language.
---

# PR/MR description

Produce one paste-ready Markdown file per MR (a GitHub PR counts as an MR throughout). The reader is the project owner. The owner maintains the whole app and knows its stack and conventions, but did not build this module, and opens a large diff cold. Give them three things the diff cannot: the runtime **flow**, the **impact** on existing behavior, and the author's **decisions**. Every sentence is backed by **evidence**. When the code proves a conclusion, state it, for example "the 4 existing callers behave the same". Write so that the owner understands it on the first read.

## Platform and language

**Platform.** Take the platform the user names; otherwise the host of the remote that holds the target branch, falling back to `origin` (`git remote -v`). A host containing `github` means GitHub, one containing `gitlab` means GitLab; for any other host, ask once, then treat it as other.

| | GitHub | GitLab | Other |
|---|---|---|---|
| Template | `.github/pull_request_template.md`, `.github/PULL_REQUEST_TEMPLATE/*.md`, or the same name in the repo root or `docs/` | `.gitlab/merge_request_templates/*.md` | Any file named like `*pull_request_template*` or `*merge_request*` |
| Create URL | `https://<host>/<repo>/compare/<target>...<source>?expand=1` | `https://<host>/<repo>/-/merge_requests/new?merge_request[source_branch]=<source>&merge_request[target_branch]=<target>` | None: report the file only |

**Language.** Write in the language the user explicitly asks for (for example `zh-TW` after the command, or "write it in Japanese"); otherwise in the template's language; with no template, in English. The language the user happens to chat in is not a request. When the output is Traditional Chinese, read `references/zh-TW.md` before drafting: it gives the exact zh-TW wording for every name and example below.

## Workflow

1. **Distill the author context.** Read the conversation and any plan, PRD, issue or spec. Extract the problem, decisions with reasons, constraints, work split and open questions that shaped the final code. Condense them into the author's decisions; keep chat order and wording out. On a cold call, use commits, MR/PR comments and the issue. Mark a material reason with no source as unknown, or ask the author. Done when each decision you keep has a traceable source.

2. **Read the net change.** The target is the branch the user names, else the base of an existing MR/PR for this branch, else the remote's default branch; fetch it when it is missing locally. Run `git log <target>..<source>`, `git diff --stat <target>...<source>` and `git diff -M --name-status <target>...<source>`, then read the diff. Describe head versus target only: a bug introduced and fixed inside the same MR is not a fix, and code added then removed inside the MR stays out of the description. Take behavior from code and intent from author context. Done when each changed file's status is known and each behavior you will describe has a code location.

3. **Trace the flow and the impact.** Follow the changed path from its entry point (user action, route, event, API response or caller) to its visible result, with its important branches. For a refactor, trace one request through the old and new shapes. Then list each shared function, provider or existing page whose behavior changed, and find its callers. Done when each major path runs entry → result and each changed shared behavior names its callers.

4. **Collect template and evidence.** Read the platform's template (see the table above) and find its AI markers. Collect what actually ran in this session (analyze, tests, manual checks, doc checks). Grep the identifiers in changed docs against the head code; collect each doc or comment that disagrees. Done when each checklist item maps to evidence or to a reason it stays unchecked.

5. **Draft.** Write `MR-<number or topic>.md` (`PR-…` on GitHub) in the path the user names, else the host's scratch or temp directory, else the repo root with a reminder not to commit it, with the layout below. Follow the **Writing rules** section below. Do not delegate them to another skill. Done when every flow step, impact line and decision matches the evidence.

6. **Reread as the reviewer.** Read the draft top to bottom as a stranger on the platform. Check: the first 2 lines say both what and why; every picture or code block has one sentence before it saying what to check in it; every count matches the items shown; each fact appears in one form only (picture, table or step); the summary and impact fit the first screen. Then do the **Reader test** in **Writing rules**. Fix what fails. Done when all checks hold.

7. **Validate and report.** For Mermaid, run `npx -y @probelabs/maid@0.0.29 <file>.md` (a Mermaid syntax checker; needs Node; pinned so results repeat); if it cannot run, check the syntax by hand and say so. Report the absolute file path, the title in a code block, the create URL (see the table above) with target branch when known, the reason for each unchecked box, and any doc conflict the author can fix before merging. "Open an MR/PR" means this file plus the URL; create it with `gh` or `glab` only when the user asks. Done when the file is ready to paste.

## Layout

First line, the title:

```
<!-- Title (paste into the Title field): #<issue> <area>: <result in one sentence> -->
```

Use the project's title convention when the template or contributing guide gives one, and drop `#<issue>` when there is none. Write the title in product words a PM understands: a place and a result, free of API fields, enum values and class names. Add `[n/N]` after the issue number in a stacked series.

**AI markers.** The template owner marks places that suit AI-written content with `<!-- ai -->` or `<!-- ai: <hint> -->`. Replace each marker with the content its hint or position calls for, and leave a marker out when this MR has nothing for it. Other comments in the template, such as `<!-- Describe your changes -->`, are for humans: leave them as written and read them only to learn what a section wants.

Keep the template's headings, checklist and emoji. Without markers, inside the template's summary section, write each section below after Summary as a `###` heading with the plain name (for example `### Impact`), in this order. Summary has no heading of its own: its text sits directly under the summary heading. The template already separates the big blocks with `---`, so add no extra `---` or emoji between sections. Write only the sections this MR needs: a small MR can have only Summary, Impact and Verification. Say each fact once. If a picture, table or code block already shows a fact, do not repeat it in prose.

1. **Summary**: 1–2 lines. Start with the problem or the behavior that changes for the reader, then what this MR does about it. Include one concrete fact (a count, a place, a scenario). A source ticket is not a why; state the problem it solves. Keep file counts, commit counts and git details out of Summary and Impact. Write only what is known here. A reason that no source shows goes to Known gaps.
2. **Impact**: up to 3 lines, directly under Summary. Each line says which existing page, shared function or provider behaves differently now, which callers reach it, and what changes for them. When the code shows that a caller's behavior stays the same, say so, for example "`parseDate` now returns UTC. Its 3 callers already pass UTC strings, so their results are unchanged." Before you write that something stays the same or now behaves differently, read its code in the target branch and confirm its old behavior. Check each item of a group on its own. If one item did not change, name it and do not include it in the group's conclusion. Omit the section when no existing behavior changed.
3. **Changes at a glance**: the visual part of the description, and the path from entry to result lives here. A reader scans this section first, so every MR that changes behavior, a shape or a structure has at least one picture. Choose by what the reader must see, not by taste:

   | The reader must see | Use |
   |---|---|
   | An existing type, field, signature, setting, call chain or branch that changed | `diff` block (`-` and `+`) with 1–2 lines of context. Add a `#` or `//` note on a line when its behavior change is not obvious. |
   | A shape that is mostly new (module, type, script, setting format) | A complete block in the language or `text`. |
   | Files added, deleted or moved (5 or more), or a layer that changed | Shallow file tree (at most 3 levels), each changed line with a `# role`. |
   | A path with a branch, a wait or a timer, or 3 or more actors going back and forth | Mermaid. Draw it. |
   | Value against meaning, input against result, before against after | Table. |
   | A chain of 4 steps or fewer, or an MR that only deletes, renames or edits docs | No picture. One sentence and a count. |

   One question per picture, and a sentence before it that says what to check. Label every branch with its observable result, and tell apart an internal failure result, a log and a user-visible message. In a timeline, name the starting event of each time, including alternate paths. Label each numbering scheme. Numbered steps are for a path with no branch and no wait, and only when no picture already shows it. A picture does not replace Impact, Known gaps or Verification: when a picture shows a change that reaches existing callers or was not run, say so in those sections.
4. **Decisions**: up to 3 choices a reviewer would question, at most 3 sentences each: what was chosen, why, and the rejected alternative when the source names one. Put implementation detail in the picture or leave it out. Cite only sources the reader can open.
5. **Other changes**: one line, only for a change that no picture, impact line or decision shows. Omit it otherwise. Name deleted tests and files by count and reason, not one by one.
6. When applicable: **Known gaps** for limitations, open questions, unknown reasons and documents that still disagree with the code at merge time. Write each unknown as a plain statement of fact, for example "Purpose of the `legacy_mode` parameter: recorded in neither code nor docs." Do not address the author or the reviewer. **Reading notes** only to name generated files or revert pairs a reviewer can skip; never list commit hashes. **Merge order** for stacked MRs.
7. **Verification**: one line naming what ran and its result; when the author or CI left a result, say which one and for which version, and say you did not rerun it if you did not. Then name what no test or manual check covered, for example "the 6 call sites have unit tests only, no manual run". After an unchecked box, write its real state, for example "(not run yet)" or "(not applicable: no dependency upgrade)". Do not deny things no one said, such as "this is not a failure".

Width (GitLab ~900px and GitHub 814px description columns): prose lines ≤100 display columns (CJK = 2), tables ≤3 columns, `diff` and code blocks ≤72 columns and ≤15 lines each, at most 4 `diff` blocks and 2 Mermaid diagrams per description (keep the ones that best answer "what moved and how"), Mermaid LR ≤5 nodes or TD ≤10, labels ≤30 columns, ASCII lines ≤72 columns. Use ASCII ids for Mermaid nodes and subgraphs, and keep quotes out of edge labels. Keep content visible; `<details>` holds at most one long reference-only list.

Tick a checklist box only with evidence. End with the template's issue section: `Related to #N` by default. Use `Fixes #N` only when the author confirms this MR completes the issue; an issue that other MRs or commits still reference stays Related. Then:

```
🤖 Generated by <agent> (<model>)
```

## Writing rules

These rules apply to every body line: summary, impact, flow, decisions, other changes, known gaps, verification and checklist notes. Code blocks, tables and headings are exempt from the sentence rules, but not from the name rules below.

**Know the reader.** The reader is the project owner. The owner knows the project's stack (its language, framework, state management, and build and test tools), the app's architecture, its shared code and the repository conventions. The owner did not build this module and does not know its internal names. Explain, once and in a short clause, every word that belongs to this module or this change: module and class roles (what this controller, session or host does here), feature and campaign names, team words for behavior (offline mode, silent update), and acronyms and external systems that only this module uses. Also explain numeric codes and enum values (what each value means here) and names this module defines for its own types, such as a reducer, a spec or a canary. Do not explain the stack's general words, such as the framework's own terms for UI parts, state, hooks, and build or test tools. Explain what a specific class or module does in this change instead. The same rule holds inside a picture: explain a name at its first appearance in a diff, tree or diagram, in the sentence before it or in a comment of about 20 characters or less.

**Prefer plain words to new words.** Do not invent a name or a metaphor for an internal concept, such as calling a class a "container" or a "manager" when the code names it otherwise. Use the identifier from the code, or say what the thing does in ordinary words. Explain a word only once, at its first use, in a short clause or in parentheses of about 20 characters or less. Never put two parentheses next to each other. Put a longer explanation in its own sentence. After the first use, keep the same word for the same concept, and use the same language for it: do not mix a native word and its English loanword for one concept.

**Write natural Taiwan Mandarin.** For Traditional Chinese output (for any other language, apply the same rules in that language as a native speaker writes it): write the way a Taiwan engineer explains the change to a colleague in person. Keep sentences short, but let them flow. A sentence can join a cause and its effect, or two closely related facts. Split a sentence when the reader must hold too much to follow it. Use Taiwan terms, and avoid Mainland or translated phrasing. Write whole Chinese sentences with English only inside code identifiers and established names. Keep each pronoun next to its subject. Never write `；` or `;` in a body line.

**Make every count add up.** When you give a total, the reader must be able to find its parts in the text, for example "adds 4 tests: A, B, C, D". Check each count against the items you list.

**Reader test.** Before you report, read the draft once as the project owner who opens it on the platform. Mark each place where this reader would stop: a word they do not know, a word you invented, a count that does not add up, a fact said twice, or a sentence they must read again. Rewrite each marked place, then read the changed lines again.
