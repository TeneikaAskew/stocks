# A fairer yardstick: the second experiment round (2026-12-13)

SPIKE under FEAT-STRAT-001. Analysis only: no production change, no job run, no database write. No
costs anywhere: R is price movement on the chart in stop distances.

The rules were frozen and pushed before anything ran (`2026-12-13-fairer-yardstick/prereg.md`, commits
`a72c905e5` and `95bca9ec8`). The full 38-row table is `2026-12-13-fairer-yardstick/results/results.md`
and every number is in `results/results.json`.

## The answer in four lines

1. **Nothing is KEPT.** Of 38 judged tests none survives the Holm correction the round was asked to apply.
2. **Three are CANDIDATES** (pass at 1.96 standard errors, in every test block, fail Holm): the
   prior-month 50% cluster as an added morning entry (two fills of one rule) and dropping IWM.
3. **The ratchet exit and the brief's structural stop stand.** Compared on the same trades, no exit and no
   stop beats them, and the exits that book profit early are measurably worse.
4. **Strat patterns on 5, 15 and 60 minute bars at the brief's levels do not beat the confirmed-close
   entry**, with or without intraday continuity.

## What was different from round one

| Round one's weakness (audit) | This round |
|---|---|
| 2.58 standard errors and every block: a real +0.10 R per trade was caught 43% of the time | 1.96 standard errors, 2 of 3 blocks; exits and stops paired on the same trades |
| Filters judged by the day total | Filters judged kept trades against dropped trades, R per trade |
| A different stop with no ATR check | Every changed stop must also win in ATR units |
| Variants with 0 to 49 test trades | Under 100 test trades gets no verdict (none fell under it) |

Same data and R rules as round one: the 2026-12-08 bar export, the same 09:25 maps, the same baseline
ledger (3,609 trades), the same five blocks of 499 session dates. Fitting blocks P1 and P2 (2017-01-04
to 2020-12-18), test blocks P3 to P5 (2020-12-21 to 2026-12-07, 1,497 dates, 2,374 baseline trades).
The baseline on the test blocks: **+0.107 R per day, +0.068 R per trade**.

## The table

"Per day" is the difference from the baseline per date; "per trade" is the difference in R per trade. For
a filter, per trade is kept less dropped and per day is what removing the dropped trades adds to the day.
z in brackets. Deciding metric: per day for exits, stops and entries; per trade for filters.

