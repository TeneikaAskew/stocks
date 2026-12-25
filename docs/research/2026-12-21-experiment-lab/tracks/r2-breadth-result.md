# Track r2-breadth: cross-ticker confirmation known at the time of entry

Folder: `/tmp/claude-0/s/510220333166/scratchpad/lab/r2-breadth/`. Every number below comes from `breadth.py`
(H1 to H5, log in `run.log` / `breadth_stdout.txt`), `robust.py` (candidate rule checks, `robust.log`) or
`h4_sign.py` (H4 coverage, `h4_sign.log`). Run each as `python3 <script>` from the folder; `breadth.py` first.

## The short answer

1. **No cross-ticker rule clears the bar.** 22 rule variants went into four walk-forward menus. With that many tries a
   winner needs z of about 3.05; the best difference found is z 2.0.
2. **"Another ticker already triggered" (H1 as written) does nothing.** Entered after an earlier same-side fill:
   +0.035 ATR a trade against +0.023 for the rest, difference +0.011 (z 0.6). Walk-forward over eight versions:
   difference +0.011 ATR (z 0.4).
3. **The opposite-side skip rule (H2) does nothing.** The trades it would skip made +0.008 ATR (z 0.3), not a loss.
4. **Waiting for the second ticker (H3) costs two thirds of the total.** It keeps 847 of 3,591 trades and 29 of 93 ATR.
5. **Breadth without the brief (H4) does nothing and is not even monotonic.** "Both other tickers moving my way" is
   the worst of the two common classes out of sample.
6. **One exploratory lean:** a card confirmed by another ticker's same-side card on the **same or an earlier
   5-minute close** made +0.043 ATR a trade out of sample (z 2.5) against +0.006 unconfirmed (difference z 2.0).
   It is not a ticker-by-ticker regularity (SPY only), it is z 0.9 in 2017 to 2022, and it does not survive the
   count of variants.
7. **Why (H5):** "all three triggered" is not just a big-range day, but confirmation at entry has no content of its
   own. It only raises the chance the session ends as an all-three session (54% against 19%). Inside all-three
   sessions the first, unconfirmed entry earns as much as the later ones.

## Population and method

- Round-one ledger reused: `brief-advisory/ledger/trades.csv` (production `confirmed-close-v1` entry, `day-type-v1`
  filter, `structural-v1` stop, exits hold-to-close and ratchet). 3,591 trades, 1,957 sessions, 2017 to 2026, one
  trade per ticker per session.
- Baseline (take all): hold +0.0259 ATR (z 2.43), ratchet +0.0198 (z 2.07), hold +0.068 R; after 1 cent +0.0233
  (z 2.18). In sample 2017 to 2022 +0.0209 (z 1.50); out of sample 2023 to 2026 +0.0329 (z 1.97). Matches round one.
- **What is known at entry.** A trade is decided on its 5-minute confirm close (`confirm_bar`) and fills on the next
  bar's open (`entry_min`). Another ticker's card counts as "earlier" when its fill bar is before mine, and as
  "same close" when it confirmed on the same 5-minute close (all three closes print together, so this is visible
  before my fill). "Not stopped" = its structural stop had not been hit by my confirm bar. Nothing later is used.
- Breadth for H4: the other two tickers' last close at my confirm bar minus their 09:30 open, in their own ATR,
  signed by my side. 1-minute closes carried forward only (never backward); a missing 09:30 bar stays missing.
- ATR per trade = R times the stop distance in ATR. Cost = 1 cent / ATR (about 0.003 ATR).
- Standard errors: each calendar session is one cluster. Differences between two groups use the same clustering.
- Walk-forward: expanding by year, test years 2018 to 2026; on the years before Y pick the variant whose taken
  trades beat the rest by the most (hold, ATR per trade), then score year Y untouched.
- Variants tried: H1 8, H2 4, H3 3, H4 7 = 22 in walk-forward menus (two of H3's repeat H1 variants, so 20
  distinct), plus descriptive splits (classes, quintiles, time buckets, ticker, side).

## The round-one lead, reproduced (end-of-day knowledge)

| Tickers that traded that session | n | N | Hold ATR | z | Total ATR |
|---|---|---|---|---|---|
| 1 | 753 | 753 | -0.0165 | -1.0 | -12.4 |
| 2 | 1,548 | 774 | -0.0101 | -0.7 | -15.7 |
| 3 | 1,290 | 430 | +0.0940 | 4.3 | +121.2 |
| 3, all the same side | 924 | 308 | +0.1330 | 4.6 | +122.9 |
| 3, sides mixed | 366 | 122 | -0.0046 | -0.2 | -1.7 |

The whole ten-year total (+93.1 ATR) comes from the 308 sessions where all three tickers traded the same side.
(`lead_by_session_count.csv`)

## H1. Same-side confirmation at entry: not supported as written

Fixed variants, hold-to-close, ATR per trade (`h1_fixed.csv`):

