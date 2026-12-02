---
name: portfolio-macro-intel
version: 3.2.0
agent_created: true
description: "Generate a second-order Traditional-Chinese macro, cross-asset price/volatility, AI technology, and portfolio briefing for SGOV, GLD, IQQ, NVDA, CIBR, SOFI, and BTC combining WebFetch primary feeds with Alpaca Free Market Data API, plus a prediction-first reader digest and X post routed by bc_angle. Trigger on: summarize our info, portfolio brief, macro briefing, /portfolio-macro-intel."
---

# Portfolio Macro, Cross-Asset & AI Intelligence Skill (v3.2.0)

Produce **three** deliverables in **Traditional Chinese** using the EXACT verified numbers emitted by `scripts/diff_and_state.py`:

- **Deliverable A:** Deep personalised portfolio brief (`{YYYY-MM-DD}.md`) — macro regime, veto gates, trigger distances, Bull-vs-Bear collision, cross-asset divergences, and conditional playbooks.
- **Deliverable B:** Single-battlefield market story for general readers (`{YYYY-MM-DD}-digest.md`, 380–700 chars). Never a portfolio update; write from a high-emotion, first-person skin-in-the-game lens with a standalone final disclaimer paragraph.
- **Deliverable C:** High-engagement X post (`{YYYY-MM-DD}-x.md`, 110–210 chars, hard cap 280).

Holdings (Deliverable A only): `SGOV`, `GLD`, `IQQ` (proxied by `QQQ` on Alpaca), `NVDA`, `CIBR`, `SOFI`, `BTC` (`BTC/USD`).

## Mandatory Reference Loading (Progressive Disclosure)
Before writing any analysis or reader copy, read these files:
1. `references/EXPERIENCES.md` — mandatory pre-flight checklist of past mistakes never to repeat.
2. `references/macro_physics.md` — directional bond physics guardrails, SOFI credit lens, AI grid/HBM canaries, and Bull-vs-Bear debate format.
3. `references/bc_style_guide.md` — high-emotion first-person persona, three-beat pain→ledger→discipline structure, banned therapy/official-tone phrasing, colloquial market terms, mode-specific emotional channels, and fictional tone-only examples that must never be copied.

---

## Hard Operational Rules

1. **Acquisition vs. Computation Split (STRICT):**
   - **FRED / Farside / Fed / CISA / TSMC / HN / HF:** ALWAYS acquire via **WebFetch** first (Chromium fallback only if JS required). NEVER use shell `curl`/`wget` for these sources.
   - **Alpaca Market Data API:** ALWAYS run `python3 scripts/fetch_alpaca.py` (uses Python stdlib OpenSSL, `feed=sip` with 20-min free-tier safety lag, `adjustment=all`). If credentials are missing or TLS fails, it degrades cleanly without crashing the pipeline.
   - **Computation:** ALWAYS run `python3 scripts/diff_and_state.py` (100% offline, zero network calls) for all diffs, Z-scores, correlations, RV, regime classification, veto checks, and state updates.
2. **Mandatory FRED Date Filter (`&cosd=YYYY-MM-DD`):**
   - Daily series: today minus **100 days** (needed for 60D Z-score).
   - `DGS10` / `DFII10`: today minus **450 days** (needed for 252D rate-velocity percentile).
   - Weekly series: today minus **180 days**.
   - Monthly / Quarterly series: today minus **450 days**.
3. **Stateless Run Safety:** Never rely on chat memory. Persist all state in `.workbuddy-ai/state/portfolio_brief_state.json` and log decisions in `.workbuddy-ai/state/decision_log.jsonl`.
4. **Freshness Gate (STRICT):** `STALE` series appear ONLY in the dashboard labelled 「舊數據（日期）」. Never narrate stale data as today's move or trigger alerts from it.
5. **Events vs. Background vs. Vetoes:**
   - `alerts` (1D, WoW, plumbing, high-volume breakdown) → `🚨 硬性異常警報`.
   - `veto_conditions` → Hard stops that override any "buy/add" verdict.
   - `regime_flags` (e.g. persistent RRP exhaustion, stale prints, provisional flows) → compact background line only.
