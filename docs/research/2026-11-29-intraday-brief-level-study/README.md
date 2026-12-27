# Intraday brief level study, November 2026

Dated research record (DOC_REGISTRY class C). States what was measured between 2026-11-20 and 2026-11-29 on SPY, QQQ and IWM 1-minute bars from January 2017 to 27 November 2026. Nothing in this record is in production code. Where a production change followed, it is named with its PR.

Companion documents in this folder:

- `audit-2026-11-29.md`: the correctness audit of every test, the period re-cut (2017 to 2021, 2022 to 2025, 2026) and the walk-forward validation. Read it before relying on any number here.
- `figures/`: the charts referenced below.

Related pull requests: TeneikaAskew/stocks#2128 (the forecasting experiments whose review started this study, left open by the owner's instruction), TeneikaAskew/stocks#2153 (spec for misprint-aware consumers, FEAT-SIGNAL-001, closed as superseded by TeneikaAskew/stocks#2159, the one production change this study produced so far), and this PR.

## 1. Question

The 09:25 premarket brief publishes, per ticker and per side, a trigger, a structural stop and a ladder of targets (T1, T2, T3) drawn from the session level map, plus ATR guides. The production resolver (`gcp/premarket_playbook_resolver.py`) scores two outcomes per side: the traded outcome under rule `cross-fill-t1-v1`, all out at the first of the stop or T1, else the last close; and the brief's published exit plan in thirds, one leg per target. Section 7 names both and places this study's exit comparisons against them. The owner asked whether those levels give a trader a tradeable edge, why the published T1 is reached so rarely, how wins should be counted, and whether anything on the briefing side should change before the work moves to the signal monitor.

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

