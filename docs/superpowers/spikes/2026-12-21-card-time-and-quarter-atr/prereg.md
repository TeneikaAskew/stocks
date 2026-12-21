# The card at 09:29 against 09:25, quarter-ATR levels, and how far price continues

**Written:** 2026-12-21, before any command of this study was run.
**Asked for by:** the owner. Three questions, all about price reaching levels, none about money:
1. If the card were built at 09:29 instead of 09:25, would its targets be hit more or less often?
2. Is a 0.25 ATR level hit more often than the 0.5 ATR level the card prints now, for every ticker?
3. From the price side: once a trigger or T1 is hit, how much further does price go?

**Kind:** SPIKE. Analysis only. Counts of price reaching levels. No entry, no stop, no R.

## What had already been seen

The census of 2026-12-19 from the 09:25 card: triggers hit about two days in three, T1 about one in
five per side, the same for the three tickers; a level within 0.25 ATR of the open is hit about 80% of
the time. The card has not been rebuilt at 09:29 on this data. An earlier comparison of 09:15, 09:20
and 09:25 was made in November on other maps. No 0.25 ATR level from the card's anchors has been
scored, and no continuation count has been made.

## Data

Unadjusted one-minute bars, the export of 2026-12-08; SPY, QQQ, IWM; sessions 2017-01-03 to
2026-12-07. Two sets of cards from the repo's maps command, identical in every input except
`--cutoff`: 09:25 (the set already built) and 09:29. The maps command reads premarket bars stamped
before the cutoff. The open is the open of the 09:30 bar; a level is hit when the session's high or
low reaches it by 16:00 (clean touch columns). The same five blocks of 499 dates.

## 0. Reading the earlier table

Per ticker, of all sessions: the upper trigger hit only, the lower only, both, neither; the same for
T1. (The two directions are counted separately, so their rates are not shares of one whole.)

## 1. The card at 09:29 against 09:25

On the sessions where both cutoffs give an `ok` card:
- how often each level differs between the two cards, and by how much in ATR: the upper and lower
  trigger, each side's T1, T2 and T3;
- for each level and each cutoff: days on the card, share already through at the open, share hit of
  those ahead of the open, share hit of all sessions, median distance from the open;
- per day: T1 hit on either side, any target hit, either trigger hit, under each cutoff;
- the paired difference (09:29 less 09:25) in "T1 hit on either side" and in "either trigger hit" per
  session, with its standard error by date, by ticker.

**Reading, frozen.** The later card **changes how often targets are hit** for a ticker if the paired
difference in "T1 hit on either side" is at least 1.96 standard errors from zero. The size is reported
whatever the reading.

## 2. Quarter-ATR levels

The card's ATR levels are an anchor plus or minus a multiple of ATR, in steps of 0.5; the anchors are
the prior day's high and low and the premarket high and low. For every session and each anchor the
09:25 card has, levels are placed at the anchor plus and minus 0.25, 0.50, 0.75, 1.00, 1.50 and 2.00
ATR, with no thinning, and counted from the open as in the census: ahead of the open, hit, median
distance from the open. By multiple and ticker, and by anchor.

Beside it, levels measured from the open itself: the share of sessions in which price travels at least
0.10, 0.25, 0.35, 0.50, 0.75 and 1.00 ATR above the open, below it, and in either direction.

## 3. How far price continues

- After a trigger ahead of the open is hit: the furthest price goes beyond the trigger in the rest of
  the session, in ATR (median, and the share reaching 0.25, 0.50 and 1.00 ATR beyond it); the share
  that go on to T1; the share in which the opposite trigger is hit later the same day.
- After T1 is hit: the furthest price goes beyond T1 in ATR; the share that go on to T2.
By ticker and direction.

No verdicts in 0, 2 and 3: they are counts. A difference between tickers is called out when it is more
than five points on at least 300 cases.

## Output

`docs/superpowers/spikes/2026-12-21-card-time-and-quarter-atr.md`, `results/`, and one row per level
per day and per cutoff under `ledgers/` with `SHA256SUMS`.
