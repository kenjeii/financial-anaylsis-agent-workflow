---
name: portfolio-macro-intel
version: 3.3.0
agent_created: true
description: "Generate a primary-source-gated Traditional-Chinese macro, cross-asset price/volatility, AI technology, portfolio briefing, and world-affairs/future-horizon synthesis for SGOV, GLD, IQQ, NVDA, CIBR, SOFI, and BTC combining English/official WebFetch primary feeds with Alpaca Free Market Data API, plus a prediction-first reader digest, X post routed by bc_angle, and falsifiable long-horizon forecast ledger. Trigger on: summarize our info, portfolio brief, macro briefing, horizon brief, 世界局勢簡報, /portfolio-macro-intel."
---

# Portfolio Macro, Cross-Asset, AI & World Horizon Skill (v3.3.0)

Produce **three daily deliverables** (plus an optional/weekly **Deliverable D** for World Horizon) in **Traditional Chinese** using the EXACT verified numbers emitted by `scripts/diff_and_state.py`:

- **Deliverable A:** Deep personalised portfolio brief (`{YYYY-MM-DD}.md`) — macro regime, veto gates, trigger distances, Bull-vs-Bear collision, cross-asset divergences, conditional playbooks, and **Section 8: 世界局勢與長期脈絡動態（Structural Horizon Delta）**.
- **Deliverable B:** Single-battlefield market story for general readers (`{YYYY-MM-DD}-digest.md`, 380–700 chars). Never a portfolio update; write from a high-emotion, first-person skin-in-the-game lens with a standalone final disclaimer paragraph.
- **Deliverable C:** High-engagement X post (`{YYYY-MM-DD}-x.md`, 110–210 chars, hard cap 280).
- **Deliverable D (Weekly / On-Demand `horizon brief` / `世界局勢簡報`):** Deep World Affairs, Future Forecasts & Tech–Economy–Society Trajectory Brief (`{YYYY-MM-DD}-horizon.md`) grounded in Tier-1/Tier-2 primary feeds, Metaculus/Polymarket base rates, and `forecast_log.jsonl`.

Holdings (Deliverable A & D Section 5 only): `SGOV`, `GLD`, `IQQ` (proxied by `QQQ` on Alpaca), `NVDA`, `CIBR`, `SOFI`, `BTC` (`BTC/USD`).

## Mandatory Reference Loading (Progressive Disclosure)
Before writing any analysis or reader copy, read these files:
1. `references/EXPERIENCES.md` — mandatory pre-flight checklist of past mistakes never to repeat.
2. `references/source_hygiene.md` — **MANDATORY (v3.3.0)**: English-first search mandate, 3-tier primary source hierarchy, Chinese secondary aggregator blocklist, and trace-back rule.
3. `references/world_horizon.md` — **MANDATORY (v3.3.0)**: 4-pillar world/tech/economy/society framework, Metaculus/Polymarket/NBER/BIS feeds, Horizon Materiality Rubric, Daily vs. Weekly cadence, and Forecast Ledger protocol.
4. `references/macro_physics.md` — directional bond physics guardrails, SOFI credit lens, AI grid/HBM canaries, and Bull-vs-Bear debate format.
5. `references/bc_style_guide.md` — high-emotion first-person persona, three-beat pain→ledger→discipline structure, banned therapy/official-tone phrasing, colloquial market terms, mode-specific emotional channels, and fictional tone-only examples that must never be copied.

---

## Hard Operational Rules

1. **Acquisition vs. Computation Split (STRICT):**
   - **FRED / Farside / Fed / CISA / TSMC / HN / HF / DefiLlama / Metaculus / Polymarket / NBER / BIS:** ALWAYS acquire via **WebFetch** first (Chromium fallback only if JS required). NEVER use shell `curl`/`wget` for these sources.
   - **Alpaca Market Data API:** ALWAYS run `python3 scripts/fetch_alpaca.py` (uses Python stdlib OpenSSL, `feed=sip` with 20-min free-tier safety lag, `adjustment=all`). If credentials are missing or TLS fails, it degrades cleanly without crashing the pipeline.
   - **Computation:** ALWAYS run `python3 scripts/diff_and_state.py` (100% offline, zero network calls) for all diffs, Z-scores, correlations, RV, regime classification, veto checks, **primary-source hygiene gating**, **horizon/forecast delta tracking**, and state updates.
