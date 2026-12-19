# Are the targets being hit? A census from the 09:30 open, by ticker

**Written:** 2026-12-19, before any command of this study was run.
**Asked for by:** the owner: stop measuring money. From the 09:30 open, does price reach the card's
targets (T1, T2, T3) and its ATR levels, and is IWM different from SPY and QQQ in that?
**Kind:** SPIKE. Analysis only. A count of price reaching levels. No entry, no stop, no exit, no R.

## What had already been seen

T1 to T3 reach after an entry and before a stop, by ticker (rung reach count of 2026-12-14): the
tickers do not differ. No count from the open, with no entry and no stop, has been made on this
data by ticker.

## Data

Unadjusted one-minute bars, the export of 2026-12-08; SPY, QQQ, IWM; the 09:25 maps from the repo's
maps command; every session whose map is `ok`, 2017-01-03 to 2026-12-07; clean touch columns
(`touch-extremes-v1`). The same five blocks of 499 dates.

## Definitions

- **The open** is the open of the 09:30 bar. The session is 09:30 to 16:00 Eastern.
- **Levels on the card, per direction.** Up: the CALL side's trigger, T1, T2, T3 and the up ATR guides.
  Down: the PUT side's trigger, T1, T2, T3 and the down ATR guides. Guides are taken in the card's
  order, nearest first, and also grouped by their ATR multiple (0.5, 1, 1.5, 2).
- **Ahead of the open**: the level is strictly beyond the open in its direction. Otherwise it is
  **already through at the open**.
- **Hit**: a level ahead of the open that the session's high (up) or low (down) reaches at any time in
  the session. Also counted: hit by 10:30 and hit by 12:00.
- **Every structural level** in the map (prior day, week, month, quarter, year highs, lows, closes and
  the premarket extremes): the same count, grouped by its distance from the open in ATR (under 0.25,
  0.25 to 0.50, 0.50 to 1.00, over 1.00).
- **How far price travels**: the session's high less the open, and the open less the low, in ATR.

## Output, by ticker and by block

1. For the trigger, T1, T2, T3 and the guides, each direction: days with the level on the card; share
   already through at the open; of those ahead, share hit in the session, by 10:30 and by 12:00; and
   the median distance from the open in ATR.
2. Per day: T1 hit on either side, on both, on neither; any target hit; any ATR guide hit.
3. Structural levels: hit rate by distance from the open.
4. Median travel up and down from the open in ATR.

No pass rule and no verdict: this is a count. A difference between tickers is called out when it is
more than five points on at least 300 level-days.

Note: `docs/superpowers/spikes/2026-12-19-target-census.md`. One row per level-day is committed
gzipped with `SHA256SUMS`.
