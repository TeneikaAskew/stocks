# RESULT: s-swing-strat (round four): swing Strat on single stocks, daily and weekly signals

Start 2026-12-24 23:48 ET. Development data only (`r4/dev`, dated to 2024-12-31). Holdout never opened.

## Answer

**The idea does not reach the bar.** No daily or weekly Strat setup, with or against timeframe continuity,
with or without an inside-week breakout, with or without earnings in the hold, and under any of six exits,
shows a net edge that survives selection on training years. The best candidate is frozen anyway (FROZEN.md).

## What was tested

- Universe: stocks (tickers with earnings history), prior close >= $5, trailing 20-session median dollar volume
  >= $20M, both known the evening before. 3.50M stock ticker-days before that screen, 2016-05 to 2024-12.
- Signals: the prior completed bar (daily or weekly) is an inside bar (1) or a 2 against the trade, and the next
  bar breaks its high (long) or low (short). The bar before is 1, 3, 2-with or 2-against, giving 8 named shapes per
  side per timeframe: 2-1-2 continuation and reversal, 3-1-2, 1-1-2, 1-2-2 RevStrat, 3-2-2, and the two 2-2
  reversals. Labels follow `lib/strat.py` `classify_candle`.
- Entry: resting stop at the trigger, or the open if it gaps beyond. Stop: other side of the signal bar.
- Exits: time 3 / 5 / 10 sessions, 1R, 2R, magnitude (the bar-before-signal's high or low), all with the stop.
  Target exits time out after 10 sessions (daily signals) or 20 (weekly).
- Conditions: continuity with / against / mixed (fill price against week and month opens), inside week breaking
  out (daily signals), liquidity half, earnings report inside the hold in or out.
- 914,954 trades (762,943 daily, 152,011 weekly). Family: 2,302 cells, 1,723 with at least 200 trades and 50 weeks.
- Costs 5 bp (median dollar volume >= $100M) or 15 bp round trip. Standard errors clustered by entry week.
- Market-relative return = trade return minus side x SPY (open of entry session to close of exit session).

## Results (scripts: build_opt.py, analyze.py, evaluate.py, persistence.py; logs alongside)

**Family, conservative fill.** Bonferroni threshold z 4.09. Largest full-development z: 2.77 net, 1.30
market-relative. 19.6% of cells have a positive net mean, 3.6% a positive market-relative mean. In every
walk-forward training window (test years 2019 to 2024) zero cells passed the threshold.

**Walk-forward, top cell chosen on prior years, scored on the next year, pooled 2019-2024:**

| chosen by | n | weeks | net mean | SE | z | market-relative | z |
|---|---|---|---|---|---|---|---|
| training net z | 2,112 | 209 | +0.285% | 0.423% | 0.67 | -0.122% | -0.62 |
| training market-relative z | 789 | 163 | +0.817% | 0.706% | 1.16 | -0.087% | -0.19 |

Top-10 cells by training z, averaged over the six test years: chosen on net z, +0.44% net and -0.26%
market-relative; chosen on market-relative z, +0.14% net and -0.50% market-relative.

**Everything pooled (conservative fill, 2R exit):** daily longs -0.12% net (z -1.5), daily shorts -0.53% (z -7.0),
weekly longs +0.45% (z 2.1) but -0.36% against SPY (z -3.0), weekly shorts -0.62% (z -2.7).
The weekly long profit is market drift in a survivor-only universe.

**Conditioning, pooled differences in net return per trade (5-session exit unless noted):**

| comparison | daily | weekly |
|---|---|---|
| continuity with minus against | -0.08% (z -0.8) | -0.43% (z -1.1) |
| inside-week breakout yes minus no | +0.04% (z 0.2) | n/a |
| no earnings in hold minus earnings in hold | -0.02% (z -0.4) | +0.15% (z 1.2) |
| inside-bar signal minus 2-2 reversal signal | 0.00% (z 0.0) | 0.00% (z 0.0) |
| liquid half minus less liquid half | +0.15% (z 10.9) | +0.14% (z 3.7) |

About 0.10% of the liquidity gap is my own cost assumption (5 bp against 15 bp); both halves are negative.

**Mirror trades.** With a 1R target and 1R stop the opposite trade at the same moment is an exact mirror.
Weekly: median cell win rate 50.0% against 49.8% for the mirror, a coin flip. Daily: 44.2% against 55.7% under
the conservative fill, and 51.7% against 48.3% under the optimistic one (see caveat 1). Magnitude (prior pivot) exits win in
a median 53% (daily) and 66% (weekly) of trades only because the pivot is closer than the stop; pooled net
expectancy is -0.38% daily long, -0.54% daily short, +0.07% weekly long, -0.36% weekly short.

**Do cell differences persist?** Rank correlation between a cell's training z and its next-year mean, averaged
over 2019-2024: 0.26 on net (long cells keep beating short cells in a rising market), 0.13 market-relative under
the conservative fill and -0.07 under the optimistic fill.

## The frozen candidate (weekly 1-1-2 with continuity, both directions, 2R; FROZEN.md)

Chosen after the fact: the long side is the top full-development cell by net z, the short side the top by
market-relative z; joined into one long-short rule so market drift roughly cancels. **Its numbers below are
in-sample: the choice used all development years.**

| window | n | weeks | gross | net | SE | z | market-relative net | z |
|---|---|---|---|---|---|---|---|---|
| 2016-05 to 2024 | 3,030 | 403 | +0.666% | +0.564% | 0.233% | 2.42 | +0.284% | 1.56 |
| 2019 to 2024 | 2,218 | 281 | | +0.848% | 0.299% | 2.83 | +0.536% | 2.40 |
| 2023 to 2024 (run_frozen.py) | 780 | 95 | +0.343% | +0.244% | 0.321% | 0.76 | +0.120% | 0.42 |

Net by year: 2016 -0.65%, 2017 -0.22%, 2018 +0.02%, 2019 -0.01%, 2020 +2.31%, 2021 +0.73%, 2022 +1.22%,
2023 +0.91%, 2024 -0.44%. Positive in 4 of 6 test years.

Against each part of the bar:
- z >= 2 net in test years: 2.83, but in-sample out of 1,723 cells; the honest walk-forward figure is 0.67. **Fail.**
- Clear majority of years: 4 of 6, 5 of 9. **Marginal.**
- Not carried by a handful of dates: the best 5 of 403 weeks carry 62% of the profit; without them +0.23%, z 1.23. **Fail.**
- One ticker: 947 tickers, largest (CVNA) 5.5%. Pass.
- Both liquidity halves: liquid +0.40% (z 1.5), less liquid +0.73% (z 2.2). Positive in both, neither clears 2 alone.
- Mirror: 2R target first 27.7% (a random walk gives 33.3%), stop first 55.7%, timed out 16.6%. Win rate 40.2%
  against 59.6% for the opposite trade. The mean is carried by the size of the winners, not by hit rate. **Fail.**
- Sides: long +1.06% net (market-relative +0.22%, z 0.9); short +0.06% net (market-relative +0.34%, z 1.2).
- Optimistic fill: +0.68% net, z 2.94 (weekly signals barely depend on the fill assumption).

Runner-ups (long-only): weekly 1-2-2 RevStrat with continuity, 2R: 4,741 trades, net +0.94% (z 2.65),
market-relative +0.08% (z 0.33), best 5 weeks 67% of profit. Weekly 3-2-2 with continuity, 2R: 3,386 trades,
net +0.91% (z 2.47), market-relative +0.03% (z 0.13).

## Hazards, as handled

- Survivorship: universe is survivors only. Liquidity screen uses trailing data. Every result is also shown
  against SPY and against mirror trades; the frozen rule is long-short. Long-only numbers are biased upward.
- Splits and dividends: returns use the data track's `adj_*` columns. A trade is dropped if any session from 26
  before entry to the end of its hold window is a low-confidence split, a suspect gap or a zero-volume row.
  Dividends are not adjusted (a small drag on longs, a small gift to shorts over a hold of days).
- Look-ahead: signal bars are complete before the trigger session; entry is a resting stop order; continuity uses
  the fill price against opens already printed; liquidity and price screens use the prior session.
- Earnings timing: sessions on the reported date, the reaction date and the reaction-date-if-after-close are all
  treated as earnings sessions, so the flag is safe under either timing. "Earnings inside the hold" assumes the date
  was known at entry (the production calendar has it; the history table here is not a point-in-time calendar).
  The frozen rule does not use earnings.
- Costs: 5 bp / 15 bp round trip as above; gross and net both reported. No borrow cost on shorts.
- Clustering: by entry week everywhere.
- Timestamps: daily bars only; the minute-bar convention problem does not arise.

## Caveats

1. **Daily signals cannot be settled with daily bars.** On 10 to 20% of daily-signal trades the entry session
   trades both the trigger and the stop, and the order is unknown. Counting all of those as stopped (conservative)
   or none (optimistic) moves the mean by about 0.3% a trade, more than any effect here. Under the optimistic
   bound the family still has no cell near the threshold (max z 2.98 net, 1.81 market-relative), so the "no" stands,
   but the size of the daily loss is not known. Weekly signals have this problem on 1 to 2.5% of trades only.
2. The frozen candidate was selected on all development years, after a change to how a fill exactly at a period's
   open is classified for continuity (first pass called it "mixed"; final rule treats that period as neutral).
3. Variants: 2,302 cells plus one two-sided combination = 2,303 rules; counting both fill bounds and the first
   continuity convention (2,100 cells), 6,705 evaluations. Two selection criteria.
4. SPY-relative return is not beta-adjusted and uses SPY's open on the entry session.
5. The split detector is a heuristic; the 2024 single-stock minute bars were not used.
6. `run_frozen.py` drops entries in the last 20 sessions of the data (hold window incomplete), and defines "stock"
   as a ticker with a row in that folder's `earnings_history.parquet`.

## Product meaning

On this evidence no daily or weekly Strat setup earns an alert as a positive-expectancy signal, and continuity,
inside-week and earnings flags do not separate winners from losers at swing horizon. If a swing Strat alert ships
anyway it should be labelled as a pattern notice, not an edge, and should not carry a continuity bonus.

## Files

FROZEN.md, run_frozen.py, swinglib.py (trade builder), build_opt.py, analyze.py, evaluate.py, persistence.py;
outputs trades_dev.parquet, trades_dev_opt.parquet, cells_fulldev.csv, cells_fulldev_opt.csv,
walkforward_selection.csv, walkforward_selection_opt.csv, coarse_conditioning.csv, headline_pooled.csv,
persistence.csv, frozen_2023_2024.csv, frozen_all_2023_2024.csv, and the logs analyze_cons.log, analyze_opt.log,
evaluate.log, persistence.log.
