# FROZEN: w-brief-best (frozen 2026-12-21, development data 2017-01-03 to 2024-12-31 only)

Nothing from 2025 or 2026 was read to build this (bars_dev, maps_dev only). One caveat the verifier must know:
the prior-month 50% cluster rule was first found by the earlier study (E14), which had seen 2017 to 2026. Its
definition is the repo's (`scripts/analysis/level_study/clusters.py`, parameters fixed by spec); I changed
nothing in it. The holdout is therefore clean for my choices but not virgin for that rule's existence.

`python3 run_frozen.py <bars_dir> <maps_file_dir> <start> <end> <out.csv>` writes every trade of all rules below,
one row per trade, column `rule`. No fitting happens in it. Proven on 2023-01-01 to 2024-12-31
(`frozen_2023_2024.csv`, log `run_frozen_2023_2024.log`; totals equal the dev tables to the cent).

## Primary rule (the one I would stake on): `pm50_morning`

The prior-month 50% cluster, morning leg. A second trade type on the briefing, not a change to the card.

- **Level.** PM 50% = (prior month high + prior month low) / 2. It counts only when at least one other map level
  (any named level or ATR guide, or the PD / PW / premarket 50%) sits within 0.10 ATR of it: a "cluster" of two or
  more levels, priced at its lowest member.
- **Entry.** Before 11:00 ET, a 1-minute bar touches that cluster having last touched a different cluster. Enter
  in the direction of arrival (came from below: long / CALL; from above: short / PUT) at the next bar's open.
  No entry if that open is already at or beyond the stop or the target, or if there is no cluster ahead.
- **Stop.** The cluster price came from (median 0.16 ATR away). On a bar that touches both, the stop wins.
- **Exit.** The nearest cluster ahead (target), else the session close. One position at a time per ticker.
- **Tickers.** SPY, QQQ, IWM. No filter, no score.
- **Dev numbers, test years 2019 to 2024, net of 1 cent:** 187 trades on 122 sessions (31 a year), 61.5% reach the
  target, +0.367 R and +0.063 ATR per trade (session-clustered SE 0.014, z 4.5), positive in 6 of 6 test years
  and in each ticker (z 2.5 to 2.8), +11.9 ATR in total, worst drawdown 0.66 ATR, +8.6 ATR without its best 5
  sessions. 2017 to 2018 (79 trades) was flat: -0.007 ATR per trade. Control (every other cluster, same rule,
  same years): 6,119 trades, -0.001 ATR per trade.

## Runner-up 1: the whole briefing system = `pm50_morning` + `brief_first` + `brief_reentry` (all rows of the file)

- `brief_first`: the 09:25 card as production draws it. Enter on the first complete 5-minute close strictly beyond
  the trigger, fill at the next bar's open, no fill after 11:30 ET; skipped when the session opens through the
  trigger or the day-type filter refuses it (`day-type-v1`). Stop = the card's structural stop. **Exit = hold to
  the close** (T1 to T3 are reference lines, not exits).
- `brief_reentry`: if the first attempt lost (ratchet result below zero), one more entry on the next 5-minute
  close beyond the same trigger, same stop, same filter and cutoff, hold to the close. Never a third.
- Dev, test years, net of 1 cent: 2,499 trades (416 a year), 45.7% end green, +0.093 R and +0.025 ATR per trade
  (z 2.07), positive 6 of 6 years, +61.9 ATR, worst drawdown 19.0 ATR. **Carried by a few sessions: without its
  best 25 sessions (2%) the total is -16.1 ATR.** The brief legs are a trend-day bet; the system reaches z 2
  only because of the pm50 and re-entry rows.

## Runner-up 2: brief rows whose take/skip score is in the top third (`meta_top` = True in the file)

- Score = `meta_model.pkl` (gradient-boosted classifier fitted on 2017 to 2024, label "+0.25 daily ATR from the
  fill before the stop", 19 features known at the confirm bar, listed in `common.FEATURES`). Take a brief row
  (first attempt or re-entry) only when score >= 0.6024 (the two-thirds line of the walk-forward scores).
- Dev, walk-forward test years: 786 kept trades, 50.4% end green, +0.130 R and +0.056 ATR per trade net (z 2.3)
  against +0.004 ATR for the 1,526 skipped; kept minus skipped +0.052 ATR (z 2.07); better than "take all" in 5
  of 6 years. **Exploratory**: it is the third of three score variants, chosen after seeing the tercile table.
  Note: run on 2023 to 2024 the frozen model scores its own training data, so that window's `meta_*` columns are
  in-sample; only the holdout is an honest read of this runner-up.

## Not frozen (tested, did not earn a place)

- The score as "skip the lowest third" (the track's question): hit rate +1.4 points, money per trade unchanged
  (+0.0218 against +0.0216 ATR; kept minus skipped z 0.02). Column `meta_take` is in the file for reference only.
- 15-minute opening-range trigger: 50% green against 44%, same money per trade, fewer trades (z -0.13).
- Premarket / prior-day confluence trigger: no difference (z +0.14); those sides lose under either trigger.
- Ratchet exit: below hold to the close in every walk-forward year's training window.

## Parameters (all of them)

| What | Value | Where it comes from |
|---|---|---|
| Cluster merge distance | 0.10 ATR | repo `clusters.MERGE_ATR` (spec) |
| Cluster minimum levels | 2 | repo `clusters.MIN_LEVELS` |
| Morning cutoff (pm50) | touch before 11:00 ET | repo `clusters.MORNING_BEFORE` |
| pm50 fill | next bar's open | `--fill next-open` |
| Brief entry | `confirmed-close-v1`, cutoff 11:30 ET | `lib.playbook_rules` |
| Brief filter | `day-type-v1` | `lib.playbook_rules` |
| Brief stop | `structural-v1` (the card's stop) | `lib.playbook_rules` |
| Brief exit | `hold-v1` (session close) | `lib.playbook_rules` |
| Re-entry | `after-losing-ratchet-v1` | `lib.playbook_rules.second_entry` |
| Touches | `touch-extremes-v1` (bad-print rule) | `lib.bar_prints` |
| ATR | prior session 14-day Wilder, from the map | maps |
| Score label / lines | +0.25 daily ATR before stop / 0.4941 (lowest third), 0.6024 (top third) | `meta_model.pkl` |
| Cost | 1 cent round trip per share | DATA3 |
