# fires track: result

Everything here is produced by scripts in `/tmp/claude-0/s/510220333166/scratchpad/lab/fires/`; details, columns and full tables are in `/tmp/claude-0/s/510220333166/scratchpad/lab/fires/README.md`.

Window: SPY, QQQ, IWM, every session 2015-01-02 to 2026-12-07 (3,000 sessions per ticker). No parameter was fitted anywhere in this track, so every year is an untouched test; tables are given by year and as 2015 to 2024 against 2025 to 2026.

## Deliverables

- `fires.parquet`: 45,000 production fires (the monitor's cap of 5 per ticker per session), with indicators at the fire, day ATR and markouts. Frozen at READY (06:31 ET).
- `signals_uncapped.parquet`: 439,346 signals, every bar the entry rules flag from 09:30 to about 11:10 ET.
- `fires_extended.parquet`: the same 45,000 fires plus the monitor's own exit for every one.
- `fires_full_replay.parquet`: 4,440 fires from the slow, full production replay (validation set).

## F1. Can the production replay run offline over twelve years? Supported, through a validated fast pass

The full replay (`scripts.replay_signal_monitor.replay_ticker` on a real `SignalMonitor`, stubs answering "unavailable") runs offline but costs about 11 s per ticker-session. The fast pass calls the same production indicator, strategy, exit-terms and exit-rule functions once per session instead of once per bar.

| Check | Ticker-sessions | Fires | Identical |
|---|---|---|---|
| Fires: minute, direction, conditions, RSI, VWAP side, target, time stop | 888 (one month from each year 2015 to 2025, plus 2026-09 to 12) | 4,440 | 4,440 (100%) |
| Exits: reason, bar, price, return | 888 | 4,440 | 4,440 (100%) |

## F2. Does the replay reproduce the live fires? Not supported as a like-for-like sample; the entry rules are reproduced, the selection is not

145 overlapping sessions, 2026-05-11 to 2026-12-07 (May 1 to 8 excluded).

| Measure | Value |
|---|---|
| Live fires reproduced by the capped replay, same minute +-1 and direction | 37.5% (690 of 1,838) |
| Replay fires with no live twin | 68.8% (1,497 of 2,175) |
| Live fires (inside the covered window) that sit on an uncapped replay signal, +-1 | 93.3% (1,453 of 1,557); chance level 38.2% |
| Ticker-sessions whose fires are all one direction | live 90.5%, replay 54.7% |
| Oracle one-direction gate + cap: live fires reproduced, +-1 | 68.5% (replay fires with no live twin 32.8%) |

The live monitor takes one direction per ticker per session (70.6% CALL); the offline replay cannot read whatever chooses it (the insight direction gate reads the database). Without that gate the replay spends its 5 fires in the first ten minutes (86% by 09:39), live spreads them (45% in 09:30 to 09:44).

## F3. Do the fires have an edge in history? Not supported: flat in every year, as in live

Entry at the next bar's open, day-ATR units, pooled mean, SE clustered by date.

| Sample | fires | dates | 5 min | 15 min | 30 min | close |
|---|---|---|---|---|---|---|
| Production fires, 2015 to 2026 | 45,000 | 3,000 | +0.0001 (z 0.1) | +0.0006 (z 0.3) | -0.0012 (z -0.5) | -0.0169 (z -2.5) |
| All uncapped signals, 2015 to 2026 | 439,346 | 3,000 | +0.0003 (z 1.1) | -0.0001 (z -0.1) | -0.0007 (z -0.6) | -0.0050 (z -1.3) |
| First 5 same-direction signals (live-like), 2015 to 2026 | 87,186 | 3,000 | +0.0001 (z 0.2) | +0.0010 (z 0.9) | +0.0006 (z 0.4) | -0.0031 (z -1.9) |
| Live fires themselves, May to Dec 2026 | 1,838 | 145 | -0.0051 (z -1.4) | -0.0050 (z -0.7) | -0.0054 (z -0.5) | -0.0099 (z -0.3) |

By year (production fires) 2 of 48 year-by-horizon cells have |z| above 2, with opposite signs. A 1 cent round trip is 0.0034 ATR on average, larger than every intraday mean.

## F4. Does the monitor's current exit (percent target + time stop) earn anything? Not supported

Production exit rule on all 45,000 fires. Target hit 27.2%, time stop 72.5%, RSI extreme 0.4%.

| Span | fires | dates | mean per fire, monitor's accounting | mean per fire, next-open entry |
|---|---|---|---|---|
| 2015 to 2024 | 37,740 | 2,516 | -0.0009 ATR (z -0.3) | -0.0007 ATR (z -0.3) |
| 2025 to 2026 | 7,260 | 484 | -0.0040 ATR (z -0.6) | -0.0040 ATR (z -0.6) |
| All | 45,000 | 3,000 | -0.0014 ATR (z -0.5) | -0.0012 ATR (z -0.5) |

Target-hit rate swings from 10.7% (2017) to 44.9% (2022) because the target is a fixed percent, not scaled to volatility.

## A trap found on the way

The mean of per-date means inside a direction subgroup turns mean reversion CALL at 30 minutes from -0.0030 ATR (z -0.6) into +0.0288 (z 6.5) on these fires. It is an artefact of weighting; use a pooled mean with a date-clustered SE (`stats_util.py`).

## Not run

- Signals after the monitor's 200-bar window rolls (about 11:10 ET): 15% of live fires fall outside the covered window. Covering it exactly needs the per-bar replay (about 11 s per ticker-session).
- `total_score`, strength and strat bonus for all years: present only on the 4,440 full-replay fires.
- A forecastable version of the live direction gate: its input is not in the lab data.
- The level gate and brief alignment: no brief was fed to the monitor (stubs answer "unavailable").

Variants tried: none were selected among. Tables looked at: 12 years by 4 horizons for two samples, plus strategy/direction, ticker and five time-of-day buckets; the time-of-day cells are exploratory.
