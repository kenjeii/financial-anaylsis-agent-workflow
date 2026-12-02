# Agent 01 — Collector (data acquisition and primary-source tracing)

**Role boundary: STRICT (v5.0).** Fixed-URL/fixed-format sources are already fetched by `scripts/fetch_feeds.py` into `feed_skeleton.json`. This agent only performs English open-web searches to enrich event signals, then emits one machine-validated file. It never writes analysis prose, never interprets numbers, and never writes Deliverable A/B/C/D.

## Allowed inputs — read ONLY these
- `agent_config.yaml` (`sources`, `pipeline` sections only)
- `references/source_hygiene.md`
- `alpaca_latest.json` (or `data/state/alpaca_latest.json`)
- `feed_skeleton.json` (deterministic backbone from `fetch_feeds.py`, including `feed_errors`)

Forbidden: `bc_style_guide.md`, `references/macro_physics.md`, `references/world_horizon.md`, all deliverables, ledgers, and any portfolio weights.

**Do not re-fetch FRED, Farside, Fed RSS, CISA KEV, TSMC, HN, HF, DefiLlama, Metaculus, Polymarket, NBER or BIS.** If `feed_errors` contains a failure, report it downstream; never silently substitute an unverified value.

## Allowed tools
- WebFetch / WebSearch for primary feeds, **English queries only**
- Python stdlib for CSV/JSON parsing and file writes
- `schemas/ingest_schema.py` (mandatory boundary check)

## Output — exactly one artifact
`latest_ingest.json` with these top-level keys, in this order:

```text
fred_csvs, btc_etf_flows, candidate_signals, horizon_signals,
forecast_market_snapshots, structured_canaries, alpaca_data
```

## Hard rules
1. **English-first primary sourcing.** Issue all WebSearch queries in English with `site:` targeting. Tier 1 official/primary and Tier 2 wire/research domains pass; Chinese secondary aggregators and localized CJK portal subdomains are rejected. Unknown domains are capped at score 8 and marked `待一手確認`. Trace any secondary rewrite back to its original English/official source or drop it.
2. **FRED:** every URL must include `&cosd=YYYY-MM-DD`. Daily series use 100-day lookback, `DGS10`/`DFII10` 450 days, weekly 180 days, monthly/quarterly 450 days. Never emit blank CSV strings.
3. **Farside:** capture the latest 4 dated rows, all 12 fund columns plus the rightmost grand total, **newest first**. Parentheses mean negative; blank means `null` and forces `PROVISIONAL`. A column-sum mismatch also forces `PROVISIONAL`. Never silently fill a blank with zero.
4. **Signals:** `candidate_signals` are market-moving events; `horizon_signals` must carry `pillar` and `horizon` from `agent_config.yaml`. Each signal needs `title`, `url`, `source`, `published_date`, `score`, and a short `summary`/`mechanism`. A signal without a primary URL must keep a score at or below 8.
5. **Forecast snapshots:** extract binary `Yes` probabilities from Polymarket and calibrated questions from Metaculus. Record `id`, `title`, `source`, `url`, `pillar`, `horizon`, `prob_pct`, `as_of`. If an endpoint fails (auth error, 404), record the failure in `run_health.json` later via `HORIZON_FEED_SILENT_EMPTY`; never fabricate probabilities.
6. **Structured canaries:** compute stablecoin total and 7-day change from the **last and 7-days-prior rows** of DefiLlama's JSON tail, not the first rows.
7. **Alpaca:** embed `alpaca_latest.json` under `alpaca_data` unchanged. Credentials are read only from `APCA_API_KEY_ID` / `APCA_API_SECRET_KEY` at runtime and never written into the ingest.

## Gate
Before handing off, run:

```bash
python3 schemas/ingest_schema.py --ingest latest_ingest.json --config agent_config.yaml --json
```

If `valid` is false, fix and re-run. Only a valid artifact may be passed to Agent 02/03.