| Variant | IS n | IS mean (z) | IS minus rest (z) | OOS n | OOS mean (z) | OOS minus rest (z) |
|---|---|---|---|---|---|---|
| Another ticker filled the same side earlier | 459 | +0.0303 (1.2) | +0.012 (0.5) | 388 | +0.0397 (1.5) | +0.009 (0.4) |
| ... and it is not stopped | 453 | +0.0301 (1.1) | +0.012 (0.5) | 379 | +0.0362 (1.3) | +0.004 (0.2) |
| Both others filled the same side earlier | 102 | +0.0582 (1.2) | +0.039 (0.9) | 80 | +0.1112 (1.9) | +0.083 (1.5) |
| Earlier or same 5-minute close, at least one | 1,040 | +0.0314 (1.5) | +0.021 (0.9) | 690 | +0.0632 (2.3) | +0.056 (1.9) |
| Earlier or same close, both | 291 | +0.0597 (1.3) | +0.045 (1.0) | 204 | +0.0752 (1.5) | +0.049 (1.0) |
| First or alone (no same-side card yet) | 1,037 | +0.0103 (0.7) | | 824 | +0.0075 (0.5) | |

Walk-forward over the eight variants, 2018 to 2026 (`h1_wf.csv`): the choice hopped between versions (it chased
the small "both" cells). Taken: n 504, N 320, **+0.0336 ATR (SE 0.0313, z 1.1)**, +0.077 R; the rest +0.0224.
Taken minus rest: **+0.011 ATR (z 0.4)** hold, +0.001 (z 0.0) ratchet, +0.014 R (z 0.2). Better than the rest in 6
of 9 years. "Not stopped" changes nothing: only 15 of 847 earlier confirmations were already stopped.

## H2. Opposite side already triggered (skip rule): not supported

The walk-forward picked "another ticker's opposite-side card is live at my confirm close" in every year
(`h2_wf.csv`). The trades it flags: n 324, N 242, **+0.0083 ATR (z 0.3)**, against +0.0258 for the rest. Flagged
minus rest: **-0.018 ATR (SE 0.027, z -0.6)** hold, -0.002 (z -0.1) ratchet. The flagged trades summed to +2.7 ATR
over nine years, so skipping them saves nothing. In sample the gap was -0.051 (z -1.4); out of sample -0.017
(z -0.5). Conflicts are rare (about 10% of trades) because all-three sessions are mostly one-sided.

## H3. Waiting rule (skip the first ticker): not supported

Totals over 2017 to 2026, hold (`h3_fixed.csv`, `h3_by_year.csv`):

| Rule | Trades | Total ATR | Per trade (z) | Minus rest (z) |
|---|---|---|---|---|
| Take all | 3,591 | +93.1 | +0.0259 (2.4) | |
| Skip the first same-side fill, take later ones | 847 | +29.3 | +0.0346 (1.8) | +0.011 (0.6) |
| Skip the first fill of either side | 1,145 | +31.5 | +0.0276 (1.8) | +0.002 (0.1) |
| Take when not alone at the confirm close (ties count) | 1,730 | +76.3 | +0.0441 (2.6) | +0.035 (2.0) |

The literal waiting rule gives up 64 ATR of the 93 for a per-trade gain inside the noise. The walk-forward (three
variants) chose the third row every year; it is the exploratory candidate described below.

## H4. Breadth at the entry minute without the brief: not supported

Three classes by the sign of the other two tickers' move since the open, all 3,591 trades
(`h4_sign_classes_fullcoverage.csv`):

| Class (share) | IS n | IS hold ATR (z) | OOS n | OOS hold ATR (z) |
|---|---|---|---|---|
| Both with the trade (65%) | 1,429 | +0.0206 (1.1) | 898 | +0.0253 (1.2) |
| Mixed (25%) | 467 | +0.0284 (1.2) | 435 | +0.0683 (2.4) |
| Both against (10%) | 181 | +0.0036 (0.1) | 181 | -0.0144 (-0.5) |

The best class out of sample is "mixed", which is the opposite of the hypothesis. Walk-forward over seven filters
in ATR units (3,253 trades where both other tickers have a map that day; `h4_wf.csv`): picked "both others more
than 0.10 ATR my way" in 8 of 9 years. Taken: n 1,100, N 714, **+0.0360 ATR (z 1.7)**; rest +0.0160. Taken minus
rest **+0.020 ATR (z 0.9)** hold, +0.006 (z 0.3) ratchet; better in 5 of 9 years. Quintiles of the mean
other-ticker move are flat (+0.014, +0.013, +0.011, +0.048, +0.033; `h4_quintiles.csv`). "Skip when both are
against" removes 10% of trades worth about zero.

## H5. Is "all three triggered" a big-range-day proxy? Partly; and confirmation adds nothing beyond it

- All-three sessions have only slightly more range: mean close-based day range 0.80, 0.88, 0.93 ATR for one, two,
  three tickers. Entry time is the same (median 10 to 15 minutes after the open).
