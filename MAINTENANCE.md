# 維護說明

用途、案例與安裝方式見 [README](README.md)。

## 技能來源

[skills/arc9](skills/arc9) 是維護與安裝使用的同一個目錄。[SKILL.md](skills/arc9/SKILL.md) 定義呼叫方式，[審查契約](skills/arc9/references/review.md) 定義查證與判斷，[輸出契約](skills/arc9/references/output.md) 定義編輯方式。[agents/openai.yaml](skills/arc9/agents/openai.yaml) 設定由使用者手動呼叫 `$arc9`。

[執行腳本](skills/arc9/scripts/run_review.py) 在獨立的唯讀 Codex CLI 會話中執行審查。查證範圍以相對路徑清單交接，程式只將選定檔案放進快照。審查 Git 提交時，從指定提交取出範圍內的一般檔案。審查未提交變更時，由呼叫端交接固定的文字材料。執行器每輪交接同一份審查規格，初審與補查共用快照和契約。240 秒從收到初審請求起算，快照準備、每個審查回合和等待指令都使用同一期限。明確關閉、輸入結束或逾時都會清理會話暫存。補查入口只收原快照內的檔案路徑。材料或前提改變時，要開新會話。Windows 在審查前停用會話目錄的寫入權，並持有目錄與檔案控制代碼，直到會話結束才解除並清理。此保護的邊界是一般檔案操作，能變更存取規則或控制執行程序的一方屬於宿主信任範圍。

## 驗證與發布

在專案根目錄執行：

```powershell
python -B -X utf8 -m unittest discover -s tests -v
```

測試涵蓋快照排除範圍外的檔案、會話順序、快照準備及閒置逾時的清理、補查沿用原材料，以及 Git 工作目錄和 `HEAD` 變動後仍讀取最初指定的提交。發布時直接提交 `skills/arc9/` 的變更。使用者依 README 複製同一個資料夾即可使用。

## 案例

[CSV 匯入案例](examples/csv-import/README.md)收錄四份題目與完整回答。更新案例時，用同一組題目重跑，再依新回答更新中英文 README 的摘要。