| Experiment | Rule | R per day | R per trade | Verdict |
|---|---|---|---|---|
| **Exits, same trades** | | | | |
| A1 Hold to the close | Paired, 1.96 SE, 2 of 3 blocks, Holm | +0.016 (1.20) | +0.010 (1.20) | Rejected |
| A2 Out at T1 or the stop | same | -0.054 (-2.50) | -0.034 (-2.50) | Rejected |
| A3 Half off at T1, half under the ratchet | same | -0.027 (-2.50) | -0.017 (-2.50) | Rejected |
| A4 Half off at T1, half held at breakeven | same | -0.027 (-2.48) | -0.017 (-2.48) | Rejected |
| A5 Thirds at T1 and T2, last third ratchet | same | -0.017 (-1.95) | -0.011 (-1.95) | Rejected |
| A6 ATR trail (1.00 ATR, chosen on P1 and P2) | same | +0.012 (0.91) | +0.008 (0.91) | Rejected |
| A7 Out on the opposite side's confirmed close | same | 0 | 0 | Rejected: never fires |
| A8 E11: five-minute close back through the trigger | same | -0.052 (-1.67) | -0.033 (-1.67) | Rejected |
| A9 E11: out at 12:00 if T1 untouched | same | -0.049 (-2.03) | -0.031 (-2.03) | Rejected |
| A10 E11: nearest level as the first rung | same | -0.025 (-1.06) | -0.016 (-1.06) | Rejected |
| A11 E11: a third off at the nearest level | same | -0.021 (-1.89) | -0.013 (-1.90) | Rejected |
| **Stops, same entries** | | | | |
| B1 ATR-multiple stop (0.75 ATR chosen) | Paired, plus the ATR check | -0.079 (-2.73) | -0.050 (-2.74) | Rejected, ATR check fails |
| B2 Five-minute stop | same | +0.019 (0.33) | +0.012 (0.33) | Rejected, ATR check fails |
| B3 Time stop, T1 untouched (60 min chosen) | Paired | -0.037 (-1.19) | -0.023 (-1.19) | Rejected |
| B4 Time stop, behind the fill (30 min chosen) | Paired | -0.012 (-0.64) | -0.008 (-0.64) | Rejected |
| **Prior-month 50% cluster, added entry** | | | | |
| C1 Touch fill, 250 entries | Added R per date above zero, 1.96 SE, 2 of 3 blocks, ATR check, Holm | +0.045 (3.08) | +0.272 a trade (3.10) | **Candidate** |
| C2 Next-open fill, 247 entries | same | +0.043 (2.93) | +0.261 a trade (2.94) | **Candidate** |
| **Strat patterns, intraday bars** | | | | |
| D-T at the trigger, brief plan: 5 / 15 / 60 min | Against the baseline per date | -0.023 / -0.088 / -0.093 | -0.015 / -0.043 / -0.016 | Rejected (all three) |
| D-T with intraday continuity: 5 / 15 / 60 min | same | -0.036 / -0.080 / -0.094 | -0.011 / -0.026 / -0.016 | Rejected (all three) |
| D-L at any brief level, setup-bar stop: 5 / 15 / 60 min | same, plus the ATR check | -0.081 / +0.010 / -0.088 | -0.063 / -0.044 / -0.060 | Rejected (all three) |
| D-L with intraday continuity: 5 / 15 / 60 min | same | -0.151 / +0.017 / -0.107 | -0.077 / -0.039 / -0.068 | Rejected (all three) |
| **Filters, kept against dropped** | | | | |
| E1 Drop IWM | Kept less dropped per trade, 1.96 SE, 2 of 3 blocks, Holm | +0.003 (0.12) | +0.112 (2.39) | **Candidate** |
| E2a With the gap, any size | same | -0.034 (-1.27) | +0.017 (0.28) | Rejected |
| E2b With the gap, at least 0.156 ATR | same | -0.032 (-0.91) | +0.072 (1.21) | Rejected |
| E3a Prior day's bar agrees | same | -0.097 (-2.60) | -0.094 (-1.53) | Rejected |
| E3b Prior day's bar, fitted classes | same | -0.077 (-2.36) | -0.068 (-1.18) | Rejected |
| E4 Stop width (wide only, fitted) | same, plus the ATR check | -0.103 (-2.50) | -0.102 (-1.93) | Rejected |
| E5a Premarket volume (high only, fitted) | same | -0.104 (-2.55) | -0.087 (-1.50) | Rejected |
| E5b Volume into the entry (skip low, fitted) | same | -0.023 (-0.99) | +0.013 (0.20) | Rejected |
| **Two-factor combinations** | | | | |
| F1 Fitted pair: not IWM and high premarket volume | Kept less dropped per trade, Holm | -0.108 (-2.52) | -0.086 (-1.40) | Rejected |
| F2 Pairs of survivors | needs two survivors | | | Not run: one survivor (E1) |

## Reading the results

### Exits: the ratchet stands, and this time the test could tell

Paired on the same 2,374 trades the standard error of an exit's difference is 0.009 to 0.031 R per day,
against a baseline of 0.107. These tests would catch a true difference of 0.024 to 0.088 R per day four
times in five, so a rejection here means "no edge of that size", not "could not tell".

- **Hold to the close against the ratchet** is the closest call: +0.010 R per trade (0.078 against
  0.068), better in P3 and P5 and worse in P4, 1.2 standard errors. The ratchet changes the outcome of
  330 of the 2,374 trades. On this evidence the two are the same; nothing says switch.
- **Booking early costs money.** T1-or-loss halves R per trade (0.034 against 0.068). Half at T1 loses
  0.017 R per trade, thirds lose 0.011. All three are about 2.5 standard errors below the ratchet.
- **E11's loss rules all lose**, as the record found on its own trade set: the close back through the
  trigger -0.033 R per trade, the noon exit -0.031, the nearest level as a first rung -0.016, a third
  off at the nearest level -0.013.
