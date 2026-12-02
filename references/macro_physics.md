# macro_physics.md — Directional Guardrails (v3.2.0)

This file exists to stop plausible-sounding but physically wrong narrative. A number is not an interpretation.

## 1. Bond direction is not negotiable
- **Yield up / price down** means someone is selling, supply is heavy, funding is tight, or the market is pricing a hike. It is never "investors rushing in".
- **Yield down / price up** means buying, easing expectations, or flight to safety. Distinguish the last one from the first two with credit and copper/gold.
- 2s10s steepening driven by long-end selling is bad for duration and growth equities. Steepening driven by front-end rally is good for banks. Never treat both as the same signal.
- DGS3MO above the Fed target upper edge is a funding/supply gap, not a forecast of an imminent hike by itself. Cross-check SOFR − IORB and TGA before concluding.

## 2. Breakeven decomposition
- `IMPLIED_10Y_BREAKEVEN = DGS10 − DFII10`.
- If |DGS10 1-step| < 5 bps (`NOISE_FLOOR`), do not narrate daily real share. Use `real_share_of_10y_wow_pct`.
- When real share is high and credit is also widening, falling real yields are recession hedging, not an equity discount-rate gift.

## 3. Plumbing first, narrative second
Order of operations for any "liquidity" claim:
1. Fed balance sheet (`WALCL`)
2. Treasury account (`WDTGAL`) — a weekly rebuild >$30B while RRP is exhausted is an event alert
3. Reverse repo buffer (`RRPONTSYD`) — <$20B is exhausted, background only after first breach
4. Bank reserves (`WRESBAL`) — <$3T is tight
5. Overnight spread (`SOFR − IORB`) — ≥+10 bps is stress
6. Net liquidity = Fed assets − TGA − RRP

If 1–5 disagree, say so. Do not smooth over a contradiction with mood words.

## 4. SOFI three-pillar credit lens
SOFI is not a pure rate trade. Evaluate every time:
- **Curve pillar:** 2s10s > 0.35% is a tailwind; < 0.20% compresses bank-like spread capture.
- **Credit pillar:** HY < 3.5% benign; > 4.0% is a hard veto (funding and underwriting both worsen). CCC−HY tail gap widening means the weakest borrowers are breaking first.
- **Funding pillar:** SOFR−IORB and bank reserves determine whether wholesale funding is available.
A fintech efficiency story does not cancel any of these in the same quarter.

## 5. Credit canaries
- HY = broad risk appetite; CCC−HY = tail stress; IG = quality-tier stress.
- HYG/IEF falling ≥0.6% in one day while FRED HY is flat is a real-time lead, not noise.
- ICSA/CCSA rising together means labor market slack is appearing; falling together means tightening.

## 6. Physical / AI canaries
- **Copper/Gold (CPER/GLD) falling** = growth fear or de-risking; rising = reflation/industrial demand.
- **WPU1174 (transformer PPI) rising + XLU/GRID strength** = power and grid are the real AI bottleneck, not just GPUs.
- **HBM / Korea 10-day export data** = leading signal for advanced-node demand; weaker than TSMC monthly revenue but faster.
- **DEXJPUS falling >2% weekly** = Yen carry unwind watch, a cross-asset deleveraging trigger.
- **Energy (DHHNGSP, DCOILWTICO) + TRUCKD11** = real-economy demand confirmation or contradiction.

## 7. Bull vs Bear debate format
For every material AI/credit event write:
1. **Strongest bull evidence** (with source, date, scale)
2. **Strongest bear evidence** (with source, date, scale)
3. **Referee convergence** — which one wins now, transmission horizon (immediate / 1–2 quarters / >1 year), and the single easiest wrong assumption.

Do not average two sides into a bland "both matter". Pick a side and state what would falsify it.

## 8. v3.0.1 corrections to avoid self-contradiction
- **Bond physics, again:** Buying pushes price up and yield down. A 3M yield above the target upper edge is never "funds rushing in". The only legal mechanisms are excess T-bill supply from TGA rebuild, dealer/repo balance-sheet contraction (verify with SOFR − IORB), or hike pricing (verify with DGS2). If you catch yourself writing "funds bought bills, so yields rose", stop and rewrite.
- **Live dollar override:** A stale `DTWEXBGS` must be replaced, not waited out. Use Alpaca UUP close, 1D/5D change and SMA20 position for every GLD/BTC dollar statement in Deliverable A.
- **Source hierarchy for Alpaca news:** A Benzinga/Alpaca headline rated 9–10 is a candidate, not a conclusion. Verify with a primary or wire source before it drives an investment claim. Unverified = STRUCTURAL_7_8 with 待一手確認.
- **Polarity separation:** CISA KEV deadlines and breach waves are CIBR-positive. Never place them in the AI bear column. Keep compute/semis bull-vs-bear (NVDA / IQQ) separate from security and power catalysts (CIBR / infrastructure).

## 9. v3.2.0 corrections
- **Spreads need a shared clock.** A SOFR−IORB spread is only valid on the latest common FRED date. If SOFR printed 11/27 and IORB 12/01, the spread is an 11/27 reading, not a 12/01 shock.
- **Weekly plumbing ages gracefully, daily plumbing does not.** Net liquidity (WALCL/TGA/RRP) is a weekly state variable with a 10-day tolerance; SOFR−IORB is a daily friction with a 4-day tolerance. Carried-forward weekly values get half weight in the liquidity axis.
- **Correlation is not hedge failure.** Read downside-conditional correlation before declaring GLD broken. Upside co-rallies inflate Pearson while the hedge still works when QQQ falls.
- **Rate velocity is its own axis.** A calm 4.9% and a violent +25 bps week are different regimes even at the same level. Use the 5D-change Z-score and available-history percentile.
- **Portfolio beta can hide inside "diversification".** When NVDA, SOFI, CIBR and BTC all correlate 0.6–0.9 with QQQ, ticker-level rules miss the book-level leverage. Diversification ratio and MRC are mandatory context before any add-on verdict.
