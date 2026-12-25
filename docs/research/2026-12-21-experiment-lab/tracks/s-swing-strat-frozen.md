# FROZEN: s-swing-strat (round four), frozen 2026-12-25 00:01 ET on development data only

Status: **does not reach the bar on development data.** Frozen anyway so the holdout can judge it.
Runner: `python3 run_frozen.py <data_dir> <start> <end> <out.csv> [primary|runner1|runner2|all]` (default primary).

## The rule, in a trader's words (PRIMARY: weekly 1-1-2 with continuity, both directions, 2R)

1. **Universe (known the evening before):** a stock (has earnings history, so no ETFs) whose prior raw close is
   at least $5 and whose trailing 20-session median dollar volume, through the prior session, is at least $20M.
2. **Setup (known at Friday's close):** the week just finished is an inside week (Strat 1: high not above and low
   not below the week before), and the week before it is also an inside week. Weeks are Monday-to-Friday calendar
   weeks built from split-adjusted daily bars; the three weeks must be consecutive.
3. **Trigger (next week only):** the first session whose high trades above the inside week's high is a long; the
   first session whose low trades below the inside week's low is a short. Entry is a resting stop order at that
   level; if the session opens beyond the level the fill is the open.
4. **Continuity filter (known at the fill):** take the long only if the fill price is at or above this month's
   open (and above the week's open or the month's open, strictly, at least one); take the short only if at or
   below. Week and day are with the trade by construction.
5. **Stop:** the other side of the inside week (its low for a long, its high for a short). If a later session
   opens through the stop, exit at that open.
6. **Target:** 2R, where R = distance from the actual fill to the stop. If a session opens beyond the target,
   exit at that open.
7. **Time exit:** close of the 20th session counting the entry session as the first.
8. **Costs:** 5 bp round trip when the trailing median dollar volume is $100M or more, otherwise 15 bp.
9. **Fill convention (conservative):** on any session where the stop level trades, the stop is taken before the
   target, including on the entry session.
10. **Data hygiene:** skip the trade if any session from 26 before entry to 19 after is a low-confidence split,
    a suspect gap, or a zero-volume row. Prices are the data track's split-adjusted `adj_*` columns.
    Earnings are not a filter (tagged in the output only).

Every parameter: price 5, dollar volume 20M (20-session median), cost split at 100M (5/15 bp), target 2R,
max hold 20 sessions, clean-history window 26 sessions, signal = two consecutive inside weeks, both directions,
continuity = month open. Nothing is fitted inside the run window.

## Runner-ups (long-only, so survivorship and market drift flatter them)

- **runner1: weekly 1-2-2 RevStrat long.** Week before last is inside, last week is a 2D (lower low, no higher
  high); buy the break of last week's high with the same continuity filter, stop at last week's low, 2R target,
  20-session time exit.
- **runner2: weekly 3-2-2 long.** Week before last is an outside week (3), last week is a 2D; same entry,
  filter, stop, target and time exit.

## What the examiner should expect if the development result were real

Primary on development (2016-05 to 2024-12): 3,030 trades (about 358 a year), net +0.56% a trade, week-clustered
z 2.4; market-relative +0.28% (z 1.6). It was picked after looking at all development years out of a family of
2,302 cells in which no cell passed family-wise control, so the expected holdout result is about zero.
