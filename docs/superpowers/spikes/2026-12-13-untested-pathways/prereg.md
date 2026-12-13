# Untested pathways: rules frozen before any run (2026-12-13)

SPIKE under FEAT-STRAT-001. Analysis only: nothing here changes production, no job is run, no row is written.
This file is committed before any of the eight experiments below is computed. The results note
(`../2026-12-13-untested-pathways.md`) is written after and may not change a rule in this file.

## What had been seen when this was frozen

- The baseline ledger and its results by period (research record, addendum of 2026-12-12).
- The record's earlier findings on features that overlap experiments 2, 4 and 5 (record sections 8 and 9,
  E9 for the opening range as a level). They were measured on a wider trade set (any open, raw bars,
  unequal periods), so they are quoted beside the new results, not used in place of them.
- Stored live alerts: counts and mean `exit_return_pct` by month, exit reason, `level_state` and
  ticker and direction (percent of the underlying, not R).
- Row counts and column shapes of the exports listed under Inputs.
- No variant below had been computed in R, on these periods, or under production's rules.

## Inputs

| Input | Source | Range |
|---|---|---|
| One-minute bars, unadjusted | `market_data_intraday` export of 2026-12-08 (432 monthly files, manifest sha256 checked by the study's loader) | 2015-01 to 2026-12-07 |
| 09:25 maps | the repository's `scripts.analysis.level_study.maps` command over that export (14,976 side rows) | sessions 2017-01-03 to 2026-12-07 |
| Baseline ledger | `scripts.analysis.level_study.trades` on main: `--entry confirmed-close-v1 --filter day-type-v1 --stop structural-v1 --ladder brief-v1 --touch touch-extremes-v1 --levels map`, first attempts only (3,609 trades) | same |
| VIX daily | `market_data_daily`, ticker `^VIX` (read-only query, 3,008 rows) | 2015-01-02 to 2026-12-11 |
| Economic calendar | `economic_events` (read-only query, 3,180 rows) | 2017-02-01 to 2026-12-31, see experiment 7 for its gaps |
| Stored live alerts | `signal_alerts` where `run_kind='live'`, SPY, QQQ and IWM (read-only query, 3,431 rows) | 2026-05-01 to 2026-12-11 |
| The brief's stored continuity | `premarket_analysis` (591 rows) | 2026-02-18 to 2026-12-11, used only to check the recomputation |

## Shared definitions

- **Baseline.** Production's rules: the brief's trigger, the confirmed five-minute close entry (a session that
  opens through its trigger is not traded), the day-type filter, the brief's structural stop, the brief's
  targets, clean bars (`touch-extremes-v1`), one attempt per side.
- **R.** Stock movement in stop distances: (exit price minus fill) over (fill minus stop), signed by side.
  No costs, fees or slippage anywhere. The headline R is the ratchet exit (`ratchet_r`); the T1-or-loss
  and hold exits and the share of trades that reach T1 are reported beside it and decide nothing.
- **Equal periods.** The 2,496 session dates of the decision set, less the earliest one, cut in order into
  five blocks of 499 session dates each: P1 to P5. P1 and P2 are the fitting blocks: every threshold
  (tercile cut points) is computed on P1 and P2 only and then fixed. P3, P4 and P5 are the test blocks.
- **R per day.** A block's summed ratchet R over 499, so a day with no trade counts as zero.
- **A filter on the baseline** keeps the baseline's traded rows that meet a condition known at or before
  the fill. Sides are independent in the baseline, so the kept rows are exactly what a rerun with the
  filter would trade.

### Pass rule A (every variant that changes which trades are taken, experiments 1 to 6)

A variant is **KEPT** only if all four hold, and is **REJECTED** otherwise:

1. its R per day is above the baseline's in each of P3, P4 and P5;
2. its R per trade is at or above the baseline's in each of P3, P4 and P5;
3. over the 1,497 test dates, the per-date difference (variant's summed ratchet R on the date minus the
   baseline's) has a mean at least 2.58 standard errors above zero;
4. it has at least 100 traded rows in each of P3, P4 and P5. A variant that fails only this is
   **NOT EVALUABLE** and is not kept.

Thirty-odd variants are tested. The 2.58 standard error bar and the every-block conditions are the guard
against keeping one by chance; no variant is added, dropped or re-thresholded after the run.

## Experiment 1: full timeframe continuity as an entry filter

Recomputed for every symbol and session as of the 09:25 brief with the brief's own function,
`lib.strat.compute_strat_status` (timeframes 1d, 1w, 1mo; clock 08:30 ET on the day; the day's own bar
excluded; the default strat configuration), over daily bars derived from the one-minute export the way
the maps command derives them. The recomputation is checked against the brief's stored
`ftfc_direction` and `ftfc_labels` for 2026-02-18 on and the agreement rate is reported.

| Variant | Filter on the baseline |
|---|---|
| 1a aligned | CALL only when `ftfc_direction` is bullish, PUT only when bearish; a mixed day trades nothing |
| 1b not against | skip a CALL when bearish and a PUT when bullish; a mixed day trades both |
| 1c all labels | CALL only when the 1d, 1w and 1mo labels are all 2U, PUT only when all are 2D |
| 1d price against period opens | the brief's `timeframe_continuity` (price-open-v1 over 1q, 1mo, 1w, latest completed close as price): CALL only when the price is above every available period open, PUT only when below every one |

## Experiment 2: the 09:30 to 10:00 window

Descriptive, by block: the first half hour's range in ATR and as a share of the day's range; how often the
rest of the day (10:00 to the close) moves the same way as the first half hour (09:30 open to the 09:59
close); how often each trigger is first crossed inside the window; the baseline's trades by fill minute
(09:35, 09:40 to 10:00, 10:05 to 10:30, later) with T1 reach and R per trade.

| Variant | Rule |
|---|---|
| 2a enter by 10:00 | baseline trades whose fill is at or before 10:00 |
| 2b later only with the first half hour | baseline trades filled by 10:00, plus later ones only when the side agrees with the first half hour's direction |
| 2c wait for 10:00 | rerun: the confirmed-close scan starts at 10:00 (first confirming group closes 10:04), everything else production's |
| 2d wait for 10:00, with the first half hour | 2c, only the side that agrees with the first half hour's direction |

## Experiment 3: opening range breakout as its own entry

Opening range = the high and low of the first 15 (and 30) clean one-minute bars. The CALL trigger is the
range high, the PUT trigger the range low. Entry is the production confirmed five-minute close, scanned
from the bar after the range forms, fill at the next bar's open, production's 11:30 cutoff. The day-type
filter is production's with one adaptation the range forces: "the opposite trigger printed first" counts
only touches after the range has formed (both extremes are touched while it forms). The stop is the
opposite extreme of the range (through `stop_structural`). Exits are the three production exits.

| Variant | Range | Ladder |
|---|---|---|
| 3a | 15 minutes | the brief's targets for the side that lie beyond the fill, in the brief's order; none means no trade |
| 3b | 15 minutes | one, two and three range heights beyond the trigger |
| 3c | 30 minutes | as 3a |
| 3d | 30 minutes | as 3b |

Each is compared with the baseline under pass rule A (trade this instead of the brief's trigger).

## Experiment 4: opening gap as a filter

Gap = (the 09:30 open minus the prior session's close) over the day's ATR. Cut points q33 and q67 are the
terciles of the absolute gap over all symbol-sessions of P1 and P2.

| Variant | Filter on the baseline |
|---|---|
| 4a skip flat opens | absolute gap at or above q33 |
| 4b large gaps only | absolute gap at or above q67 |
| 4c flat opens only | absolute gap below q33 |
| 4d with the gap | absolute gap at or above q33 and the side in the gap's direction |
| 4e against the gap | absolute gap at or above q33 and the side against the gap's direction |

## Experiment 5: volatility regime as a filter

Two measures known at 09:25: the day's ATR(14) as a percent of the prior close (terciles per symbol on P1
and P2), and the prior session's VIX close (terciles on P1 and P2). For each measure: only low, only
middle, only high, skip low, skip high (ten variants, 5a to 5j). Two more on ATR(5) over ATR(14):
5k at or above 1 (expanding), 5l below 1 (contracting).

## Experiment 6: confirmation interval

The baseline with the confirming group changed from five one-minute bars to 1, 2, 3, 10 and 15 (6a to
6e), by running the repository's trades command with `PARAMS['group_bars']` set, nothing else changed.
The fill is still the next bar's open and the cutoff still 11:30.

## Experiment 7: economic calendar and catalyst proximity

The stored calendar cannot support a study-wide day filter: it holds no row for 2023, an `FOMC` row on
every calendar day of 2024 and 2025, and CPI, NFP and PCE rows for 2024 and 2025 only. So:

- **7a (decides).** On the stored live alerts, scored as in experiment 8: skip an alert whose
  `proximity_bucket` is `imminent`, `pre`, `during` or `post`. KEPT only if the per-date difference in
  summed R (filtered minus all) is positive in each of three equal blocks of the alert dates and its mean
  over all dates is at least 2.58 standard errors above zero. Mean R by bucket and by `catalyst_session`
  is reported.
- **7b (descriptive, decides nothing).** Baseline trades on the calendar's `FOMC` dates of 2017 to 2022
  and on its CPI, NFP and PCE dates of 2024 and 2025 against all other dates of the same years.

## Experiment 8: the live signal monitor in R

The monitor stores no stop: it exits at its target, its time stop, an RSI extreme or the close. To put it
in the study's unit, each stored live alert with regular-session bars in the export (alerts through
2026-12-07) gets the study's five-minute stop at the moment it fired: the losing-side extreme of the five
completed one-minute bars before the alert, floored at 0.10 ATR from the alert price
(`stop_five_minute_floored`). Then:

- **R as stored** = the stored exit's move from `price_at_signal`, signed, over that stop distance. The
  stop is not applied, as the monitor trades. This is the headline.
- **R with the stop applied** = the same, but -1 R (or the gap open) when clean bars touch the stop
  before the stored exit time.
- **In ATR** = the stored move over the day's ATR.

Reported per alert and per day, by month, exit reason, `level_state`, distance from the alert price to
the nearest map level (within 0.10 ATR, 0.10 to 0.25, beyond), and for the first alert of each ticker,
direction and day; beside the study baseline's trades on the same dates.

**Pass rule M.** The monitor is **KEPT as proven** only if the per-date summed R as stored has a mean at
least 2.58 standard errors above zero over all alert dates and is positive in each of three equal blocks
of the alert dates. "Alerts near a level are better" is kept only if the within-0.10-ATR group's mean R
is above the beyond-0.25 group's in each of the three blocks and the pooled difference is at least 2.58
standard errors.

A full replay of the monitor through the new exit path needs the deploy the owner has not approved and is
not part of this spike.
