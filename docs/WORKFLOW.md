# Workflow data flow

```
WebFetch / WebSearch                 Alpaca Free API
(FRED, Farside, Fed, CISA,          (fetch_alpaca.py, credentials from env)
 TSMC, HN, HF, DefiLlama)                    │
            │                                │
            └──────────┬─────────────────────┘
                       ▼
             latest_ingest.json
             fred_csvs · btc_etf_flows · candidate_signals
             structured_canaries · alpaca_data
                       │
                       ▼
        ┌──── diff_and_state.py (offline) ────┐
        │ derived spreads / Z-scores / RV     │
        │ regime_matrix + axis_scores         │
        │ veto_conditions / alerts / flags    │
        │ divergences / portfolio_diagnostics │
        │ bc_angle / event_risk               │
        │ decision_log_grades                 │
        └──────────────┬──────────────────────┘
                       ▼
        A: {date}.md   B: {date}-digest.md   C: {date}-x.md
                       │
                       ▼
        --validate-bc → --log-decision → decision_log.jsonl
```

## Run order

1. **Fetch market data** — `python3 scripts/fetch_alpaca.py --out alpaca_latest.json`.
   Reads `APCA_API_KEY_ID` / `APCA_API_SECRET_KEY` from the environment. Uses `feed=sip`, `end = now_utc − 20 minutes`, `adjustment=all`. Degrades cleanly without credentials.

2. **Fetch primary sources** — WebFetch first, browser only when JavaScript is required. FRED CSVs must use `&cosd=YYYY-MM-DD`: 100 days for daily series, 180 for weekly, 450 for monthly/quarterly and for `DGS10` / `DFII10`.

3. **Assemble ingest** — combine FRED CSV strings, Farside ETF flow rows (all 12 fund columns plus the rightmost total), scored candidate signals, structured canaries, and the Alpaca payload under `alpaca_data`.

4. **Compute offline** — `python3 scripts/diff_and_state.py --ingest latest_ingest.json --state portfolio_brief_state.json > report.json`. This is the only step that mutates state. Read `regime_matrix`, `veto_conditions`, `alerts`, `regime_flags`, `divergences`, `trigger_distances`, `indicators`, `alpaca_analytics`, `portfolio_diagnostics`, `event_risk`, `structured_canaries`, `btc_etf_summary`, `new_signals`, `decision_log_grades`, and `bc_angle`.

5. **Write and validate** — draft A/B/C, apply the mandatory Humanizer pass, then run `--validate-bc` until `passed: true`. Finally upsert the verdict with `--log-decision`.

## File contracts

- `latest_ingest.json` — input to the engine. Keys: `fred_csvs`, `btc_etf_flows`, `candidate_signals`, `structured_canaries` (optional), `alpaca_data`.
- `portfolio_brief_state.json` — durable state: `trigger_config`, `event_calendar`, `last_run_utc`, dedup memory. Local only.
- `decision_log.jsonl` — one JSON object per date with verdict, thesis, invalidation, and T+5/10/20 grades. Local only.

## Hard gates

- Farside rows with a blank rightmost total or a column-sum mismatch are `PROVISIONAL`; `verified_3d_m` excludes them and `VETO_BTC_PROVISIONAL` fires.
- Derived spreads share the latest common FRED date; a non-fresh spread must quote its own date.
- A `STALE` series never triggers an alert; it appears only in the dashboard.
- When `event_risk.binary_event_window` is true, aggressive add-on language for the named symbols is suppressed.
- B/C never receive weights, MRC, personal thresholds, or internal field names.
