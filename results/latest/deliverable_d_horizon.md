# 世界局勢與未來脈絡深度簡報 — 2026-12-02（Deliverable D，v3.3.0）

> 按需深度模式。本文處理 6 個月至 5 年的結構路徑，**僅供長期框架校準，不覆蓋每日風控否決碼**（今日否決：`VETO_BTC_PROVISIONAL`、`VETO_CURVE_FLOOR`、`VETO_REPO_STRESS`）。

## 1. 本週世界局勢主軸（One Structural Spine）
AI 的瓶頸正在從「能不能做出更好的模型」移到「誰能負擔算力、電力與資安的持續成本」，而這個轉移恰好撞上資金成本重新變貴的窗口。TSMC 官方 10 月營收年增 59.7%、Amazon 開源權重模型壓低取得成本，需求與供給兩端同時加速；但 CISA KEV 在 12/01–12/02 一次新增九個已被利用的漏洞，Polymarket 對 12 月 Fed 升息 1 碼定價已達 94.4%，代表享受紅利的門檻也在升高。市場目前把這兩條線分開讀：一邊喊算力超級週期，一邊只把利率當短線噪音；真正的結構變化是兩條線開始互相壓縮。

## 2. 四大支柱深度掃描

### GEOPOLITICS_ORDER（地緣與秩序）
- **CISA KEV 12/01–12/02 新增九個 actively exploited 漏洞**（WordPress 核心、Langflow、NetScaler ADC/Gateway、UniFi OS、Adobe Experience Manager、GeoServer、Rejetto HFS、VeraCore、TeleMessage）。來源：`cve.now/feed?filter=kev`，日期 12/02。這是約束性修復壓力，不是單一新聞事件。
- **Polymarket 治理基準（12/02）**：Chuck Schumer 任下任參議院多數黨領袖 98.55%、Netanyahu 任以色列下任總理 7.9%、Macron 贏 2027 法國總統 0.05%。來源：`polymarket.com`，屬真金白銀定價，非官方預測。
- **未採信項目**：傳聞美國司法部傳喚 NVIDIA，僅找到中文二手改寫，官方新聞室與一手通訊社稿均未 locating，引擎強制降為 `STRUCTURAL_7_8`／`待一手確認`，不進入本節事實鏈。出口管制聽證（12/03）為既有日內 Tier-1 事件，遵從隔離規則，不在本節改寫為長週期結論。

### TECH_SUBSTRATE（科技與物理底座）
- **TSMC 官方月營收（12/01 公布）**：10 月 586,890 百萬新台幣、年增 59.7%；11 月仍空白。來源：`investor.tsmc.com/english/monthly-revenue/2026`。這是落後但一手的需求確認。
- **Amazon Ergo 開源權重模型（12/01）**：Hacker News 1,562 點，企業官網 `aboutamazon.com/amazon-ergo` 可查。開源模型把前沿能力往基礎設施商品化推一步；目前缺的是採用與成本實測，故僅列 7–8 分軌跡訊號。
- **Hugging Face 12/01 論文**：長週期代理的圖式脈絡自我管理僅 14 點，低於材料性門檻，只進技術雷達。

### ECONOMY_PRODUCTIVITY（經濟與生產力）
- **NBER 12/01 新論文《The Third Great Transition: From Human-Bound to Autonomous AI-Driven Innovation》**：把 AI 從被人類束縛的創新推向自主創新的轉型框架化。來源：`nber.org/rss/new.xml`，屬實證研究入口，不是政策生效。
- **Polymarket 12 月 Fed 定價（12/02）**：升 1 碼 94.4%、升 2 碼以上 4.2%、按兵不動 1.4%、降 1 碼 0.1%、降 2 碼以上 0.1%。短端實證與之呼應：DGS3MO − DFEDTARU +32 bps、SOFR − IORB +13 bps（皆 11/30 共同日期），RRP 僅 0.57B。
- **資金面的長尾含義**：若高資金成本維持兩個季度以上，AI CapEx 的融資成本會先壓到邊緣專案，而不是先壓到龍頭；這會讓「算力需求強」與「算力股票報酬強」脫鉤。

### SOCIETY_DEMOGRAPHICS（社會、人口與治理）
- **NBER 12/01 論文《What Would Jeeves Do? Inflation Expectations, AI Advice, and Household Spending》**：AI 建議如何改變家戶通膨預期與消費，是 AI 治理走進家戶決策的早期實證。
- **KEV 的社會面**：九個漏洞橫跨網站核心、路由器、內容管理與工業設備，修復壓力最終會轉成企業支出與使用者信任問題；這是技術底座寫進社會契約的具體路徑。
- **資料缺口**：本次未取得 Metaculus 授權（API 回傳僅供已驗證使用者）、BIS RSS 兩個候選網址皆 404，故社會與制度基準率主要靠 NBER 與 Polymarket，而非 Metaculus／BIS。此缺口如實揭露，不補造數字。

