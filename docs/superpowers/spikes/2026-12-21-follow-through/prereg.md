# Follow-through after a level is touched: rules frozen before any run

**Written:** 2026-12-21, before any command of this study was run.
**Asked for by:** the owner, through another chat (note of 2026-12-21 03:48Z): a touch that reverses
means nothing; find the levels and entries that lead to real runs, continuations or 2-2 setups.
**Kind:** SPIKE. Analysis only. No production write, deploy, pull request or card change.

## What had already been seen

On all ten years: how often each level is touched from the open; production's trades under the
ratchet, out at T1, out at T2, hold and ATR trails; filters by opening volume, gap, side, prior day's
bar and FTFC. So 2024 to 2026 is not unseen for those. Not computed before on any year: whether price
is still beyond a level 5 to 60 minutes after touching it, the further run before it returns to the
trigger, reversals within five minutes, 2-2 continuations after a touch, exits at quarter-ATR marks,
the trail to the last broken level, the hold-while-2s exit, and filters by EMA and relative strength.

## Data and periods

Unadjusted one-minute bars (the export of 2026-12-08, `adjusted=false`), SPY, QQQ, IWM, the 09:25
cards from the repo's maps command, clean touch columns. ATR is each ticker's own for the day.
- **Fit:** sessions 2017-01-03 to 2023-12-29. **Holdout:** 2024-01-02 to 2026-12-07.
- The fit period is built, scored and committed with the frozen choices (`frozen.json`) before the
  holdout ledger is built. Features that look back (EMAs, 20-day volume) are computed on the bars
  before each day; holdout rows are written only after the freeze.
- Every comparison is over the same session dates for both things compared.

## Definitions

A side is **up** (the CALL side of the card) or **down** (the PUT side). Minutes are after 09:30.

**Levels, per side:** the trigger; the card's T1, T2, T3; and four quarter marks Q1 to Q4 at 0.25,
0.50, 0.75 and 1.00 ATR past the trigger. A level counts only when it is ahead of the 09:30 open.

**First touch:** the first one-minute bar whose high (up) or low (down) reaches the level.

**Return to the trigger:** after the touch bar, the first bar whose low (up) or high (down) reaches
the trigger again. For the trigger itself: the first bar after the touch bar that closes back on the
open's side of the trigger.

Per touch:
- **Still beyond** at +5, +15, +30 and +60 minutes: the close of the bar that many minutes after the
  touch bar is beyond the level. A touch too late in the day for that bar is left out of that rate.
  **Beyond at the close:** the session's last close is beyond the level.
- **Further run:** the furthest price goes beyond the level from the touch bar until the return to the
  trigger (or the close), in ATR, and in R, where R is the distance from the trigger to the card's stop
  for that side.
- **Reversed within 5 minutes:** the return to the trigger happens within five bars after the touch.
- **2-2 continuation follows:** on 5 minute bars, two consecutive bars that both start after the touch
  bar, inside the next 30 minutes, are both 2s in the side's direction (2U up, 2D down, by
  `lib.strat.StratClassifier`). On 15 minute bars the same inside the next 60 minutes.
- **Real run:** price is still beyond the level at +30 minutes (at the close when the touch is in the
  last 30 minutes) **and** goes at least a further 0.25 ATR beyond the level before any return to the
  trigger.

**Entries, measured from the entry and not from the touch** (real run: still beyond the trigger 30
minutes after the entry and a further 0.25 ATR beyond the entry price before a return to the trigger):
- **Touch:** the trigger's first touch, at the trigger's price.
- **Confirmed close:** production's entry (a five-minute close beyond the trigger, the day-type
  filter, filled at the next open), read from production's own rules.
- **5 minute 2-2:** after the trigger's touch, the first pair of consecutive 5 minute bars that are
  both 2s in the side's direction and both close beyond the trigger; entry at the next bar's open, no
  later than 15:00.
- **15 minute 2-2:** the same on 15 minute bars.

## Part 1: follow-through

For every level, ticker and side: touches, each still-beyond rate, the median further run in ATR and
in R, the share reversed within 5 minutes, the 2-2 rates and the real-run rate. For every entry,
ticker and side: entries, real-run rate, median further run, share reaching the card's T1.

## Part 2: exits on production's trades, in R

R is movement in stop distances from the fill to the card's stop. No costs. Targets are the levels
strictly beyond the fill; "Q1" and "Q2" are the first and second quarter marks beyond the fill.

| Exit | Rule |
|---|---|
| Ratchet | production's exit (the baseline) |
| Out at T1 | out at the card's T1, else the stop, else the close |
| Out at Q1 | all out at the first quarter mark |
| Half Q1, rest Q2 | half out at the first quarter mark, half at the second; the stop does not move |
| Trail to the last broken level | the card's targets and the quarter marks merged in order; once a level is reached the stop moves to the level before it (the fill for the first); held to the stop or the close |
| Hold while 2s | held while completed 5 and 15 minute bars are 2s in the trade's direction or inside bars; out at the next bar's open after either timeframe completes a 2 against the trade or a 3; the first stop stays in force |

