# EXPERIENCES.md — v3.3.0 Pre-flight Checklist

Read this before any data fetch, analysis, or reader copy. Every item below comes from a past failure in this skill.

## Data acquisition
1. Every FRED CSV must carry `&cosd=YYYY-MM-DD`. Unfiltered CSVs silently truncate or return blank early rows. Daily lookback = 100d, weekly = 180d, monthly/quarterly = 450d. `DGS10` / `DFII10` need 450d for the 252D velocity percentile.
2. Never use shell `curl`/`wget` for FRED, Farside, Fed, CISA, TSMC, HN, HF, DefiLlama, Metaculus, Polymarket, NBER or BIS. `schannel` TLS disconnects and Cloudflare 403s corrupt the run. Use WebFetch first, Chromium only when JS is required.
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
27. **Alpaca/Benzinga 9–10 news needs primary verification.** Before a PRICING_9_10 item from Alpaca news (S&P CreditWatch, export controls, etc.) enters the report, run a WebSearch against the primary or a wire source (S&P, BIS, SEC, Reuters). If unverified, downgrade to STRUCTURAL_7_8 and label 待一手確認.
28. **Split the Bull-vs-Bear debate by polarity.** Do not put a CIBR-positive catalyst (CISA KEV deadlines) into the AI bear column. Section 4 has two blocks: (A) AI compute and semis (NVDA / IQQ), (B) security and power catalysts (CIBR / infrastructure).

## v3.0.2–v3.0.3 hard-won rules
29. **Never copy the few-shot examples.** Few-shot examples are fictional tone-only specimens. Rebuild every sentence from today's `bc_angle.price_pain_hook` and `primary_proof_facts`.
30. **B/C need a first-person anchor and real price pain.** Open with something I lived through (我／手上／帳戶／部位／心臟), sourced from a fresh Alpaca drawdown, shock, RV spike, or hedge erosion.
31. **The reader copy is a ledger, not a lecture.** Show the position pain first, flip the ledger with 2–3 hard facts, then end with self-deprecating discipline and a testable condition.
32. **Forcing "我" in a therapy voice is worse than writing in third person.** No therapy reports, no official-tone euphemisms.
33. **Do not waste the most dramatic facts.** Lead with the 2–3 most dramatic numbers.
34. **CONTEXT_ONLY is still usable pain.** Quote current 60D drawdown/RV/hedge snapshot as account background, never as today's single-day crash.
35. **B's disclaimer needs room to breathe.** Put 不構成投資建議。in its own final paragraph separated by a blank line.

## v3.2.0 hard-won rules
36. **Never subtract two FRED series from different dates.** Every derived spread must use `_latest_common_pair()` and carry `latest_date`.
37. **A weekly series is not stale just because daily RRP moved.** `FED_NET_LIQUIDITY` tracks its own weekly print (10-day max age); carried-forward weekly inputs get half weight.
38. **Pearson alone cannot prove a hedge failed.** Always read `downside_corr_20d` and `spearman_20d`.
39. **Prior crash numbers must come from the engine.** Use `max_1d_drop_15d` / `max_1d_jump_15d` with exact dates.
40. **Ticker-level risk understates a correlated book.** Read `portfolio_diagnostics` first.
41. **Do not let a 1-bps threshold flip the regime.** Use `axis_scores`, `confidence`, and `disagreement_flag`.
42. **Veto hit-rate is the only honest scorecard.** Grade T+5/10/20 with MAE; same-day reruns must upsert by date.

## v3.3.0 hard-won rules (Primary-Source Hygiene & World Horizon)
43. **Never search in Chinese for global macro, US tech, or geopolitics.** Because the output is Traditional Chinese, the agent tends to issue Chinese search queries and pull Chinese secondary aggregators (`wallstreetcn`, `cls.cn`, `cnyes`, `36kr`, `blocktempo`, `moneydj`, etc.) that distort numbers or lag primary releases. Always search in **English** with primary-institution keywords or `site:` filters (`references/source_hygiene.md`).
44. **Trace back, never cite secondary rewrites.** If a Chinese media site appears in search results, extract the underlying official agency, paper, or wire report and search for that primary URL. `diff_and_state.py` now blocks `TIER_3_SECONDARY_BLOCKED` domains and caps unverified domains at score 8.
45. **Keep long-horizon geopolitics/futurism isolated from daily veto discipline.** World-trajectory narratives belong in Deliverable A **Section 8** (only when a 9–10 structural inflection or ≥±10pp probability shift occurs) and Deliverable D (`{YYYY-MM-DD}-horizon.md`). Never use a 3-year macro story to override a daily `veto_conditions` hard stop.
46. **No uncalibrated punditry in Future Forecasts.** Every forecast must be anchored to an explicit probability, a base-rate source (Metaculus / Polymarket / official stats), signposts, and invalidation criteria, and tracked incrementally by `forecast_id` in `forecast_log.jsonl`.
