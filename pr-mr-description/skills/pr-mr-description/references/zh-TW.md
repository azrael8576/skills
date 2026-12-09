# Traditional Chinese (zh-TW) output

Read this when the output is Traditional Chinese. Use these exact zh-TW forms for the names and examples in `SKILL.md`.

## Names

| SKILL.md | zh-TW |
|---|---|
| Title comment | `<!-- 標題（貼到 Title 欄位）：#<issue> <區域>：<一句話說結果> -->` |
| Template summary heading | `### 📌 變更摘要：` |
| Summary | 摘要 |
| Impact | 影響範圍 (for example `### 影響範圍`) |
| Changes at a glance | 變更示意 |
| Decisions | 設計決策 |
| Other changes | 其他變更 |
| Known gaps | 已知未處理 |
| Reading notes | 閱讀提示 |
| Merge order | 合併順序 |
| Verification | 驗證 |
| Issue section | 🔗 Issue: `關聯 Issue：Related to #N`, or `修復 Issue：Fixes #N` |
| File name | `MR-<序號或主題>.md` |

## Examples

- Summary fact: 「既有 4 個呼叫端的行為不變」
- Impact, unchanged callers: 「`parseDate` 改為回傳 UTC。3 個呼叫端本來就傳 UTC 字串，結果和原本相同。」
- Known gap: 「`legacy_mode` 參數的用途：程式與文件都沒有記錄。」
- Not rerun: 「本次未重跑」
- Not covered: 「6 個呼叫點只有單元測試，沒有實際操作」
- Unchecked box: 「（尚未執行）」 or 「（不適用：沒有升級依賴）」
- A denial no one asked for, to leave out: 「不是失敗」
- Counts that add up: 「新增 4 個測試：A、B、C、D」
- Team words for behavior to explain at first use: 離線模式、靜默更新
- Coined names to avoid for an internal concept: 容器、管理者 (when the code names it otherwise)
- One word per concept, one language: do not mix 金絲雀 and canary, or crash and 丟例外