2. **Mandatory FRED Date Filter (`&cosd=YYYY-MM-DD`):**
   - Daily series: today minus **100 days** (needed for 60D Z-score).
   - `DGS10` / `DFII10`: today minus **450 days** (needed for 252D rate-velocity percentile).
   - Weekly series: today minus **180 days**.
   - Monthly / Quarterly series: today minus **450 days**.
3. **Stateless Run Safety:** Never rely on chat memory. Persist all state in `.workbuddy-ai/state/portfolio_brief_state.json`, log portfolio decisions in `.workbuddy-ai/state/decision_log.jsonl`, and log long-horizon forecasts in `.workbuddy-ai/state/forecast_log.jsonl`.
4. **Freshness Gate (STRICT):** `STALE` series appear ONLY in the dashboard labelled 「舊數據（日期）」. Never narrate stale data as today's move or trigger alerts from it.
5. **Events vs. Background vs. Vetoes:**
   - `alerts` (1D, WoW, plumbing, high-volume breakdown) → `🚨 硬性異常警報`.
   - `veto_conditions` → Hard stops that override any "buy/add" verdict.
   - `regime_flags` (e.g. persistent RRP exhaustion, stale prints, provisional flows, `SOURCE_HYGIENE_WARNING`) → compact background line only.
6. **Farside & Provisional Isolation:** Capture all 12 fund columns + rightmost grand total. Action thresholds strictly use `verified_3d_m`. When `validation_status == "PROVISIONAL"`, `VETO_BTC_PROVISIONAL` fires and strong flow claims are forbidden.
7. **Noise Floor:** When `IMPLIED_10Y_BREAKEVEN.step_regime == "NOISE_FLOOR"`, use `real_share_of_10y_wow_pct` only.
8. **Materiality Rubric:**
   - `9–10` (`PRICING_9_10`): earnings/monthly rev, binding rules/KEV deadlines, official API pricing, major grid/HBM supply bottlenecks. May drive conclusions and B/C (must be `TIER_1_PRIMARY` or `TIER_2_WIRE_RESEARCH`).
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
18. **Primary-Source Hygiene Gate (v3.3.0 — STRICT):**
   - ALL WebSearch queries in Step 3 and Step 3b MUST be written in **English** with primary-domain targeting (see `references/source_hygiene.md`).
   - NEVER cite Chinese financial/tech/crypto secondary aggregators (`wallstreetcn`, `cls.cn`, `cnyes`, `eastmoney`, `jin10`, `36kr`, `blocktempo`, `abmedia`, `moneydj`, `udn`, `hk01`, etc.). If encountered, trace back to the original English/official primary URL.
   - `diff_and_state.py` automatically rejects `TIER_3_SECONDARY_BLOCKED` URLs and caps `UNKNOWN_UNVERIFIED` sources at score 8 (`STRUCTURAL_7_8`, `待一手確認`). Target `source_hygiene_report.primary_share_pct >= 70%`.
19. **World Horizon Isolation & Falsifiable Forecasting (v3.3.0):**
   - Long-horizon geopolitics/tech/economy/society narratives (`horizon_signals`) MUST NEVER override daily quantitative `veto_conditions` in Deliverable A.
   - Deliverable A **Section 8** only expands when `horizon_analytics.daily_section8_triggered == true` (9–10 structural inflection or `>= ±10pp` probability shift); otherwise print the 1-line no-change statement.
   - Every prediction in Deliverable D (`{YYYY-MM-DD}-horizon.md`) must carry a `forecast_id`, time horizon (`6-12M`/`1-3Y`/`3-5Y`), explicit probability, base-rate source (Metaculus/Polymarket/official), signposts, and invalidation criteria, persisted via `--log-forecast` to `forecast_log.jsonl`.

