# Track w-noise-band: published intraday momentum for index ETFs

Development window only (bars_dev, maps_dev; 2016 bars as warm-up, results 2017-2024, test years 2019-2024).
No 2025-2026 bar, map or earlier-round result was read. All numbers per share. ATR = prior-session Wilder ATR14
built from regular-session bars (median 0.96 of the map's ATR, `atr_check.py`). Costs: "net 1c" = 1 cent per round
trip; "net 1c+1bp" = 1 cent plus 0.5 bp of price each way. z is session-clustered: per-date sums over all dates in
the window (flat days count as zero), summed across tickers when pooled.

## Verdict

**The noise-band rule reaches the bar on SPY and QQQ on development data. It does not on IWM.** Frozen rule:
the published configuration unchanged (14-session noise band x1.0, half-hour looks from 10:00, trail =
max(band, VWAP), flat at the close) on SPY and QQQ. See `FROZEN.md`.

| 2019-2024, frozen rule NB30 | trades/yr | gross ATR/date | net 1c ATR/date | z net 1c | z net 1c+1bp | years positive (net 1c) | worst year | top-10 sessions' share of net |
|---|---|---|---|---|---|---|---|---|
| SPY+QQQ pooled | 417 | +0.059 | +0.056 | 4.18 | 3.25 | 6/6 | 2019: +2.2 ATR | 33% |
| SPY | 209 | +0.029 | +0.028 | 3.58 | 2.64 | 6/6 | 2019: +0.6 ATR | 37% |
| QQQ | 209 | +0.030 | +0.028 | 4.01 | 3.25 | 6/6 | 2019: +1.5 ATR | 31% |
| IWM (not in the rule) | 237 | -0.008 | -0.011 | -1.47 | -2.17 | 2/6 | 2020: -9.3 ATR | n/a (loss) |
| all three pooled (no hindsight on tickers) | 654 | +0.051 | +0.045 | 2.52 | 1.53 | 6/6 | 2019: +5.2 ATR | 57% |

Source: `frozen_pooled.csv`, `frozen_by_ticker_year.csv` (`report.py`).

Three things to hold against that table:

1. **The ticker choice used hindsight.** A walk-forward that decided ticker inclusion from earlier years would have
   kept IWM (IWM was +13 ATR in 2017-2018). The number with no hindsight at all is the last row: z 2.5 net of
   1 cent, 1.5 after the extra basis point. The reason offered for SPY+QQQ only is that the paper and its
   follow-ups are on SPY/QQQ, and IWM lost over 2019-2024 under all three named rules (2 to 3 positive years of 6);
   that reason is post hoc. The
   runner writes IWM as a reference rule so the holdout shows whether the exclusion was right.
2. **SPY and QQQ are one bet, not two.** They trend on the same days. "Present in two tickers" is met in letter.
3. **Costs matter.** One cent is 6% of the gross per trade; the extra basis point (about 4 to 5 cents on SPY)
   takes another 21%. Per trade: gross +0.036 ATR (+0.046% of price), win rate 43%, average win 0.31 ATR,
   average loss -0.16 ATR (`extras.out`).

## (a) Noise-band breakout

### Per ticker and year, frozen rule (sum of per-share P&L in ATR units; percent = sum of per-trade percent)

| year | SPY trades | SPY gross | SPY net 1c | SPY net 1c+1bp | SPY net % | QQQ trades | QQQ gross | QQQ net 1c | QQQ net 1c+1bp | QQQ net % | IWM trades | IWM gross | IWM net 1c | IWM net % |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 2017 (pre-test) | 219 | -2.37 | -3.96 | -7.82 | -2.72 | 193 | 8.65 | 6.88 | 4.43 | 4.67 | 217 | 2.63 | 1.18 | 1.02 |
| 2018 (pre-test) | 226 | 19.90 | 19.04 | 16.67 | 22.48 | 216 | 19.31 | 18.38 | 16.79 | 31.16 | 240 | 13.20 | 12.04 | 17.60 |
| 2019 | 179 | 1.27 | 0.63 | -1.24 | 0.39 | 192 | 2.37 | 1.55 | 0.00 | 3.44 | 220 | 4.12 | 3.07 | 4.08 |
| 2020 | 191 | 8.76 | 8.39 | 7.20 | 1.81 | 204 | 7.55 | 7.13 | 6.08 | 8.28 | 234 | -8.65 | -9.33 | -36.57 |
| 2021 | 205 | 8.88 | 8.38 | 6.22 | 9.23 | 206 | 6.68 | 6.24 | 4.69 | 10.95 | 237 | 2.31 | 1.73 | 2.69 |
| 2022 | 245 | 8.84 | 8.52 | 7.20 | 15.17 | 249 | 7.41 | 7.10 | 6.13 | 16.39 | 271 | -3.14 | -3.73 | -11.04 |
| 2023 | 213 | 9.15 | 8.70 | 6.77 | 9.67 | 200 | 10.72 | 10.34 | 9.02 | 15.29 | 235 | 0.70 | -0.06 | 0.91 |
| 2024 | 219 | 7.44 | 7.00 | 4.67 | 4.81 | 201 | 10.47 | 10.14 | 8.59 | 11.70 | 224 | -7.34 | -7.98 | -14.22 |
| 2019-24 | 1252 | 44.34 | 41.62 | 30.82 | 41.09 | 1252 | 45.20 | 42.48 | 34.50 | 66.06 | 1421 | -11.99 | -16.31 | -54.14 |

- Low-volatility trend-less years are flat: 2017 lost on SPY, 2019 was about zero on both. The rule earns in
  years with range (2018, 2020 to 2024).
- SPY+QQQ: 12 of 12 half-years positive net of 1 cent, 45 of 72 months (`frozen_halfyears.csv`, `extras.out`).
- Concentration: net 84.1 ATR over six years; 56.4 without the ten best sessions, 37.5 without the twenty best.
  Not carried by a handful, but trend-following shaped: a few big days matter.
- Longs carry more than shorts (SPY+QQQ net 1c: long z 4.2, short z 1.9; both positive).
- A trade happens on 58% of sessions; 65% of trades are stopped by the trail, 35% reach the close; mean hold
  119 minutes, median 60. First trade of the day and the first re-entry earn the same per trade (+0.036 and
  +0.032 ATR); third and later +0.013.
- By entry time (`frozen_by_entry_time.csv`): 10:00 entries are 29% of trades and 41% of net; entries at 12:00
  and 13:00 are flat to negative. That is an in-sample observation, not frozen as a filter.

### The free choices, walk-forward

216 variants: lookback 14/30/60/90 x looks every 30/15/5 minutes x multiplier 0.8/1.0/1.2 x six stop types
(band on the look, band+VWAP on the look, VWAP on the look, none, band+VWAP every minute, band every minute).
`grid.py`, `analyze.py`, `variants_all.csv`.

In-sample picture, 2019-2024, all three tickers pooled: 95% of the 216 variants are positive net of 1 cent, 47%
after the extra basis point. Marginal means (net 1c, ATR per ticker-session): lookback 14 best (0.0093 vs 0.0064 /
0.0051 / 0.0057 for 30/60/90); 30-minute looks best (0.0089 vs 0.0076 at 15 and 0.0034 at 5); multiplier 0.8
slightly ahead of 1.0 and 1.2 gross but with more trades; stops: VWAP 0.0082, band+VWAP 0.0077, band 0.0067, none
0.0027 (the band and band+VWAP means include their every-minute versions). Looking at the stop every minute adds trades and loses after costs (0.0064 vs 0.0068; -0.0039 vs +0.0006
after the extra basis point). The published configuration sits in the best cell on every axis; nothing beat it by
more than noise.

Walk-forward (pick the best variant on all earlier years from 2017, score the next year):

| selection universe | in-sample (train mean, last fold) | OOS 2019-24 gross z | OOS net 1c z | OOS net 1c+1bp z | per ticker OOS net 1c z |
|---|---|---|---|---|---|
| all three tickers | +0.022 ATR per ticker-session | 2.22 | 1.91 | 1.07 | SPY 2.26, QQQ 4.03, IWM -1.68 |
| SPY+QQQ only (`trigger_rule.py`) | n/a | 3.21 | 2.99 | 2.21 | 5 of 6 years positive (2019 -4.2 ATR) |
| published config, no selection, SPY+QQQ | same rule every year | 4.45 | 4.18 | 3.25 | SPY 3.58, QQQ 4.01 |

Picks by year (all three tickers): 2019 L14/15m/x1.0/VWAP; 2020 L14/30m/x0.8/band+VWAP; 2021, 2023, 2024
L14/30m/x1.0/VWAP; 2022 L14/30m/x0.8/VWAP (`wf_picks_net_atr.csv`). The selection converges on lookback 14 and
30-minute looks and wobbles only between the VWAP trail and the band+VWAP trail. Selection adds nothing over the
published settings, so the frozen rule is the published one (zero parameters fitted here), with the VWAP-only
trail and the 15-minute grid as runner-ups.

Variants tried in this track: 216 band variants, 3 brief-level variants, 3 Gao-Han-Li-Zhou signals, plus the
monitor-state table below. The frozen
configuration was fixed by the paper before the grid was run; with a 216-way correction (z threshold about 3.7)
the SPY+QQQ net-of-1-cent z of 4.18 still clears, the z after the extra basis point (3.25) does not.

### Against the brief's trigger on the same days (2019-2024)

Timing (`trigger_overlap.csv`): the brief's side fired (first 5-minute close beyond its trigger) on 5,055
ticker-side-days; the band fired on 2,805. When both fired on the same day and side (2,515), the band was later in
90% of cases, by a median 25 minutes (5-minute band grid: later in 81%, median 25 minutes). Half of the brief's
fires are never confirmed by the band that day. The band almost never fires without the brief level having gone
first (290 cases). So the band is a later, stricter confirmation of the same breakouts, not a different set.
(The split "brief +0.21 ATR to the close when the band later confirms, -0.19 when it does not" is hindsight, since
the band firing later means price already went further. It is not a tradeable filter and is not counted.)

Is the band a better TRIGGER? Two fair tests:

1. Bare first fire, entry at the next bar, held to the close, gross (`trigger_compare.csv`):

| | brief 5m close | band, 30m look | band, 5m look |
|---|---|---|---|
| SPY to close (ATR, z) | +0.018 (1.5) | +0.013 (0.7) | -0.001 (-0.1) |
| QQQ to close | +0.018 (1.7) | +0.040 (2.5) | +0.026 (1.7) |
| IWM to close | -0.004 (-0.4) | -0.018 (-1.2) | -0.013 (-0.9) |
| SPY +60 min | +0.013 (1.8) | +0.032 (3.3) | +0.014 (1.5) |
| QQQ +60 min | +0.010 (1.5) | +0.026 (2.9) | +0.014 (1.5) |

   As a bare trigger held to the close the band is better on QQQ, not on SPY; it is better on both over the next
   hour. Not a clean win.

2. Same machinery, only the level swapped (`trigger_rule_compare.csv`): put the brief's trigger where the band is
   and keep everything else (half-hour look from 10:00, VWAP side required, trail = max(level, VWAP), re-entry,
   flat at close).

| 2019-24, net 1c (z) / net 1c+1bp (z), trades per year | noise band (frozen) | brief level, 30m look + trail | brief level, 5m look + trail | brief level, 5m look, hold to close |
|---|---|---|---|---|
| SPY | 3.46 / 2.56, 185 | 2.18 / 0.95, 352 | 1.23 / -1.32, 772 | 1.44 / 0.70, 278 |
| QQQ | 3.59 / 2.84, 199 | 3.04 / 2.04, 383 | 1.70 / -0.29, 851 | 1.35 / 0.77, 312 |
| IWM | -1.75 / -2.44, 222 | -1.28 / -2.18, 383 | -2.18 / -4.01, 871 | -0.40 / -0.91, 301 |

   (Sessions that have a map only, so the band's z differs slightly from the headline table.)

   Reading: most of the lift is the machinery, not the level. The brief's own level, looked at on the half hour
   with the VWAP side and the VWAP trail, goes from a coin flip (z about 1.4) to z 2.2 on SPY and 3.0 on QQQ net
   of 1 cent. The noise band then does the same job with half the trades, which is what survives the extra basis
   point. On the 5-minute grid neither level survives costs.

## (b) First half hour to last half hour (Gao, Han, Li, Zhou)

Registry E-16 verdict: true null on 2016-2026 (pooled beta negative, walk-forward logistic a coin flip). It left no
positive lead, so it was not extended. A one-table check from 1-minute bars agrees (`ghlz_check.csv`, 2017-2024,
trade the sign over 15:30 to the close, gross): first half hour SPY -0.3 bp (z -0.4), QQQ 0.0 (0.0), IWM -1.4
(-1.8), positive in 3 of 8 years each. The twelfth half hour is weakly positive (SPY +1.2 bp z 1.5, QQQ +1.2 z
1.4, IWM +0.7 z 0.9), under 1.5 bp gross, below the cost of a round trip. Not supported; not frozen.

## Band state against the monitor's own signals (exploratory, `monitor_state.py`, `monitor_state.csv`)

The replayed monitor signals (`$LAB/fires/signals_uncapped.parquet`, sessions 2019-2024 only, signals from 10:00 to
about 11:10 where that file's coverage ends) were tagged with the frozen rule's state at the signal bar. Markout
from the next bar's open, ATR, date-clustered z (signal-level mean, ratio estimator):

| SPY+QQQ | signals | +30 min | +60 min | to close |
|---|---|---|---|---|
| every signal, against the band state | 15,421 | -0.010 (z -1.9) | -0.022 (z -2.6) | -0.003 (z -0.1) |
| every signal, band flat | 75,608 | +0.001 (0.5) | 0.000 (0.0) | -0.005 (-0.7) |
| every signal, with the band state | 5,355 | -0.003 (-0.4) | -0.026 (-2.0) | -0.049 (-1.7) |
| first signal of the session, against | 1,148 | -0.018 (-2.6) | -0.033 (-3.4) | -0.016 (-0.8) |
| first signal of the session, with | 961 | +0.013 (1.7) | +0.002 (0.2) | -0.013 (-0.6) |

Reading: the monitor's mean-reversion signals that fade an active band state lose over the next hour on SPY/QQQ
(a veto candidate); signals in the band's direction are not improved by it. IWM shows nothing in any row. This is
36 cells looked at once, on the first 70 minutes after 10:00 only: exploratory, not frozen. A mean of per-session
means is deliberately not used here: the number of signals in a session depends on the outcome (correlation of
count with mean -0.45), which turns that statistic positive for every group.

## What this would change in the product

- **Brief card.** The 09:25 card can publish the noise band next to the level trigger: band values for 10:00,
  10:30 and so on are known at 09:30 (they need the open). The card's "confirmed" state becomes "half-hour close
  beyond the band and on the right side of VWAP", with the stop as max(band, VWAP) trailing on the half hour and
  no fixed target (the money is in holding winners to the close, as the prior study also found). The same
  half-hour + VWAP machinery applied to the existing level is the smaller change and already moves SPY/QQQ off a
  coin flip.
- **Signal monitor.** A trend-day state per ticker (LONG / SHORT / none), set at each half hour from 10:00 by the
  frozen rule, published as its own signal with its stop price (max(band, VWAP)). It does not rescue the existing
  mean-reversion fires: the only use for them the development data suggests is a veto on fires that fade an active
  band state (exploratory). SPY and QQQ only; on IWM the state carried no information in development.

## Checks and limits

- No look-ahead: `lookahead_test.py` scrambles every bar after 12:00 on 60 random days per ticker; entries, exits
  up to 12:00 and that day's bands are identical (0 mismatches of 120).
- `run_frozen.py` on 2023-01-01 to 2024-12-31 reproduces the development table exactly (SPY 2023 +8.70, 2024
  +7.00; QQQ +10.34, +10.14 net 1c).
- Fills are the next 1-minute open with no slippage beyond the stated costs. Bad-print handling: decisions use
  closes only, VWAP is close-weighted (not high/low/close), ATR uses open/close extremes, so wick-only bad prints
  cannot trigger anything; a bad close print could and was not filtered.
- Prices in the bar files look dividend-adjusted (fractional cents), so the prior close needs no ex-dividend fix;
  not verified against a second source.
- Not run: the paper's volatility-targeted sizing (results here are one share, unlevered), a per-minute stop on
  the frozen ticker set beyond the grid above, IWM-specific variants.
- The 2019-2024 result is in-sample for the ticker choice and for the decision to stake on this rule; the sealed
  2025-2026 holdout is the test.