- **The ATR trail** improves with a wider trail and at 1.00 ATR is level with hold: +0.008 R per trade.
- **The opposite signal never fires.** On all 3,609 baseline trades the structural stop sits at or inside
  the opposite side's trigger (exactly on it for 1,550 of them), so price reaches the stop before it can
  close beyond the opposite trigger. As an exit it is the baseline.

### Stops: tighter stops raise R and lose in ATR

A stop 0.15 ATR from the fill lifts R per trade from 0.068 to 0.113, which looks like a win. In ATR
units it is a loss (-0.007 ATR per date, z -0.57): the R figure rose because the denominator shrank.
Every ATR multiple from 0.15 to 1.00 is at or below the structural stop in ATR units, and 0.35 to 1.00
are 1.5 to 3.3 standard errors below it. The five-minute stop is +0.012 R per trade and -0.021 ATR per
date (z -1.84). Time stops do not help: out after N minutes with T1 untouched loses at every N
(-0.037 to -0.098 R per day), and out after N minutes when behind the fill is within one standard
error of zero at 15, 30 and 60 minutes (+0.011, -0.012, -0.001) and worse at 90 and 120. The brief's
structural stop is the best stop tested.

### The prior-month 50% cluster: the strongest result, still a candidate

Touches before 11:00 ET of a cluster holding the prior month's midpoint, run by the repository's own
`clusters` command: 250 entries in the test blocks at **+0.272 R per trade**, positive in all three
blocks (+0.193, +0.356, +0.279), adding **+0.045 R per day** to a baseline of +0.107. The next-open fill
gives 247 entries at +0.261. Both pass the ATR check (z 3.4 and 3.2). The control, every other cluster
in the morning, is +0.018 R per trade on 5,898 entries (z 1.09).

Why it is not KEPT: with 38 tests Holm asks the best one for a p-value under 0.00066 (about 3.2
standard errors) and this one is at 0.0010 (3.08). And the rule was found on all ten years on
2026-11-29, so P3 to P5 is not untouched by that search. Since the rule was written down on 2026-12-02
there has been no qualifying morning in the data (through 2026-12-07). The nightly forward table already
tracks it.

### Strat patterns on intraday bars: no better than the confirmed close

- **At the trigger with the brief's stop and targets (D-T).** On 5 minute bars it is nearly the same
  trade as the baseline: 2,409 test trades, +0.052 R per trade against +0.068, T1 reach 29%. On 15 and
  60 minute bars it trades less (1,198 and 425) for less R per day. Continuity changes nothing: +0.057,
  +0.041, +0.052 R per trade.
- **At any brief level with the setup bar's stop (D-L).** Many more trades (3,500 to 8,000), a tight stop
  (0.13 to 0.27 ATR), T1 reached about half the time, and R per trade of -0.009 to +0.028: nothing. All
  six fail the ATR check.
- **Per pattern (printed, no verdict, do not act on it).** The 2-1-2 on 5 minute bars at the trigger is
  the one pocket that looks good: 647 test trades at +0.151 R per trade (554 at +0.127 with
  continuity). It was one of 36 pattern cells looked at after the fact, the same pattern on 15 minute
  bars is -0.053, and the 2-2 reversal that makes up most signals is +0.014. It is a thing to test on
  its own, with its own frozen rule, not a finding.

### Filters, judged the fair way

- **Drop IWM passes at 1.96 standard errors.** SPY and QQQ: +0.108 R per trade on 1,528 test trades.
  IWM: -0.005 on 846. The gap is +0.112 (z 2.39) and holds in every test block (+0.157, +0.119,
  +0.059). Removing IWM costs nothing per day (+0.003): its trades sum to about zero. It fails Holm
  (p 0.0085), so it is a candidate.
- **With the gap.** The audit was right that the kept trades were better per trade in every block: with
  a gap of at least 0.156 ATR the kept trades earn +0.108 against +0.036 for the dropped, +0.072 better,
  in all three blocks. But that is 1.21 standard errors. The filter tests here can only catch a
  difference of 0.13 to 0.18 R per trade, so this one is "could not tell", not "no edge". It also lowers
  the day total (-0.032) because the dropped trades are still positive.