---

## Execution Pipeline (Run in Order)

### Step 1 — Compute Lookback Dates & Fetch Alpaca Market Data
Run in shell:
```bash
python3 scripts/fetch_alpaca.py --out .workbuddy-ai/state/alpaca_latest.json
```

Read stdout status (`OK` / `PARTIAL` / `SKIPPED_NO_CREDENTIALS` / `ERROR`). Also inspect fetched Alpaca `news` items for `NVDA, SOFI, PANW, CRWD, FTNT, AVGO, QQQ, GLD, BTCUSD` as candidate signals (remember Rule 12 & 18: verify 9–10 headlines against primary/wire URLs).

### Step 2 — Fetch Primary Macro, Liquidity, Tech & World Horizon Feeds (Parallel via WebFetch)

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
* Optional `structured_canaries`: `tsmc_rev_yoy_pct`, `korea_semi_export_yoy_pct`, `stablecoin_7d_chg_bn`, each with an `as_of` date.

**World Horizon & Calibrated Forecasting Feeds (v3.3.0 — Daily light check / Weekly full ingest):**

* `https://www.metaculus.com/api2/questions/?status=open&order_by=-activity&limit=20` (extract tracked geopolitical/AI/macro question probabilities into `forecast_market_snapshots`)
* `https://gamma-api.polymarket.com/markets?active=true&closed=false&limit=20&order=volume24hr&ascending=false` (extract high-volume geopolitical/macro/policy probabilities into `forecast_market_snapshots`)
* `https://www.nber.org/rss/new.xml` (Weekly / Deep Horizon mode — empirical economics & productivity papers)
* `https://www.bis.org/doclist/rss_all_categories.rss` (Weekly / Deep Horizon mode — global monetary & financial stability research)

### Step 3 — Targeted Primary-Source English Web Searches (6 Market Buckets + 4 Horizon Pillars)

**CRITICAL (Rule 18):** Issue ALL queries in **English** targeting Tier-1/Tier-2 primary domains (`references/source_hygiene.md`). Never cite Chinese secondary aggregators.

**Step 3a — Daily Market & AI Buckets (within 7 days or since `last_run_utc`):**
1. AI CapEx, HBM & **Korea 10-day/20-day semiconductor export data** (`customs.go.kr`, `reuters.com`, `bloomberg.com`, `nikkei.com`)
2. Frontier AI economics & official API pricing (`openai.com`, `anthropic.com`, `deepmind.google`, `nvidianews.nvidia.com`)
3. AI agents, MCP security & enterprise governance (`cisa.gov`, `nist.gov`, `github.com`, `arxiv.org`)
4. **AI Power / Grid / Water bottlenecks** (`pjm.com`, `ercot.com`, `eia.gov`, `iea.org`, `ferc.gov`, `reuters.com`)
5. Fintech/cyber fundamentals (`sec.gov`, official IR for SOFI/PANW/CRWD/FTNT) + **Stablecoin 7D supply change** (prefer DefiLlama JSON above)
6. Macro policy & Treasury refunding / TGA guidance (`treasury.gov`, `federalreserve.gov`, `bls.gov`, `bea.gov`)

**Step 3b — World Horizon 4 Pillars (Daily: binding 9–10 inflections only; Weekly/On-Demand `horizon brief`: full 4-pillar sweep):**
1. `GEOPOLITICS_ORDER`: binding export controls, tariffs, treaties, shipping/energy chokepoints (`bis.doc.gov`, `ustr.gov`, `ec.europa.eu`, `csis.org`, `bruegel.org`, `chathamhouse.org`)
2. `TECH_SUBSTRATE`: AI scaling/agency/robotics cost curves, energy/compute/bio inflection points (`epoch.ai`, `iea.org`, `arxiv.org`, `semianalysis.com`)
3. `ECONOMY_PRODUCTIVITY`: labor/productivity empirical data, sovereign fiscal trajectory, supply-chain/monetary shifts (`imf.org`, `oecd.org`, `nber.org`, `bis.org`, `piie.com`)
4. `SOCIETY_DEMOGRAPHICS`: demographics, inequality, institutional governance, AI social adaptation (`un.org`, `ourworldindata.org`, `pewresearch.org`, `oecd.org`)

