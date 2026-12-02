# EXPERIENCES.md — v3.2.0 Pre-flight Checklist

Read this before any data fetch, analysis, or reader copy. Every item below comes from a past failure in this skill.

## Data acquisition
1. Every FRED CSV must carry `&cosd=YYYY-MM-DD`. Unfiltered CSVs silently truncate or return blank early rows. Daily lookback = 100d, weekly = 180d, monthly/quarterly = 450d. `DGS10` / `DFII10` need 450d for the 252D velocity percentile.
2. Never use shell `curl`/`wget` for FRED, Farside, Fed, CISA, TSMC, HN or HF. `schannel` TLS disconnects and Cloudflare 403s corrupt the run. Use WebFetch first, Chromium only when JS is required.
3. Alpaca is the only exception: run `python3 scripts/fetch_alpaca.py`. It must use `feed=sip` with `end = now_utc − 20 minutes`; using recent IEX bars distorts daily returns. `adjustment=all` is mandatory for SGOV/HYG/QQQ.
4. IQQ is not Alpaca-listed. Always proxy with QQQ and say so in Deliverable A.
5. Never persist API keys in scripts, JSON, or memory. Read them from `APCA_API_KEY_ID` / `APCA_API_SECRET_KEY` at runtime only.

## Farside / BTC flows
6. Capture all 12 fund columns plus the rightmost grand total. Parentheses mean negative. Never eyeball only IBIT/FBTC/GBTC.
7. If the rightmost total is blank or the column sum disagrees, the row is `PROVISIONAL`. `verified_3d_m` must exclude it; `VETO_BTC_PROVISIONAL` fires. Never say "止血" from a provisional row.
8. A prior-day verified flow is background context, not today's event.

## Freshness and state
9. `is_fresh == false` means dashboard only, labelled 「舊數據（日期）」. Never narrate a STALE print as today's move and never fire an alert from it.
10. Run `--dry-run` before any real state write when testing. Reruns pollute dedup and freshness state.
11. Events (`alerts`), persistent states (`regime_flags`) and hard stops (`veto_conditions`) must never be mixed in one line. A red light that never turns off is not a red light.
12. A `NOISE_FLOOR` 10Y day (<5 bps) forbids daily `real_share` storytelling; use the weekly decomposition.

## Macro physics
13. Higher yield = selling / excess supply / funding tightness / hike pricing. Never write "buying rush" for a yield spike.
14. RRP exhaustion is a background amplifier, not a standalone MACRO_SHOCK_WARNING trigger. v3.0 fixes this lock-in bug.
15. SOFR − IORB ≥ +10 bps or reserves < $3T means plumbing stress even if equities are calm.
16. A long-yield drop with widening HY/CCC or falling copper/gold is recession flight, not a growth tailwind.

## Reader copy (B and C)
17. B/C must obey `bc_angle.mode` and use at most 2–3 visceral numbers. No bps, no curve jargon, no personal thresholds, no portfolio tickers.
18. The first sentence of B must be ≤45 characters and land an expectation-violating call. Never open with a neutral market recap.
19. Watch for accidental English leaks such as `already`, `step`, `wow`. The v3.0 validator bans them; allowed tokens are listed in `ALLOWED_ENGLISH_IN_BC`.
20. "Alpaca" and internal column/parser language must never appear in B or C.
21. Run `--validate-bc` and iterate until `passed == true` before showing anything.

## Alpaca analytics caveats
22. Alpaca crypto volume is not market-wide volume. Ignore it for volume-ratio logic.
23. `VXN − QQQ RV21` is an index/skew basis proxy, not a tradable spread. Always label the caveat.
24. Rolling correlations need at least 12 overlapping observations; 60D needs 35. Downside-conditional correlation may use 8 down-day observations but must report `downside_obs_20d`; never present it as a full-sample correlation.

## v3.0.1 hard-won rules
25. **Never write a Why-Chain that says one thing and claims bond physics says another.** Money chasing a security pushes its price up and its yield DOWN. A 3M yield above the Fed target upper edge has only three legitimate explanations: (a) TGA rebuild / excess T-bill supply, (b) year-end dealer balance-sheet or repo tightening (must be verified with SOFR − IORB), (c) actual hike pricing (must be verified with DGS2). "Funds rushing to buy bills" is not one of them.
26. **When FRED `DTWEXBGS` is STALE, UUP takes over.** Deliverable A's GLD/BTC playbooks and dashboard must use Alpaca UUP close, 1D/5D change and SMA20 position as the live dollar read. Never write "wait for the dollar data to update".
27. **Alpaca/Benzing 9–10 news needs primary verification.** Before a PRICING_9_10 item from Alpaca news (S&P CreditWatch, export controls, etc.) enters the report, run a WebSearch against the primary or a wire source (S&P, BIS, SEC, Reuters). If unverified, downgrade to STRUCTURAL_7_8 and label 待一手確認.
28. **Split the Bull-vs-Bear debate by polarity.** Do not put a CIBR-positive catalyst (CISA KEV deadlines) into the AI bear column. Section 4 has two blocks: (A) AI compute and semis (NVDA / IQQ), (B) security and power bottlenecks (CIBR / infrastructure).

