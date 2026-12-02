# Workflow data flow (v5.1.0)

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
                       │
                       ▼
  fetch_feeds.py → feed_skeleton.json (deterministic backbone + feed_errors)
  alpha_screener.py → alpha_screen_report.json + watchlist.jsonl (60D crowding gate)
  verify_deliverables.py → verify_report.json (Grounding Compiler, incl. Section 9)
  run_pipeline.py (checkpoint + self-repair x2) orchestrates the full DAG
  health_check.py → run_health.json (silent-failure flags for AI auditors)
  evals/run_eval.py → eval_scorecard.json (3 replay fixtures)
  export_results.py → results/{date}/ + results/latest/ (sanitized)
```

## Run order

0. **One-command runtime (recommended)** — `python3 run_pipeline.py --mode daily --provider mock --skip-network` for an offline smoke test, or `--provider openai_compatible --publish-results` for a live run. The runner checkpoints every step and retries failed Analyst/Voice output twice with compiler errors.

1. **Fetch market data** — `python3 scripts/fetch_alpaca.py --out alpaca_latest.json`.
   Reads `APCA_API_KEY_ID` / `APCA_API_SECRET_KEY` from the environment. Uses `feed=sip`, `end = now_utc − 20 minutes`, `adjustment=all`. Degrades cleanly without credentials.

2. **Fetch primary sources** — WebFetch first. All WebSearch queries must be English with `site:` targeting of primary institutions. FRED CSVs use `&cosd=YYYY-MM-DD`: 100 days for daily series, 180 for weekly, 450 for monthly/quarterly and for `DGS10` / `DFII10`.

3. **Collector gate** — `agents/01_collector.md` assembles FRED CSV strings, Farside ETF flow rows (all 12 fund columns plus the rightmost total), scored candidate signals, horizon signals, forecast market snapshots, structured canaries, and the Alpaca payload under `alpaca_data`. Then run `python3 schemas/ingest_schema.py --ingest latest_ingest.json --config agent_config.yaml --json`; abort on `valid: false`.

4. **Compute offline** — `python3 scripts/diff_and_state.py --ingest latest_ingest.json --state portfolio_brief_state.json > report_last_run.json`. This is the only step that mutates state. Read `source_hygiene_report`, `horizon_analytics`, `regime_matrix`, `veto_conditions`, `alerts`, `regime_flags`, `divergences`, `trigger_distances`, `indicators`, `alpaca_analytics`, `portfolio_diagnostics`, `event_risk`, `structured_canaries`, `btc_etf_summary`, `new_signals`, `decision_log_grades`, and `bc_angle`.

5. **Alpha Scout (optional, `--skip-alpha` to disable)** — `agents/04_alpha_scout.md` Phase A requires ≥2 independent primary clues → `alpha_hypotheses.json`; `alpha_screener.py` applies 60D SIP crowding/beta/liquidity flags → `alpha_screen_report.json` and graded `watchlist.jsonl`; Phase B adds primary-verified verdicts. Section 9 of A is compiler-checked.

6. **Write and validate** — `agents/02_analyst.md` writes A/D from `report_last_run.json`; `agents/03_voice.md` writes B/C from `bc_angle` only. Apply the mandatory Humanizer pass, then run `--validate-bc` until `passed: true`. Upsert decisions with `--log-decision` and forecasts with `--log-forecast`.

7. **Audit and publish** — `python3 scripts/health_check.py --date YYYY-MM-DD --out results/latest/run_health.json`, `python3 evals/run_eval.py`, then `python3 scripts/export_results.py --date YYYY-MM-DD --brief-a ... --brief-b ... --brief-c ... --brief-d ...`. The exporter aborts on secrets and redacts privacy fields before writing to `results/`.

## File contracts

- `latest_ingest.json` — input. Keys: `fred_csvs`, `btc_etf_flows`, `candidate_signals`, `horizon_signals`, `forecast_market_snapshots`, `structured_canaries` (optional), `alpaca_data`.
- `portfolio_brief_state.json` — durable state: `trigger_config`, `event_calendar`, `last_run_utc`, `seen_horizon_signals`, dedup memory. Local only.
- `decision_log.jsonl` — one JSON object per date with verdict, thesis, invalidation, and T+5/10/20 grades. Local only.
- `forecast_log.jsonl` — one JSON object per `forecast_id` with probability history, `delta_pp`, signposts, and invalidation. Local only.
- `agent_config.yaml` — customization layer: profile, source policy, horizon pillars, Section 8 shift threshold, Humanizer requirement, privacy terms.
- `schemas/ingest_schema.py` — stdlib boundary validator; `load_simple_yaml()` is shared by the health and export scripts.
- `run_health.json` — silent-failure report for AI auditors; `overall_status`, `silent_failure_flags`, `checks_detail`, `auditor_hints`.
- `eval_scorecard.json` — replay pass/fail scorecard from `evals/run_eval.py`.
- `alpha_hypotheses.json` — v5.1 Phase A output: ≥2 primary clues per candidate, mechanism, benchmark, invalidation.
- `alpha_screen_report.json` / `watchlist.jsonl` — deterministic 60D crowding screen and idempotent graded watchlist (T+20/T+60).
- `results/{date}/`, `results/latest/` — sanitized public evidence chain plus `audit_manifest.json`.

## Hard gates

- Tier 3 Chinese secondary aggregators are rejected; unknown domains are capped at 8 points and marked `待一手確認`. `primary_share_pct` should be >= 70%; violations emit `SOURCE_HYGIENE_WARNING`.
- Farside rows with a blank rightmost total or a column-sum mismatch are `PROVISIONAL`; `verified_3d_m` excludes them and `VETO_BTC_PROVISIONAL` fires.
- Derived spreads share the latest common FRED date; a non-fresh spread must quote its own date.
- A `STALE` series never triggers an alert; it appears only in the dashboard.
- Long-horizon horizon signals never override daily `veto_conditions`.
- Section 8 expands only on a 9–10 structural inflection or a >= ±10pp probability shift; otherwise print the one-line no-change statement.
- B/C never receive weights, MRC, personal thresholds, internal field names, or horizon forecasts.
- v4.1 context isolation: Analyst never reads `bc_style_guide.md`; Voice never reads raw FRED CSVs, the full report, weights, or MRC.
- `ingest_schema.py` must pass before the engine runs; `--validate-bc` must pass before export.
- Health flags are never deleted to make a run look clean. Commit/push only after the operator reviews `git status`, the eval scorecard, and the health file.
- `export_results.py` blocks any credential pattern and redacts privacy-listed fields before writing to `results/`.
