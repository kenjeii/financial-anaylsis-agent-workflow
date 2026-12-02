# Workflow data flow (v3.3.0)

```
English WebFetch / WebSearch          Alpaca Free API
(FRED, Farside, Fed, CISA, TSMC,     (fetch_alpaca.py, credentials from env)
 HN, HF, DefiLlama, Metaculus,               │
 Polymarket, NBER, BIS)                      │
            │                                │
            └──────────┬─────────────────────┘
                       ▼
             latest_ingest.json
             fred_csvs · btc_etf_flows · candidate_signals
             horizon_signals · forecast_market_snapshots
             structured_canaries · alpaca_data
                       │
                       ▼
     ┌──── diff_and_state.py (offline, v3.3) ───────────┐
     │ Source hygiene gate (Tier 1/2 vs blocked)        │
     │ derived spreads / Z-scores / RV                  │
     │ regime_matrix + axis_scores + vetoes             │
     │ divergences / portfolio_diagnostics              │
     │ horizon_analytics / probability deltas >= 10pp   │
     │ bc_angle / event_risk / decision_log_grades      │
     └──────────────┬───────────────────────────────────┘
                    ▼
       A (Sec 8) · B · C    |    D (weekly/on-demand)
                    │
                    ▼
  --validate-bc → --log-decision → decision_log.jsonl
                → --log-forecast → forecast_log.jsonl
```

## Run order

1. **Fetch market data** — `python3 scripts/fetch_alpaca.py --out alpaca_latest.json`.
   Reads `APCA_API_KEY_ID` / `APCA_API_SECRET_KEY` from the environment. Uses `feed=sip`, `end = now_utc − 20 minutes`, `adjustment=all`. Degrades cleanly without credentials.

2. **Fetch primary sources** — WebFetch first. All WebSearch queries must be English with `site:` targeting of primary institutions. FRED CSVs use `&cosd=YYYY-MM-DD`: 100 days for daily series, 180 for weekly, 450 for monthly/quarterly and for `DGS10` / `DFII10`.

3. **Assemble ingest** — combine FRED CSV strings, Farside ETF flow rows (all 12 fund columns plus the rightmost total), scored candidate signals, horizon signals, forecast market snapshots, structured canaries, and the Alpaca payload under `alpaca_data`.

4. **Compute offline** — `python3 scripts/diff_and_state.py --ingest latest_ingest.json --state portfolio_brief_state.json > report.json`. This is the only step that mutates state. Read `source_hygiene_report`, `horizon_analytics`, `regime_matrix`, `veto_conditions`, `alerts`, `regime_flags`, `divergences`, `trigger_distances`, `indicators`, `alpaca_analytics`, `portfolio_diagnostics`, `event_risk`, `structured_canaries`, `btc_etf_summary`, `new_signals`, `decision_log_grades`, and `bc_angle`.

5. **Write and validate** — draft A/B/C (and D when triggered), apply the mandatory Humanizer pass, then run `--validate-bc` until `passed: true`. Upsert decisions with `--log-decision` and forecasts with `--log-forecast`.

## File contracts

- `latest_ingest.json` — input. Keys: `fred_csvs`, `btc_etf_flows`, `candidate_signals`, `horizon_signals`, `forecast_market_snapshots`, `structured_canaries` (optional), `alpaca_data`.
- `portfolio_brief_state.json` — durable state: `trigger_config`, `event_calendar`, `last_run_utc`, `seen_horizon_signals`, dedup memory. Local only.
- `decision_log.jsonl` — one JSON object per date with verdict, thesis, invalidation, and T+5/10/20 grades. Local only.
- `forecast_log.jsonl` — one JSON object per `forecast_id` with probability history, `delta_pp`, signposts, and invalidation. Local only.

## Hard gates

- Tier 3 Chinese secondary aggregators are rejected; unknown domains are capped at 8 points and marked `待一手確認`. `primary_share_pct` should be >= 70%; violations emit `SOURCE_HYGIENE_WARNING`.
- Farside rows with a blank rightmost total or a column-sum mismatch are `PROVISIONAL`; `verified_3d_m` excludes them and `VETO_BTC_PROVISIONAL` fires.
- Derived spreads share the latest common FRED date; a non-fresh spread must quote its own date.
- A `STALE` series never triggers an alert; it appears only in the dashboard.
- Long-horizon horizon signals never override daily `veto_conditions`.
- Section 8 expands only on a 9–10 structural inflection or a >= ±10pp probability shift; otherwise print the one-line no-change statement.
- B/C never receive weights, MRC, personal thresholds, internal field names, or horizon forecasts.
