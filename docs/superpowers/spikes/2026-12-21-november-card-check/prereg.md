# November 2026: the 09:25 card, the 09:29 card and the card that was live. Rules frozen before any run

**Written:** 2026-12-21, before any command of this check was run.
**Asked for by:** the owner, through the stocks inventory thread (note of 2026-12-21 04:10Z): check
the 09:29 card result (commit 3e5c986d6) against what happened in November 2026.
**Kind:** SPIKE. Analysis only. Reads production with one read-only query; writes nothing there.

Already known from that thread's read of `levels.csv.gz`: over the 20 sessions 5 ticker-days have a
different trigger, T1 / T2 / T3 hits from the open are the same on both cards (28 / 4 / 1), and QQQ
2026-11-23 is the one day whose 09:29 up trigger is ahead of the open. Not known: any trade.

## Data

SPY, QQQ, IWM, sessions 2026-11-02 to 2026-11-30, unadjusted one-minute bars (export of 2026-12-08),
clean touch columns. No costs. R is movement in stop distances from the fill.
- **09:25 card:** the maps of the 2026-12-08 run. **09:29 card:** the maps built for commit 3e5c986d6
  (same command, `--cutoff 09:29`).
- **Live card:** the row of `premarket_analysis` for each ticker-day as stored today: per side the
  trigger, the stop and the plan targets (`_plan_t1_price` to `_plan_t3_price`, the T1 the study
  scores), with the row's run kind, write time and rule version.

## Part 1: production's trade on each card

Production's own rules through `trades.run_side` (confirmed-close-v1, day-type-v1, structural-v1).
Targets are the card's targets strictly beyond the fill; exit is the ratchet; T1 / T2 / T3 hit means
reached in order on or before the first stop bar. Per card: every trade with fill, stop, targets, hits
and R, and totals by ticker. Between cards a trade **appears**, **disappears** or **changes** (any
of entry minute, fill, stop or a target differs to the cent, a hit differs, or R differs by 0.005 or
more). The 09:25 run is checked against the T1 reach ledger's November figures (12 trades per ticker,
R IWM +7.78, QQQ +5.73, SPY +5.67) before anything else is read.

## Part 2: the two other entries on each card

- **5 minute 2-2 at a brief level**, on the break: the third round's list `L-5-all-2-2`, built by its
  own code (`sim3.strat_rows`) from each card.
- **Prior-month 50% cluster, morning entries:** the repo's `clusters` command (touch fill) on each
  card, entries of kind `PM50 cluster` touched before 11:00.
The same appears / disappears / changes list.

## Part 3: what was live

Per ticker-day and side, to the cent: is the live trigger equal to the 09:25 rebuild's, to the 09:29
rebuild's, to both or to neither; the same for the stop and T1 to T3. Then production's rules run on
the live card: the 09:25 record with each side's trigger, stop and targets replaced by the live
row's and the ATR replaced by the live basis's ATR when the row stores one. Trades and totals as in
Part 1, beside the two rebuilds.

If the live rows cannot be read, the note says so and what is needed.

## Not a test

Twenty sessions. Everything here is a list and a count. Nothing is chosen from it.
