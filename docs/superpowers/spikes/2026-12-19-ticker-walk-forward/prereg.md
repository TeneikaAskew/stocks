# Does choosing tickers from past results help? A walk-forward on history

**Written:** 2026-12-19, before any command of this study was run.
**Asked for by:** the owner: no nightly SPY and QQQ against IWM split, answer it from history by walking
forward.
**Kind:** SPIKE. Analysis only. Nothing in production, `lib/` or `scripts/` changes. No pull request.

## What had already been seen

- On 2020-12-21 to 2026-12-07 (blocks P3 to P5) production's SPY and QQQ trades earned +0.108 R per
  trade and IWM's -0.006 (Welch z 2.32, all three blocks), failing Holm. That is where "drop IWM" came
  from, so those years cannot confirm it.
- The per-ticker results for 2017-01-04 to 2020-12-18 (P1 and P2) under production's rules have not
  been printed in any round. The November record printed per-ticker results under a different stop.
- No rule that picks tickers from past results has been run.

## Data

The committed ledger `docs/superpowers/spikes/2026-12-13-next-round/data/step1-trades.csv.gz`:
production's 3,609 trades on SPY, QQQ and IWM, 2017-01-04 to 2026-12-07, unadjusted one-minute bars,
clean touches, with each trade's R under production's exit on the ladder of targets beyond the fill
(`ratchet_structural`) and its risk in ATR. R is movement in stop distances. No costs.

## Question 1: does "drop IWM" hold on the years it was not found on?

Kept (SPY and QQQ) less dropped (IWM) R per trade on 2017-01-04 to 2020-12-18. Reading, frozen:
**holds** if the difference is at least 1.96 Welch standard errors above zero; **fails** if it is at
or below zero; otherwise **not shown either way**. Per-ticker R per trade by calendar year is printed
beside it with no verdict.

## Question 2: would a rule that picks tickers from the past have helped?

Each test year 2018 to 2026 is decided using only trades from before that year. 2017 is history only.

| Rule | Decision for the year |
|---|---|
| D1 Drop the worst | Do not trade the one ticker with the lowest R per trade in the history |
| D2 Keep the positive | Trade only tickers whose R per trade in the history is above zero |
| D3 Drop on evidence | Drop a ticker only if its R per trade in the history is below the other two pooled by at least 1.96 Welch standard errors; otherwise trade all three |

Each under two histories: every earlier year (expanding), and the two years before (trailing). Six
rules. Beside them, with no verdict: always drop IWM, always drop QQQ, always drop SPY.

For each rule, over the trades of 2018 to 2026:
- kept less dropped R per trade, with its Welch standard error, and the count of years in which the
  kept trades did better;
- the per-date difference in R per day and in ATR per day against trading all three, with its standard
  error by date;
- trades kept and dropped, and which ticker was dropped each year.

**Reading, frozen.** A rule **helps** if kept less dropped is at least 1.96 standard errors above zero
and the kept trades did better in at least 5 of the 9 years. Holm at 5% over the six rules is printed
beside it. A year in which a rule drops nothing counts as neither better nor worse. A rule that
passes is evidence that ticker choice from past results would have worked on history; a rule that does
not pass means the IWM gap could not have been used in time, whatever it looks like in hindsight.

## Output

`docs/superpowers/spikes/2026-12-19-ticker-walk-forward.md` and `results/`. The script reads only the
committed ledger. The nightly forward report's SPY and QQQ against IWM table is removed in the same
change.
