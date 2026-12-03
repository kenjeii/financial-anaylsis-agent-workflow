# portfolio-macro-intel — 專案流程（v7.0.0）

v7.0 經過完整邏輯與假設審計後，圍繞三大核心能力全面重構：
1. **自有持倉價格異動因果拆解（`scripts/holdings_analyzer.py` + `scripts/tactical_radar.py` + `scripts/diff_and_state.py` 利率體制符號修復）**：
   - 修復 `compute_regime_matrix()` 過去將長債殖利率飆升誤判為 `GOLDILOCKS_EASING` 的符號反轉錯誤，並區分熊陡與牛陡。
   - 對每檔持倉做四因子 OLS 歸因（大盤 `SPY` × 利率 `TLT` × 美元 `UUP` × 產業輪動 × 個股特質殘差），搭配 Wyckoff 趨勢階段、20D 錨定 VWAP、ATR 支撐阻力比、量能/IV 預警，以及 60D 歷史 VaR95／CVaR95 尾端風險。
2. **世界局勢、AGI、機器人與前沿 S-Curve 識別引擎（`scripts/world_situation.py`、`references/world_tracks.json`、`scripts/fetch_feeds.py`）**：
   - 補齊真正的前沿一手源：解析 **Metaculus API v2**、擴大 **Polymarket** 至 AGI/機器人/核能/量子/半導體、新增 **arXiv `cs.AI` & `cs.RO`（機器人/具身智能）** 與 **EIA Today in Energy**、升級 **Hugging Face Daily Papers** 不再一律以 5 分丟棄。
   - 建立 6 大世界軌道（`AGI_REASONING_AGENTS`、`ROBOTICS_EMBODIED_AI`、`COMPUTE_ENERGY_SUBSTRATE`、`GEOPOLITICS_TECH_BIFURCATION`、`MACRO_PRODUCTIVITY_LABOR`、`DEMOGRAPHICS_DIGITAL_SOCIETY`），對每條軌道做「敘事 vs. 物理/市場現實交叉驗證（`REALITY_CONFIRMED` / `EARLY_SIGNAL_UNPRICED` / `NARRATIVE_AHEAD_OF_PHYSICS`）」與跨軌道因果傳導。
3. **尋找真正 Alpha、被低估（Underestimated）與未來潛力成長股（`scripts/fetch_edgar.py`、`scripts/alpha_screener.py`、`scripts/alpha_verifier.py`）**：
   - 打破單純追動能的盲點：結合 Alpaca 即時股價與 SEC EDGAR XBRL 稀釋股數／TTM 營收／研發費用／FCF，計算即時 **EV/Sales、成長調整倍數（`growth_adj_multiple`）、Rule of 40、R&D 護城河強度（`rd_to_rev_pct`）**。
   - 宇宙擴充至 10 大主題（新增 `ROBOTICS_EMBODIED_AI`、`FUTURE_ENERGY_NUCLEAR_STORAGE`、`AI_BIOTECH_SYNTHETIC_LIFE`），分三池掃描（`momentum_alpha_leaders`、`underestimated_pullbacks`、`frontier_future_growth`），新增 `UNDERESTIMATED_GROWTH_DISCONNECT` 與 `FRONTIER_FUTURE_GROWTH_OPTIONALITY` 兩大實證原型，並以 `ANTI_OVERVALUED_HYPE` 攔截高估故事股。
4. **互動式動態策略視覺化（`visualizer/` — Tidepool Kinetic Strategy Visualizer）**：
   - 嚴格遵守 `strategy-trace/v1` 與三視圖分離架構（**Bounce** 正多邊形物理彈跳空間 / **Garden** 權重呼吸球與資金流粒子 / **Analytics** 淨值與回撤潮汐＋8 格指標＋Bot Journal），零伺服器可直接 `file://` 開啟，內建合成 Demo（`js/demo.js`）、Web Audio 物理彈跳音效（`M`）與快捷鍵（`Space`/`V`/`End`/`1-5`/`M`/`Z`）。
   - 執行 `python visualizer/exporters/export_macropulse_trace.py` 即可將 Alpaca SIP＋FRED 真實 API 數據匯出為 `visualizer/traces/*.trace.js`（已加入 `.gitignore`，不推上 GitHub）。