6. **Farside & Provisional Isolation:** Capture all 12 fund columns + rightmost grand total. Action thresholds strictly use `verified_3d_m`. When `validation_status == "PROVISIONAL"`, `VETO_BTC_PROVISIONAL` fires and strong flow claims are forbidden.
7. **Noise Floor:** When `IMPLIED_10Y_BREAKEVEN.step_regime == "NOISE_FLOOR"`, use `real_share_of_10y_wow_pct` only.
8. **Materiality Rubric:**
   - `9–10` (`PRICING_9_10`): earnings/monthly rev, binding rules/KEV deadlines, official API pricing, major grid/HBM supply bottlenecks. May drive conclusions and B/C.
   - `7–8` (`STRUCTURAL_7_8`): vendor-verified deployment/efficiency shifts, security architecture shifts. Supporting evidence only.
   - `<= 6` (`RADAR_BELOW_7`): fine-tune stunts, social impressions. `TECH_RADAR` note only; never drives conclusions or B/C.
9. **Reader Lens (B & C):** Strictly follow `bc_angle.mode` and `references/bc_style_guide.md`. Write from a high-emotion first-person lens ("我／帳戶／部位／手"), opening with real price pain before the macro verdict. Use colloquial market terms (BTC, 納指, 均線, 接刀, 幫華爾街接盤), 1–2 natural question marks at the emotional peak, and the most dramatic 2–3 facts from `price_pain_hook` plus `primary_proof_facts`. Never write therapy-style reflection or official-tone euphemisms. When `price_pain_hook.freshness == "CONTEXT_ONLY"`, quote drawdown/RV only as current account background and never as today's move; when `available == false`, use the fallback without inventing numbers. Never copy few-shot skeletons or fixed life memes. B's disclaimer must be a standalone final paragraph; C carries no disclaimer. Zero bond jargon, zero personal thresholds, zero accidental English leaks. Pass `--validate-bc` after the mandatory Humanizer Pass.
10. **Bond physics in Why-Chain:** Buying lowers yield. A 3M yield above the Fed target upper edge may only be explained by TGA-driven bill supply, dealer/repo tightening (verify SOFR − IORB), or hike pricing (verify DGS2). Never write "funds rushed to buy bills, pushing yield up".
11. **Live dollar override:** When FRED `DTWEXBGS` is STALE, Deliverable A must use Alpaca UUP (close, 1D/5D, SMA20 position) for all GLD/BTC dollar statements. Do not defer the judgment.
12. **Alpaca News verification:** Any 9–10 item sourced from Alpaca/Benzinga must be checked against a primary or wire source before it drives a conclusion. If unverified, downgrade to STRUCTURAL_7_8 and mark 待一手確認.
13. **Debate polarity:** Split Deliverable A section 4 into (A) AI compute and semis (NVDA / IQQ) and (B) security and power bottlenecks (CIBR / infrastructure). CISA KEV deadlines are CIBR-positive and must never appear as AI bear evidence.
14. **Common-date spreads (v3.0.4):** Every derived spread (`SOFR_IORB_SPREAD`, `IMPLIED_10Y_BREAKEVEN`, `FED_FUNDS_UPPER_GAP`, `CCC_HY_SPREAD`) is computed on the latest shared FRED date. If a spread is not `is_fresh`, quote its `latest_date` and never call it today's print.
15. **Grounded shock numbers (v3.0.4):** B/C may only cite prior single-day extremes from `bc_angle.price_pain_hook.prior_extremes` or `max_1d_drop_15d` / `max_1d_jump_15d` (with dates). Never quote a prior crash from chat memory. `PRICE_OUTLIER_CHECK.verification == "SUSPECT_TICK"` means do not narrate that move.
16. **Portfolio risk is not ticker risk (v3.2):** Read `portfolio_diagnostics` before writing the verdict. If `diversification_ratio < 1.2`, `top_risk_contributor.share >= 0.45`, or `effective_beta.QQQ >= 1.2`, Deliverable A must say the book is effectively one directional bet, even if no single ticker veto fired. Never leak weights or MRC into B/C.
17. **Event window & continuous regime (v3.2):** When `event_risk.binary_event_window == true`, suppress aggressive add-on language for the named symbols and note the event date. Regime labels come with `axis_scores` and `confidence`; if `disagreement_flag == true`, describe it as a transition rather than a clean regime.

---

## Execution Pipeline (Run in Order)

