# T1, T2 and T3 reach by ticker and block: definitions frozen before any run

**Written:** 2026-12-14, before any command of this study was run.
**Asked for by:** the owner, through the strategy-inventory chat (note of 2026-12-14 01:31Z): hit rates
for T1, T2 and T3, not only T1, from history now.
**Kind:** SPIKE. Analysis only. Nothing in production, `lib/` or `scripts/` changes. No pull request.

## What had already been seen

T1 reach and the R of every entry below, on these blocks, from the T1 reach study of 2026-12-13.
T2 and T3 reach have not been computed for any of them, nor any split by ticker. This study has no pass
rule and gives no verdict: it is a count. Nothing is fitted.

## Data

Unadjusted one-minute bars, the `market_data_intraday` export of 2026-12-08; SPY, QQQ, IWM; maps from the
repo's maps command at the 09:25 cutoff; sessions 2017-01-03 to 2026-12-07; touch columns
`touch-extremes-v1`. No costs. Blocks: the same five of 499 dates (P1 2017-01-04 to 2018-12-27, P2 to
2020-12-18, P3 to 2022-12-13, P4 to 2024-12-09, P5 to 2026-12-07). All five are printed; none is held
out, because nothing is chosen.

## The entries

Each trade is one a rule already took; its fill, stop and targets are read from its list.

| Entry | List |
|---|---|
| Production: confirmed five-minute close, day-type filter, structural stop, the brief's targets | baseline ledger |
| Strat 15 minute, any brief level, any pattern, on the break | third round, `L-15-all-any` |
| The same with 15/60 minute continuity | third round, `L-15-tfc-any` |
| Strat 15 minute, any brief level, 2-2 reversal, on the break | third round, `L-15-all-2-2` |
| Strat 5 minute, any brief level, 2-2 reversal, on the break | third round, `L-5-all-2-2` |
| Prior-month 50% cluster, morning entries (touch before 11:00 ET) | the repo's `clusters` command, touch fill |

## Definitions

- **Rungs.** For production and the Strat entries: the list's targets that lie strictly beyond the
  fill, in order, at most three (T1, T2, T3). For the cluster entry: T1 is the entry's own target (the
  next cluster of levels ahead, as the command chose it); T2 and T3 are the next two clusters beyond
  it in the same direction, from the session's level set as the command itself builds it
  (`clusters.level_set` and `clusters.build_clusters`).
- **The stop** is the trade's first stop and never moves (no ratchet).
- **Reach of a rung.** The rung is touched on or before the first bar that touches the stop. This is
  the count production's ladder uses. Bars run from the fill bar for production and the Strat entries,
  and from the bar after the touch for the cluster entry, as its command walks it.
- **Banked** is printed beside it: the rung is touched on a bar strictly before the stop's bar (a bar
  that touches both counts the stop first).
- **Denominators.** Every rate is of all trades of the entry. A trade whose card has no T2 or T3
  counts as not reaching it. The share of trades that have each rung, and the rate among those that
  have it, are printed beside it.
- **Checks that stop the run.** Production's count of rungs reached must equal the ledger's
  `hold_max_rung` wherever no target lies at or behind the fill. T1 reach of every production and
  Strat trade must equal the T1 reach study's. The cluster's banked T1 must equal the command's
  `outcome == target`.

## Output

For each entry: trades, share with T2 and with T3, and T1 / T2 / T3 reach, by ticker (IWM, QQQ, SPY,
all) and by block (P1 to P5, all), with the median distance of each rung from the fill in stop
distances. One row per trade is committed gzipped with `SHA256SUMS` under `ledgers/`; the tables are
rebuilt from that file alone. Note: `docs/superpowers/spikes/2026-12-14-rung-reach.md`.
