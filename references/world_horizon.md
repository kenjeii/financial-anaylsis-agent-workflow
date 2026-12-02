# world_horizon.md — 世界局勢、未來預測與科技×經濟×社會脈絡 Workflow（v3.3.0）

本模組解決單純看日內價格與短線宏觀容易「見樹不見林」的問題，但同時嚴格隔離於每日交易裁決之外：**不讓長週期敘事污染短線風控否決權，也不讓日常標題口水污染長週期判斷**。

---

## 1. 四大結構支柱（4-Pillar Structural Framework）

所有世界局勢與未來脈絡分析，必須歸類到以下四大支柱，並標註跨支柱的因果傳導方向（例：`科技底座 → 生產力與就業 → 社會契約 → 地緣政治反制`）：

1. **地緣政治與秩序重塑（`GEOPOLITICS_ORDER`）**
   - 出口管制與關稅制度（BIS、USTR、歐盟貿易防衛）、能源與航道咽喉（紅海、霍爾木茲、台海）、同盟與安全架構、產業政策補貼競賽。
2. **科技範式與物理底座（`TECH_SUBSTRATE`）**
   - AI 能力邊界與成本曲線（推理成本、Agent 自主化、具身智能／機器人）、算力—電力—水資源物理瓶頸、半導體供應鏈重組、核能／儲能／生技突破。
3. **宏觀經濟與生產力結構（`ECONOMY_PRODUCTIVITY`）**
   - AI 與自動化對勞動市場的替代 vs. 增補實證、主權債務與財政主導（Fiscal Dominance）、供應鏈近岸化／友岸化、全球貨幣與結算秩序演變。
4. **社會契約、人口與治理脈絡（`SOCIETY_DEMOGRAPHICS`）**
   - 人口老化與少子化對財政與需求結構的長尾效應、技能極化與所得分配、資訊生態與制度信任、AI 監管／版權／治理框架落地。

---

## 2. 一手資訊源清單（禁止中文二手評論）

### A. 量化機率與基準率（WebFetch — 校準預測用）
- **Metaculus（社群校準預測基準率）**：
  `https://www.metaculus.com/api2/questions/?status=open&order_by=-activity&limit=20`
- **Polymarket（真金白銀事件定價）**：
  `https://gamma-api.polymarket.com/markets?active=true&closed=false&limit=20&order=volume24hr&ascending=false`

### B. 結構性一手研究與政策源（WebFetch + 英文 WebSearch）
- **NBER 最新經濟工作論文**：`https://www.nber.org/rss/new.xml`
- **國際清算銀行（BIS）研究與演講**：`https://www.bis.org/doclist/rss_all_categories.rss`
- **四大支柱英文定點檢索（Step 3b）**：
  1. 地緣與貿易：`site:bis.doc.gov OR site:ustr.gov OR site:ec.europa.eu OR site:csis.org OR site:bruegel.org OR site:chathamhouse.org`
  2. 科技與物理底座：`site:epoch.ai OR site:iea.org OR site:eia.gov OR site:arxiv.org OR site:semianalysis.com`
  3. 經濟與生產力：`site:imf.org OR site:oecd.org OR site:nber.org OR site:piie.com OR site:bls.gov`
  4. 社會與人口治理：`site:un.org OR site:ourworldindata.org OR site:pewresearch.org OR site:oecd.org`

---

## 3. 結構重要性評分表（Horizon Materiality Rubric）

與每日持倉的短線評分分開，專用於過濾「地緣口水」與「未來學空談」：

- **`9–10`（`STRUCTURAL_INFLECTION` 結構拐點）**：
  - 具約束力的法規／出口管制／關稅／條約生效。
  - 重大技術成本曲線或能力臨界點跨越（需官方基準、論文或實測數據）。
  - 預測市場或校準平台（Metaculus / Polymarket）7 日內機率跳變 **≥ ±10 個百分點（pp）**。
  - **處置**：同時觸發 Deliverable A 的 **Section 8（每日精簡脈絡更新）** 與 Deliverable D。
- **`7–8`（`TRAJECTORY_SIGNAL` 脈絡訊號）**：
  - NBER / BIS / IMF / OECD / Epoch AI / CSIS 等一手實證研究或多年期資本支出／政策路線圖。
  - **處置**：累積進 state，供 **每週／按需 Deliverable D（深度世界脈絡簡報）** 綜合撰寫，不佔用每日簡報版面。
