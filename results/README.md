# Results & AI Audit — external verification area

This directory is the public verification surface for **MacroPulse Agent v4.1**. Any independent AI can read `results/latest/` and cross-check the delivered prose against the deterministic engine report and the silent-failure health file without needing local state or credentials.

## Read in this order

1. `results/latest/run_health.json` — machine-readable health report written by `scripts/health_check.py`. Start at `overall_status` and `silent_failure_flags`.
2. `results/latest/eval_scorecard.json` — replay evaluation result from `evals/run_eval.py` across normal, stale/provisional, and horizon-inflection fixtures.
3. `results/latest/audit_manifest.json` — generation time, git commit, config version, file checksums, and sanitizer actions.
4. `deliverable_a.md`, `deliverable_b.md`, `deliverable_c.md`, `deliverable_d_horizon.md` (when generated) — the sanitized day's outputs.

Historical runs are archived under `results/{YYYY-MM-DD}/` with the same filenames.

## What to cross-check

| Check | Where to look | What a healthy result looks like |
| :--- | :--- | :--- |
| Silent failures | `run_health.json → silent_failure_flags` | Empty array, or only explicitly acknowledged warnings. `overall_status: HEALTHY`. |
| Source hygiene | `run_health.json → checks_detail[source_hygiene]` | `primary_share_pct` ≥ 70 and `blocked_secondary_count` = 0. |
| Farside integrity | `run_health.json → checks_detail[farside]` | `VERIFIED`, 12 fund columns, column sum equals rightmost total. |
| Spread dates | `run_health.json → checks_detail[derived_date_alignment]` | Derived spreads and net liquidity within configured age limits and aligned on a common date. |
| Reader copy | `run_health.json → checks_detail[bc_validator]` | `"passed": true`; B 380–700 chars, C 110–210 chars. |
| Ledgers | `run_health.json → checks_detail[ledgers]` | Today's decision verdict present; forecasts present when D or Section 8 fired. |
| Grounding compiler | `run_health.json → checks_detail[verify_compiler]` | `passed: true`; every A/D numeric claim, URL, veto and STALE rule verified. |
| Feed acquisition | `run_health.json → checks_detail[feed_fetch]` | `error_count: 0` from `fetch_feeds.py`; otherwise inspect `feed_errors`. |
| Alpha radar | `run_health.json → checks_detail[alpha_scout]` | Section 9 tickers match `alpha_screen_report.json`, cite ≥2 primary URLs, and disclose all crowding flags. |
| Replay suite | `eval_scorecard.json → summary` | `failed: 0`, `pass: true`. |

## How to interpret a flag

Each flag in `silent_failure_flags` has a `code`, `severity`, `message`, `observed`, and `expected`. `auditor_hints` gives a concrete next step. A flag is **not** deleted to make a run look clean: the purpose of this file is to expose failures that are invisible in the prose of Deliverable A/B/C/D, such as a stale spread quoted as today's move or a provisional ETF flow driving an action threshold.

## Privacy

`scripts/export_results.py` scans every exported file for credentials, tokens, emails, local user paths, and fields listed in `agent_config.yaml → privacy`. Detected secrets abort the export. Portfolio weights, MRC, and cash-drag lines are redacted from public deliverables. If you see `[REDACTED]` or `[BLOCKED_SECRET]`, that is the sanitizer doing its job — not a corrupted run.

## Reproduce locally

```bash
python3 schemas/ingest_schema.py --ingest latest_ingest.json --config agent_config.yaml --json
python3 scripts/diff_and_state.py --ingest latest_ingest.json --state portfolio_brief_state.json > report_last_run.json
python3 scripts/health_check.py --date YYYY-MM-DD --out results/latest/run_health.json
python3 evals/run_eval.py
```