- Regression of hold ATR, session-clustered (`h5_regressions.csv`): all-three alone +0.106 (z 4.3); with the day's
  realised range added +0.080 (z 3.6), range itself +0.33 ATR per ATR of range (z 6.7). So range explains a
  quarter of it, not all of it.
- Range tercile by all-three (`h5_range_x_all3.csv`): high-range days +0.282 (all three) against +0.117 (not);
  low-range days -0.068 against -0.085. Both facts are known only at the close.
- Confirmation at entry (same or earlier close) with entry-time buckets: +0.035 (z 1.97) becomes +0.036 (z 1.93);
  adding range-so-far at entry +0.035 (z 1.88). It is not a time-of-day artefact. Within buckets the gap is
  +0.015 (09:35, z 0.4), +0.057 (09:40 to 09:45, z 1.5), +0.011 (09:50 to 10:00, z 0.3), +0.064 (after 10:00,
  z 1.9): same sign everywhere, never significant alone (`h5_time_bucket_diffs.csv`).
- Add all-three and day range to that regression and confirmation falls to **-0.004 (z -0.2)**.
- Inside all-three sessions (`h5_within_all3.csv`): first entry +0.115 ATR (z 3.9), later entries +0.071 (z 2.9);
  unconfirmed at entry +0.096, confirmed +0.093. Outside them: confirmed -0.013, unconfirmed -0.012.
- So confirmation works only as a forecast of the session type: 54% of confirmed entries end in an all-three
  session (44% same side) against 19% (8%) of unconfirmed ones (`robust_candidate.csv`).

## The rule I would ship if one had survived, and why it does not

**Candidate:** take a brief card only when at least one other ticker's same-side card has confirmed on the same or
an earlier 5-minute close. Structural stop, hold to the close.

Walk-forward 2018 to 2026 (chosen in every training window of the H3 menu; `h3_wf.csv`, `robust_candidate.csv`):

| | n | N | Mean ATR | SE | z | After 1 cent (z) | R (z) |
|---|---|---|---|---|---|---|---|
| Candidate, hold | 1,642 | 960 | +0.0428 | 0.0173 | 2.47 | +0.0405 (2.34) | +0.097 (2.37) |
| Candidate, ratchet | 1,642 | 960 | +0.0311 | | 2.01 | +0.0288 (1.86) | |
| Unconfirmed trades, hold | 1,732 | 1,475 | +0.0064 | 0.0104 | 0.62 | +0.0040 (0.38) | +0.036 (1.20) |
| Take all, hold | 3,374 | 1,829 | +0.0241 | 0.0109 | 2.21 | +0.0218 (1.99) | +0.066 (2.39) |

Candidate minus unconfirmed: +0.036 ATR (SE 0.018, z 1.99) hold; +0.027 (z 1.61) ratchet; +0.062 R (z 1.35).
Total: 70.2 ATR on 1,642 trades against 81.4 ATR on 3,374 for take-all.

Why it stays exploratory:

- 22 variants were tried; the bar is z 3.05 and the difference is z 2.0. In the H1 menu of eight the walk-forward
  did not even pick it.
- In sample (2017 to 2022) the gap is +0.021 (z 0.9); the result leans on 2023 to 2026 (+0.056, z 1.9), mainly
  2025 and 2026. It loses to the unconfirmed trades in 2021, 2022 and 2024.
- It is one ticker: SPY confirmed +0.058 against +0.004 unconfirmed; QQQ +0.033 against +0.034; IWM +0.034 against
  -0.012.
- The gain is in the same-close ties (+0.053, n 883), not in "already triggered" (+0.035, n 847). The ties are
  411 sessions, so the effective sample is small.
- H5 shows there is no mechanism beyond guessing the session type.

## Caveats

- Confirmation counts only cards that traded under the production filter; cards that crossed but were filtered
  out are not counted as confirmation.
- One trade per ticker per session in this ledger, so "opposite side" always means a different ticker.
- H4 in ATR units covers 3,253 trades (338 have another ticker without a map that day); the sign-only table
  covers all 3,591 and says the same.
- The ledger and its exits were verified in round one; I did not rebuild them.

## Files

`breadth.py`, `robust.py`, `h4_sign.py`; `baseline.csv`, `lead_by_session_count.csv`, `h1_fixed.csv`, `h1_wf.csv`,
`h2_fixed.csv`, `h2_wf.csv`, `h3_fixed.csv`, `h3_wf.csv`, `h3_by_year.csv`, `h4_classes.csv`, `h4_fixed.csv`,
`h4_wf.csv`, `h4_quintiles.csv`, `h4_sign_classes_fullcoverage.csv`, `h5_within_all3.csv`, `h5_range_x_all3.csv`,
`h5_time_x_confirm.csv`, `h5_time_bucket_diffs.csv`, `h5_regressions.csv`, `robust_candidate.csv`,
`robust_diffs.csv`, `robust_by_year.csv`, `trades_with_breadth.csv` (trade ledger with every at-entry flag).
