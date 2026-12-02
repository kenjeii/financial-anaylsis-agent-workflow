# source_hygiene.md — 一手資訊源鐵律與二手污染防線（v3.3.0）

本文件用於根治「中文財經／科技二手轉載網站污染」問題。所有進入 `latest_ingest.json` 的 `candidate_signals` 與 `horizon_signals`，都必須同時通過**檢索層紀律**與 `diff_and_state.py` 的**程式化網域閘門（Source Hygiene Gate）**。

---

## 1. 檢索層硬規則（Query Discipline）

1. **英文檢索優先（English-First Search Mandate）**：
   - Step 3（每日 6 大領域）與 Step 3b（世界局勢與未來脈絡）的 WebSearch **一律使用英文關鍵字**，並在查詢中主動搭配一手機構或 `site:` 限定詞（例：`site:federalreserve.gov`、`site:bis.doc.gov`、`site:iea.org`、`site:reuters.com`、`site:nber.org`）。
   - **禁止**為了方便翻譯成繁體中文，而直接用中文搜尋美國宏觀、AI 算力、聯準會政策、加密資金流或歐美科技公司動態。
2. **溯源鐵律（Trace-Back Rule）**：
   - 若在搜尋過程意外碰到中文財經／科技媒體（如華爾街見聞、財聯社、鉅亨網、36Kr、動區、鏈新聞、東方財富等），**絕對禁止直接引用該網址**。
   - 必須抽出內文提到的原始機構、論文標題、財報日期或法規編號，改用英文檢索該**一手原文網址**並驗證數字，再將一手網址寫入 `latest_ingest.json`。
3. **大中華與東亞官方例外（Official Regional Exception）**：
   - 僅當事件主體為中國大陸、台灣、香港、日本或韓國官方政策／監管／交易所／上市公司 IR 時，才允許引用當地官方網域（如 `pbc.gov.cn`、`stats.gov.cn`、`mofcom.gov.cn`、`hkma.gov.hk`、`moea.gov.tw`、`twse.com.tw`、`customs.go.kr`、`boj.or.jp`、`investor.tsmc.com`），且有英文官方頁面時仍優先採用英文版。

---

## 2. 三級來源分層（Source Tiering）

`scripts/diff_and_state.py` 會在離線階段自動對每條訊號的 `url` 與 `source` 進行分層裁決：

| 層級代碼 | 定義 | 代表網域 | 引擎處理方式 |
| :--- | :--- | :--- | :--- |
| **`TIER_1_PRIMARY`** | 央行、財政／商務／監管機構、官方統計、公司 IR 與官方工程部落格、論文預印本、一級數據與預測市場 API | `federalreserve.gov`, `treasury.gov`, `sec.gov`, `bis.doc.gov`, `cisa.gov`, `bls.gov`, `bea.gov`, `ecb.europa.eu`, `boj.or.jp`, `bis.org`, `imf.org`, `worldbank.org`, `oecd.org`, `iea.org`, `eia.gov`, `ustr.gov`, `ec.europa.eu`, `wto.org`, `customs.go.kr`, `hkma.gov.hk`, `investor.tsmc.com`, `nvidianews.nvidia.com`, `openai.com`, `anthropic.com`, `deepmind.google`, `ai.meta.com`, `arxiv.org`, `huggingface.co`, `nber.org`, `epoch.ai`, `fred.stlouisfed.org`, `farside.co.uk`, `defillama.com`, `metaculus.com`, `polymarket.com` | 完整放行，可達 `PRICING_9_10` / `STRUCTURAL_INFLECTION` |
| **`TIER_2_WIRE_RESEARCH`** | 國際一手通訊社、具獨立調查採訪能力的國際財經媒體、一線智庫與產業深度研究 | `reuters.com`, `bloomberg.com`, `ft.com`, `wsj.com`, `economist.com`, `apnews.com`, `nikkei.com`, `theinformation.com`, `semianalysis.com`, `csis.org`, `chathamhouse.org`, `bruegel.org`, `piie.com`, `sipri.org`, `rand.org`, `brookings.edu`, `carnegieendowment.org`, `ourworldindata.org`, `cfr.org`, `iiss.org` | 完整放行；若涉具體法規或財報數字，建議附帶 Tier 1 交叉驗證 |
| **`UNKNOWN_UNVERIFIED`** | 未在白名單、也未在黑名單的網域（例如個人部落格、小眾媒體、Benzinga/Alpaca 未驗證快訊） | 其他英文獨立站點 | **強制降級上限為 8 分（`STRUCTURAL_7_8`）**，加註 `待一手確認`，不可主導結論或 B/C |
| **`TIER_3_SECONDARY_BLOCKED`** | 中文財經／科技／幣圈二手轉載與聚合站、內容農場、無一手出處的編譯新聞 | `wallstreetcn.com`, `cls.cn`, `cnyes.com`, `eastmoney.com`, `jin10.com`, `36kr.com`, `huxiu.com`, `ithome.com`, `blocktempo.com`, `abmedia.io`, `blockcast.it`, `foresightnews.pro`, `panewslab.com`, `odaily.news`, `chaincatcher.com`, `moneydj.com`, `udn.com`, `ltn.com.tw`, `chinatimes.com`, `ctee.com.tw`, `bnext.com.tw`, `technews.tw`, `hk01.com`, `sina.com.cn`, `163.com`, `sohu.com`, `qq.com`, `zhihu.com`, `xueqiu.com`, `futunn.com`, `cn.investing.com`, `tw.stock.yahoo.com` | **直接攔截丟棄（Rejected）**，不進入 `new_signals` 與 `new_horizon_signals`，並記錄於 `source_hygiene_report` |

---

## 3. 健康度門檻（Hygiene Gate）

- 每次執行的 `source_hygiene_report.primary_share_pct`（Tier 1 + Tier 2 佔存活訊號比例）應 **≥ 70%**。
- 若低於 70% 或單次出現任何被攔截的 `TIER_3_SECONDARY_BLOCKED` 條目，引擎會發出 `SOURCE_HYGIENE_WARNING` 旗標，簡報末尾審計行必須揭露「攔截二手源 N 條」。