## v3.0.2 hard-won rules
29. **Never copy the few-shot examples.** The v3.0.1 "clean market observer" samples were reused almost verbatim, producing cold third-person copy. Few-shot examples are fictional tone-only specimens. If a sentence can be pasted into an older brief without changing its structure, rewrite it from today's `bc_angle.price_pain_hook` and `primary_proof_facts`.
30. **B/C need a first-person anchor and real price pain.** A neutral recap such as "那指反彈，但..." is not a persona. Open with something I lived through (我／手上／帳戶／部位／心臟), sourced from a fresh Alpaca drawdown, shock, RV spike, or hedge erosion. If no fresh pain exists, use the explicit fallback and do not invent a number.
31. **The reader copy is a ledger, not a lecture.** Show the position pain first, flip the ledger with 2–3 hard facts, then end with self-deprecating discipline and a testable condition. C carries no disclaimer; B only needs to end with 不構成投資建議。

## v3.0.3 hard-won rules
32. **Forcing "我" in a therapy voice is worse than writing in third person.** v3.0.2 produced "我反而更不舒服／少了平常那點安全感／讓帳戶留在旁邊", which reads like an AI imitating a diary. Emotion must land in physical reactions and real-life embarrassment (血壓飆高、關看盤軟體、手癢、幫華爾街接盤、黃金背刺), colloquial market nouns (BTC、納指、均線), and sharp conversational turns. No therapy reports, no official-tone euphemisms.
33. **Do not waste the most dramatic facts.** When the hook contains a huge drawdown, a one-day washout/rebound, or a large ETF outflow, lead with that 2–3 number emotional gap. Dry macro plumbing alone cannot carry the piece.
34. **CONTEXT_ONLY is still usable pain.** On reruns or weekends when Alpaca dates do not advance, `price_pain_hook.freshness` becomes `CONTEXT_ONLY`. Quote current 60D drawdown/RV/hedge snapshot as account background, but never call it today's single-day crash.
35. **B's disclaimer needs room to breathe.** Put 不構成投資建議。in its own final paragraph separated by a blank line; gluing it to the last joke destroys the rhythm validator checks for.

## v3.2.0 hard-won rules
36. **Never subtract two FRED series from different dates.** 11/27 SOFR minus 12/01 IORB produces a phantom 25–50 bps repo shock. Every derived spread must use `_latest_common_pair()` and carry `latest_date`; if `is_fresh == false`, quote the as-of date.
37. **A weekly series is not stale just because daily RRP moved.** `FED_NET_LIQUIDITY` freshness tracks its own weekly print, with a 10-day max age; daily plumbing gets 4 days. Carried-forward weekly inputs get half weight in the regime score, so a 6-day-old liquidity drop cannot dominate today's label.
38. **Pearson alone cannot prove a hedge failed.** GLD's +0.46 Pearson can be entirely upside co-rallies. Always read `downside_corr_20d` and `spearman_20d`; `GLD_HEDGE_INTACT` means the hedge still works on down days, `GLD_HEDGE_EROSION` requires downside failure.
39. **Prior crash numbers must come from the engine.** Use `max_1d_drop_15d` / `max_1d_jump_15d` with exact dates. Never quote "NVDA 一天崩 14%、隔天彈 31%" from chat memory; if `PRICE_OUTLIER_CHECK.verification == "SUSPECT_TICK"`, do not narrate it at all.
40. **Ticker-level risk understates a correlated book.** Read `portfolio_diagnostics` first. DR near 1.0, one holding at ≥45% MRC, or QQQ beta ≥1.2 means the book is one directional bet even when every ticker passes.
41. **Do not let a 1-bps threshold flip the regime.** Use `axis_scores` and `confidence`; when `disagreement_flag` is true, call it a transition, not a clean regime. A Tier-1 event inside 48h suppresses aggressive add-on language.
42. **Veto hit-rate is the only honest scorecard.** Grade T+5/10/20 with MAE; a veto that repeatedly misses a rally is a cost, not a virtue. Same-day reruns must upsert by date, never append duplicates.

