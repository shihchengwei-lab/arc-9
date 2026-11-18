# 維護說明

用途、案例與安裝方式見 [README](README.md)。

## 技能來源

[skills/arc9](skills/arc9) 是維護與安裝使用的同一個目錄。[SKILL.md](skills/arc9/SKILL.md) 定義呼叫方式，[審查契約](skills/arc9/references/review.md) 定義查證與判斷，[輸出契約](skills/arc9/references/output.md) 定義編輯方式。[agents/openai.yaml](skills/arc9/agents/openai.yaml) 設定由使用者手動呼叫 `$arc9`。

[審查腳本](skills/arc9/scripts/run_review.py) 選取固定文字材料，將材料和審查契約一起交給單次 Codex CLI 執行。每次輸入包含問題與完整材料兩個欄位，回傳一則結果。Git 材料以完整提交 ID 固定，未提交改動由呼叫端一次交接。補查時原樣重用完整材料物件，只更換問題。唯讀權限、執行期限與程序收尾由執行環境負責。

## 驗證與發布

在專案根目錄執行：

```powershell
python -B -X utf8 -m unittest discover -s tests -v
```

測試涵蓋材料選取、指定 Git 提交的內容、獨立補查的材料版本，以及沒有完整回答時的回報。發布時直接提交 `skills/arc9/` 的變更。使用者依 README 複製同一個資料夾即可使用。

## 案例

[CSV 匯入案例](examples/csv-import/README.md)收錄四份題目與完整回答。更新案例時，用同一組題目重跑，再依新回答更新根 README 的案例摘要。
