# The card at 09:29 against 09:25, quarter-ATR levels, and how far price continues

**Date:** 2026-12-21
**Kind:** SPIKE. Counts of price reaching levels. No entry, no stop, no R, no money.
**Asked for by:** the owner.
**Definitions frozen first:** `2026-12-21-card-time-and-quarter-atr/prereg.md`, commit `9c1fb7c84`.
**Full tables:** `2026-12-21-card-time-and-quarter-atr/results/results.md`.
**Data:** `ledgers/` beside it (one row per level per day per card time; quarter-ATR levels; travel;
continuation), with `SHA256SUMS`. `study.py tables` rebuilds every table from that folder.

SPY, QQQ, IWM, 2017 to 2026, every session with a card: IWM 2,398, QQQ 2,389, SPY 2,254. The open is
the 09:30 bar's open. A level is hit when the session's high or low reaches it by 16:00.

## Plain words

1. **Building the card at 09:29 instead of 09:25 changes almost nothing.** The targets come from
   earlier days' highs, lows and closes, which do not move in the last four minutes. T1 is the same
   price on all but about a dozen days per ticker in ten years. The trigger (the premarket high or low) moves on
   4% to 8% of days, by a median 0.02 ATR. T1 is hit on one side or the other on 34.0% of IWM's days
   with the 09:25 card and 33.8% with the 09:29 card; QQQ 31.4% and 31.3%; SPY 30.3% and 30.1%. That
   is two to four days in ten years. Triggers are hit one to two points more often with the later
   card, because fewer of them are already behind the open.
2. **A 0.25 ATR level is hit more often than a 0.5 ATR level, for every ticker, but not 80% of the
   time.** Measured from the premarket high or low (the trigger): 0.25 ATR beyond it is hit on 52% to
   56% of days, 0.5 ATR beyond on 34% to 37%, 0.75 on 21%, 1.0 on 12%. The 80% of the last note was
   for levels within 0.25 ATR of the *open*; a 0.25 ATR guide is measured from its anchor, so it sits
   about 0.3 ATR from the open.
3. **From the open itself**, price goes at least 0.25 ATR above it on about 62% of days and at least
   0.25 ATR below it on 60% to 66%; at least 0.35 ATR on about half of days each way; at least 0.5 ATR
   on about a third each way; at least 1 ATR on 6% to 12%.
4. **Once a trigger is hit, price typically goes about 0.3 ATR further and then comes back.** It goes
   0.25 ATR further 52% to 59% of the time, 0.5 ATR further 23% to 33%, 1 ATR further 3% to 11%. It
   goes on to T1 25% to 31% of the time. On about a third of days the opposite trigger is hit later
   the same day, and the median close is back at the trigger.
5. **Once T1 is hit, price goes about another 0.22 to 0.34 ATR**, and goes on to T2 19% to 30% of the
   time.
6. **IWM is the same as the other two on all of this**, with one small difference: after a downside T1
   is hit, IWM goes a further 1 ATR 7% of the time against 12% for QQQ and SPY, and on to T2 24%
   against 28% to 30%. Upside, IWM continues as far as the others or slightly further.

## 0. Why "upper" and "lower" do not add to 100%

Every day's card has two triggers, one above the open and one below, and each is counted on its own.
A day can reach both, one or neither. Of all sessions:

| | Upper only | Lower only | Both | Neither |
|---|---|---|---|---|
| Trigger, IWM | 25% | 27% | 32% | 16% |
| Trigger, QQQ | 30% | 27% | 33% | 10% |
| Trigger, SPY | 31% | 27% | 29% | 13% |
| T1, IWM | 15% | 19% | 1% | 66% |
| T1, QQQ | 13% | 18% | 0% | 69% |
| T1, SPY | 13% | 17% | 1% | 70% |

Those four columns add to 100%. "Upper trigger hit" is upper only plus both (IWM 57% of all sessions);
the 66% in the last note was of the days the trigger was ahead of the open, which leaves out the 7% to
9% of days the open was already through it. IWM's two triggers come out the same because its up and
down days are even; SPY reaches its upper trigger a little more than its lower.

## 1. The card at 09:29 against 09:25

| | IWM | QQQ | SPY |
|---|---|---|---|
| Upper trigger differs between the cards | 7% of days | 8% | 8% |
| Lower trigger differs | 4% | 5% | 5% |
| Median size of the trigger's move | 0.02 ATR | 0.02 ATR | 0.02 ATR |
| T1 at a different price, either side | 11 days | 13 days | 7 days |
| T1 on only one of the two cards | 2 days | 0 days | 2 days |
| T1 hit on either side, 09:25 card | 34.0% | 31.4% | 30.3% |
| T1 hit on either side, 09:29 card | 33.8% | 31.3% | 30.1% |
| Days that gain a T1 hit / lose one | 0 / 4 | 0 / 2 | 0 / 4 |
| Either trigger hit, 09:25 card | 84.4% | 90.0% | 87.0% |
| Either trigger hit, 09:29 card | 85.7% | 92.3% | 88.6% |

The frozen reading ("the paired difference in T1 hits is at least 1.96 standard errors from zero")
is met for IWM and SPY and not for QQQ. That is a statistical technicality: the difference is four
days in ten years, all in one direction. In practice the later card does not change how often
targets are hit. It does make the trigger slightly more current.

