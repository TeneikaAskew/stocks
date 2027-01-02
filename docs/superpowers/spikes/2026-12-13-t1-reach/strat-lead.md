# The Strat lead: forward tracking beside production

**Updated through:** 2026-12-31, by the nightly forward run (`forward.sh`). Analysis only; nothing in production reads this.

**What is tracked.** The lead of the T1 reach study (`../2026-12-13-t1-reach.md`): a Strat setup bar on 15 minute bars whose range, widened by 0.10 ATR, holds a price printed in the 09:25 brief; entry on the break; stop at the setup bar's far side; T1 and T2 the brief's next prices ahead. Two versions: the 2-2 reversal, and any of 2-1-2, 3-1-2 and 2-2 with 15/60 minute continuity. Beside them, production's own trades on the same sessions. SPY, QQQ, IWM; unadjusted one-minute bars, clean touches; R is movement in stop distances; ATR per day is R times each trade's risk in ATR; no costs.

**Plans.** Ratchet: production's exit. H1: out at T1, else the stop, else the close. H2: out at T2 (T1 when there is one target), else the stop, else the close.

**How to read it (frozen 2026-12-13).** Sessions through 2026-12-07 were inside the study that found the lead, so only sessions after it (starred) are new evidence. Nothing is read before 40 of them. From then on the lead holds if its H2 R per day less production's ratchet R per day is at least 1.96 standard errors above zero by date and its H2 ATR per day is above production's ratchet ATR per day; it is dropped if its H2 R per day is below production's ratchet R per day. One trade can carry a small sample: the medians and the per-session rows are there for that.

## Running total since 2026-11-19 (29 sessions)

| Entry | Trades | A day | T1 reach | Ratchet: R per trade / per day / ATR per day | H1: R per trade / per day / ATR per day | H2: R per trade / per day / ATR per day |
|---|---|---|---|---|---|---|
| Production | 53 | 1.83 | 30% | +0.150 / +0.274 / +0.084 | +0.030 / +0.054 / +0.013 | +0.062 / +0.114 / +0.015 |
| Strat 2-2 | 135 | 4.66 | 47% | +0.294 / +1.369 / +0.297 | +0.055 / +0.254 / +0.031 | +0.119 / +0.555 / +0.109 |
| Strat any, 15/60 | 135 | 4.66 | 52% | +0.378 / +1.762 / +0.312 | +0.154 / +0.717 / +0.098 | +0.281 / +1.308 / +0.209 |

## New evidence: sessions after 2026-12-07 (17 sessions)

| Entry | Trades | A day | T1 reach | Ratchet: R per trade / per day / ATR per day | H1: R per trade / per day / ATR per day | H2: R per trade / per day / ATR per day |
|---|---|---|---|---|---|---|
| Production | 35 | 2.06 | 29% | +0.159 / +0.327 / +0.110 | +0.018 / +0.037 / +0.020 | +0.057 / +0.117 / +0.015 |
| Strat 2-2 | 77 | 4.53 | 44% | +0.318 / +1.442 / +0.174 | +0.092 / +0.417 / +0.038 | +0.179 / +0.811 / +0.056 |
| Strat any, 15/60 | 74 | 4.35 | 54% | +0.382 / +1.664 / +0.150 | +0.200 / +0.869 / +0.077 | +0.246 / +1.070 / +0.076 |

- Strat 2-2, H2 less production's ratchet: +0.484 R per day (SE 0.872, z +0.55); in ATR -0.054 per day; 17 sessions, not evaluable before 40.
- Strat any, 15/60, H2 less production's ratchet: +0.743 R per day (SE 1.022, z +0.73); in ATR -0.034 per day; 17 sessions, not evaluable before 40.

Median trade under H2 since 2026-11-19: Production -0.03 R, Strat 2-2 -1.00 R, Strat any, 15/60 -0.40 R. Largest three Strat trades under H2: QQQ 2026-11-25 CALL +6.83 R (Strat any, 15/60); SPY 2026-12-30 PUT +5.81 R (Strat 2-2); SPY 2026-12-30 PUT +5.81 R (Strat any, 15/60).

## By session (a star marks a session after the data cut)