### Step 1 — Compute Lookback Dates & Fetch Alpaca Market Data
Run in shell:
```bash
python3 scripts/fetch_alpaca.py --out .workbuddy-ai/state/alpaca_latest.json
```

Read stdout status (`OK` / `PARTIAL` / `SKIPPED_NO_CREDENTIALS` / `ERROR`). Also inspect fetched Alpaca `news` items for `NVDA, SOFI, PANW, CRWD, FTNT, AVGO, QQQ, GLD, BTCUSD` as candidate signals.

### Step 2 — Fetch Primary Macro, Liquidity & Tech Feeds (Parallel via WebFetch)

**FRED CSVs** (`https://fred.stlouisfed.org/graph/fredgraph.csv?id={SERIES}&cosd={COSD}`):

* **Daily (100 days):** `DGS3MO`, `DGS2`, `T10Y2Y`, `DFEDTARU`, `BAMLH0A0HYM2`, `BAMLH0A3HYC`, `BAMLC0A0CM`, `RRPONTSYD`, `SOFR`, `IORB`, `VIXCLS`, `VXNCLS`, `DEXJPUS`, `DHHNGSP`, `DCOILWTICO`, `DTWEXBGS`
* **Daily long history (450 days, for 252D rate-velocity percentile):** `DGS10`, `DFII10`
* **Weekly (180 days):** `WALCL`, `WDTGAL`, `WRESBAL`, `ICSA`, `CCSA`
* **Monthly / Quarterly (450 days):** `DRCCLACBS`, `WPU1174`, `PCOPPUSDM`, `TRUCKD11`

**Primary Crypto, Fed, Cyber & Semi Feeds:**

* `https://farside.co.uk/btc/` (latest **4 dated rows**, all 12 fund columns + rightmost grand total; parentheses = negative)
* `https://www.federalreserve.gov/feeds/press_monetary.xml`
* `https://cve.now/feed?filter=kev`
* `https://investor.tsmc.com/english/monthly-revenue/2026`

**AI Tech & Agent Feeds:**

* `https://hn.algolia.com/api/v1/search_by_date?tags=story&numericFilters=points%3E150`
* `https://huggingface.co/api/daily_papers`

**Structured Canaries (v3.1):**

* `https://stablecoins.llama.fi/stablecoincharts/all` — compute total circulating USD and its 7D change, then write `structured_canaries.stablecoin_7d_chg_bn` into `latest_ingest.json`.
* Optional `structured_canaries`: `tsmc_rev_yoy_pct`, `korea_semi_export_yoy_pct`, `stablecoin_7d_chg_bn`, each with an `as_of` date. The engine gates them by freshness and can trigger deterministic divergences.

### Step 3 — Targeted Primary-Source Web Searches (6 Buckets + Physical Canaries)

Search within 7 days or since `last_run_utc` across:

1. AI CapEx, HBM & **Korea 10-day/20-day semiconductor export data**
2. Frontier AI economics & official API pricing
3. AI agents, MCP security & enterprise governance
4. **AI Power / Grid / Water bottlenecks** (PJM/ERCOT capacity auctions, utility interconnection delays, data center cooling/drought constraints)
5. Fintech/cyber fundamentals (SOFI credit trends, PANW/CRWD/FTNT) + **Stablecoin 7D supply change** (prefer the DefiLlama JSON above; WebSearch is only a fallback)
6. Macro policy & Treasury refunding / TGA guidance

Score every candidate signal (including Alpaca news) strictly by the Materiality Rubric.

### Step 4 — Compute Offline Diff, Cross-Asset Analytics & Routing

1. Assemble `.workbuddy-ai/state/latest_ingest.json` containing `fred_csvs`, `btc_etf_flows`, `candidate_signals`, and embed `.workbuddy-ai/state/alpaca_latest.json` under key `"alpaca_data"` (or run `fetch_alpaca.py --merge-ingest .workbuddy-ai/state/latest_ingest.json`).
2. Run:
```bash
python3 scripts/diff_and_state.py \
  --ingest .workbuddy-ai/state/latest_ingest.json \
  --state .workbuddy-ai/state/portfolio_brief_state.json
```
3. Inspect stdout JSON: `regime_matrix` (including `axis_scores`, `confidence`, `disagreement_flag`), `veto_conditions`, `alerts`, `regime_flags`, `divergences`, `why_chain_triggers`, `trigger_distances`, `indicators`, `alpaca_analytics`, `portfolio_diagnostics`, `event_risk`, `structured_canaries`, `btc_etf_summary`, `new_signals`, `decision_log_grades` (including `veto_attribution`), and `bc_angle` (including `price_pain_hook.prior_extremes` and `anti_parroting`).

