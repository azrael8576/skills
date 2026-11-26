---
name: gitlab-mr-description
version: 2.0.0
description: Write a paste-ready GitLab MR title and description in 繁體中文 from the repository template. Use when asked to write or open an MR (寫 MR、開 MR), including stacked MRs.
---

# GitLab MR description

Produce one paste-ready Markdown file per MR. The reader is the project owner. The owner maintains the whole app and knows its stack and conventions, but did not build this module, and opens a large diff cold. Give them three things the diff cannot: the runtime **flow**, the **impact** on existing behavior, and the author's **decisions**. Every sentence is backed by **evidence**. When the code proves a conclusion, state it, for example 「既有 4 個呼叫端的行為不變」. Write so that the owner understands it on the first read.

## Workflow

1. **Distill the author context.** Read the conversation and any plan, PRD, issue or spec. Extract the problem, decisions with reasons, constraints, work split and open questions that shaped the final code. Condense them into the author's decisions; keep chat order and wording out. On a cold call, use commits, MR comments and the issue. Mark a material reason with no source as unknown, or ask the author. Done when each decision you keep has a traceable source.

2. **Read the net change.** Run `git log <target>..<source>`, `git diff --stat <target>...<source>` and `git diff -M --name-status <target>...<source>`, then read the diff. Describe head versus target only: a bug introduced and fixed inside the same MR is not a fix, and code added then removed inside the MR stays out of the description. Take behavior from code and intent from author context. Done when each changed file's status is known and each behavior you will describe has a code location.

3. **Trace the flow and the impact.** Follow the changed path from its entry point (user action, route, event, API response or caller) to its visible result, with its important branches. For a refactor, trace one request through the old and new shapes. Then list each shared function, provider or existing page whose behavior changed, and find its callers. Done when each major path runs entry → result and each changed shared behavior names its callers.

4. **Collect template and evidence.** Read `.gitlab/merge_request_templates/*.md`. Collect what actually ran in this session (analyze, tests, manual checks, doc checks). Grep the identifiers in changed docs against the head code; collect each doc or comment that disagrees. Done when each checklist item maps to evidence or to a reason it stays unchecked.

5. **Draft.** Write `MR-<序號或主題>.md` in the scratchpad with the layout below. Follow the **Writing rules** section below. Do not delegate them to another skill. Done when every flow step, impact line and decision matches the evidence.

6. **Reread as the reviewer.** Read the draft top to bottom as a stranger on GitLab. Check: the first 2 lines say both what and why; every count matches the items shown; each fact appears in one form only (picture, table or step); the summary and impact fit the first screen. Then do the **Reader test** in **Writing rules**. Fix what fails. Done when all checks hold.

7. **Validate and report.** For Mermaid, run `npx -y @probelabs/maid@0.0.29 <file>.md`; if it cannot run, say so. Report the absolute file path, the title in a code block, the create-MR URL with target branch when known, the reason for each unchecked box, and any doc conflict the author can fix before merging. Done when the file is ready to paste.

## Layout

First line, the title:

```
<!-- 標題（貼到 Title 欄位）：#<issue> <區域>：<一句話說結果> -->
```

Write the title in product words a PM understands: a place and a result, free of API fields, enum values and class names. Add `[n/N]` after the issue number in a stacked series.

Keep the template's headings, checklist and emoji. Inside 📌 變更摘要, use the sections below in this order. Write only the sections this MR needs: a small MR can have only 摘要, 影響範圍 and 驗證. Say each fact once. If a picture, table or code block already shows a fact, do not repeat it in prose.