For each: R per trade, R per day, T1 / T2 / T3 reach before the first stop, and the worst move against
the fill before the trade ends (in R, floored at the stop).

## Part 3: filters on production's trades

Each is "kept" when the statement is true at the entry; all use only bars before the fill.

| Filter | Kept when |
|---|---|
| Volume, first 5 minutes | 09:30 to 09:35 volume over its 20-session average is at or above the ticker's own fit-period median |
| Volume, first 15 minutes | the same for 09:30 to 09:45 (entries before 09:45 are left out) |
| 5 minute EMAs | the last completed 5 minute close is beyond both its 9 and 21 EMA in the trade's direction |
| Daily EMAs | the prior day's close is beyond both its 9 and 21 day EMA in the trade's direction |
| Stronger than SPY | QQQ and IWM only: the move from the open to the entry, less SPY's over the same minutes, is in the trade's direction |
| With the prior day | the entry price is beyond the prior day's close in the trade's direction |
| FTFC | the stored full-timeframe-continuity direction agrees with the trade |

Judged by the real-run rate of kept against dropped trades, and by R per day (what dropping the
dropped trades changes per date).

## Part 4: validation

**On the fit period**, per ticker and pooled, these are chosen and written to `frozen.json`:
the volume medians; the exit with the highest R per day; and the direction each filter points (kept
better or dropped better on real-run rate).

**On the holdout**, with nothing re-chosen:
- each exit against the ratchet: per-date paired difference in R, per ticker and pooled;
- each filter in the direction frozen on the fit period: kept less dropped real-run rate and R per
  trade (Welch), per ticker and pooled;
- each entry against the touch: real-run rate difference, per ticker and pooled;
- the exit chosen on the fit period against the ratchet.
**Holds on the holdout** means: the holdout statistic is at least 1.96 standard errors in the frozen
direction **and** has the same sign as on the fit period. Holm at 5% over every holdout test is
printed beside it.

**Walk-forward by year:** for each year 2019 to 2026 and each ticker, the exit with the highest R per
day in all earlier years is used that year; the result is compared with the ratchet per date.

Level-by-level follow-through rates are printed for both periods with no test: they are descriptions.

## Output

Scripts, `frozen.json`, one row per touch, per entry and per trade (gzipped, `SHA256SUMS`), result
data, and a plain-words note: `docs/superpowers/spikes/2026-12-21-follow-through.md`.

## Addendum, 2026-12-21, written after the fit ledger was first built and before any result was read

Only row counts had been printed. Three points the text above left open are settled here, and one
table is added at the owner's request (message of 03:52Z: validate by walk-forward on history).

1. **One return rule for every entry.** An entry is measured against the trigger, so its return to the
   trigger is the trigger's own rule: the first bar that closes back on the open's side of it (from
   the entry bar on, for entries filled at a bar's open). The same rule for all four entries, so the
   comparison with the touch is like for like.
2. **Worst adverse move per exit.** Each exit's own last bar ends its trade (the later of the two
   halves for the half and half exit).
3. **Volume medians are over sessions**, not over trades: each ticker's median of the opening
   volume ratio over every fit session.
4. **Bars in a 2-2 window:** both bars start after the touch bar and the second starts inside the
   window. **Further run:** the bar that returns to the trigger is not counted.
5. **Added table, descriptions with no test: levels by year, walking forward.** For each level and
   year 2019 to 2026: how often it is touched from the open and how often a touch becomes a real run,
   beside the same rate over all earlier years (the number a card would have printed that year), and
   the gap between the two. For production's trades by year: the first and second quarter marks and
   the card's T1 reached before the first stop, beside the rate over all earlier years.

## Second addendum, 2026-12-21: the 2-2 entries with a stop (written before this run)

The holdout has been read for everything above. This run follows the note's "single best next step"
at the owner's instruction (03:52Z: validate by walk-forward on history, no waiting for new data).
What has not been computed on any year: the two 2-2 entries defined above, traded with a stop.

- **Entries:** production's confirmed close; the 5 minute 2-2 beyond the trigger; the 15 minute 2-2
  beyond the trigger (definitions above, unchanged; one trade per side per day for each).
- **Stop and exit for all three:** the card's stop for the side and production's ratchet over the
  card's targets strictly beyond the fill. Nothing else is varied.
- **Measured:** R per trade, R per day, movement in ATR per day (R times the trade's risk in ATR, so
  entries with different stop distances can be compared in price), T1 / T2 / T3 reached before the
  first stop, share stopped at the first stop.
- **Test:** the sign of each 2-2 entry's per-date difference from production in R per day on the fit
  years; on the holdout it holds when it is at least 1.96 standard errors in that direction with the
  same sign. Six tests (two entries, R and ATR, all three tickers together) plus the same per ticker
  as descriptions; Holm over the six.
- **Walk-forward by year:** for each year 2019 to 2026 and each ticker, the entry with the highest R
  per day in all earlier years is used that year and compared with production per date.
