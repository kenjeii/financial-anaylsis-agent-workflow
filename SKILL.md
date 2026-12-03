---
name: portfolio-macro-intel
version: 7.0.0
agent_created: true
description: "Code-First Agent Runtime for MacroPulse Agent v7.0: fixed rate-regime physics, 4-factor holdings price movement causal attribution + 60D VaR/CVaR, tactical volume/IV microstructure early-warning radar, World Situation S-Curve engine (AGI/Robotics/Energy/Geopolitics/Demographics via arXiv/HF/EIA/Metaculus/Polymarket), SEC EDGAR live valuation & R&D moat fetcher, underestimated & frontier future-growth alpha archetypes, Grounding Compiler, and GitHub CI."
---

# MacroPulse Agent v7.0 — Code-First Runtime Dispatcher

First principle: **deterministic work belongs in Python; only open-ended retrieval, causal reasoning and writing belong to the LLM.** This file dispatches; domain rules live in isolated agent specs and reference docs. Never bypass a gate.

## Single command entry point

```bash
# Daily, fully offline smoke or real run
python3 run_pipeline.py --mode daily --provider mock --skip-network
python3 run_pipeline.py --mode daily --provider openai_compatible --publish-results

# Weekly / on-demand world-horizon brief
python3 run_pipeline.py --mode horizon --provider openai_compatible --publish-results
```

`run_pipeline.py` executes the DAG, writes a checkpoint to `data/state/run_checkpoint.json`, resumes completed steps, and retries a failed Analyst or Voice step up to two times after feeding compiler errors back into the prompt. `--dry-run` keeps state untouched; `--skip-network` reuses a deterministic fixture backbone; `--skip-alpha` disables the v5.1 Alpha Scout stage. `openai_compatible` reads `LLM_API_KEY`, `LLM_BASE_URL`, `LLM_MODEL` from the environment only — never from a file.

## Role routing (context isolation is mandatory)

| Phase | Spec / script | Reads | Writes |
| :--- | :--- | :--- | :--- |
| Deterministic feeds | `scripts/fetch_feeds.py` | fixed primary URLs + config | `feed_skeleton.json`, `feed_errors` |
| Market data | `scripts/fetch_alpaca.py` | Alpaca Free API, runtime env credentials | `alpaca_latest.json` |
| Collector | `agents/01_collector.md` | config, source hygiene, feed skeleton, Alpaca | `latest_ingest.json` |
| Compute | `scripts/diff_and_state.py` | validated ingest + prior state | `report_last_run.json`, state/ledgers |
| Alpha Scan | `scripts/alpha_screener.py --scan-universe` | `references/alpha_universe.json` + Alpaca SIP | `alpha_universe_scan.json` (residual alpha + tactical coil) |
| Alpha A | `agents/04_alpha_scout.md` | verified signals + `causal_graph.json` + scan | `alpha_hypotheses.json` (≥2 clues) |
| Alpha screen | `scripts/alpha_screener.py` | hypotheses + SIP bars | `alpha_screen_report.json` (dual-factor OLS + tactical) |
| Alpha verify | `scripts/alpha_verifier.py` + `fetch_edgar.py` | screen report + SEC EDGAR + `alpha_archetypes.json` | `alpha_verify_report.json` (characteristic match proof) |
| Alpha B | `agents/04_alpha_scout.md` | verify report + primary second-hop searches | verdicts (`WATCH_HIGH`/`WATCH_RADAR`/`REJECT`) + `watchlist.jsonl` |
| Analyze | `agents/02_analyst.md` | report, macro physics, world horizon, experiences | `{date}.md` incl. Section 9, `{date}-horizon.md` |
| Translate | `agents/03_voice.md` | `bc_angle`, style guide, profile/privacy | `{date}-digest.md`, `{date}-x.md` |
| Compile | `scripts/verify_deliverables.py` | report, ingest, A/D | `verify_report.json` |
| Audit | `scripts/health_check.py` | all artifacts + verify + feed errors | `run_health.json` |
| Publish | `scripts/export_results.py` | sanitized deliverables, health, scorecard | `results/{date}/`, `results/latest/` |

`Agent 02` must never read `bc_style_guide.md`. `Agent 03` must never read raw FRED CSVs, the full report, portfolio weights, or MRC. The Collector must never re-fetch fixed-format sources already handled by `fetch_feeds.py`.

## Manual DAG (equivalent to the runner)

```bash
python3 scripts/fetch_alpaca.py --out alpaca_latest.json
python3 scripts/fetch_feeds.py --out feed_skeleton.json --config agent_config.yaml
# Collector enriches only open-web event signals, then:
python3 schemas/ingest_schema.py --ingest latest_ingest.json --config agent_config.yaml --json
python3 scripts/diff_and_state.py --ingest latest_ingest.json --state portfolio_brief_state.json > report_last_run.json
# Alpha Scout (optional): Phase A -> screen -> Phase B -> watchlist
python3 scripts/alpha_screener.py --hypotheses alpha_hypotheses.json \
  --out alpha_screen_report.json --state-dir data/state --mock --log-watchlist
# Analyst writes A (and D on horizon mode); Voice writes B/C, then:
python3 scripts/verify_deliverables.py --report report_last_run.json --ingest latest_ingest.json \
  --brief-a {date}.md --brief-d {date}-horizon.md \
  --alpha-report alpha_screen_report.json --out verify_report.json
python3 scripts/diff_and_state.py --validate-bc --state portfolio_brief_state.json \
  --file-b {date}-digest.md --file-c {date}-x.md
python3 scripts/health_check.py --date {date} --verify-report verify_report.json \
  --feed-report feed_skeleton.json --out results/latest/run_health.json
python3 evals/run_eval.py
python3 scripts/export_results.py --date {date} --brief-a {date}.md \
  --brief-b {date}-digest.md --brief-c {date}-x.md --brief-d {date}-horizon.md
```

## Hard gates

1. No LLM may replace `diff_and_state.py` for numeric computation.
2. `ingest_schema.py` must pass before the engine runs.
3. `verify_deliverables.py` must pass; failures trigger at most two Analyst self-repair rounds.
4. `--validate-bc` must pass; failures trigger at most two Voice self-repair rounds.
5. `run_health.json` flags are never deleted to make a run look clean.
6. `export_results.py` and `scripts/secret_scan.py` must report `PASS`; no API key, token, email, local user path, or privacy-listed field may enter `results/`.
7. CI runs compile, evals, compiler guard, mock pipeline smoke, and secret scan on every push/PR.

## Deliverables

- **A** `{YYYY-MM-DD}.md` — full brief with Section 8 horizon delta and Section 9 dynamic alpha radar.
- **B** `{YYYY-MM-DD}-digest.md` — 380–700 chars, first-person reader story, standalone disclaimer.
- **C** `{YYYY-MM-DD}-x.md` — 110–210 chars (hard cap 280), no disclaimer.
- **D** `{YYYY-MM-DD}-horizon.md` — four-pillar world brief with falsifiable forecasts.

See `docs/WORKFLOW.md`, `results/README.md`, and `evals/` for details.
