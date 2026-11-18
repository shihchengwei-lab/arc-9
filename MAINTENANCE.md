# 維護說明

用途、案例與安裝方式見 [README](README.md)。

## 技能來源

[skills/arc9](skills/arc9) 是維護與安裝使用的同一個目錄。[SKILL.md](skills/arc9/SKILL.md) 定義呼叫方式，[審查契約](skills/arc9/references/review.md) 定義查證與判斷，[輸出契約](skills/arc9/references/output.md) 定義編輯方式。[agents/openai.yaml](skills/arc9/agents/openai.yaml) 設定由使用者手動呼叫 `$arc9`。

[執行腳本](skills/arc9/scripts/run_review.py) 在獨立的唯讀 Codex CLI 會話中執行審查。查證範圍以相對路徑清單交接，程式只將選定檔案放進快照。審查 Git 提交時，從指定提交取出範圍內的一般檔案。審查未提交變更時，由呼叫端交接固定的文字材料。初審與補查共用同一份快照、契約和 240 秒期限。

## 驗證與發布

在專案根目錄執行：

```powershell
python -B -X utf8 -m unittest discover -s tests -v
```

測試涵蓋快照排除範圍外的檔案、會話順序、逾時清理、補查沿用原材料，以及 Git 工作目錄和 `HEAD` 變動後仍讀取最初指定的提交。發布時直接提交 `skills/arc9/` 的變更。使用者依 README 複製同一個資料夾即可使用。

## 案例

[CSV 匯入案例](examples/csv-import/README.md)收錄四份題目與完整回答。更新案例時，用同一組題目重跑，再依新回答更新中英文 README 的摘要。