v6.0 全面升級為 **Tactical Microstructure + Fact-Verified Alpha Engine**：
- **短線量能／IV／微結構預警雷達（`scripts/tactical_radar.py`）**：利用 Alpaca SIP bars（含交易筆數 `n`）、SIP snapshots（買賣價差）與 Indicative Options Snapshots（ATM IV、IV−RV 溢價、25D Put/Call Skew、Call/Put 量比），自動偵測 `BREAKOUT_COIL_WITH_ACCUMULATION`、`STEALTH_ACCUMULATION`、`BLOCK_FOOTPRINT_SURGE`、`IV_EVENT_PRICING_SPIKE`、`CALL_SKEW_GAMMA_PRESSURE`、`DISTRIBUTION_CHURN_WARNING`，在行情發動前於 Section 2 與 Section 9 發出預警。
- **Supply-Chain Universe + 因果圖譜發現（`references/alpha_universe.json`、`references/causal_graph.json`）**：以 7 大主題供應鏈（電網電力、先進封裝與光通訊、資安零信任、國防自主、金融信貸軌、金屬工業回流、雲端數據）進行全市場掃描。
- **雙因子殘差 Alpha 拆解（`scripts/alpha_screener.py`）**：對 `QQQ` 與產業基準做雙因子 OLS 回歸，分離真正個股超額報酬（`resid_alpha_20d_pct`、`info_ratio_60d`、`beta_qqq_60d`），杜絕偽裝成 Alpha 的大盤 Beta；觀察名單帳本升級追蹤 Beta 調整後 Alpha 與 MFE／MAE。
- **SEC EDGAR 一手財報與原型特徵實證引擎（`scripts/fetch_edgar.py`、`scripts/alpha_verifier.py`、`references/alpha_archetypes.json`）**：直接抓取 SEC XBRL（營收加速、毛利率／營益率擴張、現金負債比、稀釋率）與近期 8-K／Form 4 公告，與歷史 Alpha 原型特徵庫進行定量比對，輸出「原型具有 X/Y 特徵，目標標的符合 k/n 項＋一手 SEC 連結」的可驗證證明。
- **滾動樣本外回測（`evals/backtest_archetypes.py`）**：跨主題驗證殘差 Alpha 與微結構蓄勢規則之 T+20 勝率、MFE／MAE 與期望值。

v5.1 新增 Clue-Driven Alpha Discovery：`agents/04_alpha_scout.md` 要求 ≥2 個獨立一手線索，`scripts/alpha_screener.py` 用 60D SIP bars 檢查拥挤／beta／流動性並維護 `watchlist.jsonl`，Deliverable A Section 9 由 Grounding Compiler 驗證，永不流入 B/C，也不覆蓋每日否決。
v5.0 把確定性抓取、格式校驗、數值核對與規則把關全部下沉到零外部依賴 Python：`fetch_feeds.py` 並發抓固定一手源、`verify_deliverables.py` 當 Grounding Compiler 檢查 A/D、`run_pipeline.py` 提供單一 CLI（checkpoint／self-repair／mock／API provider），並由 GitHub Actions 自動把关。v4.1 的 `Collector → Analyst → Voice` 角色隔離、`agent_config.yaml`、`run_health.json`、`evals/` 與 `results/` 全部保留；`fetch_alpaca.py` 與 `diff_and_state.py` 的指令介面保持不變。

這個資料夾保留 **pipeline 實際會讀寫的檔案**，並於 v3.3.0 完成兩項核心升級：
1. **一手資訊源衛生閘門（Primary-Source Hygiene Gate）**：檢索層強制英文一手查詢＋引擎層自動攔截中文財經／科技／幣圈二手轉載網域，未知網域強制降級並標註 `待一手確認`。
2. **世界局勢、未來預測與科技×經濟×社會脈絡 Workflow（World Horizon）**：新增四大結構支柱、Metaculus／Polymarket／NBER／BIS 一手源、Deliverable A **Section 8**（每日結構變動精簡版）、Deliverable D（每週／按需深度簡報 `{YYYY-MM-DD}-horizon.md`）與貝葉斯預測帳本 `forecast_log.jsonl`。

---

## 目錄角色

