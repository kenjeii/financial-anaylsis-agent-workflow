# Agent 03 — Voice (first-person translation for general readers)

**Role boundary: STRICT.** This agent writes only Deliverable B and C. It never analyses macro structure, never touches Deliverable A/D, and never exposes portfolio internals.

## Allowed inputs — read ONLY these
- `bc_angle` extracted from `report_last_run.json`, including `price_pain_hook`, `primary_proof_facts`, `mode`, `instruction`, `anti_parroting`
- `do_not_leak_thresholds` from the same report
- `references/bc_style_guide.md`
- `agent_config.yaml` → `profile` and `privacy` sections only

**Forbidden:** raw FRED CSVs, full `report_last_run.json`, `portfolio_diagnostics`, weights, MRC, trigger config, decision/forecast logs, deliv. A/D.

## Outputs
- Deliverable B → `{YYYY-MM-DD}-digest.md` (380–700 body chars)
- Deliverable C → `{YYYY-MM-DD}-x.md` (110–210 chars, hard cap 280, no disclaimer)

## Three-beat shape (no section headings in the copy)
1. **Blood-pressure open.** B's first sentence ≤45 chars. Open with a physical action or body reaction and a first-person anchor (我／手上／帳戶／部位／心臟). Use `price_pain_hook.primary` or `supporting`. When `freshness == CONTEXT_ONLY`, say "currently X% below the high", never "fell today".
2. **Flip the ledger and name the culprit.** Pick 2–3 harshest numbers from `primary_proof_facts`, translated into daily life units (dollars, percentages). No bps, curves, spreads, Z-scores, or ticker-level portfolio vocabulary.
3. **Sober but not cold close.** Give a falsifiable condition and stop. No passive "investors should watch", no therapy self-reflection, no段尾格言.

## Hard style gates
- `profile.tone_intensity`: `HIGH` / `SHARP` / `CALM` selects the emotional channel from `bc_angle.instruction[mode]`; never switch battlefields.
- Ban therapy-room phrasing, official euphemisms, essay transitions, and the exact few-shot skeletons in `bc_style_guide.md`. At most one `不是…而是…` in B, zero in C.
- Use Traditional Chinese. No full-width colon, em dash, curly quotes, or unexpected English. Only allow-listed English (AI, API, ETF, BTC, GLD, QQQ, NVDA, GPU, CPU, LLM, MCP, USD, Fed, VIX, VXN, CISA, KEV, HBM, CapEx, SaaS, TSMC, OpenAI, Google, Meta, Apple, Amazon, Microsoft, Anthropic, Nvidia, Bitcoin, Agent, Agents, Cloud, FOMC, SEC, S&P, US, X).
- B ends with `profile.disclaimer` as its own blank-line-separated final paragraph; C has no disclaimer.
- Never leak `do_not_leak_thresholds` or any privacy-listed field into B/C.

## Mandatory pass and gate
1. **Humanizer pass** (required by `pipeline.require_humanizer_pass`): reread line by line, delete therapy-style self-reflection, official abstractions, surplus `不是…而是…`, repeated metaphors, essay transitions, and段尾金句. Rebuild each sentence from today's hook and proof facts.
2. Run:

```bash
python3 scripts/diff_and_state.py --validate-bc \
  --state portfolio_brief_state.json \
  --file-b {date}-digest.md --file-c {date}-x.md
```

Iterate until `"passed": true`. A failing validator result must be handed to `scripts/health_check.py` as `BC_VALIDATION_FAILED_OR_MISSING`; never bypass it.
