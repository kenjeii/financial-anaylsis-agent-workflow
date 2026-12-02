# financial-analysis-agent-workflow

A reproducible, two-stage workflow for a Traditional-Chinese macro / cross-asset / AI portfolio briefing system.

This repo contains **the workflow definition, source scripts, and reference docs only**. It does not contain any API credentials, personal portfolio state, decision history, or generated briefs. Those stay in the local workspace and are never committed.

## What it does

Every run produces three deliverables in Traditional Chinese:

- **A** — deep portfolio brief: macro regime, veto gates, trigger distances, cross-asset divergences, conditional playbooks.
- **B** — reader-facing market story (380–700 chars), first-person, high-emotion, no portfolio leakage.
- **C** — X/Twitter post (110–210 chars, hard cap 280).

The design principle is a strict split:

1. **Acquisition (online):** primary sources via WebFetch / WebSearch; market data via Alpaca Free API.
2. **Computation (offline):** one script does every diff, Z-score, correlation, regime score, veto check, and state update. It makes zero network calls.

## Repo layout

```
SKILL.md                       # v3.2 workflow spec: hard rules, A/B/C formats, 5-step pipeline
scripts/
  fetch_alpaca.py              # Alpaca bars + news (23 stocks, BTC/USD); stdlib only
  diff_and_state.py            # offline analytics, B/C validator, decision-log grader
references/
  EXPERIENCES.md               # pre-flight checklist of past mistakes
  macro_physics.md             # bond-direction guardrails, credit lens, physical canaries
  bc_style_guide.md            # B/C voice, banned phrasing, anti-parroting rules
docs/
  WORKFLOW.md                  # one-page data-flow and run instructions
```

Alpaca API keys are read at runtime from `APCA_API_KEY_ID` / `APCA_API_SECRET_KEY` environment variables. The fetch script degrades cleanly if they are absent. No key value is stored in this repo.

## Quick start

```bash
python3 scripts/fetch_alpaca.py --out alpaca_latest.json
# assemble latest_ingest.json from FRED/Farside/Fed/CISA/TSMC/HN/HF feeds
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
```

See `docs/WORKFLOW.md` for the full pipeline and file contracts.

## Privacy

- No credentials, tokens, or secrets are committed.
- No personal state, holdings weights, trigger config, decision log, or generated briefs are committed.
- Default weights in `diff_and_state.py` are generic demo values; real allocations are supplied at runtime via state files that remain local.