Place market signals in `candidate_signals` and world-trajectory signals in `horizon_signals` (each with `pillar`, `horizon`, `score`, `title`, `source`, `url`, `published_date`, `summary`).

### Step 4 — Compute Offline Diff, Source Hygiene Gate, Horizon Deltas & Routing

1. Assemble `.workbuddy-ai/state/latest_ingest.json` containing `fred_csvs`, `btc_etf_flows`, `candidate_signals`, `horizon_signals`, `forecast_market_snapshots`, `structured_canaries`, and embed `.workbuddy-ai/state/alpaca_latest.json` under key `"alpaca_data"`.
2. Run:
```bash
python3 scripts/diff_and_state.py \
  --ingest .workbuddy-ai/state/latest_ingest.json \
  --state .workbuddy-ai/state/portfolio_brief_state.json
```
3. Inspect stdout JSON: `regime_matrix`, `veto_conditions`, `alerts`, `regime_flags`, `divergences`, `why_chain_triggers`, `trigger_distances`, `indicators`, `alpaca_analytics`, `portfolio_diagnostics`, `event_risk`, `structured_canaries`, `btc_etf_summary`, `new_signals`, **`source_hygiene_report`**, **`horizon_analytics`**, `decision_log_grades`, and `bc_angle`.
4. If `source_hygiene_report.blocked_secondary_count > 0`, trace back any dropped items to their primary English/official source before writing deliverables if they were material.

### Step 5 — Synthesize Deliverables A, B, C (and D if triggered) & Enforce Hard Gates

1. Write Deliverable A to `.workbuddy-ai/briefs/{YYYY-MM-DD}.md`, Deliverable B to `.workbuddy-ai/briefs/{YYYY-MM-DD}-digest.md`, and Deliverable C to `.workbuddy-ai/briefs/{YYYY-MM-DD}-x.md`.
   - If running Weekly / On-Demand Horizon mode (`horizon brief` / `世界局勢簡報`), also write Deliverable D to `.workbuddy-ai/briefs/{YYYY-MM-DD}-horizon.md` following `references/world_horizon.md`.
2. **Step 5.1b — Humanizer & Anti-Parroting Pass (MANDATORY):** After drafting B and C but BEFORE running `--validate-bc`, reread both line by line and remove every therapy-style self-reflection, official-tone euphemism, surplus `不是…而是…`, repeated metaphor, essay transition and段尾格言. Verify each piece opens with visceral price pain and a first-person anchor, then escalates into the mode-specific emotional channel.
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
5. If any long-horizon forecast was added or updated (in Section 8 or Deliverable D), persist it to `.workbuddy-ai/state/forecast_log.jsonl`:
```bash
python3 scripts/diff_and_state.py \
  --ingest .workbuddy-ai/state/latest_ingest.json \
  --state .workbuddy-ai/state/portfolio_brief_state.json \
  --log-forecast --forecast-id "{id}" --pillar "{PILLAR}" --horizon "{1-3Y}" \
  --claim "{命題}" --prob 65 --base-rate-source "{基準率來源}" \
  --signposts "{確認路標}" --invalidation "{證偽條件}"
```
6. Present A, then B, then C (and D if generated) in chat.

---

## Mandatory Output Format — Deliverable A