303 isolated wicks 2017 to 2026, concentrated 2023 to 2026, vendor side (a second vendor shows real highs). The production rule `isolated-print-v1` (`lib/bar_prints.py`, PR #2001) flags 5 of the 9 spikes in the #2128 holdout and misses four QQQ bars. On the final rule the clip changes 32 of about 8,000 entries; on 24 of them a spike through the ratcheted stop ends the trade at 0 R on raw bars where clipped bars run to +2 to +12 R. Raw vs clipped, 5-minute stop: +0.079 vs +0.097 R per trade all years, +0.039 vs +0.079 out of sample. The difference is concentrated in 2022 to 2025 (+0.076 vs +0.110), absent in 2017 to 2021 (+0.051 vs +0.053), and present in 2026 (+0.237 vs +0.258 over 388 trades, about 8 R). Figures: `figures/badprint-QQQ-2026-07-15-PUT.png` (production's recorded stop-hit timestamp, 11:05, is the bad print), `figures/badprint-SPY-2023-06-15-CALL.png`. Production outcome: spec PR #2153 (consumers honour the flags; EOD resolver, which compares closes, out of scope).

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

See `audit-2026-11-29.md`. Summary: two trades recomputed by hand from the bars match the simulator and charts exactly; map cutoff, ATR source, simulator ordering and the no-memory formula verified; one defect found and fixed in the audit's own first period re-cut (a wildcard double-counted the 5-minute-stop trades; no earlier number was affected). Period re-cut, final rule, structural stop: 2017 to 2021 +0.025 R per trade (s.e. 0.027), 2022 to 2025 +0.096 (0.029), 2026 +0.118 (0.062); the first period is within one standard error of zero under every stop and IWM is negative there. Walk-forward of the final rule's stop and exit chosen on prior years and scored forward, 2019 to 2026: positive under every criterion, 6 to 7 of 8 years, +0.017 to +0.025 ATR per trade. The low end is the highest-mean-R criterion, which picks the tight stop and hold every year and earns +0.127 R but only +0.017 ATR per trade; the ATR and mean/sd criteria earn +0.025 and +0.024 ATR. Hold to the close is chosen over the ratchet in every year under every criterion; R favours the tight stop and dollars favour the structural stop. Walk-forward of the level-family screen: chosen by z it picks large-sample slices that pay nothing forward (+0.011 R per leg); chosen by mean R per leg it picks the prior month 50% cluster in the morning every year from 2022 and that pick pays forward in each of those five years (+0.28, +0.57, +0.35, +0.35, +0.12 R per leg). The prior month 50% morning rule first reaches z of 2 on prior data at the start of 2024; the three qualifying years forward: 128 entries, +41 R, 3 of 3 positive.

## 4. Findings

Holds across all three audit periods:

1. The final rule (confirmed entry, day-type filter, ratchet) is positive under every stop. Its money is 2022 onward; 2017 to 2021 is within noise.
2. The brief's trigger, structural stop and spaced ladder are each the best of what was tested. The trigger beats every nearest-level alternative; the structural stop is the steadiest and best per trade in ATR terms; denser ladders raise hit counts and lower money.
3. Win rate is the T1 reach rate: 36% under the structural stop, 26% under the tight stop, stable by ticker and year. Strict booking is negative everywhere; take-profit at T1 is near zero; the money is in the runs past T1. Hold to the close beats the ratchet by a little in every period.
4. No level family on the map predicts the direction price leaves it, in any period, with one exception: the prior month 50% level when it coincides with another level, touched before 11:00, continues 8 to 16 points more often than chance out of sample, with the control flat. It survived the in/out split, the confluence control, two fill assumptions and a walk-forward of the screen that found it.
5. ATR guides can be rungs at no cost; session 50% levels should be shown with their reach rates and not acted on; blank cards should stay unscored.
6. Bad prints are a vendor problem concentrated in 2022 to 2025 and still present in 2026; the spec in #2153 is the fix for consumers that read highs and lows.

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
| `corr-three-questions.png` | Section 10: every 09:25 feature against prints, confirms and reaches T1, in and out of sample |

## 7. What production scores, and the matched comparison in #2128

### 7a. Two scoring rules in the resolver

`gcp/premarket_playbook_resolver.py` writes two outcomes for each side of each brief, both from the same session bars:

| Rule | Function | Entry | Exit | Columns written |
|---|---|---|---|---|
| `cross-fill-t1-v1` (FEAT-SIGNAL-001, spec `docs/superpowers/specs/2026-11-11-feat-signal-001-honest-outcome-scoring.md`) | `_traded_exit` via `resolve_leg` | no entry if the session's first bar opens at or beyond the trigger (`gap_through`), even if price later recrosses; otherwise the first bar that reaches the trigger, filled at the trigger or at that bar's own open when it opened beyond | all out at the first of the stop or T1 (T1 from the bar after the fill), else the last RTH close | `calls_entry_status`, `calls_fill_price`, `calls_exit_reason`, `calls_eod_pnl_pct`, and the `puts_` set |
| The brief's published plan in thirds (FEAT-STRAT-001, spec `docs/superpowers/specs/2026-11-11-feat-strat-001-brief-exits-in-thirds.md`, Design 6) | `resolve_plan` | same opening-gap exclusion (`opened_through`, no entry), same cross otherwise, and no entry when the first reaching bar is at or after the plan's entry cutoff (`late_cross`) | one leg per published target, each leg out at its target; a leg with no target is held to the stop or the close; stop fills before a target on a bar touching both | `calls_plan_entry_status`, `calls_plan_fill_price`, `calls_plan_r`, `calls_plan_exit` (each leg's exit in order), `calls_plan_t1_hit_ts` to `t3_hit_ts`, and the `puts_plan_` set |

This study's exit comparisons (E4, E7, E10, E11) do not replay either rule. They enter on the first 5-minute close beyond the trigger at the next bar's open, use the three stops named in section 2, and exit by the ratchet or its variants. Their R values therefore answer "what does a confirmed entry on this map earn under these exits over ten years", not "what did the published brief earn as scored by the resolver". The two must not be read against each other without that caveat.

### 7b. The matched comparison on the same later entries, from #2128

The companion record on #2128 (`docs/research/2026-11-23-intraday-forecast/`, at 6dc70c19 on that branch) compares exit rules on identical entries over the later period, September 1 to November 18, 2026, 56 sessions, serial trading, with January 2 to August 31 as the earlier period. Serial total R per ticker, from its `evidence/15-profile-comparisons.csv` and `evidence/17-four-approach-comparison.csv`:

| Rule, later period | IWM (entries) | QQQ (entries) | SPY (entries) |
|---|---|---|---|
| Earlier ticker rule (reference) | +5.08 (143) | +3.77 (149) | +27.82 (106) |
| Mapped thirds (the published plan) | −7.39 (125) | +13.33 (104) | +35.39 (91) |
| Mapped full T1 (all out at T1) | −6.53 (156) | +14.33 (151) | +25.11 (125) |
| ATR checkpoint only | −4.08 (126) | +3.41 (107) | +36.09 (92) |
| ATR checkpoint and protection | −5.55 (135) | +5.11 (123) | +31.29 (99) |

Mean outcome per eligible signal in the later period, mapped thirds: IWM −0.002, QQQ +0.241, SPY +0.268 R; medians −0.55, −0.61 and −0.52 R, so right-tail winners carry the averages. Removing each ticker's best date turns every later-period difference against the reference negative (that record's `difference_excluding_best_date_R` column), and the earlier period changed which rule led (SPY full T1 +38.08 against thirds +11.65; IWM thirds +21.43 against full T1 +10.00). The #2128 record's own reading is that no exit rule separates from the reference on this evidence once the best day is removed.

Two further figures were reported from the session that produced #2128 but are not in its committed evidence: a pooled later-period comparison on 181 entries, thirds +0.148 R, full T1 +0.092 R, nearer checkpoint +0.058 R; and a one-minute-confirmation comparison on 156 entries, +0.114 R at the original T1 and +0.153 R moving the stop to entry after the nearer checkpoint, with an uncertainty that includes no improvement. They are recorded here as reported. They come from that session's scorecard workbook, which should be attached to #2128 or to this record before either number is relied on.

The opening-forecast result that #2128 carries as its most useful finding, 45 of 107 to 65 of 107 correct after five completed minutes on the same ETF-days, with its paired predictions in `evidence/opening-forecast-pairs.csv` and the monitor holdout in `evidence/08-monitor-holdout.json`, is a different question from this study's and is not restated here.

### 7c. How the two records fit

#2128 asks whether the issued brief, scored as issued, earned money in 2026 and whether the forecast can be updated at 09:35. This record asks what the map's levels are worth over ten years under controlled entries and exits, and which parts of the brief are worth changing. The ten-year result (E5, E7) and the later-period matched comparison (7b) agree on the shape: the published ladder is as good as any denser one, the money sits in a small number of running days, and medians are negative under every rule. Where they differ is scale and period, and 7a is why: different entry, different stop, different exit, different years.

## 8. Anatomy of the T1 misses (added 2026-11-29)

Structural stop, confirmed entry, day-type filter: 4,128 trades, 1,489 reached T1 (36.1%), 2,639 did not. What the 2,639 did:

| How far the miss got toward T1 (best point as a share of the entry-to-T1 distance) | Share of misses |
|---|---|
| never above the entry | 1% |
| 0 to 25% | 38% |
| 25 to 50% | 28% |
| 50 to 75% | 19% |
| 75 to 90% | 8% |
| 90 to 100% (near miss) | 6% |

| How the miss ended | Share of misses |
|---|---|
| stopped at the structural stop | 58% (median 65 minutes after entry; 27% within 30 minutes; median best point before the stop 21% of the way) |
| still open at the close, ahead | 25% |
| still open at the close, behind | 18% |

Two thirds of the misses never got halfway. They are not trades that nearly made it; they are entries after which the move did not develop.

**Geometry and the clock account for the rate.** The two-barrier expectation from the entry-to-T1 and entry-to-stop distances alone is 48.4% against the 36.1% observed. The 12-point shortfall is the session ending: 1,114 trades (27%) closed with neither barrier hit, and their T1 was a median 0.62 ATR from the entry against 0.36 for the trades that resolved. Among the 3,014 trades that did resolve, 49.4% reached T1 against 50.6% expected. Once the clock is allowed for, the reach rate is what the distances say it should be. Nothing at the level of the map makes price reach T1 more often than its distance predicts, which is the E9 census result seen from the other side.

**What was known at entry, and whether it holds by period** (2017 to 2021 / 2022 to 2025 / 2026):

| Feature at entry | Reach T1 | Ratchet R per trade | Stable across the three periods |
|---|---|---|---|
| T1 under 0.30 ATR from the entry | 60 / 58 / 62% | +0.04 / +0.02 / +0.11 | yes, on reach |
| T1 0.30 to 0.60 ATR | 35 / 36 / 40% | +0.04 / +0.10 / +0.24 | yes; the bucket that carries the money |
| T1 over 0.60 ATR | 10 / 10 / 14% | −0.01 / +0.16 / −0.05 | yes on reach; the money is one period's runners |
| Entry at 09:35 | 42 / 36 / 47% | +0.05 / +0.11 / +0.25 | yes, the best bucket in every period |
| Entry 10:05 or later | 31 to 41% | +0.03 / +0.11 / −0.21 | no |
| Opening gap flat (within 0.1 ATR) | 37 / 31 / 37% | −0.04 / +0.02 / +0.21 | no |
| Trade against a gap over 0.3 ATR | 46 / 49 / 48% | +0.02 / +0.25 / +0.17 | reach yes, money no |
| Day of week, side, premarket range | | | no stable pattern |

Skipping flat-open days, the one candidate filter this suggested, raises R per trade in the two long periods and lowers it in 2026 (+0.059 / +0.121 / +0.093 against +0.025 / +0.096 / +0.118), so it is not a rule.

**What a trader can use from this.** The distance to T1 is the one thing on the card that predicts the reach rate, and it is printed on the card: under 0.30 ATR reaches three times in five, over 0.60 ATR one in ten, in every period. Counting the ATR guides as rungs (E13) gives the far-target cards a nearer first rung at no cost. Early entries are better than late ones in every period. The rest of the misses are the coin the census describes: price entered, went a fifth of the way, and came back.

## 9. Hits against misses on entry-time indicators (added 2026-11-29)

For every one of the 4,128 trades (structural stop, confirmed entry, day-type filter) a feature table was built from information available at the entry bar and nothing later: the day's premarket, the regular-session bars before the entry, and prior sessions. Twenty-four features: the two distances (entry to T1, entry to stop) and the entry minute; the opening gap, premarket range, range so far; daily RSI(14), prior-day and five-day return in the trade direction, ATR(5)/ATR(14), position in the 20-day range, prior-day range; premarket volume against its 20-day median, premarket VWAP distance; volume to the entry against the 20-day median of the same minutes, volume of the confirming five bars against the same, VWAP distance at entry, the confirming close's distance beyond the trigger, the confirming bar's range, the first-five-minute range, open-to-entry move, minutes from first touch to confirmation, one-minute RSI(14) in the trade direction, and the number of map levels between the entry and T1.

**Medians, hit against miss.** The only differences larger than noise are geometric: T1 0.30 ATR from the entry on hits against 0.51 on misses; two map levels between entry and T1 on hits against three. Every indicator sits within a few percent: volume to entry 1.06 against 0.98 of normal, confirming-bar volume 1.19 against 1.10, premarket volume 1.04 against 0.98, one-minute RSI in the trade direction 69.9 against 67.6, daily RSI 53.6 against 54.6, VWAP distance 0.11 against 0.10 ATR.

**Misses by how far they got.** Grouping the misses by the share of the entry-to-T1 distance they covered, the groups differ in T1 distance (0.57 ATR for the trades that got under a quarter of the way, 0.43 for those that got three quarters, 0.30 for the hits) and in nothing else: volume, RSI, VWAP, gap, confirmation strength and volatility regime are flat across the groups to two decimals.

**Reach rate by quintile, with the no-memory expectation subtracted.** The spread of edge across quintiles is 16 points for T1 distance, 13 for stop width, 10 for premarket range, 8 for entry minute. Every indicator spreads 6.5 points or less, and the ones that look monotone in-sample do not out of sample: one-minute RSI runs +10.4 points across quintiles on 2017 to 2022 and −0.3 on 2023 to 2026; premarket volume +2.6 then −8.1; confirmation strength −1.5 then +8.0.

**Multivariate, walk-forward.** Trained on 2017 to 2022, scored on 2023 to 2026, predicting whether T1 is reached:

| Model | Inputs | Out-of-sample AUC |
|---|---|---|
| The no-memory formula alone | the two distances | 0.727 |
| Logistic regression | distances and entry minute | 0.747 |
| Logistic regression | distances, entry minute and all twenty indicators | 0.745 |
| Gradient boosting | distances and entry minute | 0.732 |
| Gradient boosting | everything | 0.732 |

Adding the indicators adds nothing. Permutation importance on the out-of-sample set: T1 distance 0.140, the distance ratio 0.023, and no indicator above 0.0025.

**Money.** The same test on the ratchet R: the out-of-sample top-against-bottom quintile differences that are largest (premarket VWAP distance, open-to-entry move, volatility regime) have the opposite sign in-sample, and the ones with the same sign are at most 0.2 R and small in-sample. One structural result stands: the trades the model is least sure will reach T1, the far-target decile, earn the most per trade out of sample (+0.18 R against 0.00 for the top decile), because a far target that is reached has been travelled to.

**Reading.** The cohort that misses T1 is the cohort whose T1 was far, and nothing in volume, RSI, VWAP, gap, premarket or volatility separates it further once distance is accounted for. The indicators that look promising in one period reverse in the next. This is the census result of E9 and the anatomy of section 8 confirmed at the level of the individual trade with twenty more measurements: the map tells a trader how far, and nothing measured here tells them whether.

## 10. The three questions as a correlation matrix (added 2026-11-29)

Section 9 compared hits against misses among trades already entered. The owner asked the wider question: for a side on the 09:25 map, is there any correlation between what is known then and whether the trigger prints, whether the entry confirms, and whether T1 is reached. This section answers it with one matrix over every side with a trigger, 12,649 sides on SPY, QQQ and IWM from 2017 to 2026 after excluding the 6% of sides (12% of days, one side) the open was already through. Seventeen features computed at 09:25 and nothing later: trigger distance from the 09:25 price, T1 distance from the trigger, stop distance, premarket range, overnight gap toward the side, premarket drift toward the side over the whole premarket and over its last 30 minutes, 09:25 price against premarket VWAP, premarket volume against its 20-day median, prior-day range and volume, ATR(5)/ATR(14), daily RSI(14), one-day and five-day return toward the side, position in the 20-day range, day of week. Three outcomes: printed (the trigger was touched in the session), confirmed given printed (a five-minute close beyond it before the last bar), reached T1 given entered (the structural-stop trade of E9 under the final rule). Each correlation is computed on 2017 to 2022 and separately on 2023 to 2026, so a number that holds in both is one that was not fitted. The figure is `figures/corr-three-questions.png`, the table `corr-three-questions.csv`.

**Base rates.** 66% of sides print, 90% of printed sides confirm, 30% of entered sides reach T1.

**Will the trigger print.** This is the one question with real correlations, and they hold out of sample. Trigger distance −0.26 in-sample, −0.32 out: a trigger within 0.14 ATR of the 09:25 price prints 79% of the time, one beyond 0.38 ATR prints 36%. Premarket drift toward the side +0.24 and +0.29: the side the premarket has been moving toward is the side that prints. Stop distance −0.21 and −0.25, premarket range −0.13 and −0.14, overnight gap toward the side +0.11 and +0.17, last-30-minute drift +0.14 and +0.13, price against premarket VWAP −0.15 and −0.15. Walk-forward (trained on 2017 to 2022, scored on 2023 to 2026) the logistic model reaches AUC 0.73 with geometry and the premarket indicators, 0.69 with trigger distance alone. The practical form: on the 5,809 days with both triggers and at least one print, the side the premarket drifted toward printed 79% of the time in-sample and 78% out, the other side 63% and 55%; the drift side was the only side to print on 37% and 45% of those days, the other side alone on 20% and 22%.

**Will the entry confirm, given a print.** Nothing. Every correlation is within ±0.03 in both periods and the walk-forward AUC is 0.52 to 0.54. Nine printed sides in ten confirm, and nothing known at 09:25 says which tenth will not.

**Will T1 be reached, given an entry.** T1 distance −0.32 in both periods, and nothing else above ±0.09. Premarket volume is the largest indicator at +0.09 in-sample and +0.06 out, a 27% to 34% reach rate across its quintiles, and it is the only indicator whose sign holds in both periods. Daily RSI −0.05 and −0.04, position in the 20-day range −0.04 and −0.04, the gap −0.06 and −0.06, all with the wrong-way reading that a side already extended toward is slightly less likely to reach. Walk-forward AUC: T1 distance alone 0.719, geometry 0.720, geometry and indicators 0.729, indicators alone 0.545. The side the premarket drifted toward reaches T1 at 31% when entered, the other side at 29% and 28%: the drift tells which side will print, not whether the trade works.

**Reading.** The 09:25 features predict which trigger prints, and that prediction is mostly geometry (how far the trigger is) plus the direction the premarket is already moving. They predict nothing about confirmation. They predict T1 only through the distance to T1. So the map carries information about the first question and the last, and that information is the distances it already prints; the indicators add a 0.01 of AUC on reaching T1 and nothing a trader could size on. "No memory" in this record means exactly this: once price is at the trigger, the path it took to get there (the premarket, the prior days, the volume) does not change where it goes next by any amount these 12,649 sides can detect; only the distances ahead and behind do.

**Where this could still be wrong.** The features are side-relative and linear; an interaction (drift and low volume, say) would not show in a point-biserial r, though the gradient-boosting fits of section 9 did not find one either. The outcome "printed" is partly tautological with trigger distance. The matrix is over three index ETFs; single names may differ.

## 11. What to fix, what to expect, and the experiment for each (added 2026-11-29)

Everything found in this study and the two related PRs that is wrong, missing or untested, in priority order. Each item names the fix, the expected effect once fixed, and the experiment that shows it. None of these is done; the owner decides which go first. No costs anywhere, by design.

| # | Problem (where) | Fix | Expected after the fix | Experiment that proves it |
|---|---|---|---|---|
| 1 | Replay never completes the last minute: `scripts/replay_signal_monitor.py` sets the clock to bar start, so the 15:59 bar is never a completed bar and the monitor's close-minute logic never runs in replay (#2159 round two, new on 33099493) | In the r3 spec: a bar whose minute is the session's last is complete on arrival; replay clock set to bar end | Replay and live agree on every session's last decision; the misprint fixtures of FEAT-DATA-001 can pass | `python -m scripts.replay_signal_monitor --date D` on the four flagged QQQ days and the SPY 2023-06-15 day against the live resolver's rows for the same days: identical fire and exit minutes |
| 2 | Fire-test fixtures cannot pass under the completed-bar boundary without a follower bar (#2159 round two, missed on 700c439) | Fixtures may add a follower bar; spec says so | The AST contract test and the fire tests both green on one tree | The existing `tests/gcp/test_signal_monitor*.py` fire cases plus the new boundary test, run in CI |
| 3 | `simulate_exit` in the replay harness compares high/low to the target while the live EOD resolver compares closes (`gcp/signal_monitor_eod_resolver.py:_detect_exit`, `scripts/replay_signal_monitor.py:515`) | One exit function in `lib/`, imported by both | Replay R equals live R for the same session; the +0.02 to +0.05 R gap between touch and close accounting (E5) stops appearing as a parity error | Replay October 2026 for SPY/QQQ/IWM and diff exits against `signal_alerts` rows: zero mismatches |
| 4 | Four unflagged QQQ bad prints change outcomes (E8, FEAT-DATA-001 r2) | The isolated-wick clip of `cleanbars.py` (0.3 ATR) as a flag in the misprint detector | Those four days score as the clipped series does; nothing else changes | Re-run E8 with the production flag instead of the scratch clip: same 28 affected sides, same outcome changes |
| 5 | Blank T1 cards: 30% of sides have a trigger and no spaced T1 (E12), so a confirmed trigger is not a trade | Publish the nearest ATR guide as T1 when the spacing walk leaves the card blank (E13) | More cards tradeable, hit counts up, R per trade unchanged (+0.002 against spaced in E13) | E13 re-run from inside the repo on the walk-forward split: guides-as-T1 R within 0.01 of spaced in both periods |
| 6 | Walk-forward and the PM 50% tracker exist only in the scratch harness | Port `exp3.py`, `agg3.py`, `legs.py`, `pm50.py` into `scripts/analysis/` as a CHANGE under FEAT-STRAT-001 with the production builder as the only level source | Every number in this record reproducible by one command on any date range | Reproduce sections 3 to 10 from the repo copy and diff the tables: equal |
| 7 | The card shows one hit rate per rung in no form; the trader cannot see the 60% / 10% reach spread by T1 distance (section 8) | Print the reach rate for the T1 distance bucket on the card (under 0.30 ATR, 0.30 to 0.60, over 0.60) | A trader reading the card knows the base rate before entry | Playwright screenshot of the card on an under-0.30 and an over-0.60 day; the rates match `miss_anatomy.csv` buckets |
| 8 | Session 50% levels drawn as rungs cost money (E14, −60% of R) but raise hit counts; the card does not draw them | Draw them as reference lines, never as rungs | No change to R; a trader can see the magenta lines the Pine script shows | Chart screenshot against `hitrate-*.png` |
| 9 | Monitor fires on the wick touch; the study's confirmed entry with the day-type filter is better in every period (E2, E4) | A confirmed-close entry and the filter as a monitor strategy variant, behind a flag | Fewer trades, higher R per trade, same R per day as the study shows | Replay 2022 to 2026 with the flag on and off and compare to E4's table |
| 10 | PM 50% cluster mornings are the one directional signal (E15, z 3.9 out of sample) and nothing watches them | A tracker that marks a PM 50% level within 0.10 ATR of another level and logs the first touch before 11:00 | A log of such mornings and their continuation, scored live, no trading change | Walk-forward from the repo copy (item 6) reproduces +8.2 / +15.9 points; then the live log compared to it monthly |
| 11 | Open issues #815 and #915 on exit accounting are still open | Close against the matched comparison of section 7 or re-cut | Their claims either confirmed or retired with the ledger in this record | Each issue's example recomputed by the repo harness |

Items 1 to 4 are correctness, and until they land the replay cannot be the arbiter of anything in items 5 to 10. Items 5, 7 and 8 are card changes that cost nothing in R by the evidence here. Item 6 is the precondition for every experiment above being rerunnable. Items 9 and 10 are the only trading-rule changes the study supports, and both are gated on item 6 so the walk-forward that justified them runs from the repo, not from scratch files.

## Correction and addendum, 2026-11-30 (appended; nothing above is rewritten)

Codex's review of sections 10 and 11 on #2158 (four findings on 2fdddb14, all verified, classified on their threads and resolved without a push under the review cap) and the owner's reconciliation of the bucket counts found the following errors in this record. Each is stated here against the line it corrects; the original text stands as the dated record of what was claimed.

1. **Section 11, item 5 (blank cards).** "+0.002 R against spaced" misreads E13: +0.002 R is the mean R of the 819 blank-card trades filled with the ATR guide ladder, on their own, not a difference against the spaced ladder. Adding them to the 4,128-trade cohort at +0.064 R lowers the pooled R per trade. E13's recommendation that blank cards stay unscored stands; a guide published on a blank card is labelled as a guide, and the structural T1 stays blank (program plan, #2160).
2. **Section 8 and section 11, item 7 (the reach rate by distance).** Section 8's 60% / 10% buckets were measured from the entry price to T1, a distance the card does not know at 09:25. On the same 4,128 trades, by the trigger-to-T1 distance the card does print: 63% under 0.30 ATR (n=540), 44% between (2,152), 15% over 0.60 (1,436), in every period (65/44/15 for 2017-2021, 59/43/14 for 2022-2025, 65/46/19 for 2026), conditional on entering. By entry-to-T1 distance the same trades give 60% (1,167) / 36% (1,741) / 11% (1,175); the remaining 45 filled at or beyond T1 on the confirming bar and count as hits. A 55% / 37% / 12% table posted on the review thread on 2026-11-29 was computed over 6,865 entered sides without the day-type filter and is withdrawn.
3. **Section 11, item 3 (replay exit parity).** `scripts/replay_signal_monitor.py` defines `simulate_exit` and never calls it; `main` captures fires through `make_capturing_fire_alert` and registers no positions, so the replay produces no exits at all. The prerequisite is an exit-producing replay path, not a shared exit function alone (program plan, item 1b).
4. **Section 11, item 9 (the monitor baseline).** The production monitor does not fire on a wick touch: `evaluate_ticker` runs the mean-reversion and momentum strategies with their RSI gates. The wick-touch entry is this record's E2 baseline and the playbook resolver's fill rule. A matched replay of the monitor's actual fires against the confirmed-close entry has not been run; item 9's expected effect is unmeasured (program plan, E-A).
5. **Section 10, the open-through exclusion.** 6% of sides, 12% of days, were excluded; the sentence said 12% of sides before f5f6c0f4 was corrected in 2fdddb14.

**Addendum: the same trade measured ten minutes after entry.** The owner's separate 2026 replay found the momentum readings more informative ten minutes after entry than at entry. Rerun on this record's 4,128 trades (`ten-minute-study-2026-11-30.txt` beside this file): 3,799 were still open ten minutes after the fill (241 had reached T1, 88 had stopped). Correlation with the eventual T1 hit, 2023 to 2026, at entry and ten minutes later: distance left to T1 −0.32 and −0.40; EMA 9 minus EMA 20 +0.05 and +0.26; one-minute RSI(14) +0.06 and +0.26; distance from VWAP +0.03 and +0.19; five-minute relative volume +0.03 and +0.06. Walk-forward (train 2017 to 2022, test 2023 to 2026, 1,551 trades): the updated geometry alone (distance left, move since entry, last five minutes, risk, entry minute) scores AUC 0.780; adding the four indicators 0.782, a gain of +0.002 with bootstrap interval −0.004 to +0.007; the indicators alone 0.669. A warning exit (out at the next open when the EMA spread and RSI both oppose the trade at ten minutes, else hold to T1, stop or close) marks trades that reach T1 17% of the time against 35% unwarned, but earns +0.003 R per trade over all years (standard error 0.005), +0.005 out of sample, +0.019 in 2026 on 36 warnings; IWM +0.013, QQQ +0.001, SPY −0.007. Reading: ten minutes in, the momentum readings restate the trade's own progress; the halved reach rate on warned trades is worth showing, and the money says hold the original stop and target. The owner's 91-trade holdout (AUC 0.761 to 0.780, +0.0075 R, 2 of 8 against 33 of 83) is the same result at a smaller size.

**Addendum: IWM 2026-11-17, the blank-card example.** Verified on the stored bars: CALL trigger 272.94 touched 09:46; PUT trigger 270.74 touched 10:36; first five-minute close below it ends 10:39; fill at the 10:40 open, 270.64; stop 271.97 (risk 1.33 from the fill, 1.23 from the trigger); structural T1 blank; prior-month low 269.875 touched 10:42; ATR guide 268.28 touched 10:51. Under this record's day-type filter the PUT is skipped because the CALL printed first. The published thirds plan did score the day (+1.398 R in the owner's reconstruction, holding three unassigned legs to the close); what is missing is the record of which rungs it reached.

**Addendum: the QQQ prints (E6, FEAT-DATA-001).** All four bars the misprint spec named as unflagged are bad on an independent feed, and the two-month sample holds ten, six of them unflagged, with one genuine 20-point wick the rule flags: TeneikaAskew/stocks#2164.

## Addendum, 2026-11-30: the rules re-run as production scores them (appended; nothing above is rewritten)

The study's maps and rules were written into the repository as one maps command, one trades command and versioned rule functions (specs #2162 and #2163). The figures below were measured on 2026-11-30 with that implementation, run over this record's pinned bars, before it is pushed; the implementation PRs reproduce them in their bodies from the code that merges.

**The maps.** The maps command rebuilds this record's 09:25 maps through the production calibrator, premarket snapshot and level builder with no differing ticker-day for any of the three tickers: 4,583, 4,571 and 4,285 sides with a trigger (IWM, QQQ, SPY), as in the census. It writes 444 days the census lacks. Neither group produces a trade:

- 231 sessions whose stored bars fail the basis check (`session_bars_unavailable`);
- 213 sessions that follow one of them (`stale_daily`, production's own freshness rule).

**The trades.** The rules reproduce 3,543 of this record's 4,128 trades exactly. Re-running the rules with the deviations below reproduces each of the other 586 rows: one cause explains 579 of them and two together explain 7.

| What this record's simulator did | Rows |
|---|---|
| Entered sessions that opened at or beyond the trigger; production's resolver never enters them | 536 |
| Clipped bad prints that the stored bars keep | 35 |
| Read bars after a half day's 13:00 close | 15 |
| Floored the structural stop at 0.10 ATR from the fill | 6 |
| Counted the entry minute in bars (SPY 2020-03-09, the market-wide halt) | 1 |

**Under production's rules on the stored bars** there are 3,592 trades and T1 is reached on 34.7% of them (this record: 36.1%). Mean R per trade, standard error in brackets:

| | 2017-2021 | 2022-2025 | 2026 | All |
|---|---|---|---|---|
| Trades | 1,634 | 1,599 | 359 | 3,592 |
| Ratchet | +0.034 (0.030) | +0.058 (0.030) | +0.072 (0.063) | +0.048 (0.020) |
| Hold | +0.051 (0.032) | +0.067 (0.031) | +0.101 (0.066) | +0.063 (0.021) |
| T1 or loss | +0.000 (0.026) | +0.039 (0.026) | +0.014 (0.049) | +0.019 (0.017) |
| This record, ratchet | +0.025 | +0.096 | +0.118 | +0.064 |

The card-time T1 reach rates by trigger-to-T1 distance, conditional on entering, become:

| Trigger-to-T1 distance | Trades | Reached T1 | Same bucket in the correction above |
|---|---|---|---|
| Under 0.30 ATR | 467 | 62% | 63% |
| 0.30 to 0.60 ATR | 1,877 | 42% | 44% |
| Over 0.60 ATR | 1,248 | 14% | 15% |

**What this changes in section 4.** Finding 1 holds in sign: the final rule is positive in every period under production's rules, and over the ten years together the ratchet is about 2.4 standard errors above zero. Its size and its timing change:

- per trade, the 2022-2025 ratchet is +0.058 rather than +0.096;
- no single period's ratchet is two standard errors from zero;
- the gap between 2017-2021 and the years from 2022 is within noise.

Most of this record's later-period edge was the opened-through sessions, which production excludes. As this record's simulator scored them:

| Opened-through sessions | 2017-2021 | 2022-2025 | 2026 |
|---|---|---|---|
| Trades | 324 | 183 | 29 |
| Ratchet | −0.043 | +0.329 | +0.528 |

Whether production should enter a session that opens beyond its trigger is an experiment for the program plan (#2160), with its decision rule frozen before the run. Nothing in this addendum changes a rule.

**Clean bars.** The figures above use the stored highs and lows. A scratch estimate on clipped bars gave a ratchet of +0.038, +0.073 and +0.085 for the three periods. The repository's clean-bar run follows once the misprint-aware consumers helper (#2161) is on main.

That helper's rule, over the pinned 2015-2026 bars of the three tickers:

- flags 459 regular-session bar-sides: 454 wicks, 3 open prints and 2 close prints;
- agrees with the nightly flag table's rule on 420 of them and differs on 68;
- places 51 of the 68 differences on 2025-04-23, a feed defect in which SPY's and IWM's stored highs sat near the morning's price for hours.

## Addendum, 2026-12-10: the Phase 2 experiments rerun from repository commands (appended; nothing above is rewritten)

Everything above this addendum was produced by a scratch harness that is archived and not to be run. This addendum reports the same experiments rerun from commands that are on `main` and can be run again by anyone: `python -m scripts.analysis.level_study.trades`, `aggregate`, `ten_minute` and `clusters` ([#2227](https://github.com/TeneikaAskew/stocks/pull/2227), merged as `9c88b6664`; [#2228](https://github.com/TeneikaAskew/stocks/pull/2228), merged as `83cc06653`). Each experiment ran under a decision rule that its spec froze before the command existed (`docs/superpowers/specs/2026-12-02-feat-strat-001-level-study-variants.md` and `...-trackers.md`). The full tables, input hashes and commands are in the two pull request descriptions; this addendum gives the outcomes and says where they differ from the text above. Figures are price on the chart only: no cost, fee or slippage is modelled.

**Inputs.** Two sets, both named in the pull requests by sha256.

- The #2180 pin: 1-minute bars 2017-01 to 2026-11 (357 monthly files) and this record's census maps (7,008 ticker-days, 14,016 side-rows), sessions through 2026-11-18.
- The 12-08 export: the production bar export downloaded 2026-12-08 and the maps the repository's own `maps` command builds from it, sessions through 2026-12-07.

Bars are read through `lib.bar_prints.touch_extremes` (rule touch-extremes-v1), which sets aside single prints the tape does not confirm. "Clean" below means that reading and "raw" means the stored highs and lows as they are.

### Clean bars against raw bars

Production rules (confirmed close, day-type filter, structural stop), census maps. Mean ratchet R per traded side, standard error in brackets.

| Run | Traded sides | T1 reach | 2017-2022 | 2023-2025 | 2026 |
|---|---|---|---|---|---|
| Raw bars | 3,592 | 34.7% | +0.041 (0.027) | +0.054 (0.034) | +0.072 (0.063) |
| Clean bars | 3,591 | 34.7% | +0.044 (0.027) | +0.074 (0.034) | +0.085 (0.064) |

The misprint rule changes 39 of 14,016 side-rows: one side stops being traded (SPY 2019-06-20 PUT), no entry or fill moves, and 34 sides traded under both readings differ in an exit, an R or a filter input, on 26 of them in R (the ratchet R is higher on clean bars on 24 of the 25 rows where it differs). The means move by less than one standard error in every period. The findings above do not depend on bad prints.

### Card rates: T1 reach by the distance from trigger to T1 (program experiment E-D)

Clean bars, census maps, production rules.

| Trigger to T1, in ATR | 2017-2022 | 2023-2025 | 2026 | All years |
|---|---|---|---|---|
| under 0.30 | 63.7% (177 of 278) | 58.9% (83 of 141) | 60.4% (29 of 48) | 61.9% (289 of 467) |
| 0.30 to 0.60 | 41.3% (454 of 1,098) | 41.8% (252 of 603) | 44.6% (78 of 175) | 41.8% (784 of 1,876) |
| over 0.60 | 12.8% (90 of 701) | 14.6% (60 of 411) | 17.6% (24 of 136) | 13.9% (174 of 1,248) |

**Frozen rule: met.** The buckets keep their order in all three periods, and each later rate is within the rule's tolerance of its 2017-2022 rate. A card may print these odds beside T1.

### Sessions that open through the trigger

The production entry skips a side whose session opens beyond its trigger. The variant `confirmed-close-any-open-v1` trades it. The opened-through sides alone, clean bars:

| Exit rule | 2017-2022 | 2023-2025 | 2026 |
|---|---|---|---|
| T1 or loss | -0.008 (0.044), n 373 | +0.203 (0.092), n 134 | +0.350 (0.171), n 29 |
| Ratchet | +0.013 (0.051), n 373 | +0.309 (0.120), n 134 | +0.528 (0.228), n 29 |
| Hold | +0.039 (0.056), n 373 | +0.323 (0.124), n 134 | +0.619 (0.224), n 29 |

**Frozen rule: met, on a thin first period.** The rule asks for the cohort to be above zero in both scoring periods with at least 100 trades in 2023-2025 and R per day at or above the baseline's, and it is. The 2017-2022 mean is a quarter of a standard error above zero under the ratchet and below zero under T1 or loss, so the case rests on 2023 onward. The spec expected "not a candidate" here. It goes to the owner as a proposal for a flagged resolver change; nothing in production was changed.

### ATR guides on a blank card (program experiment E-E)

A side whose map has no structural target ("blank card") is skipped by production. The ladder `guides-on-blank-v1` gives it the ATR guides as rungs. The blank-card sides alone:

| Exit rule | 2017-2022 | 2023-2025 | 2026 |
|---|---|---|---|
| T1 or loss | -0.035 (0.049), n 383 | +0.086 (0.065), n 245 | +0.126 (0.099), n 72 |
| Ratchet | -0.007 (0.056), n 383 | +0.111 (0.071), n 245 | +0.077 (0.108), n 72 |
| Hold | -0.016 (0.061), n 383 | +0.050 (0.074), n 245 | +0.027 (0.112), n 72 |

**Frozen rule: not met.** Pooled R per day falls below the baseline's in 2017-2022. Blank cards stay untraded. The first guide was reached on 38.9%, 46.9% and 47.2% of those sides in the three periods, which a card may state as a rate without making the side a trade.

### The ten-minute read (program experiment E-B; section 9 and `ten-minute-study-2026-11-30.txt` above)

The command reads each production-rule trade at its fill bar and ten bars later. Clean ledger, #2180 pin: 3,591 trades, 243 resolved inside ten minutes, 3,348 still open.

- Walk-forward (trained 2017-2022, scored 2023-2026): geometry at entry AUC 0.710; geometry at ten minutes 0.782; geometry and indicators at ten minutes 0.785. The gain from the indicators is +0.003 with a 95% bootstrap interval of -0.002 to +0.008, which includes zero. What improves the forecast at ten minutes is where price is, as the record found.
- The warning rule (EMA9 below EMA20 and RSI below 50 at the ten-minute bar): exiting on it changes the mean by +0.004 R (standard error 0.005) over all years. It is not an exit rule and none was built.
- Warned trades reach T1 less often than unwarned ones in every period: 17.1% against 34.9% (2017-2022), 10.0% against 34.2% (2023-2025), 12.1% against 36.0% (2026), with 120 and 33 warned trades in the two later periods.

**Frozen rule: met.** A status line may quote the warned and unwarned T1 reach rates. It may not tell the trader to exit.

**Where this differs from the text above.** The record's ten-minute file counts 4,128 trades. 537 of them are trades the production rules do not take (536 opened-through sessions and one side the day-type filter refuses). On the 3,591 trades both hold, the entry minute is the same on every row and the same 243 resolve inside ten minutes. The record's conclusions hold; its counts are for a wider trade set than production trades.

### The prior-month 50% cluster (program experiment E-C; E14 and E15 above)

Morning touches (before 11:00 ET) of the cluster that holds the prior month's midpoint, clean bars. Each cell: entries at mean R (standard error), z.

| | Census maps, touch fill | Census maps, next-open fill | The repository's maps, touch fill | The repository's maps, next-open fill |
|---|---|---|---|---|
| 2017-2022 | 210 at +0.218 R (0.084), z +2.61 | 210 at +0.170 R (0.083), z +2.04 | 191 at +0.240 R (0.089), z +2.69 | 191 at +0.183 R (0.087), z +2.10 |
| 2023-2026 | 151 at +0.396 R (0.102), z +3.89 | 151 at +0.388 R (0.106), z +3.65 | 169 at +0.297 R (0.097), z +3.05 | 166 at +0.324 R (0.102), z +3.17 |
| 2026 alone | 67 at +0.259 R (0.157), z +1.65 | 67 at +0.298 R (0.168), z +1.77 | 75 at +0.188 R (0.149), z +1.26 | 74 at +0.234 R (0.160), z +1.46 |
| Other clusters, 2023-2026 | 4,365 at +0.005 R (0.018) | 4,329 at +0.007 R (0.019) | 3,890 at +0.011 R (0.019) | 3,858 at +0.009 R (0.020) |

**Frozen rule: met** on every input set and under both fills, on raw bars too. Filling at the next bar's open instead of at the touch does not remove the result.

**Where this differs from the text above.**

1. On the census maps the command reproduces E15 exactly in 2023-2026: the same 151 touches with the same outcome on all 151, +0.396 R.
2. On the repository's own maps the figure is 169 at +0.297 R. The cause is measured, not inferred: the census carried 17 level names under `extra`, and the `maps` command on `main` writes none of them. Twelve are absent from its ledger altogether (the current week, month, quarter and year highs and lows, the current quarter and year opens, and the prior quarter and year opens). Emptying `extra` in the census and rerunning gives 169 at +0.297 R, z 3.05, the repository's figure to every digit. A tracker built on `main` today would see the smaller level set and should be expected to earn the lower figure. Adding the twelve levels to the `maps` command is separate work with its own spec.
3. On the repository's maps, 279 sessions between 2017-01-03 and 2017-06-09 are not walked, because the map marks their ATR guides unavailable (`insufficient_history`). They are counted as `guides_unavailable` and hold no entries. The census carries no such status, so nothing is excluded there.
4. Not examined: in 2017-2022 on the census maps, four touches that are only in the record and two only in the command; and the control's 2023-2026 points, which read -0.8 here against -0.7 in the record.

### What has not been rerun

Program experiments E-A (the monitor's exits in a common unit) and E-F need a replay of the signal monitor that produces exits. That code is [#2230](https://github.com/TeneikaAskew/stocks/pull/2230) and it has to be merged and deployed before either can run through the production replay path. Nothing about them is claimed here.

## Addendum, 2026-12-12: the trigger, re-entry and ladder variants rerun under production's rules (appended; nothing above is rewritten)

The 2026-12-10 addendum left three of this record's experiments unrun from repository commands: the alternative triggers (E3), re-entry after a stop (E8) and the denser ladders (E13). This addendum reports them rerun from commands on `main` ([#2239](https://github.com/TeneikaAskew/stocks/pull/2239), merged as `31fd09363`), under a decision rule frozen before the code existed (`docs/superpowers/specs/2026-12-12-feat-strat-001-level-study-reruns.md`, Design 5). The trades command gained `--trigger`, `--levels`, `--reentry` and five ladders; `aggregate --compare BASELINE` writes one `comparison.json` per comparison with the outcome `candidate`, `not a candidate` or `not evaluable`. The full tables, input hashes, commands and the ten `comparison.json` files are in the pull request's description and its first four comments; this addendum gives the outcomes and says where they differ from the text above. Figures are price on the chart only: no cost, fee or slippage is modelled.

**What changed from the record's versions of these experiments.** Each variant is scored the way production trades: the confirmed-close entry (a session that opens through its trigger is not traded), the day-type filter, clean bars (`touch-extremes-v1`), and the same stop as the baseline it is compared with. The record scored them on a wider trade set (any-open entry, raw bars). One thing changes at a time against a clean baseline under the same stop.

**Inputs.** The decision set is the 12-08 export of the 2026-12-10 addendum: the production bar export downloaded 2026-12-08 (432 monthly files) and the maps the repository's own `maps` command builds from it, 14,976 side-rows, sessions through 2026-12-07. The reconciliation set is the #2180 pin.

**The frozen rule, in short.** A variant is a `candidate` only if all five hold: its ratchet R per day is above the baseline's and its R per trade is at or above the baseline's in each of 2017-2022 (condition 1), 2023-2025 (condition 2) and 2026 (condition 3); the per-date difference from 2023 is at least 2.58 standard errors above zero (condition 4); and R per day in ATR is above the baseline's in every period (condition 5). A variant with fewer than 100, 100 and 30 traded rows in the three periods (second attempts, for the re-entry comparisons) is `not evaluable`.

### The two clean baselines

Ratchet R per trade (standard error), then ratchet R per day.

| Baseline | 2017-2022 | 2023-2025 | 2026 |
|---|---|---|---|
| Structural stop (2,077 / 1,155 / 377 trades) | +0.044 (0.027), +0.0221 per day | +0.074 (0.034), +0.0386 per day | +0.087 (0.062), +0.0467 per day |
| Five-minute stop (same trades) | +0.115 (0.046), +0.0579 per day | -0.023 (0.060), -0.0119 per day | +0.164 (0.125), +0.0879 per day |

Both baselines equal the ledgers the commands on `main` already wrote, on every column: the new options change nothing when they are not used.

### The ten comparisons

| # | Variant (one change against its baseline) | Outcome | Conditions 1 to 5 | Per-date difference from 2023: mean against the mean needed |
|---|---|---|---|---|
| 1 | Trigger: the nearest level of any kind, full ladder | **not a candidate** | none met | -0.0613 against +0.1368 |
| 2 | Trigger: the nearest level at least a floor away, full ladder | **not a candidate** | none met | -0.0786 against +0.1318 |
| 3 | Trigger: the nearest structural level, full ladder | **not a candidate** | none met | -0.1010 against +0.1449 |
| 4 | Ladder: every level beyond the trigger (full) | **not a candidate** | none met | -0.0384 against +0.1089 |
| 5 | Ladder: nearest level first | **not a candidate** | 1 and 3 met | -0.0517 against +0.0923 |
| 6 | Ladder: the brief's targets plus ATR guides | **not a candidate** | 3 met | -0.0004 against +0.0375 |
| 7 | Ladder: the brief's targets plus range midpoints | **not a candidate** | 3 met | -0.0132 against +0.0659 |
| 8 | Ladder: the builder's targets without spacing | **not a candidate** | 1 met | -0.0424 against +0.0881 |
| 9 | Re-entry after a stop, structural stop | **not evaluable** | 1, 2, 3 and 5 met | +0.0130 against +0.0221 |
| 10 | Re-entry after a stop, five-minute stop | **not a candidate** | 2 and 5 met | +0.0985 against +0.1191 |

**No candidate.** Nothing here proposes a change to production's trigger, ladder or entry count.

- **Triggers (E3).** All three nearest-level triggers trade a nearer level, reach their first rung far more often (0.81, 0.80 and 0.85 of trades against 0.35 for the brief's trigger) and earn less per day in every period. Reaching a nearer first rung more often is not the same as earning more.
- **Ladders (E13).** No denser ladder beats the brief's spaced targets. Adding ATR guides to the brief's targets is the closest to neutral (a per-date difference of -0.0004 R). The record's finding that the published ladder is as good as any denser one holds under production's rules.
- **Re-entry (E8).** Under the structural stop the second attempts are positive in all three periods (+0.467, +0.358 and +0.345 R per trade) but there are only 36, 26 and 10 of them against the 100, 100 and 30 the rule requires, so the comparison is `not evaluable`: 1,370 first attempts met the gate and 72 second attempts were written (859 never crossed again, 321 crossed too late). Under the five-minute stop there are 829 second attempts and the comparison fails condition 1 (2017-2022) and condition 3 (2026), with the per-date difference at +0.0985 against the +0.1191 needed.

### Where this differs from the text above

1. **E3, E8 and E13 were scored on a wider trade set.** The record's figures include sessions that open through the trigger and raw bar prints. The outcomes above are for the trades production takes.
2. **A defect in the record's ladder script (E13).** The script built the guide and midpoint ladders of every row from the PUT side's trigger, so on a CALL row a guide or midpoint lying between the two triggers became a rung below the CALL's own trigger. It touches CALL rows of the two "plus" ladders only: 68 of the record's 4,128 rows for the guides ladder and 1,971 for the midpoints ladder. The repository's rule was not changed to match it. Mean ratchet R over the record's 4,128 sides under the record's own settings: plus-guides +0.0618 in the record against +0.0516 under the repository's rule, plus-mids +0.0274 against +0.0460, nearest-first +0.0411 against +0.0372.
3. **The record's rows reconcile.** Under the record's settings and the #2180 pin, every row of E3 (54,724 trigger, stop and rung-count comparisons, all equal), E13 (4,128 trades under each of three ladders) and E8 (105 of 108 second attempts equal, 3 on a flagged bar) is either reproduced or carries a named cause; none is unexplained (`tests/scripts/test_level_study_trades.py::test_variants_reconcile_with_record`).

### What has not been rerun

- E11 and E12: no saved definition of either exists, so neither can be rebuilt as a named rule. The spec leaves them out for that reason.
- Program experiments E-A and E-F have not been run: they need the signal monitor's replay from [#2230](https://github.com/TeneikaAskew/stocks/pull/2230) (merged) to produce exits. Nothing about them is claimed here.
- The repository's `maps` command still writes none of the twelve `extra` level names (2026-12-10 addendum, point 2), so `--levels map-and-extra` can read the census maps only; the nearest-level triggers and the full ladder above read the levels the repository's maps carry.