- **`<= 6`（`COMMENTARY_NOISE` 評論雜訊）**：
  - 外交放話、名嘴專欄、社群情緒、缺乏數據支撐的末日論或烏托邦預測。
  - **處置**：**直接濾除**。

---

## 4. 雙節奏執行模式（Daily Light vs. Weekly Deep）

### 模式一：每日輕量掃描（Deliverable A — Section 8）
- 觸發條件：`horizon_analytics.daily_section8_triggered == true`（存在 `STRUCTURAL_INFLECTION` 9–10 分訊號，或任一追蹤預測機率變動 ≥ ±10pp）。
- 格式：限 **1–2 條**精簡結構變動，每條包含：`支柱標籤` + `一手事實（來源／日期）` + `跨維度傳導（科技→經濟→社會→地緣）` + `對既有長期預測機率的修正（貝葉斯增量）`。
- 若當日無觸發：固定輸出一行「今日無結構性世界脈絡變動，維持既定長期主軸與機率基準。」

### 模式二：每週／按需深度世界脈絡簡報（Deliverable D：`{YYYY-MM-DD}-horizon.md`）
- 觸發詞：`horizon brief`、`世界局勢簡報`、`未來脈絡`、`每週世界推演`（建議每週日或週一跑一次）。
- 強制輸出結構：
  1. **本週世界局勢主軸（One Structural Spine）**：用 3 句話定調本週跨支柱最核心的一條暗線（禁止新聞聯播式羅列）。
  2. **四大支柱深度掃描（Geopolitics / Tech / Economy / Society）**：每支柱只留最高訊噪比的 1–2 個一手進展，明列來源與日期。
  3. **跨維度因果推演（Cross-Pillar Synthesis）**：明確寫出一條貫穿「科技底座 → 經濟生產力 → 社會結構 → 地緣博弈」的二階傳導鏈，並指出**市場共識忽略的滯後效應**。
  4. **可證偽未來預測矩陣（Falsifiable Forecast Matrix）**：
     | ID | 時間尺度 | 核心預測命題 | 當前機率（較上次變動） | 基準率來源 | 確認路標（Signposts） | 證偽條件（Invalidation） |
     | :--- | :--- | :--- | :--- | :--- | :--- | :--- |
     - 覆蓋 **6–12 個月**、**1–3 年**、**3–5 年**三個尺度。
     - 每次更新必須沿用 `forecast_log.jsonl` 中既有 `forecast_id` 做貝葉斯增量更新（例如 `35% → 45% (+10pp)`），不得每次推倒重寫。
  5. **對投資組合的長週期二階映照（Long-Horizon Portfolio Lens）**：
     - 說明結構趨勢對 `NVDA / IQQ / CIBR / SOFI / GLD / BTC / SGOV` 的 1–3 年順風／逆風，但明文標註**「僅供框架校準，不覆蓋每日風控否決碼」**。
  6. **資訊源衛生審計（Source Hygiene Audit）**：列出本次 Tier 1 / Tier 2 佔比與被攔截的二手源數量。

---

## 5. 預測帳本紀律（Forecast Ledger）

每次更新或新增長期預測，必須執行：
```bash
python3 scripts/diff_and_state.py \
  --ingest .workbuddy-ai/state/latest_ingest.json \
  --state .workbuddy-ai/state/portfolio_brief_state.json \
  --log-forecast \
  --forecast-id "ai-power-grid-2027" \
  --pillar "TECH_SUBSTRATE" \
  --horizon "1-3Y" \
  --claim "美國主要資料中心電網互連排隊中位數在 2027 年底前仍高於 4 年" \
  --prob 65 \
  --base-rate-source "LBNL Queued Up 2026 / Metaculus" \
  --signposts "PJM/ERCOT 容量拍賣續創新高；自建燃氣／核電直供案增加" \
  --invalidation "聯邦審批改革使排隊中位數連續兩年回落至 3 年以下"
```
引擎會自動記錄機率歷史軌跡（`history`），讓未來的你可以回頭校準自己的預測準確度，而不是事後諸葛。
