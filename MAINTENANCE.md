# 維護說明

## 來源與成品

用途、案例與安裝方式見 [README](README.md)。本文件說明重建與維護方式。

[drafts/arc9.md](drafts/arc9.md) 維護入口。[執行腳本](drafts/scripts/run_review.py) 維護唯讀 CLI 的啟動、接續與結果擷取。[第一層](drafts/references/review.md) 維護審查契約與五個審查模式，[第二層](drafts/references/output.md) 維護輸出編輯契約。各項規則在其負責的來源維護。修改後建置新成品，再更新 `dist/`。

入口把使用者原始請求與可用材料交給獨立的 CLI 會話，並把審查契約原樣複製到該會話的暫存工作目錄。執行腳本先固定材料。Git 審查從已解析的提交取得一般檔案，未提交審查由呼叫端交接一份固定的文字材料。初審與補查沿用同一份快照及契約副本，審查者在唯讀沙箱內執行。審查者按問題選用審查模式查證並形成結論，需要交叉核對時可用裁決表。腳本在同一程序內保管契約副本和會話 ID，依序完成初審、補查和清理。初審與補查共用 240 秒期限。

[封裝腳本](scripts/package_skills.py) 維護呼叫名稱與介面描述，為入口加上 SKILL.md 識別資訊，複製參考文件與執行腳本，另產生 agents/openai.yaml。單一成品名稱為 `arc9`，設定 `allow_implicit_invocation: false`，維持使用者明確呼叫。

成品目錄與 ZIP 均只含 `arc9`，內有 SKILL.md、references/review.md、references/output.md、agents/openai.yaml、scripts/run_review.py 與 LICENSE，共 6 個檔案。授權文字來自根目錄 LICENSE。ZIP 只包含執行 skill 所需的檔案。

## 建置、驗證與發布

在僅由本次建置者控制的本機目錄下，為每次建置選一個全新名稱。建置期間維持來源及輸出上層目錄不變。封裝腳本會以一次目錄建立操作取得新目錄，若名稱已存在便停止。

```powershell
python -B -X utf8 scripts/package_skills.py --output 'C:/path/to/controlled-parent/arc9-candidate'
python -B -X utf8 scripts/package_skills.py --check --output 'C:/path/to/controlled-parent/arc9-candidate'
python -B -X utf8 -m unittest discover -s tests -v
```

由持有工作目錄寫入控制的維護者，在獨占的 Git checkout 更新 `dist/`。以驗證過的候選版本替換同名成品，並透過 Git 檢視需要移除的舊路徑。然後執行 `python -B -X utf8 scripts/package_skills.py --check`，確認 repo 的 ZIP 與展開版一致，再提交兩份成品及來源。共享目錄需要更新時，以該 Git 提交為發布單位。

封裝只需 Python 標準函式庫。ZIP 檔案時間固定，使得同一環境下可以重現封裝。`--check` 唯讀比對指定目錄中的名稱、內容與多餘檔案，省略 `--output` 時檢查 repo 的 `dist/`。核對時須讓成品與上層目錄保持不變。

測試涵蓋來源與成品一致、建置拒絕既有目錄、連結與不一致成品的檢查，以及補查完成後才清理會話。

## 案例

[CSV 匯入案例](examples/csv-import/README.md)收錄四份題目與完整回答。更新案例時，用同一組題目重跑，再依新回答更新中英文 README 的摘要。