```
project_flow/
├── SKILL.md                     # v4.1.0 薄調度層（詳細規則移到 agents/）
├── agent_config.yaml            # v4.1 客製化：語氣、來源政策、Horizon 支柱、隱私遮罩
├── agents/
│   ├── 01_collector.md          # 僅讀 config/source_hygiene/alpaca，只產出 validate 過的 ingest
│   ├── 02_analyst.md            # 僅讀 report/macro/world/EXPERIENCES，產出 A/D
│   └── 03_voice.md              # 僅讀 bc_angle + style guide + profile，產出 B/C
├── schemas/
│   └── ingest_schema.py         # Step 4 前綴邊界檢查 + 共用極簡 YAML reader
├── evals/
│   ├── run_eval.py              # schema → engine → health → B/C validator 重播評測
│   └── fixtures/*.json          # normal_day / stale_and_provisional / horizon_inflection_10pp
├── results/
│   └── README.md                # 外部 AI 檢驗指南（公開版本由 export_results.py 填充）
├── scripts/
│   ├── fetch_alpaca.py          # Step 1：Alpaca 23 檔股票 + BTC/USD + news；憑證只用環境變數
│   ├── diff_and_state.py        # Step 4–5：離線運算、一手源網域閘門、Horizon 機率差、B/C validator、雙帳本
│   ├── health_check.py          # v4.1/v5：產出 run_health.json，納入 verify_report 與 feed_errors
│   ├── export_results.py        # v4.1：去識別化後同步 results/{date}/ 與 results/latest/
│   ├── fetch_feeds.py           # v5.0：並發抓取固定一手源 + feed_errors
│   ├── verify_deliverables.py   # v5.0/v5.1：Grounding Compiler，檢查 A/D/Section 9
│   ├── alpha_screener.py        # v5.1：60D SIP 拥挤/beta 閘門 + watchlist.jsonl
│   └── secret_scan.py           # v5.0：憑證／PII 掃描，供 CI 與本機驗證
├── run_pipeline.py              # v5.0：單一 CLI 編排器（checkpoint、self-repair、mock/API）
├── references/
│   ├── EXPERIENCES.md           # 必讀：過去犯過的錯與檢查清單（含 v3.3 規則 #43–#46）
│   ├── source_hygiene.md        # 必讀（v3.3 新增）：英文一手檢索規則、三級來源分層與二手站黑名單
│   ├── world_horizon.md         # 必讀（v3.3 新增）：四大結構支柱、預測基準率、雙節奏模式與預測帳本
│   ├── macro_physics.md         # 必讀：債市方向護欄、信貸三支柱、HBM/電網 canary
│   └── bc_style_guide.md        # 必讀：B/C 高情緒第一人稱語氣與禁用語
├── data/
│   ├── state/
│   │   ├── alpaca_latest.json        # Step 1 產出：最新 bars / news
│   │   ├── latest_ingest.json        # Step 2–3 產出：FRED + Farside + signals + horizon + alpaca_data
│   │   ├── portfolio_brief_state.json # 跨日狀態（含 seen_horizon_signals、tracked_forecasts）
│   │   ├── decision_log.jsonl        # 每日投資裁決帳本（T+5/10/20、MAE、veto attribution）
│   │   └── forecast_log.jsonl        # 新增（v3.3）：長期世界預測帳本（貝葉斯機率歷史與證偽條件）
│   └── briefs/
│       ├── {YYYY-MM-DD}.md           # Deliverable A：深度持倉簡報（含 Section 8 每日結構變動）
│       ├── {YYYY-MM-DD}-digest.md    # Deliverable B：散戶文章
│       ├── {YYYY-MM-DD}-x.md         # Deliverable C：X 貼文
│       └── {YYYY-MM-DD}-horizon.md   # Deliverable D（每週／按需）：世界局勢與未來脈絡深度簡報
└── README.md                    # 本檔
```

---

## 資料流（由左到右）

