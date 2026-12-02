# MacroPulse Agent — Quantitative Macro, Cross-Asset & World-Horizon Workflow

A primary-source-gated autonomous workflow that turns macro regime data, cross-asset price action, AI/tech signals, and falsifiable world-horizon forecasts into four decision-ready deliverables in Traditional Chinese.

![Python 3](https://img.shields.io/badge/python-3.11%2B-blue)
![Zero external dependencies](https://img.shields.io/badge/dependencies-stdlib--only-green)
![Alpaca Free API](https://img.shields.io/badge/Alpaca-Free%20API-purple)
![Version](https://img.shields.io/badge/version-v3.3.0-orange)

This repository contains the workflow definition, source scripts, and reference docs only. No credentials, personal state, decision history, forecast history, or generated briefs are committed.

---

## Architecture

### End-to-end data and execution pipeline

```mermaid
flowchart LR
  subgraph ACQ["Acquisition — online"]
    P1["Primary feeds<br/>FRED · Farside · Fed · CISA<br/>TSMC · HN · HF · DefiLlama<br/>Metaculus · Polymarket · NBER · BIS"]
    P2["Alpaca Free API<br/>fetch_alpaca.py<br/>feed=sip · adjustment=all"]
  end

  subgraph ING["Ingest contract"]
    I1["latest_ingest.json<br/>fred_csvs · btc_etf_flows<br/>candidate_signals · horizon_signals<br/>forecast_market_snapshots<br/>structured_canaries · alpaca_data"]
  end

  subgraph ENG["Offline engine — diff_and_state.py"]
    E1["Source hygiene gate<br/>TIER_1 / TIER_2 allow<br/>TIER_3 block · unknown cap 8"]
    E2["Quantitative core<br/>spreads on common dates<br/>Z-scores · RV · correlations<br/>regime matrix · vetoes"]
    E3["Cross-asset and book risk<br/>divergences · portfolio diagnostics<br/>event risk · decision grades"]
    E4["Horizon analytics<br/>4 pillars · probability deltas<br/>Section 8 trigger"]
  end

  subgraph OUT["Deliverables"]
    A["A · Portfolio brief<br/>date.md"]
    B["B · Reader digest<br/>date-digest.md"]
    C["C · X post<br/>date-x.md"]
    D["D · World horizon brief<br/>date-horizon.md"]
  end

  subgraph LED["Validation and ledgers"]
    V["validate-bc<br/>humanizer · anti-parroting"]
    L1["decision_log.jsonl<br/>T+5 / T+10 / T+20 · MAE"]
    L2["forecast_log.jsonl<br/>Bayesian probability history"]
  end

  P1 --> I1
  P2 --> I1
  I1 --> E1
  E1 --> E2
  E2 --> E3
  E3 --> E4
  E4 --> A
  E4 --> D
  A --> B
  B --> C
  B --> V
  V --> L1
  D --> L2
```

### Module and directory map

```mermaid
flowchart TB
  S["SKILL.md<br/>v3.3.0 spec · 19 hard rules<br/>A/B/C/D formats · 5-step pipeline"]

  subgraph SRC["scripts"]
    F["fetch_alpaca.py<br/>market bars and news<br/>credentials from environment"]
    D["diff_and_state.py<br/>offline engine · hygiene gate<br/>validator · ledger graders"]
  end

  subgraph REF["references"]
    R1["EXPERIENCES.md<br/>mistake checklist"]
    R2["source_hygiene.md<br/>English-first search · tier rules"]
    R3["world_horizon.md<br/>pillars · forecast matrix · ledger"]
    R4["macro_physics.md<br/>bond physics · credit lens"]
    R5["bc_style_guide.md<br/>reader voice · banned phrasing"]
  end

  subgraph DOC["docs"]
    W["WORKFLOW.md<br/>run order · file contracts"]
    H["index.html<br/>GitHub Pages showcase"]
  end

  subgraph ST["state — local only, never committed"]
    S1["alpaca_latest.json"]
    S2["latest_ingest.json"]
    S3["portfolio_brief_state.json"]
    S4["decision_log.jsonl"]
    S5["forecast_log.jsonl"]
  end

  S --> F
  S --> D
  S --> R1
  S --> R2
  S --> R3
  S --> R4
  S --> R5
  F --> S1
  S1 --> S2
  S2 --> D
  D --> S3
  D --> S4
  D --> S5
  S --> W
  S --> H
```

---

## Deliverables

| Deliverable | File | Trigger | Format | Purpose |
| :--- | :--- | :--- | :--- | :--- |
| **A — Portfolio Brief** | `{YYYY-MM-DD}.md` | Daily | Full brief with 8 sections | Macro regime, veto gates, trigger distances, cross-asset divergences, portfolio risk, conditional playbooks, structural horizon delta |
| **B — Reader Digest** | `{YYYY-MM-DD}-digest.md` | Daily | 380–700 chars | Single-battlefield market story for general readers; first person, high emotion, no portfolio leakage |
| **C — X Post** | `{YYYY-MM-DD}-x.md` | Daily | 110–210 chars, hard cap 280 | High-engagement post routed by `bc_angle` |
| **D — World Horizon Brief** | `{YYYY-MM-DD}-horizon.md` | Weekly or on demand | Deep brief | Four-pillar world scan, cross-pillar transmission, falsifiable 6–12M / 1–3Y / 3–5Y forecast matrix, long-horizon portfolio lens |

Section 8 of Deliverable A expands only on a structural inflection or a forecast probability shift of at least 10 percentage points; otherwise it prints a one-line no-change statement.

---

## Engineering highlights

- **Strict acquisition versus computation split.** All primary feeds and market data are acquired online; one offline script performs every diff, Z-score, correlation, volatility measure, regime score, veto check, and state update. The engine makes zero network calls.
- **Primary-source hygiene gate.** English-first WebSearch with `site:` targeting. Tier 1 official/primary and Tier 2 wire/research domains pass; 40+ Chinese secondary aggregators and localized CJK portal subdomains are rejected; unknown domains are capped at 8 points and marked `待一手確認`. `source_hygiene_report.primary_share_pct` should stay at or above 70 percent, otherwise `SOURCE_HYGIENE_WARNING` fires.
- **Common-date spreads.** `SOFR − IORB`, implied breakeven, funds-upper gap, and `CCC − HY` are computed on the latest shared FRED date, never on mismatched prints. Non-fresh spreads quote their own date.
- **Portfolio risk diagnostics.** Diversification ratio, effective beta, and marginal risk contribution expose a correlated book even when every ticker passes its own rule. Weights and MRC never reach Deliverable B or C.
- **Empirical ledgers.** `decision_log.jsonl` grades verdicts at T+5, T+10, and T+20 with MAE and veto attribution. `forecast_log.jsonl` stores one idempotent record per `forecast_id` with probability history and delta in percentage points, enabling Bayesian revision instead of rewriting history.
- **Freshness gates and provisional isolation.** Stale series stay in the dashboard only. A Farside row with a blank total or column-sum mismatch is `PROVISIONAL` and cannot drive action thresholds.

---

## Quick start

Requirements: Python 3.11+ and an Alpaca Free API key. The two scripts use only the Python standard library.

```bash
git clone https://github.com/kenjeii/financial-anaylsis-agent-workflow.git
cd financial-anaylsis-agent-workflow
export APCA_API_KEY_ID="your-key-id"
export APCA_API_SECRET_KEY="your-secret-key"

# Step 1: market data
python3 scripts/fetch_alpaca.py --out alpaca_latest.json

# Steps 2–3: acquire primary feeds with WebFetch and English WebSearch,
# then assemble latest_ingest.json with fred_csvs, btc_etf_flows,
# candidate_signals, horizon_signals, forecast_market_snapshots,
# structured_canaries, and alpaca_data.

# Step 4: offline computation
python3 scripts/diff_and_state.py \
  --ingest latest_ingest.json \
  --state portfolio_brief_state.json > report.json
```

### Daily commands

```bash
# Validate reader copy after the mandatory Humanizer pass
python3 scripts/diff_and_state.py --validate-bc \
  --state portfolio_brief_state.json \
  --file-b brief-digest.md --file-c brief-x.md

# Upsert today's decision verdict
python3 scripts/diff_and_state.py \
  --ingest latest_ingest.json \
  --state portfolio_brief_state.json \
  --log-decision --verdict "..." --thesis "..." --invalidation "..."
```

### Weekly or on-demand commands

```bash
# Write Deliverable D via the `horizon brief` / `世界局勢簡報` trigger,
# then upsert each falsifiable forecast into the Bayesian ledger
python3 scripts/diff_and_state.py \
  --ingest latest_ingest.json \
  --state portfolio_brief_state.json \
  --log-forecast \
  --forecast-id "ai-power-grid-2027" \
  --pillar "TECH_SUBSTRATE" \
  --horizon "1-3Y" \
  --claim "..." \
  --prob 65 \
  --base-rate-source "..." \
  --signposts "..." \
  --invalidation "..."
```

See [`docs/WORKFLOW.md`](docs/WORKFLOW.md) for run order, file contracts, and hard gates.

---

## Privacy check

- No API keys, tokens, account numbers, or secrets are committed. Alpaca keys are read only at runtime from environment variables.
- No personal state, holdings weights, trigger configuration, decision log, forecast log, or generated briefs are committed.
- Default weights in `diff_and_state.py` are generic demo values; real allocations are supplied at runtime by local state files.
- This repository is a workflow template, not a portfolio disclosure.
