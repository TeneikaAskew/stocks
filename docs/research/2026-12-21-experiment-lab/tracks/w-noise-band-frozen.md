# FROZEN rule: noise-band intraday momentum (track w-noise-band)

Frozen 2026-12-21 before any 2025-2026 bar or map was read. Runner: `run_frozen.py` (no fitting, no pickle;
every parameter is a constant in that file). Development evidence: `RESULT.md`.

## The rule to stake on: NB30 (SPY and QQQ)

This is the published Zarattini-Aziz-Barbon configuration, unchanged. Nothing in it was tuned here.

**Before the open (per ticker).** For every minute of the regular session, take the last 14 sessions and average
the absolute move from that session's 09:30 open to that minute's close, as a fraction of the open. Call it the
noise for that minute (it grows through the day; half days simply have no minutes after 13:00).

**Bands (known at 09:30, one value per minute).**
- Upper band = max(today's 09:30 open, prior session close) x (1 + noise for that minute).
- Lower band = min(today's 09:30 open, prior session close) x (1 - noise for that minute).
- Multiplier on the noise: 1.0.

**Session VWAP.** Volume-weighted average of 1-minute closes from 09:30 up to the decision minute.

**Decision times.** Every half hour from 10:00 to 15:30 ET (12 looks a day), using the close of the 1-minute bar
that ends at that time (09:59 bar for 10:00, and so on). Nothing is done between looks.

**Entry.** At a look, if flat (or short): go LONG when the price is above the upper band AND above VWAP. If flat
(or long): go SHORT when the price is below the lower band AND below VWAP. Fill at the open of the next 1-minute
bar. A long flips straight to a short (and back) if the opposite condition is met at a look. Last entry look 15:30.

**Stop (trailing, looked at on the half hour only).** Long: exit at the next bar's open when the price at a look
is at or below max(upper band, VWAP). Short: exit when it is at or above min(lower band, VWAP). Re-entry is allowed
at a later look if the entry condition is met again.

**Exit.** Otherwise flat at the session close (15:59 bar close; 12:59 on half days). Never held overnight.

**No other filter.** No day-type filter, no volatility filter, no time-of-day filter, both sides.

**Units reported.** Per share. ATR = Wilder 14-day ATR of the prior session computed from regular-session bars
(about 4% smaller than the map's ATR). R in the output file = P&L / max(|entry - trail level at entry|, 0.10 ATR);
the trail starts very close to the entry, so R is a weak unit for this rule: judge it in ATR and percent.

**Tickers.** SPY and QQQ. IWM is NOT part of the frozen rule: on development data the same rule lost on IWM
(2 positive years of 6). That exclusion was made with hindsight on the development window (see RESULT.md); the
runner writes IWM as `NB30_IWM_ref` so the holdout can show whether the exclusion was right.

**What the holdout must show for it to count** (pre-stated): SPY+QQQ net of 1 cent positive, date-clustered z of
the per-date sum at least 2 over 2025-01-01 to 2026-12-07, both tickers positive, and still positive after adding
0.5 bp each way. Development reference: mean +0.056 ATR per date (two tickers summed) net of 1 cent, z 4.2;
about 0.034 ATR per trade; about 209 trades a year per ticker; win rate 43%.

## Runner-up 1: NB30_vwaptrail (SPY, QQQ)

Same bands, same looks, same entry. Trail is VWAP only (long exits when the half-hour price is at or below VWAP;
short when at or above). Fewer trades (about 178 a year per ticker), same edge per date. The walk-forward selection
picked this stop in most test years.

## Runner-up 2: NB15 (SPY, QQQ)

NB30 with looks every 15 minutes from 10:00 to 15:30 (stop also looked at every 15 minutes). More trades (about
270 a year per ticker), similar gross, more cost drag.

## How to run

```
python3 run_frozen.py <bars_dir> <maps_file_dir> <start YYYY-MM-DD> <end YYYY-MM-DD> <out.csv>
```

`<maps_file_dir>` is accepted and not read. Six months of bars before `<start>` are read as warm-up. Output: one row
per trade with rule, ticker, session_date, entry_time_et, side, entry, stop, exit_time_et, exit_price, R, atr_units,
pct_of_price, net_atr_1c, net_atr_1c_plus_halfbp_each_way, net_R_1c, atr. Tested on 2023-01-01 to 2024-12-31:
`frozen_2023_2024.csv`, summary in `run_frozen_2023_2024.out` (matches the development table to the cent).
