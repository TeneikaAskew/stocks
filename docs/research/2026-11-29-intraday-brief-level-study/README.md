# Intraday brief level study, November 2026

Dated research record (DOC_REGISTRY class C). States what was measured between 2026-11-20 and 2026-11-29 on SPY, QQQ and IWM 1-minute bars from January 2017 to 27 November 2026. Nothing in this record is in production code. Where a production change followed, it is named with its PR.

Companion documents in this folder:

- `audit-2026-11-29.md`: the correctness audit of every test, the period re-cut (2017 to 2021, 2022 to 2025, 2026) and the walk-forward validation. Read it before relying on any number here.
- `figures/`: the charts referenced below.

Related pull requests: TeneikaAskew/stocks#2128 (the forecasting experiments whose review started this study, left open by the owner's instruction), TeneikaAskew/stocks#2153 (spec for misprint-aware consumers, FEAT-SIGNAL-001, the one production change this study produced so far), and this PR.

## 1. Question

The 09:25 premarket brief publishes, per ticker and per side, a trigger, a structural stop and a ladder of targets (T1, T2, T3) drawn from the session level map, plus ATR guides. The production resolver scores the brief's plan as "exit at T1" (rule `cross-fill-t1-v1`). The owner asked whether those levels give a trader a tradeable edge, why the published T1 is reached so rarely, how wins should be counted, and whether anything on the briefing side should change before the work moves to the signal monitor.

## 2. Data and shared mechanics

- Bars: vendor 1-minute bars, regular session 09:30 to 15:59 ET, held as private parquet files outside the repository. Isolated bad-print wicks are clipped (an isolated wick more than 0.3 ATR beyond both neighbours and the body); the raw-bar version of the main result is reported alongside.
- Map: the production builder `lib.strat_levels.build_session_levels`, called at 09:25 with the walk-forward weekly calibration (parameters fitted only on prior data), ATR the prior session's 14-day Wilder ATR. The builder's own premarket spike filter is in effect (verified on SPY 2026-10-05, where the raw premarket high 770.07 was excluded and the trigger is 769.93).
- Entry: first 5-minute close beyond the trigger, filled at the next bar's open.
- Stops tested: the 5-minute low or high before entry floored at 0.10 ATR; a 0.25 ATR floor; the brief's structural stop. Stop fills at the stop price or at the bar's open when it gaps through.
- Targets: a rung is reached when the bar's extreme touches it. Within a bar the stop is tested before the rungs.
- Day-type filter: skip if the other side printed first; no entry after 11:30; after 10:30 only if the day's range so far is at least 0.5 ATR. Under it a ticker-day holds at most one trade.
- Ratchet exit: at T1 the stop moves to entry, at Tk to T(k-1). Open trades are marked at the 15:59 close.
- R is the move from entry to exit divided by the distance from entry to the first stop. 1 R is the first stop by definition. ATR is used as the ruler for distances so tickers and years compare.
- No transaction costs anywhere. The brief and the signals are deliberately about price on the chart, so no table in this study carries spread, slippage or commission, and none should be added.

The harness lives in the session scratch folder (`wf/`: `census.py`, `census_score.py`, `trigger_defs.py`, `ratchet2.py`, `hybrid.py`, `exp2.py`, `exp3.py`, `legs.py`, `legs50.py`, `pm50.py`, `cleanbars.py`, `charts3.py` to `charts6.py`, `agg3.py`). It wraps the production builder exactly as the repository's reconstruction scripts do and is not committed here because it reads the private bars; it can be added as a CHANGE with a spec if wanted.

## 3. Experiments, in the order they were run

### E1. The brief as published, scored literally

Per side with a trigger: T1 touched at any time in the session 29%, reached before the stop 25%. Of stop-first sides only 9% later touched T1. Day level, among days with a print: either side reached T1 before its stop 32%. The spaced T1 sits a median 0.47 ATR beyond the trigger; the signal-side stop is about 0.13 ATR. A side with a trigger has a published T1 70% of the time (the other 30% are blank cards, a spacing and window artefact, not a missing level).

### E2. Level census: what price actually hits