Why this differs from what the 09:15, 09:20 and 09:25 comparison suggested: over ten minutes the
premarket high and low move more often, and the trigger with them. Between 09:25 and 09:29 they move
on about one day in sixteen, and the targets behind them stay where they are.

## 2. Quarter-ATR levels

Levels placed beyond the anchor, in the direction the card prints them, counted when ahead of the open:

| Beyond the anchor by | From the premarket high or low: IWM / QQQ / SPY hit | Distance from the open | From the prior day's high or low: IWM / QQQ / SPY hit | Distance from the open |
|---|---|---|---|---|
| 0.25 ATR | 56% / 54% / 52% | 0.31 ATR | 38% / 36% / 36% | 0.55 ATR |
| 0.50 ATR | 37% / 36% / 34% | 0.52 ATR | 30% / 28% / 28% | 0.68 ATR |
| 0.75 ATR | 21% / 21% / 21% | 0.76 ATR | 23% / 22% / 21% | 0.85 ATR |
| 1.00 ATR | 12% / 12% / 12% | 1.00 ATR | 16% / 16% / 15% | 1.05 ATR |
| 1.50 ATR | 3% / 4% / 4% | 1.50 ATR | 7% / 7% / 7% | 1.51 ATR |
| 2.00 ATR | 1% / 1% / 1% | 2.00 ATR | 3% / 3% / 3% | 2.00 ATR |

Share of sessions in which price travels at least this far from the open (above / below / either way):

| From the open | IWM | QQQ | SPY |
|---|---|---|---|
| 0.10 ATR | 83% / 85% / 100% | 84% / 83% / 100% | 84% / 82% / 100% |
| 0.25 ATR | 62% / 66% / 99% | 63% / 60% / 97% | 61% / 60% / 96% |
| 0.35 ATR | 50% / 54% / 91% | 50% / 49% / 87% | 48% / 48% / 84% |
| 0.50 ATR | 33% / 39% / 69% | 34% / 35% / 66% | 32% / 34% / 62% |
| 0.75 ATR | 16% / 21% / 37% | 15% / 20% / 35% | 14% / 20% / 34% |
| 1.00 ATR | 7% / 11% / 18% | 7% / 12% / 18% | 6% / 11% / 17% |

## 3. How far price continues

| After | Direction | Ticker | Cases | Median further travel | 0.25 ATR further | 0.50 ATR further | 1.00 ATR further | On to the next target | Opposite trigger hit later |
|---|---|---|---|---|---|---|---|---|---|
| Trigger hit | up | IWM | 1,373 | 0.29 ATR | 56% | 26% | 5% | 27% | 37% |
| Trigger hit | up | QQQ | 1,496 | 0.28 ATR | 54% | 25% | 3% | 25% | 36% |
| Trigger hit | up | SPY | 1,351 | 0.27 ATR | 52% | 23% | 3% | 28% | 33% |
| Trigger hit | down | IWM | 1,417 | 0.32 ATR | 59% | 32% | 8% | 31% | 38% |
| Trigger hit | down | QQQ | 1,444 | 0.31 ATR | 58% | 32% | 11% | 30% | 37% |
| Trigger hit | down | SPY | 1,272 | 0.30 ATR | 56% | 33% | 10% | 31% | 35% |
| T1 hit | up | IWM | 367 | 0.23 ATR | 47% | 21% | 5% | 24% | |
| T1 hit | up | QQQ | 319 | 0.22 ATR | 46% | 18% | 3% | 22% | |
| T1 hit | up | SPY | 304 | 0.22 ATR | 46% | 15% | 2% | 19% | |
| T1 hit | down | IWM | 460 | 0.29 ATR | 56% | 30% | 7% | 24% | |
| T1 hit | down | QQQ | 439 | 0.34 ATR | 62% | 33% | 12% | 28% | |
| T1 hit | down | SPY | 394 | 0.33 ATR | 62% | 32% | 12% | 30% | |

"On to the next target" is T1 after a trigger and T2 after T1, of the cases whose card has one. The
median close after a trigger is hit is within 0.04 ATR of the trigger itself, either side.

## What this points to

- The time the card is built is not the lever between 09:25 and 09:29.
- Distance is. The card's T1 sits about 0.5 ATR beyond the trigger and is reached on about one
  triggered day in four. A level 0.25 ATR beyond the trigger is reached on more than half of them,
  and that holds for all three tickers.
- A card that wants its first target hit most of the time has that level available: the trigger plus
  or minus 0.25 ATR, with 0.5 ATR as the second and the current structural T1 as the third.

## Notes

- The 09:29 card reads premarket bars stamped before 09:29, as the 09:25 card reads those before
  09:25. Everything else is identical between the two sets.
- Quarter-ATR levels are computed here from the card's own anchors; the card today prints its ATR
  levels in steps of 0.5.
- No level here involves an entry or a stop. The "reach" figures of earlier notes (34% to 36%) were
  after an entry and before a stop, a different count.

## Recompute

```
cd docs/superpowers/spikes/2026-12-21-card-time-and-quarter-atr
sha256sum -c ledgers/SHA256SUMS
python3 study.py tables --ledgers ledgers --out results
```