```
WebFetch / English WebSearch          Alpaca Free API
(FRED, Farside, Fed, CISA, TSMC,     (fetch_alpaca.py, 環境變數憑證)
 HN, HF, DefiLlama,                           │
 Metaculus, Polymarket, NBER, BIS)            │
            │                                 │
            └───────────┬─────────────────────┘
                        ▼
              latest_ingest.json
              (fred_csvs, btc_etf_flows,
               candidate_signals,
               horizon_signals,
               forecast_market_snapshots,
               structured_canaries,
               alpaca_data)
                        │
                        ▼
     ┌──── diff_and_state.py (offline, v3.3) ────┐
     │ Source Hygiene Gate (Tier 1/2 vs Blocked) │
     │ derived spreads / Z-scores / RV           │
     │ regime_matrix + axis_scores + vetoes      │
     │ divergences / portfolio_diagnostics       │
     │ horizon_analytics + prob_shifts (>=10pp)  │
     │ bc_angle / decision_log_grades            │
     └──────────────────┬────────────────────────┘
                        ▼
   A: {date}.md (含 Sec 8)  |  B: {date}-digest.md  |  C: {date}-x.md
   D (每週/按需): {date}-horizon.md
                        │
                        ▼
   --validate-bc → --log-decision → --log-forecast
```

---

## 每天／每週怎麼跑

```bash
# Step 1  抓 Alpaca（需要 APCA_API_KEY_ID / APCA_API_SECRET_KEY 環境變數）
python3 scripts/fetch_alpaca.py --out data/state/alpaca_latest.json

# Step 2–3  用 WebFetch / 英文 WebSearch 抓一手資料（含 Metaculus / Polymarket / NBER / BIS），
#           組出 data/state/latest_ingest.json（包含 candidate_signals、horizon_signals、
#           forecast_market_snapshots）並合併 alpaca_latest.json

# Step 4  離線運算（自動執行一手源網域閘門與 Horizon 機率變動計算）
python3 scripts/diff_and_state.py \
  --ingest data/state/latest_ingest.json \
  --state data/state/portfolio_brief_state.json \
  > data/state/report_last_run.json

# Step 5a 寫 A/B/C（每週或按需再寫 D），Humanizer Pass 後驗證 B/C
python3 scripts/diff_and_state.py --validate-bc \
  --state data/state/portfolio_brief_state.json \
  --file-b data/briefs/2026-12-02-digest.md \
  --file-c data/briefs/2026-12-02-x.md

# Step 5b 記錄每日裁決到決策帳本
python3 scripts/diff_and_state.py \
  --ingest data/state/latest_ingest.json \
  --state data/state/portfolio_brief_state.json \
  --log-decision --verdict "一句話裁決" \
  --thesis "核心論點" --invalidation "失效條件"

# Step 5c（當 Section 8 或 Deliverable D 有新增／修正預測時）寫入長期預測帳本
python3 scripts/diff_and_state.py \
  --ingest data/state/latest_ingest.json \
  --state data/state/portfolio_brief_state.json \
  --log-forecast \
  --forecast-id "ai-power-grid-2027" \
  --pillar "TECH_SUBSTRATE" \
  --horizon "1-3Y" \
  --claim "美國主要資料中心電網互連排隊中位數在 2027 年底前仍高於 4 年" \
  --prob 65 \
  --base-rate-source "LBNL Queued Up / Metaculus" \
  --signposts "PJM/ERCOT 容量拍賣續創新高" \
  --invalidation "聯邦審批改革使排隊中位數連續兩年回落至 3 年以下"

# v5.0 新增：確定性抓取、Grounding Compiler、單一編排器與公開檢驗區
python3 scripts/fetch_feeds.py --out data/state/feed_skeleton.json --config agent_config.yaml
python3 schemas/ingest_schema.py --ingest data/state/latest_ingest.json --config agent_config.yaml --json
python3 scripts/verify_deliverables.py --report data/state/report_last_run.json \
  --ingest data/state/latest_ingest.json --brief-a data/briefs/YYYY-MM-DD.md \
  --out data/state/verify_report.json
python3 scripts/health_check.py --date YYYY-MM-DD \
  --repo-root . --config agent_config.yaml \
  --verify-report data/state/verify_report.json \
  --feed-report data/state/feed_skeleton.json \
  --out data/state/run_health.json
python3 evals/run_eval.py
python3 run_pipeline.py --mode daily --provider mock --skip-network
# 僅在要公開發佈時執行；會阻擋憑證並遮罩隱私欄位
python3 scripts/export_results.py --date YYYY-MM-DD \
  --brief-a data/briefs/YYYY-MM-DD.md \
  --brief-b data/briefs/YYYY-MM-DD-digest.md \
  --brief-c data/briefs/YYYY-MM-DD-x.md \
  --brief-d data/briefs/YYYY-MM-DD-horizon.md
```