Every level the builder knows (prior day, week, month, quarter, year highs, lows, closes and opens; current-period levels; premarket; gap edges; ATR guides) was scored against the bars. Price touches a level beyond the trigger on 69.5% of printed sides and on 84% of days. Full-level ladders (nearest level first, no spacing) reach their first rung 60 to 70% of the time. The 25% is a placement artefact of a far T1 and a tight stop, not evidence that price avoids levels.

### E3. Trigger definitions

Production trigger (the filtered premarket extreme) against nearest-any-level, nearest-any at least 0.10 ATR away, nearest-structural, and the production trigger with a full ladder. The alternatives fire on more days and reach their first rung 62 to 74% of the time, and make a quarter to a third of the money per side (+0.006 to +0.020 R against +0.044 for the production trigger under the 5-minute-stop study). Conclusion: keep the trigger.

### E4. Exits and legs made

Under the production map with the confirmed entry and 0.10 ATR floor (4,128 trades after the day-type filter): legs made T1 26%, T2 5% (20% given T1), T3 1%; on trades that made T2 or more, 65% reverse. Exit comparison per trade: exit at T1 +0.017, scale-out in thirds +0.025, ratchet +0.097, hold to the close +0.118, credit at the top rung reached (not realisable) +0.125. Microscopic 5-minute stops inflated R before the floor: 58 trades with R above 10 carried 307% of the total; the 0.10 ATR floor removed that.

### E5. The final scratch rule

Production map, confirmed 5-minute entry at the next open, 5-minute stop floored at 0.10 ATR, day-type filter, ratchet, clipped bars. Ten years: SPY +0.19 R per trade (9 of 10 years positive, out-of-sample 2023 to 2026 +0.158), QQQ +0.12 (out-of-sample +0.071), IWM about 0. October 2026: 45 entries, 13 reached T1 (29%), QQQ +10.0 R, SPY −3.2, IWM +1.6. Figure: `figures/count-tally.png` (every October trading day as a cell, with the count by year underneath).

### E6. Bad prints