| Session | Production: trades, reach, ratchet R, H1 R, H2 R | Strat 2-2: trades, reach, ratchet R, H1 R, H2 R | Strat any, 15/60: trades, reach, ratchet R, H1 R, H2 R |
|---|---|---|---|
| 2026-11-19 | 2, 100%, +2.64, +1.13, +1.13 | 5, 40%, +3.54, -2.43, -1.11 | 6, 67%, +4.54, -0.77, -2.11 |
| 2026-11-20 | 2, 50%, +2.47, +1.76, +1.76 | 4, 75%, +12.17, +1.39, +7.74 | 3, 100%, +11.56, +4.17, +9.88 |
| 2026-11-23 | 0 | 6, 67%, -2.00, +0.08, -0.59 | 3, 67%, +0.07, -0.13, +0.79 |
| 2026-11-24 | 2, 0%, -0.46, -0.46, -0.46 | 4, 0%, -1.50, -1.50, -1.50 | 6, 33%, +0.14, -0.61, +1.09 |
| 2026-11-25 | 2, 50%, -1.00, -0.88, -0.88 | 5, 40%, -3.22, -1.95, -1.52 | 6, 50%, +4.75, -0.17, +5.62 |
| 2026-11-27 | 0 | 4, 50%, +2.78, +1.17, +2.90 | 4, 25%, -3.00, -2.76, -0.71 |
| 2026-11-30 | 1, 0%, -0.07, -0.07, -0.07 | 6, 50%, -2.84, -1.76, -1.47 | 6, 50%, -2.84, -1.76, -1.47 |
| 2026-12-01 | 1, 0%, -1.00, -1.00, -1.00 | 6, 100%, +6.01, +2.17, +2.38 | 6, 67%, +3.46, +0.64, +0.90 |
| 2026-12-02 | 1, 0%, +0.10, +0.10, +0.10 | 6, 33%, +0.62, +1.08, +0.25 | 5, 20%, +1.58, +2.23, +3.01 |
| 2026-12-03 | 1, 0%, -0.89, -0.89, -0.89 | 3, 0%, +1.21, +1.21, +1.21 | 6, 33%, -0.74, +0.21, +0.21 |
| 2026-12-04 | 3, 0%, -0.44, -0.44, -0.44 | 6, 50%, -0.57, +1.01, -3.57 | 5, 60%, +2.56, +3.46, +3.20 |
| 2026-12-07 | 3, 67%, +1.03, +1.70, +2.05 | 3, 67%, -1.00, -0.21, -2.40 | 5, 40%, +0.72, +1.51, -0.68 |
| 2026-12-08 * | 3, 33%, -2.00, -1.29, -1.29 | 6, 67%, -1.29, +0.68, -1.43 | 6, 50%, -1.27, -0.42, -1.44 |
| 2026-12-09 * | 3, 67%, -1.00, -0.06, -3.00 | 6, 67%, +3.45, +2.01, +6.27 | 5, 20%, -4.00, -3.66, -5.00 |
| 2026-12-10 * | 1, 0%, -1.00, -1.00, -1.00 | 3, 67%, +3.82, -0.57, +0.11 | 3, 67%, +3.88, +1.57, +2.89 |
| 2026-12-11 * | 1, 0%, -1.00, -1.00, -1.00 | 4, 50%, -0.16, -1.18, -1.16 | 4, 50%, +3.97, -0.47, +2.07 |
| 2026-12-14 * | 3, 0%, -3.00, -3.00, -3.00 | 4, 25%, -3.00, -3.00, -4.00 | 4, 100%, +0.00, +1.69, +4.05 |
| 2026-12-15 * | 3, 67%, +5.54, +3.97, +5.54 | 5, 20%, +2.54, +0.05, +2.54 | 6, 17%, -5.00, -4.46, -6.00 |
| 2026-12-16 * | 2, 0%, -2.00, -2.00, -2.00 | 6, 33%, -1.96, -2.44, -2.96 | 6, 50%, +1.80, +0.02, +0.80 |
| 2026-12-17 * | 3, 67%, +6.23, +3.72, +3.72 | 1, 0%, +4.87, +4.87, +4.87 | 2, 50%, +4.87, +5.27, +3.87 |
| 2026-12-18 * | 0 | 5, 40%, +0.74, +0.89, +0.75 | 3, 67%, +3.85, +4.00, +3.86 |
| 2026-12-21 * | 1, 0%, -0.21, -0.21, -0.21 | 6, 50%, -1.59, -1.67, -0.24 | 4, 100%, +1.55, +3.23, +2.88 |
| 2026-12-22 * | 3, 0%, -0.69, -0.69, -0.69 | 6, 17%, -2.88, -2.28, -3.88 | 5, 60%, -0.76, -0.96, -2.76 |
| 2026-12-23 * | 2, 0%, -0.36, -0.36, -0.36 | 5, 60%, +10.23, +4.64, +7.36 | 5, 40%, +8.38, +2.80, +4.51 |
| 2026-12-24 * | 2, 0%, +0.06, +0.06, +0.06 | 2, 0%, -2.00, -2.00, -2.00 | 1, 100%, +0.58, +0.74, +0.58 |
| 2026-12-28 * | 2, 0%, -2.00, -2.00, -2.00 | 6, 50%, +5.24, +4.33, +5.32 | 6, 50%, -1.01, +1.17, -1.18 |
| 2026-12-29 * | 2, 0%, -0.60, -0.60, -0.60 | 6, 50%, +0.32, +1.13, -0.68 | 6, 50%, +0.86, +1.86, +0.04 |
| 2026-12-30 * | 2, 100%, +6.69, +3.43, +6.92 | 3, 67%, +8.20, +3.05, +5.93 | 3, 100%, +10.58, +4.98, +8.31 |
| 2026-12-31 * | 2, 50%, +0.91, +1.65, +0.91 | 3, 33%, -2.00, -1.43, -3.00 | 5, 40%, +0.02, -2.58, +0.70 |

Every trade is in `strat-lead-trades.csv.gz` beside this file. Rebuild: `python3 docs/superpowers/spikes/2026-12-13-t1-reach/forward_strat.py WORK START --write docs/superpowers/spikes/2026-12-13-t1-reach` on a `forward.sh` work folder.
