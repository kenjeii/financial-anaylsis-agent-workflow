# financial-analysis-agent-workflow

A reproducible workflow for a Traditional-Chinese macro / cross-asset / AI portfolio briefing system with a primary-source hygiene gate and a long-horizon world-affairs forecast ledger (skill v3.3.0).

This repo contains **the workflow definition, source scripts, and reference docs only**. It does not contain any API credentials, personal portfolio state, decision history, forecast history, or generated briefs. Those stay in the local workspace and are never committed.

## What it does

Daily deliverables:

- **A** — deep portfolio brief: macro regime, veto gates, trigger distances, cross-asset divergences, conditional playbooks, and Section 8 for structural world-horizon changes.
- **B** — reader-facing market story (380–700 chars), first-person, high-emotion, no portfolio leakage.
- **C** — X/Twitter post (110–210 chars, hard cap 280).

Weekly / on-demand deliverable:

- **D** — World Horizon brief (`horizon brief` / `世界局勢簡報`): four structural pillars, falsifiable 6–12M / 1–3Y / 3–5Y forecast matrix, and Bayesian updates in a forecast ledger.

Two guardrails were added in v3.3.0:

1. **Primary-source hygiene gate** — English-first WebSearch; Tier 1 (central banks, official statistics, company IR, arXiv, NBER, Metaculus, Polymarket) and Tier 2 (Reuters, Bloomberg, FT, etc.) allowed; 40+ Chinese secondary aggregators blocked; unknown sources capped at score 8 with `待一手確認`.
2. **World horizon workflow** — four pillars (geopolitics, tech substrate, economy/productivity, society/demographics), Metaculus / Polymarket / NBER / BIS primary feeds, daily-light vs weekly-deep cadence, and an idempotent `--log-forecast` ledger.

## Repo layout

```
SKILL.md                        # v3.3 workflow spec: 19 hard rules, A/B/C/D formats, pipeline
scripts/
  fetch_alpaca.py               # Alpaca bars + news (23 stocks, BTC/USD); stdlib only
  diff_and_state.py             # offline analytics, source hygiene gate, horizon deltas,
                                # B/C validator, decision + forecast ledger graders
references/
  EXPERIENCES.md                # pre-flight checklist of past mistakes
  source_hygiene.md             # English-first search, source tiers, aggregator blocklist
  world_horizon.md              # four pillars, forecast matrix, Bayesian ledger protocol
  macro_physics.md              # bond-direction guardrails, credit lens, physical canaries
  bc_style_guide.md             # B/C voice, banned phrasing, anti-parroting rules
docs/
  WORKFLOW.md                   # data-flow and run instructions
```

Alpaca API keys are read at runtime from `APCA_API_KEY_ID` / `APCA_API_SECRET_KEY` environment variables. The fetch script degrades cleanly if they are absent. No key value is stored in this repo.

## Quick start

```bash
python3 scripts/fetch_alpaca.py --out alpaca_latest.json
# assemble latest_ingest.json from primary feeds (FRED/Farside/Fed/CISA/TSMC/HN/HF,
# Metaculus/Polymarket/NBER/BIS) with English-only WebSearch
python3 scripts/diff_and_state.py \
  --ingest latest_ingest.json \
  --state portfolio_brief_state.json > report.json
python3 scripts/diff_and_state.py --validate-bc \
  --state portfolio_brief_state.json \
  --file-b brief-digest.md --file-c brief-x.md
python3 scripts/diff_and_state.py \
  --ingest latest_ingest.json \
  --state portfolio_brief_state.json \
  --log-decision --verdict "..." --thesis "..." --invalidation "..."
python3 scripts/diff_and_state.py \
  --ingest latest_ingest.json \
  --state portfolio_brief_state.json \
  --log-forecast --forecast-id "..." --pillar "..." --horizon "1-3Y" \
  --claim "..." --prob 65 --base-rate-source "..." --signposts "..." --invalidation "..."
```

See `docs/WORKFLOW.md` for the full pipeline and file contracts.

## Privacy

- No credentials, tokens, or secrets are committed.
- No personal state, holdings weights, trigger config, decision log, forecast log, or generated briefs are committed.
- Default weights in `diff_and_state.py` are generic demo values; real allocations are supplied at runtime via state files that remain local.