303 isolated wicks 2017 to 2026, concentrated 2023 to 2026, vendor side (a second vendor shows real highs). The production rule `isolated-print-v1` (`lib/bar_prints.py`, PR #2001) flags 5 of the 9 spikes in the #2128 holdout and misses four QQQ bars. On the final rule the clip changes 32 of about 8,000 entries; on 24 of them a spike through the ratcheted stop ends the trade at 0 R on raw bars where clipped bars run to +2 to +12 R. Raw vs clipped, 5-minute stop: +0.079 vs +0.097 R per trade all years, +0.039 vs +0.079 out of sample; the difference is confined to 2022 to 2025. Figures: `figures/badprint-QQQ-2026-07-15-PUT.png` (production's recorded stop-hit timestamp, 11:05, is the bad print), `figures/badprint-SPY-2023-06-15-CALL.png`. Production outcome: spec PR #2153 (consumers honour the flags; EOD resolver, which compares closes, out of scope).

### E7. Stop rules

Same 4,128 trades, filter, ratchet:

| Stop | Reached T1 | Stopped | Mean R | Mean P&L in ATR | Out-of-sample mean R | Worst year |
|---|---|---|---|---|---|---|
| 5-minute, 0.10 floor | 26.3% | 65.4% | +0.097 | +0.014 | +0.079 | −21.9 |
| 0.25 ATR floor | 32.3% | 51.4% | +0.074 | +0.019 | +0.091 | −32.6 |
| Structural (the brief's) | 36.1% | 36.9% | +0.064 | +0.022 | +0.100 | −14.5 |

How trades end under the structural stop: stopped 37%, reached T1 36%, still open at the close ahead 16%, behind 11%. The wider stop converts stop-outs mostly into trades that reach nothing. R per trade falls with a wider stop because R is in stop units; dollars per trade rise. Figures: `figures/count-tally-struct.png`, `figures/count-SPY-2026-10-05.png` and `figures/count-struct-SPY-2026-10-05.png` (same day, same trade, 1.17-point and 2.84-point stops, +3.50 R and +1.44 R), `figures/count-struct-QQQ-2026-10-05.png` (tight stop hit at 10:00, structural stop never hit, trade reaches T1).

### E8. Re-entry

After a losing first attempt, re-enter on the next 5-minute close back through the trigger with the filter applied at re-entry. 5-minute stop: 1,021 second attempts, +0.13 R each, out-of-sample +0.079 to +0.123 per trade. Structural stop: 108 second attempts, 53% reach T1, +0.34 R each, out-of-sample +0.100 to +0.107. Positive in all three audit periods on about ten trades a year.

### E9. The trader's accounting and the all-levels census

The owner's dots on eight marked October charts count level-to-level moves. Scored that way on every level of the map (brief levels, guides, gap edges, current-period levels, ORB15 and ORB30 from formation, levels within 0.10 ATR merged), ten years, 48,725 legs: continuation 45%, mean R per leg −0.01. Against the no-memory expectation back ÷ (ahead + back) the actual rate is within one point in every slice (ticker, year, target distance, ratio, before and after 10:30, ORB vs brief level). The brief's T1 is a specific leg (0.47 ATR ahead, 0.13 ATR behind) whose no-memory expectation is 22%; observed 26%. Under the owner's rule (a reversal after a banked level costs nothing) the score is positive, and a no-memory price scores higher still under the same rule, because it books gains and drops the re-entry's loss. Conclusion: the levels are where price pauses; the direction it leaves them is not in the map.

### E10. Win rate, strict accounting and the ratchet

Win = entered and reached T1; loss = entered and never reached T1; a day with no entry is not a trade. Under the structural stop: 1,489 of 4,128 = 36.1% (SPY 457/1,216, QQQ 493/1,449, IWM 539/1,463); 22 to 42% in every ticker-year. Strict booking (win pays T1's R, everything else −1 R) is negative in 28 of 30 ticker-years under the current stop and in all 30 under the structural stop, because one win in three paying 0.7 to 1.7 R cannot carry two losses at −1 R. The ratchet is positive because it keeps the runners: on SPY 2026-10-16 the strict rule books +0.94 R at T1 and the ratchet +3.85 R after three rungs. Consecutive legs counted as separate trades: entry to T1 36%, T1 to T2 27%, T2 to T3 28%, all legs 34%, stable between 30% and 38% in every year. Figures: `figures/count-struct-SPY-2026-10-16.png`, `figures/count-struct-QQQ-2026-10-16.png`, `figures/count-struct-IWM-2026-10-16.png`.

### E11. Rules aimed at the losses

Of the structural stop's 2,639 losses, 1,665 (63%) reached the nearest level beyond the trigger before failing; 1,525 were full stop-outs; 1,114 were still open at the close. Every rule that acts on that halves the full losses and lowers the total:

| Rule | Full losses | Mean R | Out of sample |
|---|---|---|---|
| Ratchet on the brief ladder (current) | 36.9% | +0.064 | +0.100 |
| Nearest level as rung 1 (stop to entry there) | 18.8% | +0.034 | +0.054 |
| Exit on a 5-minute close back through the trigger before T1 | 18.7% | +0.052 | +0.074 |
| Exit at 12:00 if T1 not reached | 26.5% | +0.036 | +0.052 |
| Book a third at the nearest level, keep the rest | 17.3% | +0.029 | +0.056 |

The near level is a median 0.08 R from the entry under the structural stop, so a stop moved there is the tight stop reinstalled, and a reversal at a level is indistinguishable from a pullback while it is happening (E9). Figures: `figures/count-struct-QQQ-2026-10-01.png`, `figures/count-struct-QQQ-2026-10-19.png`.

### E12. Entry confirmation beyond the nearest level; sizing by stop width

Confirming the 5-minute close beyond the first level past the trigger: 2,525 trades, 46% reach T1 (from 36%), full losses 26% (from 37%), mean R +0.061 (from +0.064), sum 40% lower. Halving size when the stop exceeds 0.55 ATR does not help: wide-stop trades reach T1 more often (48% at 0.70 to 1.00 ATR against 26% under 0.30) and earn the same in ATR; only stops over a full ATR (106 trades) earn nothing.

### E13. Ladders: ATR guides, 50% levels, blank cards

Same 4,128 trades, structural stop:

| Ladder | Rung 1 | Rung 2 | Rung 3 | Ends at 0 R | Mean R | Out of sample |
|---|---|---|---|---|---|---|
| A, brief targets | 36% | 7% | 1% | 13% | +0.064 | +0.100 |
| B, brief targets with ATR guides as rungs | 48% | 20% | 7% | 19% | +0.062 | +0.100 |
| C, brief targets with the session 50% levels as rungs | 77% | 52% | 27% | 22% | +0.027 | +0.053 |
| Nearest map level first | 76% | 31% | | | +0.041 | +0.055 |

The session 50% levels follow the Pine script `session-levels-trends`: the midpoint of the prior day, prior week, prior month and premarket ranges, (high + low) ÷ 2. A first attempt used halfway marks to each target, which is not that definition; it was discarded and is noted in the audit. A session 50% level lies beyond the trigger on 75% of entered sides and between the trigger and T1 on 46%, a median 0.36 ATR out. As rungs the ratchet acts on, they cost more than half the money. Under the 5-minute stop the guides are a small gain (+0.097 to +0.105) and the 50% levels again cost two thirds. Blank cards (no published T1, 30% of sides, 819 trades): filling them with the ATR guide ladder reaches the guide 44% and earns +0.002 R. Recommendation: guides as rungs; 50% levels drawn with their rates, not acted on; T1 stays the scored target; blank cards stay unscored. Figures: `figures/hitrate-IWM-2026-10-16-PUT.png`, `figures/hitrate-QQQ-2026-10-16-PUT.png`, `figures/hitrate-SPY-2026-10-05-CALL.png` (each day on all three ladders with every 50% level drawn and its formula).

### E14. Direction at the 50% levels: the prior month midpoint

Leg census with the four session midpoints as named levels, 59,000 legs. As a family the 50% levels are like every other level (+0.7 points over no-memory, mean R 0.00). By level: prior day −0.4, premarket +0.3, prior week +2.5, prior month +5.1 points. Split: prior month 50% in-sample 2017 to 2022 +4.5 (z 2.4), out-of-sample 2023 to 2026 +5.8 (z 2.8), positive in 9 of 10 years; prior week fades (+3.1 to +1.8). Control: clusters of two or more levels in general carry nothing (−0.5 out of sample); clusters containing the prior month 50% carry +5.3 in and +8.2 out (z 3.6); the prior month 50% standing alone carries nothing (+2.9 in, −1.7 out, small samples). Partners: premarket 50%, premarket key high and low, prior day 50%, prior day close and open.

Two tests of the cluster. Inside the final rule: a prior month 50% cluster sits between the trigger and T1 on 5% of trades; those trades earn +0.289 R in-sample and +0.327 out against +0.027 and +0.090 for the rest (z 1.8 and 2.0), and the control cluster shows no difference. As a standalone entry (touch arriving from another level, enter in that direction, stop at the level price came from, target the next level, mark at the close): all day +1.2 and +3.0 points (weak); before 11:00, 212 entries in-sample +8.2 points (z 2.4) mean R +0.205, 151 out-of-sample +15.9 points (z 3.9) mean R +0.396, positive in all three tickers out of sample and in 9 of 10 years; the same morning entry at every other cluster is +0.2 and −0.7 points. Worth about 36 entries a year across three tickers at +0.2 to +0.4 R with a 0.15 ATR stop, roughly +10 to +15 R a year. Next-open fill instead of the touch price: +5.7, +16.6, +10.2 points by audit period; holds.

### E15. Audit, period re-cut, walk-forward

See `audit-2026-11-29.md`. Summary: two trades recomputed by hand from the bars match the simulator and charts exactly; map cutoff, ATR source, simulator ordering and the no-memory formula verified; one defect found and fixed in the audit's own first period re-cut (a wildcard double-counted the 5-minute-stop trades; no earlier number was affected). Period re-cut, final rule, structural stop: 2017 to 2021 +0.025 R per trade (s.e. 0.027), 2022 to 2025 +0.096 (0.029), 2026 +0.118 (0.062); the first period is within one standard error of zero under every stop and IWM is negative there. Walk-forward of the final rule's stop and exit chosen on prior years and scored forward, 2019 to 2026: positive under every criterion (6 to 7 of 8 years, +0.024 to +0.025 ATR per trade); hold to the close is chosen over the ratchet in every year under every criterion; R favours the tight stop and dollars favour the structural stop. Walk-forward of the level-family screen: chosen by z it picks large-sample slices that pay nothing forward (+0.011 R per leg); chosen by mean R per leg it picks the prior month 50% cluster in the morning every year from 2022 and that pick pays forward in each of those five years (+0.28, +0.57, +0.35, +0.35, +0.12 R per leg). The prior month 50% morning rule first reaches z of 2 on prior data at the start of 2024; the three qualifying years forward: 128 entries, +41 R, 3 of 3 positive.

## 4. Findings

Holds across all three audit periods:

1. The final rule (confirmed entry, day-type filter, ratchet) is positive under every stop. Its money is 2022 onward; 2017 to 2021 is within noise.
2. The brief's trigger, structural stop and spaced ladder are each the best of what was tested. The trigger beats every nearest-level alternative; the structural stop is the steadiest and best per trade in ATR terms; denser ladders raise hit counts and lower money.
3. Win rate is the T1 reach rate: 36% under the structural stop, 26% under the tight stop, stable by ticker and year. Strict booking is negative everywhere; take-profit at T1 is near zero; the money is in the runs past T1. Hold to the close beats the ratchet by a little in every period.
4. No level family on the map predicts the direction price leaves it, in any period, with one exception: the prior month 50% level when it coincides with another level, touched before 11:00, continues 8 to 16 points more often than chance out of sample, with the control flat. It survived the in/out split, the confluence control, two fill assumptions and a walk-forward of the screen that found it.
5. ATR guides can be rungs at no cost; session 50% levels should be shown with their reach rates and not acted on; blank cards should stay unscored.
6. Bad prints are a 2022 to 2025 vendor problem; the spec in #2153 is the fix for consumers that read highs and lows.

## 5. Recommendations

For the briefing card: count the ATR guides as rungs so reported reach rates are 48% / 20% / 7% at the same money; print reach probabilities per rung rather than a win rate; draw the session 50% levels with their rates; keep T1 as the scored target. Everything else on the card stays.

For the signal monitor (where the rest belongs): the confirmed entry and day-type filter; the structural stop or a size-adjusted tight stop depending on whether R or dollars is the unit; re-entry after a losing first attempt; a prior month 50% cluster leg tracker for the morning, frozen as written in E14 and the audit, scored by the resolver as a separate rule.

Not done: a cloud spec for any visible change, per the repository's review guidelines. The walk-forward and the prior month 50% tracker are to be rerun from inside the repository once the harness is committed; until then the study stays a documentation record.

## 6. Figures

| File | What it shows |
|---|---|
| `count-tally.png` | October 2026 as cells (win = reached T1), 5-minute stop, with the count by year |
| `count-tally-struct.png` | Same with the structural stop and the ratchet R per cell |
| `count-SPY-2026-10-05.png`, `count-struct-SPY-2026-10-05.png` | Same trade, two stops: how R is the move in stop units |
| `count-struct-QQQ-2026-10-05.png` | Tight stop hit at 10:00, structural stop survives, trade reaches T1 |
| `count-struct-IWM-2026-10-06.png` | The two zeros: initial stop −1 R, ratcheted stop at entry 0 R |
| `count-struct-SPY-2026-10-16.png`, `-QQQ-`, `-IWM-` | The one October trend day on three indexes |
| `count-struct-QQQ-2026-10-01.png`, `count-struct-QQQ-2026-10-19.png` | Losses that reached a level and reversed |
| `count-struct-SPY-2026-10-06.png` | A blank card: confirmed trigger, no published T1, not a trade |
| `hitrate-*.png` | One day on three ladders with every session 50% level drawn and its formula |
| `badprint-*.png` | Raw vendor bars against clipped bars on days the bad print changed the outcome |