- **Prior day's bar, stop width, premarket volume.** Each was fitted on P1 and P2 and pointed the wrong
  way on P3 to P5. Trading with the prior day's bar earns +0.004 against +0.098 for the rest. Wide stops
  only earns +0.007 against +0.109. High premarket volume only earns +0.007 against +0.094. A fit that
  flips out of sample is the usual sign there was nothing there.
- **Combinations.** The pair the fitting blocks chose (not IWM, high premarket volume) flipped too:
  -0.001 against +0.085. Only one filter survived on its own, so there was no survivor pair to test.

## How much to trust three candidates

At 1.96 standard errors each test has a 2.5% chance of passing with no edge. Across 38 tests about one
false pass is expected, and the chance of at least one is about 60%. Three passed, and two of them are
the same rule with two fills. So the count alone does not prove anything; what separates the candidates
from luck is that each holds in all three test blocks and one of them (the cluster) is 3.1 standard
errors out with a flat control beside it.

## What I recommend

1. **Change nothing in production on this round.** The exit, the stop and the entry all stand.
2. **Keep the cluster on the forward table** (it is there) and let the sessions since 2026-12-02 decide it.
3. **Add an SPY and QQQ against IWM split to the nightly forward table** so the IWM candidate is scored
   on sessions no search has seen. This is a change to the spike's own summary script, not to production.
4. **If one more test is wanted, make it the 5 minute 2-1-2 at the trigger**, alone, frozen first.

## Checks

- Production's own choices through `trades.run_side` reproduce the baseline ledger row for row: 14,088
  rows compared, 3,609 trades in both, the same rows traded, ratchet R equal to 1e-12.
- The spike's bar walk with production's switches reproduces the ledger's ratchet, hold and T1-or-loss R
  on all 3,609 trades with a largest difference of 0.0. The run stops if any trade differs by 1e-9.
- The date-clustered standard error was checked against a 4,000-draw bootstrap over dates on E1:
  0.0469 against 0.0466.
- Choices made on P1 and P2 by the code: trail 1.00 ATR; stop 0.75 ATR; time stops 60 and 30 minutes;
  prior-day classes 1, 2D with, 2D against; stop width "wide only" (cuts 0.296 and 0.438 ATR); premarket
  volume "high only" (cuts 0.63 and 1.08); entry volume "skip low" (cuts 0.77 and 1.07); pair "not IWM
  and high premarket volume". All values of every parameter are in `results.json` under `descriptive`.
- No trade lacked a gap, stop width or volume feature; 32 test trades lacked a prior-day label and are
  in neither group of E3a and E3b.

## Disclosures

- The rules file was amended once before any run (`95bca9ec8`): A10 and A11 take the nearest level
  beyond the fill, not beyond the trigger. The file says why.
- The evaluator was run once, then the ATR check was added for the cluster entries (the rules file's
  ATR clause covers any stop that is not the baseline's, and the first pass had not computed it for
  group C), and it was run again. Both cluster rows pass it; no verdict changed.
- The per-pattern Strat figures and every non-chosen parameter value are printed without a verdict, as
  the rules file fixed.

## Reproduce

From the repository root, with the maps and bars of the 2026-12-08 export and round one's outputs:

```
python3 docs/superpowers/spikes/2026-12-13-fairer-yardstick/sim2.py --maps <maps dir> --bars-dir <bars dir> --out <out>/sim2
python3 -m scripts.analysis.level_study.clusters --maps <maps dir> --bars-dir <bars dir> --touch touch-extremes-v1 --fill touch --out <out>/clusters-touch
python3 -m scripts.analysis.level_study.clusters --maps <maps dir> --bars-dir <bars dir> --touch touch-extremes-v1 --fill next-open --out <out>/clusters-next-open
python3 docs/superpowers/spikes/2026-12-13-fairer-yardstick/evaluate2.py --baseline <baseline trades.csv> --runs <out>/sim2 --round-one <round one out dir> --clusters-touch <out>/clusters-touch --clusters-next-open <out>/clusters-next-open --out <out>/eval2
```

The simulation takes about 90 seconds on three cores and the cluster runs a few minutes each.