### Step 5 — Synthesize Deliverables A, B, C & Enforce Hard Gates

1. Write Deliverable A to `.workbuddy-ai/briefs/{YYYY-MM-DD}.md`, Deliverable B to `.workbuddy-ai/briefs/{YYYY-MM-DD}-digest.md`, and Deliverable C to `.workbuddy-ai/briefs/{YYYY-MM-DD}-x.md`.
2. **Step 5.1b — Humanizer & Anti-Parroting Pass (MANDATORY):** After drafting B and C but BEFORE running `--validate-bc`, reread both line by line and remove every therapy-style self-reflection, official-tone euphemism, surplus `不是…而是…`, repeated metaphor, essay transition and段尾格言. Verify each piece opens with visceral price pain and a first-person anchor, then escalates into the mode-specific emotional channel. Convert abstract nouns into blood-pressure language, hand-flexing, app-slamming and concrete money flows. If `price_pain_hook.freshness == "CONTEXT_ONLY"`, keep drawdown/RV as background only. Compare every sentence against the fictional few-shot skeletons in `references/bc_style_guide.md`; if a sentence could be pasted into an older brief without changing structure, rewrite it from today's `bc_angle` facts. Keep at most one physical metaphor per piece and make B's disclaimer its own final paragraph. Only then proceed to validation.
3. Run mandatory B/C validator:
```bash
python3 scripts/diff_and_state.py --validate-bc \
  --state .workbuddy-ai/state/portfolio_brief_state.json \
  --file-b .workbuddy-ai/briefs/{YYYY-MM-DD}-digest.md \
  --file-c .workbuddy-ai/briefs/{YYYY-MM-DD}-x.md
```
Iterate until `"passed": true`.
4. Log today's Action Verdict to `.workbuddy-ai/state/decision_log.jsonl`:
```bash
python3 scripts/diff_and_state.py \
  --ingest .workbuddy-ai/state/latest_ingest.json \
  --state .workbuddy-ai/state/portfolio_brief_state.json \
  --log-decision --verdict "{一句話裁決}" --thesis "{核心論點}" --invalidation "{失效條件}"
```
5. Present A, then B, then C in chat.

---

## Mandatory Output Format — Deliverable A

