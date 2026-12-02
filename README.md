# MacroPulse Agent — Quantitative Macro, Cross-Asset & World-Horizon Workflow

A primary-source-gated autonomous workflow that turns macro regime data, cross-asset price action, AI/tech signals, and falsifiable world-horizon forecasts into four decision-ready deliverables in Traditional Chinese.

![Python 3](https://img.shields.io/badge/python-3.11%2B-blue)
![Zero external dependencies](https://img.shields.io/badge/dependencies-stdlib--only-green)
![Alpaca Free API](https://img.shields.io/badge/Alpaca-Free%20API-purple)
![Version](https://img.shields.io/badge/version-v5.1.0-orange)
![4-Agent Architecture](https://img.shields.io/badge/agents-Collector%20%E2%86%92%20Alpha%20Scout%20%E2%86%92%20Analyst%20%E2%86%92%20Voice-blueviolet)
![Code-First Runtime](https://img.shields.io/badge/runtime-Code--First%20%2B%20Grounding%20Compiler-blue)
![CI](https://github.com/kenjeii/financial-anaylsis-agent-workflow/actions/workflows/ci.yml/badge.svg)

v5.1 keeps the v5.0 code-first runtime and adds **clue-driven alpha discovery**: two independent primary clues → deterministic price/beta/crowding screen → adversarial primary verification → graded watchlist. LLMs only do open-web retrieval, causal reasoning and writing, under a Grounding Compiler that now also validates Section 9. The whole DAG is executable via `run_pipeline.py` and guarded by GitHub Actions. No credentials, personal state, decision history, forecast history, or unsanitized briefs are committed.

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

### v5.0 Code-First runtime and compiler gates

```mermaid
flowchart TB
  R["run_pipeline.py<br/>CLI · checkpoint · self-repair x2"]

  subgraph DET["Deterministic Python — zero dependencies"]
    FA["fetch_alpaca.py<br/>bars + news"]
    FF["fetch_feeds.py<br/>ThreadPoolExecutor<br/>FRED · Farside · Fed · CISA<br/>HN · HF · DefiLlama · Metaculus<br/>Polymarket · NBER · BIS"]
    SC["schemas/ingest_schema.py<br/>boundary gate"]
    DS["diff_and_state.py<br/>offline quant core"]
    ALPHA["alpha_screener.py<br/>60D SIP bars · crowding flags<br/>watchlist.jsonl"]
    VC["verify_deliverables.py<br/>Grounding Compiler<br/>numbers · URLs · veto · STALE · Section 9"]
    BC["--validate-bc"]
    HC["health_check.py<br/>run_health.json"]
    EV["evals/run_eval.py<br/>replay + compiler guard"]
    EX["export_results.py<br/>sanitizer + results/"]
  end

  subgraph LLM["Isolated LLM roles"]
    CO["01_collector.md<br/>English open-web enrichment only"]
    AS["04_alpha_scout.md<br/>2 clues → screen → verify"]
    AN["02_analyst.md<br/>A + D from report"]
    VO["03_voice.md<br/>B + C from bc_angle"]
  end

  CI[".github/workflows/ci.yml<br/>compile · eval · smoke · secret scan"]

  R --> FA
  R --> FF
  FF --> CO
  FA --> CO
  CO --> SC
  SC --> DS
  DS --> AS
  AS --> ALPHA
  ALPHA --> AN
  DS --> AN
  DS --> VO
  AN --> VC
  VC -- "errors x2" --> AN
  VO --> BC
  BC -- "errors x2" --> VO
  VC --> HC
  BC --> HC
  DS --> HC
  ALPHA --> HC
  FF -- "feed_errors" --> HC
  HC --> EX
  EV --> EX
  R --> CI
```

### Module and directory map

```mermaid
flowchart TB
  S["SKILL.md<br/>v5.1 dispatcher · DAG · hard gates"]

  subgraph SRC["scripts + runtime"]
    RP["run_pipeline.py<br/>DAG · checkpoint · self-repair"]
    F["fetch_alpaca.py<br/>bars + news · env credentials"]
    FF["fetch_feeds.py<br/>concurrent primary feeds"]
    D["diff_and_state.py<br/>offline quant core · validator"]
    AS["alpha_screener.py<br/>crowding gate · watchlist"]
    VC["verify_deliverables.py<br/>Grounding Compiler"]
    HC["health_check.py<br/>run_health.json"]
    EX["export_results.py<br/>sanitized results/"]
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
    S6["watchlist.jsonl"]
  end

  S --> RP
  RP --> F
  RP --> FF
  F --> S1
  FF --> S2
  S1 --> S2
  S2 --> D
  D --> S3
  D --> S4
  D --> S5
  D --> AS
  AS --> S6
  AS --> VC
  VC --> HC
  HC --> EX
  S --> R1
  S --> R2
  S --> R3
  S --> R4
  S --> R5
  S --> W
  S --> H
```

---

## Deliverables

| Deliverable | File | Trigger | Format | Purpose |
| :--- | :--- | :--- | :--- | :--- |
| **A — Portfolio Brief** | `{YYYY-MM-DD}.md` | Daily | Full brief with 9 sections | Macro regime, veto gates, trigger distances, cross-asset divergences, portfolio risk, conditional playbooks, structural horizon delta, Section 9 Dynamic Watchlist |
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
- **Code-first acquisition.** `fetch_feeds.py` concurrently fetches all fixed-format primary sources with the Python standard library; failures are recorded in `feed_errors` instead of silently poisoning reports.
- **Grounding Compiler.** `verify_deliverables.py` checks A/D numeric claims, URLs, active veto consistency, STALE isolation and required sections; failures are returned to the Analyst for up to two repair rounds.
- **Executable runtime.** `run_pipeline.py` runs the full DAG with checkpoint resume, `mock` / `openai_compatible` providers, `--dry-run`, `--skip-network` and optional result publishing.
- **Clue-driven alpha discovery.** `agents/04_alpha_scout.md` requires ≥2 independent primary clues; `alpha_screener.py` applies deterministic 60D crowding/beta/liquidity flags; the graded `watchlist.jsonl` is measured at T+20/T+60. Section 9 is compiler-checked and never reaches B/C.
- **CI as a quality gate.** GitHub Actions compiles every Python file, replays fixtures plus alpha/compiler-violation tests, smoke-tests the mock pipeline and scans tracked files for secrets/PII (`--tracked-only`) on every push and PR, so ignored runtime artifacts never create false positives.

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

### One-command v5.0 runtime

```bash
# Offline end-to-end smoke test (no credentials, no network)
python3 run_pipeline.py --mode daily --provider mock --skip-network
# Add --skip-alpha to disable the optional Alpha Scout stage

# Live run with LLM roles (reads LLM_API_KEY / LLM_BASE_URL / LLM_MODEL from env)
python3 run_pipeline.py --mode daily --provider openai_compatible --publish-results
python3 run_pipeline.py --mode horizon --provider openai_compatible --publish-results
```

See [`docs/WORKFLOW.md`](docs/WORKFLOW.md) for run order, file contracts, and hard gates.

---

## Results & AI Audit（產出與外部 AI 檢驗區）

Every run now publishes a structured, sanitized evidence chain. Paste this repo URL to any independent AI and ask it to check `results/latest/run_health.json` against the deliverables.

| Artifact | Direct link | Purpose |
| :--- | :--- | :--- |
| AI health file | [`results/latest/run_health.json`](results/latest/run_health.json) | `HEALTHY` / `DEGRADED` / `SILENT_FAILURE_DETECTED`, explicit silent-failure codes, per-check observations, auditor hints |
| Replay scorecard | [`results/latest/eval_scorecard.json`](results/latest/eval_scorecard.json) | Schema → engine invariants → alpha convergence → health → B/C validator across four fixtures |
| Manifest | [`results/latest/audit_manifest.json`](results/latest/audit_manifest.json) | Generation time, git commit, config version, checksums, sanitizer actions |
| Deliverable A | [`results/latest/deliverable_a.md`](results/latest/deliverable_a.md) | Full macro / cross-asset / portfolio brief (privacy lines redacted) |
| Deliverable B | [`results/latest/deliverable_b.md`](results/latest/deliverable_b.md) | Reader digest |
| Deliverable C | [`results/latest/deliverable_c.md`](results/latest/deliverable_c.md) | X post |
| Deliverable D | [`results/latest/deliverable_d_horizon.md`](results/latest/deliverable_d_horizon.md) | World Horizon brief, when generated |
| Auditor guide | [`results/README.md`](results/README.md) | Read order, cross-check table, flag interpretation, reproduction commands |

The health file is designed to catch failures that prose hides: a stale `SOFR − IORB` spread quoted as today's move, a `PROVISIONAL` Farside row driving BTC thresholds, empty horizon feeds, a blocked Chinese secondary source, a missing ledger entry, or a failed reader-copy validator. Flags are disclosed, never silently removed.

Run locally with:

```bash
python3 evals/run_eval.py
python3 scripts/health_check.py --date YYYY-MM-DD --out results/latest/run_health.json
python3 scripts/export_results.py --date YYYY-MM-DD \
  --brief-a {date}.md --brief-b {date}-digest.md \
  --brief-c {date}-x.md --brief-d {date}-horizon.md
```

`export_results.py` aborts on any detected credential and redacts portfolio weights, MRC, cash-drag lines, emails, and local user paths before writing to `results/`.

---

## Privacy check

- No API keys, tokens, account numbers, or secrets are committed. Alpaca keys are read only at runtime from environment variables.
- No personal state, holdings weights, trigger configuration, decision log, forecast log, or generated briefs are committed.
- Default weights in `diff_and_state.py` are generic demo values; real allocations are supplied at runtime by local state files.
- This repository is a workflow template, not a portfolio disclosure.
