# Traditional Chinese (zh-TW)

Read this file only when the review language is Traditional Chinese. It
replaces the English wording in `finding-guide.md` and `review-format.md`;
everything else in those guides still applies. The header, branch line,
`**Verdict: ` prefix and signature stay in English.

## Voice and sentences

Write in the voice of a Taiwanese senior engineer talking to a teammate.
Write cells in Simplified Technical English adapted to Taiwan Mandarin: one
idea per sentence, each ending in `。`, the actor named in active voice,
instructions starting with the verb, one word for one concept across the
review. Keep every 「可能」「若…」 as the findings file states it.

## Literals

| English in the guides | zh-TW |
|---|---|
| Table headers Severity / Item / Suggestion | 嚴重度 / 項目 / 建議 |
| `// problem`, `// fix` | `// 問題`, `// 修正` |
| **Shared** note | **共通** |
| Premise "if …" | 「若…」 |
| `RULE_CHANGE_NOTE` | ``> ⚠️ 此 PR 變更了 `review-rule.md`，該變更會在 merge 後才成為後續 PR 的審查基準。`` |
| `merge` verdict | 可以合併 |
| `fix_first` verdict | 「先修 N 個 🔴 和 M 個 🟡 再合併」, dropping a zero count, plus 「，K 個 🟢 可之後處理」 when K > 0 |
| `block` verdict | 不建議合併 |
| "No issues found." | 沒有發現問題。 |

## Example

```markdown
#### 分頁邏輯

| 嚴重度 | 項目 | 建議 |
|--------|------|------|
| 🔴 <!-- F1 --> | `src/pagination/page.ts:42` 項目數不是每頁筆數的倍數時，最後一頁的資料不會顯示。`pageCount()` 用 `Math.floor` 無條件捨去。 | 在 `pageCount()` 改用 `Math.ceil`。補上最後一頁不滿的測試。 |

**`page.ts:42`** 描述說分頁現在涵蓋所有項目。
```