```markdown
# 宏觀、跨資產與 AI 情報簡報 — {YYYY-MM-DD}

## 今日真正變動（What Actually Changed）
- 只列 `is_fresh` 指標、VERIFIED/REVISED 資金流、Alpaca 最新價格／量能異常，與通過一手源檢核且去重存活的 `PRICING_9_10` 事件。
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
- **波動率溢價與內部撕裂：** `VXNCLS − QQQ RV21`（標註指數／偏斜基準差）、`SMH/IGV`、`HYG/IEF` 與 `UUP` 即時校準。
- **宏觀 vs. 價格背離：** 列出 `divergences` 並給出解讀。

## 2b. 組合層風險（Portfolio Risk Diagnostics，v3.2）
- 讀 `portfolio_diagnostics`：`diversification_ratio`、`effective_beta`（QQQ / TLT）、`marginal_risk_contribution`、`top_risk_contributor`、`cash_drag`。
- 若 DR < 1.2、單一持倉 MRC ≥ 45%、或 QQQ beta ≥ 1.2，必須明說「個別 ticker 沒觸發，但組合已接近單向押注」。
- 權重與 MRC 只留在 A，禁止流入 B/C。

## 3. Why-Chain（僅在 `why_chain_triggers` 非空時）
- 每個觸發點列 2 個符合債市物理的機制假說，並明定未來 3–5 日的證偽觀測點。

## 4. AI 技術、電力瓶頸與資安多空對撞（Bull vs. Bear Debate）
- 僅處理通過一手源檢核的 `PRICING_9_10` 與 `STRUCTURAL_7_8`（`RADAR_BELOW_7` 僅附於末尾一行「技術雷達」）。
- **(A) AI 算力與半導體多空對撞（NVDA / IQQ）**：多頭最強證據 vs. 空頭最強證據 → 裁判收斂；CISA KEV 等資安利多不得放入此欄。
- **(B) 資安與電力瓶頸催化（CIBR / 基礎設施）**：KEV 期限、真實攻擊、電網／HBM／水資源瓶頸分開評估，同樣給出傳導時間尺度與最容易錯的假設。

## 5. 持倉條件式劇本（含價格紀律與失效條件）
- 逐檔評估 `BTC`、`IQQ / NVDA`、`CIBR`、`SOFI`（必套用 `macro_physics.md` 銀行信貸三支柱）、`SGOV`、`GLD`，結合 Alpaca 20D 均線／60D 回撤給出 If-Then 劇本。

## 6. 核心指標與「代表意義」儀表板
| 指標 | 最新值（日期） | 1D / 1W 變動 | 60D Z-Score / 狀態 | 白話解讀 | 主要持倉 |
| :--- | :--- | :--- | :--- | :--- | :--- |

## 7. 決策帳本回顧與資訊源衛生審計
- 若 `decision_log_grades` 有滿 5 日以上歷史紀錄，簡列 T+5／T+10／T+20 的實際回報與 MAE；若 `veto_attribution` 有樣本，回報各否決碼 firing 後 QQQ 相對 SGOV 的 10 日超額。
- 保留 X 條 ｜ 阻擋重複 Y 條 ｜ 濾除口水 Z 條 ｜ **攔截二手源 S 條（一手占比 P%）** ｜ 警報 A 條 ｜ 否決 V 條 ｜ Alpaca 狀態 K ｜ 存檔路徑 `.workbuddy-ai/briefs/{YYYY-MM-DD}.md`

## 8. 世界局勢、未來預測與科技—經濟—社會脈絡（Structural Horizon Delta，v3.3）
- 若 `horizon_analytics.daily_section8_triggered == false`：只寫一行「今日無結構性世界脈絡變動，維持既定長期主軸與機率基準。」
- 若 `daily_section8_triggered == true`：僅列 1–2 條 `STRUCTURAL_INFLECTION`（9–10 分）或 `>= ±10pp` 預測市場機率跳變：
  - 標註支柱（`GEOPOLITICS_ORDER` / `TECH_SUBSTRATE` / `ECONOMY_PRODUCTIVITY` / `SOCIETY_DEMOGRAPHICS`）＋一手來源與日期
  - 跨維度傳導鏈（科技 → 經濟 → 社會 → 地緣）
  - 對應既有 `forecast_id` 的貝葉斯機率修正（僅更新長期框架，不覆蓋上方每日風控否決）
```