1. **摘要**: 1–2 lines. Start with the problem or the behavior that changes for the reader, then what this MR does about it. Include one concrete fact (a count, a place, a scenario). A source ticket is not a why; state the problem it solves. Keep file counts, commit counts and git details out of 摘要 and 影響範圍. Write only what is known here. A reason that no source shows goes to 已知未處理.
2. **影響範圍**: up to 3 lines, directly under 摘要. Each line says which existing page, shared function or provider behaves differently now, which callers reach it, and what changes for them. When the code shows that a caller's behavior stays the same, say so, for example 「`buildNavigateUrl` 改為先編碼整個網址。側欄、常用功能、儲值中心傳的是原始網址，解碼後的連結和原本相同。」 Before you write that something stays the same or now behaves differently, read its code in the target branch and confirm its old behavior. Check each item of a group on its own. If one item did not change, name it and do not include it in the group's conclusion. Omit the section when no existing behavior changed.
3. **圖表**: pictures where structure or time is hard to follow in prose: component data flow, timeline, before/after, small table. One idea per picture, as many pictures as help. Prose and picture complement each other: a linear chain that the flow list already states stays as prose. Label each numbering scheme. In a timeline, name the starting event of each time, including alternate paths.
4. **流程**: write it only when the path from entry to result is not clear from 摘要 and the pictures. Numbered steps in runtime order, matching the diagrams. Each step says what happens and ends with its symbol, for example 「點擊活動按鈕後，程式決定用哪種方式開啟活動頁（`CampaignLauncher`）」。 Keep the steps a reviewer needs to follow the change, usually 3–6. Tie each important branch to its observable result, and tell apart an internal failure result, a log and a user-visible message.
5. **設計決策**: up to 5 choices a reviewer would question. For each, say what was chosen and why in a normal sentence, and name the rejected alternative when the source names one. Cite only sources the reader can open.
6. **其他變更**: small changes outside the main theme.
7. When applicable: **已知未處理** for limitations, open questions, unknown reasons and documents that still disagree with the code at merge time. Write each unknown as a plain statement of fact, for example 「`legacy_mode` 參數的用途：程式與文件都沒有記錄。」 Do not address the author or the reviewer. **閱讀提示** for diff tools or commits to skip (by title). **合併順序** for stacked MRs.
8. **驗證**: one line naming what ran, when something ran. After an unchecked box, write its real state, for example 「（尚未執行）」 or 「（不適用：沒有升級依賴）」. Do not deny things no one said, such as 「不是失敗」.

GitLab width (~900px column): prose lines ≤100 display columns (CJK = 2), tables ≤3 columns, Mermaid LR ≤5 nodes or TD ≤10, labels ≤30 columns, ASCII lines ≤72 columns. Use ASCII ids for Mermaid nodes and subgraphs, and keep quotes out of edge labels. Keep content visible; `<details>` holds at most one long reference-only list.

Tick a checklist box only with evidence. End with the template's 🔗 Issue section: `關聯 Issue：Related to #N` by default. Use `修復 Issue：Fixes #N` only when the author confirms this MR completes the issue; an issue that other MRs or commits still reference stays Related. Then:

```
🤖 Generated with [Claude Code](https://claude.com/claude-code)
```

## Writing rules

These rules apply to every body line: summary, impact, flow, decisions, other changes, known gaps, verification and checklist notes. Code blocks, tables and headings are exempt.

**Know the reader.** The reader is the project owner. The owner knows the project's stack (its language, framework, state management, and build and test tools), the app's architecture, its shared code and the repository conventions. The owner did not build this module and does not know its internal names. Explain, once and in a short clause, every word that belongs to this module or this change: module and class roles (what this controller, session or host does here), feature and campaign names, team words for behavior (內開、外開、貼邊), and acronyms and external systems that only this module uses. Do not explain the stack's general words, for example widget and provider in a Flutter app, component and hook in a web app, or analyzer and fixture in a lint package. Explain what a specific class or module does in this change instead.

**Prefer plain words to new words.** Do not invent a name or a metaphor for an internal concept, such as 舞台, 宿主 or 比對成員. Use the identifier from the code, or say what the thing does in ordinary words. Explain a word only once, at its first use, in a short clause or in parentheses of about 20 characters or less. Never put two parentheses next to each other. Put a longer explanation in its own sentence. After the first use, keep the same word for the same concept, and use the same language for it: do not mix 金絲雀 and canary, or crash and 丟例外.

**Write natural Taiwan Mandarin.** Write the way a Taiwan engineer explains the change to a colleague in person. Keep sentences short, but let them flow. A sentence can join a cause and its effect, or two closely related facts. Split a sentence when the reader must hold too much to follow it. Use Taiwan terms, and avoid Mainland or translated phrasing. Write whole Chinese sentences with English only inside code identifiers and established names. Keep each pronoun next to its subject. Never write `；` or `;` in a body line.

**Make every count add up.** When you give a total, the reader must be able to find its parts in the text, for example 「新增 4 個測試：A、B、C、D」. Check each count against the items you list.

**Reader test.** Before you report, read the draft once as the project owner who opens it on GitLab. Mark each place where this reader would stop: a word they do not know, a word you invented, a count that does not add up, a fact said twice, or a sentence they must read again. Rewrite each marked place, then read the changed lines again.
