# 維護說明

用途、案例與安裝方式見 [README](README.md)。

## 技能來源

[skills/arc9](skills/arc9) 是維護與安裝使用的同一個目錄。[SKILL.md](skills/arc9/SKILL.md) 定義呼叫方式，[審查契約](skills/arc9/references/review.md) 規範審查者如何查證並提出建議，[輸出契約](skills/arc9/references/output.md) 規範主模型如何獨立核實、在授權內決定取捨與交付，並向讀者說明。[agents/openai.yaml](skills/arc9/agents/openai.yaml) 設定由使用者手動呼叫 `$arc9`。

[審查腳本](skills/arc9/scripts/run_review.py) 將固定材料及審查契約交給單次 Codex CLI 執行。每次 JSON 輸入包含問題與完整材料，回傳一則結果。呼叫端依[技能的選源規則](skills/arc9/SKILL.md#input)一次固定整個範圍，再為補查原樣重用材料。呼叫端可依[查核方法索引](skills/arc9/references/lenses.md)用 `--lens NAME` 選取方法，重複指定即可組合。結果分別記錄材料、共用契約與組合後契約的雜湊。

每次審查只從 `$CODEX_HOME/config.toml`（預設為 `~/.codex/config.toml`）讀取頂層 `model`，透過 `--model` 交給 CLI。缺少檔案或欄位時由 CLI 選擇預設模型。保留 `--ignore-user-config`，推理強度固定為 `high`，服務層級固定為 `default`。設定無效或審查失敗時回報阻礙，不自動切換模型。修改後先測試專案版，再同步安裝目錄並比對檔案。

在 Windows，啟動器用 Windows Job Object 管理審查程序樹，啟動器逾時或退出時可回收程序。Codex CLI 負責唯讀沙箱，其他平台由執行環境負責期限與程序收尾。

送審前若已看出承諾受同一物理限制牽制，首輪就加上 `--physical-boundaries`。若首輪才發現衝突，補查開始時載入。腳本把[取捨判準](skills/arc9/references/physical-boundaries.md)放在選定的查核方法之前，讓審查先定比較情境和需要的證據。

## 驗證與發布

在專案根目錄執行：

```powershell
python -B -X utf8 -m unittest discover -s tests -v
```

測試涵蓋材料選取、指定 Git 提交、獨立補查的材料版本、失敗回報，以及 Windows 審查逾時。Windows 發布驗收從已安裝的技能入口啟動實際 Codex CLI。安裝步驟見 README。

## 案例

[CSV 匯入案例](examples/csv-import/README.md)收錄四份題目與完整回答。更新案例時，用同一組題目重跑，再依新回答更新根 README 的案例摘要。