```markdown
# 宏觀、跨資產與 AI 情報簡報 — {YYYY-MM-DD}

## 今日真正變動（What Actually Changed）
- 只列 `is_fresh` 指標、VERIFIED/REVISED 資金流、Alpaca 最新價格／量能異常，與去重存活的 `PRICING_9_10` 事件。
- 明確列出 STALE 序列與其最後日期，不重複解讀。

## 🎯 操作裁決與一票否決（Action Verdict & Veto Gates）
- **宏觀體制（Regime Matrix）：** `{regime}` — 一句話解讀。附 `axis_scores`（成長／流動性／利率）、`confidence`；若 `disagreement_flag == true`，明說這是過渡而非乾淨體制。
- **事件視窗（Event Risk）：** 若 `event_risk.binary_event_window == true`，列出 48 小時內 Tier-1 事件與標的，並抑制加碼語言。
- **一句話裁決：** （不動手／減風險／準備加倉）。若 `veto_conditions` 非空，先明列一票否決項。
- **預期差速覽（Expectations Gap）：** 2–3 行對照「市場表面共識 vs. 底層數據現實」。
- 原樣呈現 `trigger_distances` 表格（決策規則｜持倉｜當前讀數｜觸發門檻｜距離／狀態），以最接近觸發的一條指出今日焦點。

## 🧠 今日思維更新（Mental Model Delta，限 1 條）
- 只提煉一個修正長期框架的洞見；若無則直寫「今日無新增認知，僅維持既有框架」。

## 🚨 硬性異常警報（若無則省略）
- 僅列 `alerts`（含 1D、WoW、回購壓力與放量破線）。
- 另起一行寫「背景狀態：」濃縮呈現 `regime_flags`。

## 1. 二階宏觀與資金管線拆解
- 實質利率 vs. 通膨預期（遵守 5 bps 噪音地板；附 60D Z-Score 座標）。
- 短端定價與回購管線：`DGS2`、`DGS3MO − DFEDTARU`、`SOFR − IORB`、`WRESBAL`、TGA、RRP 聯合判讀（嚴守 `references/macro_physics.md` 方向護欄）。
- 信貸金絲雀與實體瓶頸：`HY`、`CCC − HY` 尾端利差、`IG`、`ICSA/CCSA`、`DEXJPUS`、銅金比（`CPER/GLD`）、變壓器 PPI（`WPU1174`）與電力電網（`XLU/GRID`）。

## 2. 跨資產價格驗證與背離（Alpaca Cross-Asset Audit）
- **相關性與對沖體檢：** `Corr(NVDA, QQQ)` 重疊度、`Corr(GLD, QQQ)` 是否仍有效對沖、`Corr(BTC, QQQ)`。
- **波動率溢價與內部撕裂：** `VXNCLS − QQQ RV21`（標註指數／偏斜基準差）、`SMH/IGV`（IQQ 內半導體 vs 軟體強弱）、`HYG/IEF` 與 `UUP` 即時校準。
- **宏觀 vs. 價格背離：** 列出 `divergences` 並給出解讀。

## 2b. 組合層風險（Portfolio Risk Diagnostics，v3.2）
- 讀 `portfolio_diagnostics`：`diversification_ratio`、`effective_beta`（QQQ / TLT）、`marginal_risk_contribution`、`top_risk_contributor`、`cash_drag`。
- 若 DR < 1.2、單一持倉 MRC ≥ 45%、或 QQQ beta ≥ 1.2，必須明說「個別 ticker 沒觸發，但組合已接近單向押注」。
- 權重與 MRC 只留在 A，禁止流入 B/C。

## 3. Why-Chain（僅在 `why_chain_triggers` 非空時）
- 每個觸發點列 2 個符合債市物理的機制假說，並明定未來 3–5 日的證偽觀測點。

## 4. AI 技術、電力瓶頸與資安多空對撞（Bull vs. Bear Debate）
- 僅處理 `PRICING_9_10` 與 `STRUCTURAL_7_8`（`RADAR_BELOW_7` 僅附於末尾一行「技術雷達」）。
- **(A) AI 算力與半導體多空對撞（NVDA / IQQ）**：多頭最強證據 vs. 空頭最強證據 → 裁判收斂；CISA KEV 等資安利多不得放入此欄。
- **(B) 資安與電力瓶頸催化（CIBR / 基礎設施）**：KEV 期限、真實攻擊、電網／HBM／水資源瓶頸分開評估，同樣給出傳導時間尺度與最容易錯的假設。
- 兩小塊都需傳導至持倉，逐一標註「傳導時間尺度」與「最容易錯的假設」。

## 5. 持倉條件式劇本（含價格紀律與失效條件）
- 逐檔評估 `BTC`、`IQQ / NVDA`、`CIBR`、`SOFI`（必套用 `macro_physics.md` 銀行信貸三支柱）、`SGOV`、`GLD`，結合 Alpaca 20D 均線／60D 回撤給出 If-Then 劇本。

## 6. 核心指標與「代表意義」儀表板
| 指標 | 最新值（日期） | 1D / 1W 變動 | 60D Z-Score / 狀態 | 白話解讀 | 主要持倉 |
| :--- | :--- | :--- | :--- | :--- | :--- |

## 7. 決策帳本回顧與過濾紀錄
- 若 `decision_log_grades` 有滿 5 日以上歷史紀錄，簡列 T+5／T+10／T+20 的實際回報與 MAE；若 `veto_attribution` 有樣本，回報各否決碼 firing 後 QQQ 相對 SGOV 的 10 日超額。
- 保留 X 條 ｜ 阻擋重複 Y 條 ｜ 濾除口水 Z 條 ｜ 警報 A 條 ｜ 否決 V 條 ｜ Alpaca 狀態 S ｜ 存檔路徑 `.workbuddy-ai/briefs/{YYYY-MM-DD}.md`
```
