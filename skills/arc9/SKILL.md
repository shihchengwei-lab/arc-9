---
name: arc9
description: "使用者呼叫 arc9 濾鏡時，以唯讀方式依任務材料審查方案、說明未知並提出必要改動建議。"
license: MIT
---

# arc9

## 輸入

先從使用者請求辨認要審查的問題、對象和查證範圍。從本檔位置解析[審查腳本](scripts/run_review.py)與[編輯契約](references/output.md)，並載入編輯契約。

把一份 UTF-8 JSON 送進 `python <腳本絕對路徑>` 的標準輸入，送完即關閉輸入。使用執行環境管理唯讀沙箱、執行期限和程序收尾。

輸入只有兩個欄位。先組好完整的 `materials`，再交給審查腳本。

- `request` 是這次要回答的問題。
- `materials` 是可原樣重用的完整材料物件。`text` 放文字背景與已接受的限制，沒有時用空字串。`scope` 列出要交接的相對檔案或目錄路徑，以 `/` 分隔。`["."]` 選整個來源，`[]` 用於純文字材料。
- Git 材料在 `materials` 中指定 `original_cwd`（專案的絕對路徑）和 `revision`（完整提交 ID，可用 `git rev-parse HEAD` 取得目前提交）。路徑相對於儲存庫根目錄。特殊檔案或非 UTF-8 文字檔列於 `omitted_paths`，有影響時在結果交代。
- 未提交或非 Git 檔案在 `materials.files` 中提供固定內容，鍵為相對路徑，值為 UTF-8 文字。

## 審查與交接

腳本把固定材料和[審查契約](references/review.md)完整交給一個獨立的唯讀 Codex CLI 回合，並回傳一份結果。依 `answer` 編輯回答，以 `snapshot` 核對結果對應的材料。沒有完整回答時，回報受阻及 `reason`。

補查時另開一次獨立審查。把原輸入中的 `materials` 整份原樣送入，只更換 `request`。材料變更時，依新版本另行判定。