## 3. 跨維度因果推演（Cross-Pillar Synthesis）
**科技底座 → 經濟生產力 → 社會結構 → 地緣博弈**：TSMC 營收與開源模型一同壓低算力取得成本 → 企業把 AI 從試驗轉成正式資本開支，碰撞集中在電力與資安（KEV 九漏洞、XLU/GRID 站上 20 日均線）→ 家戶開始透過 AI 建議形成通膨預期與消費決策（NBER Jeeves），技能與資訊落差擴大 → 各國用出口管制、KEV 式約束與補貼競賽爭奪底座控制權，反過來抬高資金與合規成本。

**市場共識忽略的滯後效應**：共識把「需求強」直接映射到半導體與軟體估值，但真正的滯後在於融資成本。當升息機率被定價到 94.4%、回購價差又已達 +13 bps，CapEx 的邊際專案會先被砍，而財報要過 1–2 季才看得出來；在那之前，股價會先表現得像需求從未放緩。這段錯位既是機會也是陷阱，不能用每日強勢 K 線去證明長期邏輯沒變。

## 4. 可證偽未來預測矩陣（Falsifiable Forecast Matrix）

| ID | 時間尺度 | 核心預測命題 | 當前機率（較上次變動） | 基準率來源 | 確認路標（Signposts） | 證偽條件（Invalidation） |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| `fed-hike-dec2026-20261202` | 6–12M | Fed 在 2026 年 12 月會議升息 1 碼 | 94.4%（首次建檔，無前值） | Polymarket 3215008，12/02 | DGS3MO 續高於政策上緣、SOFR − IORB 維持兩位數、官方談話轉鷹 | 決議按兵不動或降息，且回購價差回落 <10 bps 並持續一週 |
| `kev-patch-burden-20261202` | 6–12M | KEV 新增漏洞的修復需求使資安支出動能延續 | 60%（首次建檔） | CISA KEV 12/01–12/02 九案；NBER/BIS 缺口已揭露 | KEV 每月新增 ≥5 案、CIBR/IGV 相對強勢延續 | KEV 新增連續兩個月少於 3 案且 CIBR/IGV 轉弱超過 10% |
| `ai-substrate-capex-20261202` | 1–3Y | 到 2028 年底，AI 算力底座需求仍維持年增 40% 以上 | 65%（首次建檔） | TSMC 官方 10 月 +59.7%；NBER Third Great Transition | TSMC 月營收 YoY 連續 3 個月 >40%、電力／電網資本開支續創高 | TSMC YoY 連續 3 個月 <25%，且雲端龍頭下修 CapEx 指引 |
| `ai-household-inflation-20261202` | 3–5Y | AI 建議對家戶通膨預期與消費決策產生可測量的結構性影響 | 45%（首次建檔） | NBER《What Would Jeeves Do?》；Amazon Ergo 開源擴散 | Fed 家戶調查出現 AI 資訊來源分项、後續 NBER 實證重複結果 | 八個季度內主流家戶調查仍看不到可辨識的 AI 資訊效果 |

所有 `forecast_id` 以冪等 upsert 寫入 `.workbuddy-ai/state/forecast_log.jsonl`；下次更新沿用同一 ID 做貝葉斯增量，不推倒重寫。

## 5. 對投資組合的長週期二階映照（Long-Horizon Portfolio Lens）
- **NVDA / IQQ**：1–3 年順風來自底座需求與模型成本下降，但升息定價與 12/03 聽證是逆風；长期框架看多不等於今日可加碼。
- **CIBR**：KEV 約束性修復需求是 6–12 個月順風；下跌日與 QQQ 相關 0.922，不能當避險。
- **SOFI**：高資金成本與曲線壓縮對批發融資是逆風，金融 α 強也抵銷不了結構性的資金價格。
- **GLD**：AI 基礎設施與財政擴張若推升實體需求與通膨預期，是 1–3 年溫和順風；短期仍受強美元壓制。
- **BTC**：穩定幣 7 日 −0.98B，加密原生資金未回流；长期可視為高波動風險資產，不是避險。
- **SGOV**：短端高於政策上緣反映供給與資金壓力，長期框架下是子彈而非收益競賽。

**明文標註：以上僅供框架校準，不覆蓋每日風控否決碼。**

## 6. 資訊源衛生審計（Source Hygiene Audit）
- 市場信號：保留 4 條（Tier 1 = 2、Tier 2 = 1、未驗證降級 = 1）、重複抑制 30 條、低分濾除 4 條、二手源攔截 0 條、一手占比 **75.0%**，gate passed。
- 脈絡信號：保留 6 條（Tier 1 = 5、Tier 2 = 1、未驗證 = 0）、低分濾除 1 條、二手源攔截 0 條、一手占比 **100%**，gate passed。
- 排除與限制：東財 BAAJA 改寫因找不到一手英文源剔除；NVIDIA 司法部傳喚因缺一手 URL 降級且不作 driver；Metaculus API 需授權、BIS RSS 網址失效，已如實揭露。
- 存檔路徑 `.workbuddy-ai/briefs/2026-12-02-horizon.md`