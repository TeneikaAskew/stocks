"""Unit tests for gcp/fetchers/compute_earnings_reactions.py

Focus on the pure-compute layer (`normalize_timing`, `compute_reaction`)
which can be tested without Cloud SQL.

Covers:
- AMC happy path (post-market reporter)
- BMO happy path (pre-market reporter)
- Timing normalization (various source formats)
- Edge cases: missing D-1, missing D+1, missing D+5/D+10, no D-10
- Reversal flag firing correctly
- Direction consistency edge cases (zero reaction_gap)
"""
from datetime import date, timedelta

import pandas as pd
import pytest

from gcp.fetchers.compute_earnings_reactions import (
    normalize_timing,
    compute_reaction,
)


# ────────────────────────────────────────────────────────────
# normalize_timing — resolves reaction_basis from the two sources
# ────────────────────────────────────────────────────────────

class TestNormalizeTiming:
    def test_report_time_pre_market_wins(self):
        assert normalize_timing('pre-market', None) == 'BMO'

    def test_report_time_post_market_wins(self):
        assert normalize_timing('post-market', None) == 'AMC'

    def test_report_time_takes_precedence_over_calendar(self):
        # AV report_time says BMO, calendar says postmarket
        # AV wins over calendar (Yahoo not present)
        assert normalize_timing('pre-market', 'postmarket') == 'BMO'

    def test_calendar_fallback_premarket(self):
        assert normalize_timing(None, 'premarket') == 'BMO'

    def test_calendar_fallback_postmarket(self):
        assert normalize_timing(None, 'postmarket') == 'AMC'

    def test_both_missing_is_unavailable(self):
        assert normalize_timing(None, None) is None

    def test_unknown_value_falls_through(self):
        # 'unknown' is not in the recognized list → falls back to next source
        assert normalize_timing('unknown', 'premarket') == 'BMO'

    def test_both_unknown_is_unavailable(self):
        assert normalize_timing('unknown', 'unknown') is None

    def test_case_insensitive(self):
        assert normalize_timing('Pre-Market', None) == 'BMO'
        assert normalize_timing('POST-MARKET', None) == 'AMC'

    def test_whitespace_handled(self):
        assert normalize_timing('  pre-market  ', None) == 'BMO'

    def test_empty_string_falls_through(self):
        assert normalize_timing('', 'postmarket') == 'AMC'

    # ── Yahoo precedence tests (added 2026-05-01 per user directive) ──

    def test_yahoo_overrides_av_disagreement(self):
        """The NVDA 2026-02-25 case: AV=pre-market (wrong), Yahoo=post-market.
        Yahoo wins. This is the exact bug the directive came from."""
        result = normalize_timing(
            report_time='pre-market',
            earnings_time=None,
            yahoo_report_time='post-market',
        )
        assert result == 'AMC'

    def test_yahoo_overrides_av_other_direction(self):
        """Yahoo says BMO, AV says AMC — Yahoo wins."""
        result = normalize_timing(
            report_time='post-market',
            earnings_time='postmarket',
            yahoo_report_time='pre-market',
        )
        assert result == 'BMO'

    def test_yahoo_missing_falls_back_to_av(self):
        """When yahoo_report_time is None, AV report_time is the source."""
        result = normalize_timing(
            report_time='post-market',
            earnings_time=None,
            yahoo_report_time=None,
        )
        assert result == 'AMC'

    def test_yahoo_present_av_missing(self):
        """Yahoo alone is sufficient when AV is missing."""
        result = normalize_timing(
            report_time=None,
            earnings_time=None,
            yahoo_report_time='pre-market',
        )
        assert result == 'BMO'

    def test_yahoo_unknown_falls_through_to_av(self):
        """Yahoo 'unknown' value falls through to AV (next in precedence)."""
        result = normalize_timing(
            report_time='post-market',
            earnings_time=None,
            yahoo_report_time='unknown',
        )
        assert result == 'AMC'


# ────────────────────────────────────────────────────────────
# compute_reaction — core math
# ────────────────────────────────────────────────────────────

def _bars(prices_per_day):
    """Build a daily OHLCV DataFrame from a list of (date, o, h, l, c) tuples."""
    rows = [
        {'date': d, 'open': o, 'high': h, 'low': l, 'close': c, 'volume': 100_000}
        for d, o, h, l, c in prices_per_day
    ]
    return pd.DataFrame(rows)


def _eps(reported_date, ticker='TEST', surprise_pct=2.5):
    return {
        'ticker': ticker,
        'fiscal_date_ending': date(2026, 1, 31),
        'reported_date': reported_date,
        'reported_eps': 2.05,
        'estimated_eps': 2.00,
        'surprise_pct': surprise_pct,
    }


class TestComputeReactionAMC:
    """AMC: report drops 4:15 PM on D. Reaction = D+1 open vs D close."""

    def _build_bars(self):
        # 15 trading days, simple linear, with a clear "earnings reaction" on D+1.
        # D = 2026-03-04 (Wednesday). Need D-10..D+10.
        return _bars([
            # D-10..D-1 — drift up from 100 to 110
            (date(2026, 2, 18), 100.0, 101.0, 99.5, 100.5),
            (date(2026, 2, 19), 100.5, 102.0, 100.0, 101.0),
            (date(2026, 2, 20), 101.0, 103.0, 100.5, 102.0),
            (date(2026, 2, 23), 102.0, 104.0, 101.5, 103.0),
            (date(2026, 2, 24), 103.0, 105.0, 102.5, 104.0),
            (date(2026, 2, 25), 104.0, 106.0, 103.5, 105.0),
            (date(2026, 2, 26), 105.0, 107.0, 104.5, 106.0),
            (date(2026, 2, 27), 106.0, 108.0, 105.5, 107.0),
            (date(2026, 3, 2),  107.0, 109.0, 106.5, 108.0),
            (date(2026, 3, 3),  108.0, 110.5, 107.5, 110.0),  # D-1 close = 110
            # D — report day (AMC report drops at 4:15 PM)
            (date(2026, 3, 4),  110.5, 112.0, 109.5, 111.0),  # close = 111
            # D+1 — gap up (the reaction)
            (date(2026, 3, 5),  120.0, 125.0, 119.0, 122.0),  # open = 120 (gap +8.1%)
            # D+2..D+5 — fade slightly
            (date(2026, 3, 6),  121.0, 122.0, 119.5, 121.5),
            (date(2026, 3, 9),  121.0, 123.0, 120.0, 122.5),
            (date(2026, 3, 10), 122.0, 123.5, 121.0, 123.0),
            (date(2026, 3, 11), 122.5, 124.0, 121.0, 123.5),  # D+5 close = 123.5
            (date(2026, 3, 12), 123.0, 124.5, 122.0, 123.0),
            (date(2026, 3, 13), 122.5, 124.0, 121.5, 122.0),
            (date(2026, 3, 16), 121.0, 123.0, 120.0, 121.5),
            (date(2026, 3, 17), 121.5, 122.0, 120.0, 120.5),
            (date(2026, 3, 18), 120.0, 121.5, 119.0, 121.0),  # D+10 close = 121
        ])

    def test_amc_reaction_gap_is_d1_open_vs_d_close(self):
        df = self._build_bars()
        r = compute_reaction(_eps(date(2026, 3, 4)), df, 'AMC')
        assert r is not None
        # post_gap = (120.00 - 111.00) / 111.00 * 100 ≈ 8.1081
        assert abs(r['post_gap_pct'] - 8.1081) < 0.01
        assert abs(r['reaction_gap_pct'] - 8.1081) < 0.01
        assert r['reaction_basis'] == 'AMC'
        # Anchor for AMC = D+1 open
        assert r['reaction_anchor_price'] == 120.0

    def test_amc_sustain_5d_anchored_at_d_plus_1_open(self):
        df = self._build_bars()
        r = compute_reaction(_eps(date(2026, 3, 4)), df, 'AMC')
        # sustain_5d = (D+5 close 123.5 - D+1 open 120.0) / 120.0 * 100 ≈ 2.917%
        assert abs(r['sustain_5d_pct'] - 2.9167) < 0.01

    def test_amc_pre_drift_10d(self):
        df = self._build_bars()
        r = compute_reaction(_eps(date(2026, 3, 4)), df, 'AMC')
        # D-10 close = 100.5 (from 2026-02-18). D-1 close = 110.0
        # drift = (110.0 - 100.5) / 100.5 ≈ 9.45%
        assert r['d_minus_10_close'] == 100.5
        assert r['d_minus_1_close'] == 110.0
        assert abs(r['pre_earnings_drift_10d_pct'] - 9.4527) < 0.01

    def test_amc_pre_drift_5d_and_3d(self):
        """Added 2026-05-14 with the pre-earnings drift pipeline. Pins
        the new D-5/D-3 close columns + drift_5d_pct / drift_3d_pct."""
        df = self._build_bars()
        r = compute_reaction(_eps(date(2026, 3, 4)), df, 'AMC')
        # D = 2026-03-04 → D-5 = 2026-02-25 (close 105.0), D-3 = 2026-02-27 (close 107.0)
        # D-1 close = 110.0
        assert r['d_minus_5_close'] == 105.0
        assert r['d_minus_3_close'] == 107.0
        assert r['d_minus_2_close'] == 108.0
        # drift_5d_pct = (110 - 105) / 105 ≈ 4.762
        # drift_3d_pct = (110 - 107) / 107 ≈ 2.804
        assert abs(r['drift_5d_pct'] - 4.7619) < 0.01
        assert abs(r['drift_3d_pct'] - 2.8037) < 0.01

    def test_amc_pre_drift_flags(self):
        """The two derived booleans on the pre-drift row."""
        df = self._build_bars()
        r = compute_reaction(_eps(date(2026, 3, 4)), df, 'AMC')
        # Both drift_5d (+4.76) and drift_3d (+2.80) are positive and
        # drift_5d magnitude > 1% → consistent_5d True.
        assert r['pre_drift_consistent_5d'] is True
        # drift_5d > 0 AND reaction_gap > 0 → no reversal
        assert r['pre_drift_reverses_into_gap'] is False

    def test_amc_pre_window_intraday_high_low(self):
        """Added 2026-05-14. Intraday max_high / min_low over each pre-window,
        anchored at the D-N close (symmetric with post-earnings max_high_*d_pct
        and min_low_*d_pct). Captures 'ran and gave back' patterns that pure
        close-to-close drift misses."""
        df = self._build_bars()
        r = compute_reaction(_eps(date(2026, 3, 4)), df, 'AMC')

        # 5d pre-window (D-5=2/25 .. D-1=3/3):
        #   bars: 2/25 (high 106, low 103.5), 2/26 (107, 104.5),
        #         2/27 (108, 105.5), 3/2 (109, 106.5), 3/3 (110.5, 107.5)
        #   max(high) = 110.5, min(low) = 103.5
        #   anchor = D-5 close = 105
        #   max_high_pre_5d_pct = (110.5 - 105) / 105 * 100 ≈ 5.238
        #   min_low_pre_5d_pct  = (103.5 - 105) / 105 * 100 ≈ -1.429
        assert abs(r['max_high_pre_5d_pct'] - 5.2381) < 0.01
        assert abs(r['min_low_pre_5d_pct']  - (-1.4286)) < 0.01

        # 3d pre-window (D-3=2/27 .. D-1=3/3): highs [108,109,110.5], lows [105.5,106.5,107.5]
        #   anchor = D-3 close = 107
        #   max_high_pre_3d_pct = (110.5 - 107) / 107 * 100 ≈ 3.271
        #   min_low_pre_3d_pct  = (105.5 - 107) / 107 * 100 ≈ -1.402
        assert abs(r['max_high_pre_3d_pct'] - 3.2710) < 0.01
        assert abs(r['min_low_pre_3d_pct']  - (-1.4019)) < 0.01

        # 10d pre-window (D-10=2/18 .. D-1=3/3):
        #   max(high) across 10 bars = 110.5 (3/3)
        #   min(low) across 10 bars = 99.5 (2/18)
        #   anchor = D-10 close = 100.5
        #   max_high_pre_10d_pct = (110.5 - 100.5) / 100.5 * 100 ≈ 9.950
        #   min_low_pre_10d_pct  = (99.5  - 100.5) / 100.5 * 100 ≈ -0.995
        assert abs(r['max_high_pre_10d_pct'] - 9.9502) < 0.01
        assert abs(r['min_low_pre_10d_pct']  - (-0.9950)) < 0.01

    def test_amc_max_run_and_drawdown(self):
        df = self._build_bars()
        r = compute_reaction(_eps(date(2026, 3, 4)), df, 'AMC')
        # On D+1: open=120, high=125, low=119
        # max_run = (125 - 120) / 120 * 100 ≈ 4.17%
        # max_drawdown = (119 - 120) / 120 * 100 ≈ -0.83%
        assert abs(r['reaction_max_run_pct'] - 4.1667) < 0.01
        assert abs(r['reaction_max_drawdown_pct'] - (-0.8333)) < 0.01

    def test_amc_direction_consistent(self):
        df = self._build_bars()
        r = compute_reaction(_eps(date(2026, 3, 4)), df, 'AMC')
        # reaction_gap +8.1%, sustain_5d +2.9% — same sign
        assert r['direction_consistent_5d'] is True
        assert r['is_reversal_5d'] is False


class TestComputeReactionBMO:
    """BMO: report drops 6:30 AM on D. Reaction = D open vs D-1 close."""

    def _build_bars(self):
        return _bars([
            (date(2026, 1, 21), 100.0, 101.0, 99.5, 100.5),
            (date(2026, 1, 22), 100.5, 102.0, 100.0, 101.0),
            (date(2026, 1, 23), 101.0, 103.0, 100.5, 102.0),
            (date(2026, 1, 26), 102.0, 104.0, 101.5, 103.0),
            (date(2026, 1, 27), 103.0, 105.0, 102.5, 104.0),
            (date(2026, 1, 28), 104.0, 106.0, 103.5, 105.0),
            (date(2026, 1, 29), 105.0, 107.0, 104.5, 106.0),
            (date(2026, 1, 30), 106.0, 108.0, 105.5, 107.0),
            (date(2026, 2, 2),  107.0, 109.0, 106.5, 108.0),
            (date(2026, 2, 3),  108.0, 110.5, 107.5, 110.0),  # D-1 close = 110
            # D — report drops 6:30 AM, market opens with a big gap
            (date(2026, 2, 4),  120.0, 125.0, 118.0, 122.0),  # open=120 (gap +9.09%), close=122
            # D+1..D+5
            (date(2026, 2, 5),  121.5, 123.0, 119.0, 119.5),
            (date(2026, 2, 6),  119.0, 121.0, 118.5, 120.5),
            (date(2026, 2, 9),  120.0, 122.0, 119.0, 121.0),
            (date(2026, 2, 10), 121.0, 122.5, 120.0, 121.5),
            (date(2026, 2, 11), 121.0, 123.0, 120.0, 122.5),  # D+5 (sustain anchor=D close=122; sustain ≈ +0.41%)
            (date(2026, 2, 12), 122.0, 124.0, 121.0, 123.0),
            (date(2026, 2, 13), 122.5, 123.5, 121.5, 122.0),
            (date(2026, 2, 17), 121.0, 122.0, 119.5, 120.5),
            (date(2026, 2, 18), 120.0, 121.0, 119.0, 119.5),
        ])

    def test_bmo_reaction_gap_is_d_open_vs_d_minus_1_close(self):
        df = self._build_bars()
        r = compute_reaction(_eps(date(2026, 2, 4)), df, 'BMO')
        assert r is not None
        # pre_gap = (120 - 110) / 110 * 100 ≈ 9.0909%
        assert abs(r['pre_report_gap_pct'] - 9.0909) < 0.01
        assert abs(r['reaction_gap_pct'] - 9.0909) < 0.01
        assert r['reaction_basis'] == 'BMO'
        # Anchor for BMO = D close
        assert r['reaction_anchor_price'] == 122.0

    def test_bmo_sustain_5d_anchored_at_d_close(self):
        df = self._build_bars()
        r = compute_reaction(_eps(date(2026, 2, 4)), df, 'BMO')
        # For BMO, D+5 means "5 trading days after D" = d_idx + 0 + 5 = d_idx + 5
        # In our bars D is at index 10, so D+5 is at index 15 (2026-02-11)
        # close at D+5 = 122.5; anchor = 122.0
        # sustain = (122.5 - 122.0) / 122.0 ≈ 0.41%
        assert abs(r['sustain_5d_pct'] - 0.4098) < 0.01

    def test_bmo_max_run_uses_d_high(self):
        df = self._build_bars()
        r = compute_reaction(_eps(date(2026, 2, 4)), df, 'BMO')
        # On D: open=120, high=125
        # max_run = (125 - 120) / 120 * 100 ≈ 4.17%
        assert abs(r['reaction_max_run_pct'] - 4.1667) < 0.01

    def test_bmo_post_gap_still_computed_for_completeness(self):
        df = self._build_bars()
        r = compute_reaction(_eps(date(2026, 2, 4)), df, 'BMO')
        # post_gap = (D+1 open 121.5 - D close 122) / 122 = -0.41%
        # We compute this even though reaction_gap uses pre_gap for BMO
        assert abs(r['post_gap_pct'] - (-0.4098)) < 0.01


class TestComputeReactionEdgeCases:
    def test_missing_d_minus_1_returns_none(self):
        """Reported_date is the very first bar — no D-1 available."""
        df = _bars([
            (date(2026, 3, 4), 100.0, 102.0, 99.0, 101.0),
            (date(2026, 3, 5), 105.0, 107.0, 104.0, 106.0),
        ])
        r = compute_reaction(_eps(date(2026, 3, 4)), df, 'AMC')
        assert r is None

    def test_missing_d_plus_1_returns_none(self):
        """Reported_date is the very last bar — no D+1 available."""
        df = _bars([
            (date(2026, 3, 3), 99.0, 100.5, 98.5, 100.0),
            (date(2026, 3, 4), 100.0, 102.0, 99.0, 101.0),
        ])
        r = compute_reaction(_eps(date(2026, 3, 4)), df, 'AMC')
        assert r is None

    def test_empty_daily_returns_none(self):
        r = compute_reaction(_eps(date(2026, 3, 4)), pd.DataFrame(), 'AMC')
        assert r is None

    def test_reported_date_after_window_returns_none(self):
        df = _bars([
            (date(2026, 1, 1), 100.0, 101.0, 99.0, 100.5),
            (date(2026, 1, 2), 100.5, 101.5, 100.0, 101.0),
        ])
        r = compute_reaction(_eps(date(2026, 6, 1)), df, 'AMC')
        assert r is None

    def test_no_d_minus_10_leaves_drift_null_but_returns_row(self):
        """Window only has D-1, D, D+1 — drift_10d should be null but row is OK."""
        df = _bars([
            (date(2026, 3, 3), 99.0, 100.5, 98.5, 100.0),
            (date(2026, 3, 4), 100.0, 102.0, 99.0, 101.0),
            (date(2026, 3, 5), 105.0, 107.0, 104.0, 106.0),
        ])
        r = compute_reaction(_eps(date(2026, 3, 4)), df, 'AMC')
        assert r is not None
        assert r['d_minus_10_close'] is None
        assert r['pre_earnings_drift_10d_pct'] is None
        # But the reaction itself is computed
        assert r['reaction_gap_pct'] is not None

    def test_no_d_plus_5_leaves_sustain_null_but_returns_row(self):
        df = _bars([
            (date(2026, 3, 3), 99.0, 100.5, 98.5, 100.0),
            (date(2026, 3, 4), 100.0, 102.0, 99.0, 101.0),
            (date(2026, 3, 5), 105.0, 107.0, 104.0, 106.0),
            (date(2026, 3, 6), 106.0, 108.0, 105.0, 107.0),
        ])
        r = compute_reaction(_eps(date(2026, 3, 4)), df, 'AMC')
        assert r is not None
        assert r['sustain_5d_pct'] is None
        assert r['sustain_3d_pct'] is None
        # Reaction still valid
        assert r['reaction_gap_pct'] is not None
        # Direction consistency requires sustain_5d, so it should be None too
        assert r['direction_consistent_5d'] is None
        assert r['is_reversal_5d'] is None

    def test_reversal_detected_when_gap_up_then_dump(self):
        """post_gap +8%, sustain_5d -10% — sign flip + magnitude meets threshold"""
        df = _bars([
            (date(2026, 3, 3), 100.0, 101.0, 99.0, 100.0),
            (date(2026, 3, 4), 100.0, 102.0, 99.0, 100.0),  # D close = 100
            (date(2026, 3, 5), 108.0, 110.0, 107.0, 109.0),  # D+1 open = 108 (gap +8%)
            (date(2026, 3, 6), 108.0, 109.0, 105.0, 105.0),
            (date(2026, 3, 9), 105.0, 106.0, 100.0, 100.0),
            (date(2026, 3, 10), 100.0, 101.0, 95.0, 96.0),
            (date(2026, 3, 11), 96.0, 98.0, 95.0, 97.0),
            (date(2026, 3, 12), 97.2, 98.0, 96.5, 97.20),  # D+5 — anchor was 108
            # sustain_5d = (97.20 - 108) / 108 = -10.0%, |sustain| > 0.5*|gap|
        ])
        r = compute_reaction(_eps(date(2026, 3, 4)), df, 'AMC')
        assert r is not None
        assert r['reaction_gap_pct'] > 0
        assert r['sustain_5d_pct'] < 0
        assert r['direction_consistent_5d'] is False
        assert r['is_reversal_5d'] is True

    def test_no_reversal_when_magnitude_below_threshold(self):
        """post_gap +8%, sustain_5d -1% — sign flip but magnitude too small"""
        df = _bars([
            (date(2026, 3, 3), 100.0, 101.0, 99.0, 100.0),
            (date(2026, 3, 4), 100.0, 102.0, 99.0, 100.0),
            (date(2026, 3, 5), 108.0, 110.0, 107.0, 109.0),  # D+1 open = 108
            (date(2026, 3, 6), 108.0, 109.0, 107.0, 108.5),
            (date(2026, 3, 9), 108.5, 109.0, 107.0, 108.0),
            (date(2026, 3, 10), 108.0, 109.0, 107.0, 107.5),
            (date(2026, 3, 11), 107.5, 108.0, 106.0, 107.0),
            (date(2026, 3, 12), 107.0, 108.0, 106.5, 106.92),  # sustain ≈ -1%
        ])
        r = compute_reaction(_eps(date(2026, 3, 4)), df, 'AMC')
        assert r is not None
        # Sign flipped, but magnitude (1%) << threshold (0.5 * 8% = 4%)
        assert r['direction_consistent_5d'] is False
        assert r['is_reversal_5d'] is False

    def test_zero_reaction_gap_yields_null_consistency(self):
        """When reaction_gap is exactly 0, direction can't be determined."""
        df = _bars([
            (date(2026, 3, 3), 100.0, 100.0, 100.0, 100.0),
            (date(2026, 3, 4), 100.0, 100.0, 100.0, 100.0),
            (date(2026, 3, 5), 100.0, 100.0, 100.0, 100.0),  # D+1 open = D close (zero gap)
            (date(2026, 3, 6), 100.0, 100.0, 100.0, 100.0),
            (date(2026, 3, 9), 100.0, 100.0, 100.0, 100.0),
            (date(2026, 3, 10), 100.0, 100.0, 100.0, 100.0),
            (date(2026, 3, 11), 100.0, 100.0, 100.0, 100.0),
            (date(2026, 3, 12), 100.0, 100.0, 100.0, 100.0),
        ])
        r = compute_reaction(_eps(date(2026, 3, 4)), df, 'AMC')
        assert r is not None
        assert r['reaction_gap_pct'] == 0.0
        assert r['direction_consistent_5d'] is None
        assert r['is_reversal_5d'] is None

    def test_split_anomaly_nulls_sustain(self):
        """The WMT 2024-02-20 case: 3-for-1 split between D+1 and D+5
        produces a fictitious -66% sustain. compute_reaction must null
        the affected sustain values so they don't poison aggregates."""
        # D=2026-03-04 reaction. Then a 3-for-1 split between D+4 and D+5
        # collapses prices by 1/3.
        df = _bars([
            (date(2026, 3, 3), 100.0, 101.0, 99.0, 100.0),
            (date(2026, 3, 4), 100.0, 102.0, 99.0, 100.0),  # D close = 100
            (date(2026, 3, 5), 105.0, 107.0, 104.0, 106.0),  # D+1 anchor=105 (AMC)
            (date(2026, 3, 6), 106.0, 108.0, 105.0, 107.0),
            (date(2026, 3, 9), 107.0, 109.0, 106.0, 108.0),
            (date(2026, 3, 10), 108.0, 110.0, 107.0, 109.0),
            (date(2026, 3, 11), 36.0, 37.0, 35.5, 36.5),  # 3-for-1 split executed
            (date(2026, 3, 12), 36.5, 37.5, 36.0, 37.0),
            (date(2026, 3, 13), 37.0, 38.0, 36.5, 37.5),
            (date(2026, 3, 16), 37.0, 38.5, 36.5, 38.0),
            (date(2026, 3, 17), 38.0, 39.0, 37.5, 38.5),
            (date(2026, 3, 18), 38.5, 39.5, 38.0, 39.0),  # D+10 (post-split)
        ])
        r = compute_reaction(_eps(date(2026, 3, 4)), df, 'AMC')
        assert r is not None
        # Reaction itself is fine (D vs D+1 doesn't span the split)
        assert abs(r['reaction_gap_pct'] - 5.0) < 0.01  # (105-100)/100 = 5%
        # sustain_5d would have been (36.5 - 105) / 105 ≈ -65% — should be NULL
        assert r['sustain_5d_pct'] is None
        # sustain_10d also crossed the split — should be NULL
        assert r['sustain_10d_pct'] is None
        # direction_consistent_5d / is_reversal_5d need sustain_5d, so also NULL
        assert r['direction_consistent_5d'] is None
        assert r['is_reversal_5d'] is None
        # sustain_3d does NOT cross the split (D+3 = 2026-03-09 close=108)
        # = (108 - 105) / 105 ≈ 2.86%, well within threshold
        assert r['sustain_3d_pct'] is not None
        assert abs(r['sustain_3d_pct'] - 2.857) < 0.01

    def test_amc_and_bmo_yield_different_reaction_for_same_bars(self):
        """Sanity check: same OHLCV, different reaction_basis -> different reaction_gap."""
        df = _bars([
            (date(2026, 3, 3), 100.0, 101.0, 99.0, 100.0),
            (date(2026, 3, 4), 105.0, 106.0, 104.0, 105.5),  # gapped up at D open
            (date(2026, 3, 5), 110.0, 112.0, 109.0, 111.0),  # then gapped up again at D+1
            (date(2026, 3, 6), 111.0, 112.0, 110.0, 111.0),
            (date(2026, 3, 9), 111.0, 112.0, 110.0, 111.0),
            (date(2026, 3, 10), 111.0, 112.0, 110.0, 111.0),
            (date(2026, 3, 11), 111.0, 112.0, 110.0, 111.0),
            (date(2026, 3, 12), 111.0, 112.0, 110.0, 111.0),
        ])
        r_amc = compute_reaction(_eps(date(2026, 3, 4)), df, 'AMC')
        r_bmo = compute_reaction(_eps(date(2026, 3, 4)), df, 'BMO')
        # AMC reaction = D+1 open vs D close = (110 - 105.5)/105.5 ≈ 4.27%
        # BMO reaction = D open vs D-1 close = (105 - 100)/100 = 5.00%
        assert abs(r_amc['reaction_gap_pct'] - 4.265) < 0.01
        assert abs(r_bmo['reaction_gap_pct'] - 5.0) < 0.01
        assert r_amc['reaction_anchor_price'] == 110.0  # D+1 open
        assert r_bmo['reaction_anchor_price'] == 105.5  # D close


# ────────────────────────────────────────────────────────────
# Best-exit / worst-drawdown over the swing window (PR #240)
# Window starts at reaction-day bar (D for BMO, D+1 for AMC).
# Anchor matches sustain math: D close (BMO) or D+1 open (AMC).
# ────────────────────────────────────────────────────────────

class TestComputeReactionSwingWindowExtremes:

    def test_amc_max_high_3d_above_d_plus_3_close(self):
        """The screenshot's PRIME case: stock spikes to a peak on day +1
        but closes lower; sustain_3d_close shows 0% but max_high captures
        the actual best exit."""
        df = _bars([
            (date(2026, 3, 3), 99.0, 100.5, 98.5, 100.0),     # D-1
            (date(2026, 3, 4), 100.0, 102.0, 99.0, 100.0),    # D close=100
            (date(2026, 3, 5), 105.0, 115.0, 104.0, 106.0),   # D+1: anchor=105, high=115 (+9.52%)
            (date(2026, 3, 6), 106.0, 108.0, 102.0, 105.0),
            (date(2026, 3, 9), 105.0, 106.0, 101.0, 105.0),   # D+3 close = 105 (sustain ≈ 0)
            (date(2026, 3, 10), 105.0, 106.0, 102.0, 105.0),
            (date(2026, 3, 11), 105.0, 106.0, 102.0, 105.0),
            (date(2026, 3, 12), 105.0, 106.0, 102.0, 105.0),
        ])
        r = compute_reaction(_eps(date(2026, 3, 4)), df, 'AMC')
        assert r is not None
        # sustain_3d at the close: D+3 close (105) vs anchor (105) ≈ 0%
        assert abs(r['sustain_3d_pct']) < 0.01
        # But max_high_3d captures the actual peak: high (115) on D+1 vs anchor (105)
        # = (115 - 105) / 105 × 100 = 9.524%
        assert abs(r['max_high_3d_pct'] - 9.524) < 0.01

    def test_amc_min_low_3d_below_d_plus_3_close(self):
        """Mirror case: stock dipped below anchor intraday but recovered."""
        df = _bars([
            (date(2026, 3, 3), 99.0, 100.5, 98.5, 100.0),
            (date(2026, 3, 4), 100.0, 102.0, 99.0, 100.0),
            (date(2026, 3, 5), 105.0, 106.0, 95.0, 105.0),    # D+1 open=105 (anchor), low=95
            (date(2026, 3, 6), 105.0, 106.0, 102.0, 105.0),
            (date(2026, 3, 9), 105.0, 106.0, 102.0, 105.0),
            (date(2026, 3, 10), 105.0, 106.0, 102.0, 105.0),
            (date(2026, 3, 11), 105.0, 106.0, 102.0, 105.0),
            (date(2026, 3, 12), 105.0, 106.0, 102.0, 105.0),
        ])
        r = compute_reaction(_eps(date(2026, 3, 4)), df, 'AMC')
        assert r is not None
        # min_low_3d: 95 vs 105 anchor = -9.524%
        assert abs(r['min_low_3d_pct'] - (-9.524)) < 0.01

    def test_bmo_window_starts_at_d(self):
        """For BMO reports, the reaction is on D itself; the window
        should INCLUDE D's high/low, not start at D+1."""
        df = _bars([
            (date(2026, 3, 3), 99.0, 100.5, 98.5, 100.0),    # D-1
            (date(2026, 3, 4), 105.0, 115.0, 104.0, 110.0),  # D = reaction day, high=115 (+10.0%)
            (date(2026, 3, 5), 110.0, 112.0, 108.0, 110.0),
            (date(2026, 3, 6), 110.0, 112.0, 108.0, 110.0),
            (date(2026, 3, 9), 110.0, 112.0, 108.0, 110.0),
            (date(2026, 3, 10), 110.0, 112.0, 108.0, 110.0),
            (date(2026, 3, 11), 110.0, 112.0, 108.0, 110.0),
        ])
        r = compute_reaction(_eps(date(2026, 3, 4)), df, 'BMO')
        assert r is not None
        # BMO anchor = D close = 110. max_high_3d = max high in [D, D+1, D+2, D+3]
        # = 115 on D itself = (115-110)/110 = +4.55%
        assert abs(r['max_high_3d_pct'] - 4.5455) < 0.01

    def test_5d_and_10d_windows_extend_past_3d(self):
        """A spike on day +6 should appear in 10d but NOT in 3d or 5d windows."""
        df = _bars([
            (date(2026, 3, 3), 99.0, 100.5, 98.5, 100.0),
            (date(2026, 3, 4), 100.0, 102.0, 99.0, 100.0),
            (date(2026, 3, 5), 100.0, 101.0, 99.0, 100.0),    # D+1: anchor=100
            (date(2026, 3, 6), 100.0, 101.0, 99.0, 100.0),
            (date(2026, 3, 9), 100.0, 101.0, 99.0, 100.0),
            (date(2026, 3, 10), 100.0, 101.0, 99.0, 100.0),
            (date(2026, 3, 11), 100.0, 101.0, 99.0, 100.0),
            (date(2026, 3, 12), 100.0, 120.0, 99.0, 100.0),   # D+7: spike to 120
            (date(2026, 3, 13), 100.0, 101.0, 99.0, 100.0),
            (date(2026, 3, 16), 100.0, 101.0, 99.0, 100.0),
            (date(2026, 3, 17), 100.0, 101.0, 99.0, 100.0),
            (date(2026, 3, 18), 100.0, 101.0, 99.0, 100.0),
        ])
        r = compute_reaction(_eps(date(2026, 3, 4)), df, 'AMC')
        assert r is not None
        # 3d window: [D+1..D+4] = max high 101 → +1.0%
        assert abs(r['max_high_3d_pct'] - 1.0) < 0.01
        # 5d window: [D+1..D+6] = still 101 (spike on D+7 not yet) → +1.0%
        assert abs(r['max_high_5d_pct'] - 1.0) < 0.01
        # 10d window: [D+1..D+11] = includes D+7 spike → +20.0%
        assert abs(r['max_high_10d_pct'] - 20.0) < 0.01

    def test_truncated_window_returns_null(self):
        """If the daily window doesn't reach D+10, max_high_10d_pct stays NULL
        but the 3d / 5d versions still populate when their windows fit."""
        df = _bars([
            (date(2026, 3, 3), 99.0, 100.5, 98.5, 100.0),
            (date(2026, 3, 4), 100.0, 102.0, 99.0, 100.0),
            (date(2026, 3, 5), 100.0, 105.0, 99.0, 100.0),    # D+1
            (date(2026, 3, 6), 100.0, 101.0, 99.0, 100.0),
            (date(2026, 3, 9), 100.0, 101.0, 99.0, 100.0),
            (date(2026, 3, 10), 100.0, 101.0, 99.0, 100.0),
            # No data past D+5 — 10d window can't fit
        ])
        r = compute_reaction(_eps(date(2026, 3, 4)), df, 'AMC')
        assert r is not None
        # 3d fits — should be populated (max high 105 vs anchor 100 = +5%)
        assert abs(r['max_high_3d_pct'] - 5.0) < 0.01
        # 10d doesn't fit — should be NULL
        assert r['max_high_10d_pct'] is None
        assert r['min_low_10d_pct'] is None

    def test_split_anomaly_nulls_the_extreme(self):
        """A 3-for-1 split between D+1 and D+5 produces a fictitious -66%
        min_low. Should be nulled the same way sustain handles it."""
        df = _bars([
            (date(2026, 3, 3), 100.0, 101.0, 99.0, 100.0),
            (date(2026, 3, 4), 100.0, 102.0, 99.0, 100.0),
            (date(2026, 3, 5), 105.0, 107.0, 104.0, 106.0),   # D+1 anchor=105
            (date(2026, 3, 6), 106.0, 108.0, 105.0, 107.0),
            (date(2026, 3, 9), 107.0, 109.0, 106.0, 108.0),
            (date(2026, 3, 10), 108.0, 110.0, 107.0, 109.0),
            (date(2026, 3, 11), 36.0, 37.0, 35.0, 36.5),       # 3-for-1 split → low 35
            (date(2026, 3, 12), 36.5, 37.5, 36.0, 37.0),
        ])
        r = compute_reaction(_eps(date(2026, 3, 4)), df, 'AMC')
        assert r is not None
        # min_low_5d would be 35 vs 105 = -66.7%, exceeds 50% anomaly cap → null
        assert r['min_low_5d_pct'] is None


# ────────────────────────────────────────────────────────────
# _resolve_tickers — broadened default scope (Phase 1.6 fix)
# ────────────────────────────────────────────────────────────

class TestResolveTickersBroadScope:
    """Default scope changed from "watchlist + tomorrow's brief-set"
    to "every ticker in earnings_history" so the brief sees historical
    profiles for all major reporters automatically."""

    def test_default_returns_all_earnings_history_tickers(self, monkeypatch):
        """The new default queries earnings_history (broad), not the
        narrow brief-set + watchlist union."""
        import argparse
        from gcp.fetchers import compute_earnings_reactions as cer

        captured = {}
        def fake_query(sql, params=None):
            captured['sql'] = sql
            return pd.DataFrame({'ticker': ['AMZN', 'AVGO', 'MSFT', 'NVDA']})
        monkeypatch.setattr(cer, 'query_to_dataframe', fake_query)

        args = argparse.Namespace(tickers=None, dry_run=False)
        result = cer._resolve_tickers(args)
        assert result == ['AMZN', 'AVGO', 'MSFT', 'NVDA']
        # Verify it queries earnings_history, not the narrow brief-set
        sql_upper = captured['sql'].upper()
        assert 'EARNINGS_HISTORY' in sql_upper
        # No longer scoped via watchlists or earnings_calendar
        assert 'WATCHLISTS' not in sql_upper
        assert 'EARNINGS_CALENDAR' not in sql_upper

    def test_filters_placeholder_rows(self, monkeypatch):
        """The query should exclude placeholder rows (NULL or 0
        reported_eps) so we don't waste compute on rows that aren't
        actually reports yet."""
        import argparse
        from gcp.fetchers import compute_earnings_reactions as cer

        captured = {}
        def fake_query(sql, params=None):
            captured['sql'] = sql
            return pd.DataFrame({'ticker': ['AAA']})
        monkeypatch.setattr(cer, 'query_to_dataframe', fake_query)

        args = argparse.Namespace(tickers=None, dry_run=False)
        cer._resolve_tickers(args)
        # The placeholder filter pattern from the rest of the codebase
        sql_compact = ' '.join(captured['sql'].split())
        assert 'reported_eps > 0 OR reported_eps < 0' in sql_compact

    def test_explicit_tickers_override_still_works(self):
        """--tickers override bypasses DB query entirely."""
        import argparse
        from gcp.fetchers import compute_earnings_reactions as cer

        args = argparse.Namespace(tickers='avgo,nvda,fdx', dry_run=False)
        result = cer._resolve_tickers(args)
        assert result == ['AVGO', 'NVDA', 'FDX']

    def test_empty_db_returns_empty(self, monkeypatch):
        import argparse
        from gcp.fetchers import compute_earnings_reactions as cer
        monkeypatch.setattr(cer, 'query_to_dataframe',
                            lambda sql, params=None: pd.DataFrame())
        args = argparse.Namespace(tickers=None, dry_run=False)
        assert cer._resolve_tickers(args) == []


# ────────────────────────────────────────────────────────────
# ATR context (added 2026-05-04). Extends the daily window with an
# atr_14 column and asserts compute_reaction emits the 4 new
# size-relative fields. Independent test class so the existing
# _bars() helper stays untouched (it builds frames WITHOUT atr_14
# to confirm graceful-NULL behaviour for legacy data).
# ────────────────────────────────────────────────────────────

def _bars_with_atr(prices_per_day):
    """Build a daily OHLCV DataFrame WITH an atr_14 column.

    Each row tuple: (date, o, h, l, c, atr_14)
    """
    rows = [
        {'date': d, 'open': o, 'high': h, 'low': l, 'close': c,
         'volume': 100_000, 'atr_14': atr}
        for d, o, h, l, c, atr in prices_per_day
    ]
    return pd.DataFrame(rows)


class TestComputeReactionATR:
    """Timing-aware ATR columns:
       pre_report_atr / pre_report_atr_pct / post_report_atr /
       reaction_day_range / reaction_day_range_in_atr_units.

    Mapping:
       BMO: pre = atr on D-1, post = atr on D, reaction_bar = D
       AMC: pre = atr on D,  post = atr on D+1, reaction_bar = D+1
    """

    def test_amc_uses_d_for_pre_and_d_plus_1_for_reaction(self):
        """AMC report: D is normal trading (pre), D+1 is the reaction day."""
        df = _bars_with_atr([
            (date(2026, 3, 3), 99.0, 100.5, 98.5, 100.0, 2.0),    # D-1
            (date(2026, 3, 4), 100.0, 102.0, 99.0, 101.0, 2.2),   # D = pre
            (date(2026, 3, 5), 105.0, 115.0, 104.0, 110.0, 3.0),  # D+1 = reaction (range 11.0)
            (date(2026, 3, 6), 110.0, 111.0, 109.0, 110.0, 3.1),
            (date(2026, 3, 9), 110.0, 111.0, 109.0, 110.0, 3.2),
            (date(2026, 3, 10), 110.0, 111.0, 109.0, 110.0, 3.3),
            (date(2026, 3, 11), 110.0, 111.0, 109.0, 110.0, 3.4),
        ])
        r = compute_reaction(_eps(date(2026, 3, 4)), df, 'AMC')
        assert r is not None
        # AMC: pre = D's atr (2.2), post = D+1's atr (3.0)
        assert r['pre_report_atr'] == 2.2
        assert r['post_report_atr'] == 3.0
        # pre_atr_pct: 2.2 / 101.0 (D close) * 100 ≈ 2.178
        assert abs(r['pre_report_atr_pct'] - 2.178) < 0.01
        # reaction-day range: D+1 high - D+1 low = 115 - 104 = 11.0
        assert r['reaction_day_range'] == 11.0
        # range/pre_atr: 11.0 / 2.2 = 5.0
        assert abs(r['reaction_day_range_in_atr_units'] - 5.0) < 0.001

    def test_bmo_uses_d_minus_1_for_pre_and_d_for_reaction(self):
        """BMO report: D-1 is pre-report (last bar before), D is the
        reaction day (gap-and-go on the open)."""
        df = _bars_with_atr([
            (date(2026, 3, 3), 99.0, 100.5, 98.5, 100.0, 2.0),    # D-1 = pre
            (date(2026, 3, 4), 105.0, 115.0, 104.0, 110.0, 3.0),  # D = reaction (range 11.0)
            (date(2026, 3, 5), 110.0, 112.0, 109.0, 111.0, 3.1),
            (date(2026, 3, 6), 111.0, 112.0, 110.0, 111.0, 3.2),
            (date(2026, 3, 9), 111.0, 112.0, 110.0, 111.0, 3.3),
        ])
        r = compute_reaction(_eps(date(2026, 3, 4)), df, 'BMO')
        assert r is not None
        # BMO: pre = D-1's atr (2.0), post = D's atr (3.0)
        assert r['pre_report_atr'] == 2.0
        assert r['post_report_atr'] == 3.0
        # pre_atr_pct: 2.0 / 100.0 (D-1 close) * 100 = 2.0
        assert abs(r['pre_report_atr_pct'] - 2.0) < 0.001
        # reaction-day range: D high - D low = 115 - 104 = 11.0
        assert r['reaction_day_range'] == 11.0
        # range/pre_atr: 11.0 / 2.0 = 5.5
        assert abs(r['reaction_day_range_in_atr_units'] - 5.5) < 0.001

    def test_amc_mck_2026_02_screenshot_match(self):
        """Smoke test against the McKesson 2026-02-04 AMC report. Real
        numbers from market_data_daily — confirms the timing-aware
        calc reproduces the third-party screenshot's 6.0× day-range/ATR
        for AMC reports (the buggy first cut produced 1.92×)."""
        df = _bars_with_atr([
            (date(2026, 1, 21), 800.0, 802.0, 798.0, 800.0, 17.0),
            (date(2026, 1, 22), 800.0, 802.0, 798.0, 800.0, 17.1),
            (date(2026, 1, 23), 800.0, 802.0, 798.0, 800.0, 17.2),
            (date(2026, 1, 26), 800.0, 802.0, 798.0, 800.0, 17.3),
            (date(2026, 1, 27), 800.0, 802.0, 798.0, 800.0, 17.4),
            (date(2026, 1, 28), 800.0, 802.0, 798.0, 800.0, 17.5),
            (date(2026, 1, 29), 800.0, 802.0, 798.0, 800.0, 17.6),
            (date(2026, 1, 30), 800.0, 802.0, 798.0, 800.0, 17.7),
            (date(2026, 2, 2),  800.0, 802.0, 798.0, 800.0, 17.7),
            (date(2026, 2, 3),  850.0, 852.0, 848.0, 851.12, 17.68),  # D-1
            # D = AMC report day (still a regular session, 33.94 range)
            (date(2026, 2, 4),  845.0, 851.11, 817.17, 822.0, 18.80),  # D = pre
            # D+1 = reaction day. $109.93 range — the 6× ATR move.
            (date(2026, 2, 5),  862.0, 971.93, 862.0, 957.80, 22.50),  # D+1 = reaction
            (date(2026, 2, 6),  957.0, 960.0, 950.0, 955.0, 22.0),
            (date(2026, 2, 9),  955.0, 957.0, 950.0, 953.0, 21.8),
            (date(2026, 2, 10), 953.0, 955.0, 949.0, 952.0, 21.6),
        ])
        r = compute_reaction(_eps(date(2026, 2, 4)), df, 'AMC')
        assert r is not None
        # Pre-report ATR for AMC = atr on D = 18.80 (matches third-party)
        assert r['pre_report_atr'] == 18.80
        # Reaction day range = 971.93 - 862.00 = 109.93
        assert abs(r['reaction_day_range'] - 109.93) < 0.01
        # 109.93 / 18.80 = 5.847... ≈ the screenshot's 6.0×
        assert abs(r['reaction_day_range_in_atr_units'] - 5.847) < 0.01

    def test_atr_columns_null_when_atr_14_missing_from_frame(self):
        """Legacy daily windows (no atr_14 column at all) — the populator
        must return the row with reaction stats intact and ATR fields NULL."""
        df = _bars([
            (date(2026, 3, 3), 99.0, 100.5, 98.5, 100.0),
            (date(2026, 3, 4), 100.0, 105.0, 99.0, 102.0),
            (date(2026, 3, 5), 105.0, 107.0, 104.0, 106.0),
        ])
        r = compute_reaction(_eps(date(2026, 3, 4)), df, 'AMC')
        assert r is not None
        assert r['pre_report_atr'] is None
        assert r['pre_report_atr_pct'] is None
        assert r['post_report_atr'] is None
        # reaction_day_range comes from raw OHLC, doesn't need atr_14
        assert r['reaction_day_range'] is not None
        # but the ratio needs pre_atr — null without it
        assert r['reaction_day_range_in_atr_units'] is None
        # And the existing reaction fields are unaffected
        assert r['reaction_gap_pct'] is not None

    def test_amc_pre_atr_null_when_d_atr_is_nan(self):
        """Even if the column exists, individual NaN values stay NULL.
        For AMC, pre_report_atr looks at D — if D's atr is NaN, pre is null."""
        import numpy as np
        df = _bars_with_atr([
            (date(2026, 3, 3), 99.0, 100.5, 98.5, 100.0, 2.0),
            (date(2026, 3, 4), 100.0, 105.0, 99.0, 102.0, np.nan),  # D atr missing
            (date(2026, 3, 5), 105.0, 107.0, 104.0, 106.0, 2.4),
        ])
        r = compute_reaction(_eps(date(2026, 3, 4)), df, 'AMC')
        assert r is not None
        assert r['pre_report_atr'] is None       # AMC pre = D's atr (NaN)
        assert r['pre_report_atr_pct'] is None
        # reaction-day range computable from raw OHLC
        assert r['reaction_day_range'] is not None
        # But ratio needs pre — null
        assert r['reaction_day_range_in_atr_units'] is None
        # post_report_atr (D+1 for AMC) is independent and present
        assert r['post_report_atr'] == 2.4

    def test_inline_atr14_fallback_when_upstream_column_missing(self):
        """When ``atr_14`` is NaN/missing but the daily window has ≥15
        bars, the populator computes ATR-14 inline from OHLC and produces
        a non-NULL pre_report_atr. Guards against the regression where
        the column was 1.7%-populated upstream and silently NULLed 99%
        of earnings_reactions rows for the brief."""
        import numpy as np
        # 16 bars (15 pre + 1 reaction). Synthetic OHLC with constant
        # 2.0-wide bars makes ATR-14 deterministic.
        rows = []
        for i in range(15):
            d = date(2026, 3, 2) + timedelta(days=i)
            # weekday-only — skip weekends
            if d.weekday() >= 5:
                continue
            rows.append((d, 100.0, 102.0, 100.0, 101.0, np.nan))
        # tack on extras until we have at least 17 trading days
        cur = rows[-1][0] + timedelta(days=1)
        while len(rows) < 18:
            if cur.weekday() < 5:
                rows.append((cur, 100.0, 102.0, 100.0, 101.0, np.nan))
            cur += timedelta(days=1)
        df = _bars_with_atr(rows)
        # Pick a D that has 14+ prior bars in the frame
        d_report = df.iloc[15]['date']
        r = compute_reaction(_eps(d_report), df, 'AMC')
        assert r is not None, "compute should succeed with 16 bars"
        assert r['pre_report_atr'] is not None, \
            "inline ATR-14 should fire when upstream is NaN"
        # All bars have TR = high - low = 2.0; ATR-14 converges to 2.0
        assert abs(r['pre_report_atr'] - 2.0) < 0.01

    def test_atr_ratio_null_when_pre_atr_is_zero(self):
        """A zero pre-report ATR (synthetic / market-closed edge case)
        shouldn't produce a divide-by-zero — the ratio stays NULL.

        Post-fix semantics: a zero atr_14 in the daily frame is treated
        as 'missing' and triggers the inline ATR-14 fallback in _atr().
        With only 3 bars in this fixture the inline fallback also can't
        compute (needs 14 prior bars), so pre_report_atr surfaces as
        None. The original assertion only cared that the ratio not
        divide-by-zero — both old (=0.0) and new (=None) shapes satisfy
        that, and None is a more honest value for a meaningless 0 ATR.
        """
        df = _bars_with_atr([
            (date(2026, 3, 3), 100.0, 100.0, 100.0, 100.0, 1.0),
            (date(2026, 3, 4), 100.0, 100.0, 100.0, 100.0, 0.0),  # D atr = 0 (AMC pre)
            (date(2026, 3, 5), 105.0, 107.0, 104.0, 106.0, 0.7),
        ])
        r = compute_reaction(_eps(date(2026, 3, 4)), df, 'AMC')
        assert r is not None
        assert r['pre_report_atr'] is None
        # ratio undefined regardless of which path produced the None
        assert r['reaction_day_range_in_atr_units'] is None


# ─────────────────────────────────────────────────────────────
# fetch_daily_windows_for_ticker_dates — per-ticker batching
# (issue #452 — N+1 → 1 SQL query per ticker)
# ─────────────────────────────────────────────────────────────

from unittest.mock import patch

class TestFetchDailyWindowsForTickerDates:
    """The bulk fetcher is the architectural fix for the 30-min Cloud Run
    task-timeout — it MUST issue exactly one query per ticker (not one
    per reported_date). Pin that contract with a query-counter test."""

    def _sample_bars(self):
        """30-year daily-bar coverage spanning two reported_dates."""
        import pandas as pd
        from datetime import date as _date, timedelta as _td
        rows = []
        start = _date(2025, 1, 1)
        for i in range(500):
            d = start + _td(days=i)
            rows.append({
                'date': d, 'open': 100.0, 'high': 101.0,
                'low':  99.0, 'close': 100.5, 'volume': 1000,
                'atr_14': 1.5,
            })
        return pd.DataFrame(rows)

    def test_empty_reported_dates_returns_empty(self):
        from gcp.fetchers.compute_earnings_reactions import (
            fetch_daily_windows_for_ticker_dates,
        )
        out = fetch_daily_windows_for_ticker_dates('AAPL', [])
        assert out == {}

    def test_one_query_per_ticker_regardless_of_date_count(self):
        """4 reported_dates → 1 SQL query (not 4). This is the contract
        that makes the timeout fix work."""
        from gcp.fetchers import compute_earnings_reactions as cer
        bars = self._sample_bars()
        with patch.object(cer, 'query_to_dataframe', return_value=bars) as qm:
            from datetime import date
            out = cer.fetch_daily_windows_for_ticker_dates(
                'AAPL',
                [date(2025, 2, 1), date(2025, 4, 15),
                 date(2025, 6, 1), date(2025, 12, 1)],
            )
        assert qm.call_count == 1, (
            "bulk fetcher must issue exactly one DB round-trip per ticker "
            "regardless of how many reported_dates are passed in"
        )
        assert set(out.keys()) == {
            __import__('datetime').date(2025, 2, 1),
            __import__('datetime').date(2025, 4, 15),
            __import__('datetime').date(2025, 6, 1),
            __import__('datetime').date(2025, 12, 1),
        }

    def test_window_slices_per_reported_date(self):
        """Each returned df is bounded to [reported_date-90d, +25d].
        The -90 floor gives the inline ATR-14 fallback ~60 prior bars."""
        from gcp.fetchers import compute_earnings_reactions as cer
        bars = self._sample_bars()
        from datetime import date, timedelta
        with patch.object(cer, 'query_to_dataframe', return_value=bars):
            out = cer.fetch_daily_windows_for_ticker_dates(
                'AAPL', [date(2025, 6, 1)],
            )
        win = out[date(2025, 6, 1)]
        assert not win.empty
        assert win['date'].min() >= date(2025, 6, 1) - timedelta(days=90)
        assert win['date'].max() <= date(2025, 6, 1) + timedelta(days=25)

    def test_empty_db_returns_empty_window_per_date(self):
        """If market_data_daily has no rows for the ticker (sparse data),
        every reported_date maps to an empty DataFrame so the caller's
        compute_reaction returns None for each — never crashes."""
        import pandas as pd
        from gcp.fetchers import compute_earnings_reactions as cer
        from datetime import date
        with patch.object(cer, 'query_to_dataframe',
                          return_value=pd.DataFrame()):
            out = cer.fetch_daily_windows_for_ticker_dates(
                'XYZ',
                [date(2025, 1, 1), date(2025, 6, 1)],
            )
        assert all(df.empty for df in out.values())
        assert set(out.keys()) == {date(2025, 1, 1), date(2025, 6, 1)}

    def test_query_range_covers_union_of_dates(self):
        """The single SQL query's date range must cover the union of all
        reported_dates' windows — min-90d to max+25d. The -90 floor gives
        the inline ATR-14 fallback ~60 prior trading bars (well above 14)."""
        from gcp.fetchers import compute_earnings_reactions as cer
        bars = self._sample_bars()
        from datetime import date, timedelta
        with patch.object(cer, 'query_to_dataframe', return_value=bars) as qm:
            cer.fetch_daily_windows_for_ticker_dates(
                'AAPL', [date(2025, 2, 1), date(2025, 10, 1)],
            )
        args, kwargs = qm.call_args
        # query_to_dataframe(sql, params) — params is the 2nd positional
        params = args[1] if len(args) > 1 else kwargs.get('params') or kwargs
        # Accept either dict-style or kwargs-style param passing
        if hasattr(params, 'get'):
            assert params['start'] == date(2025, 2, 1) - timedelta(days=90)
            assert params['end']   == date(2025, 10, 1) + timedelta(days=25)


# ────────────────────────────────────────────────────────────────────────────
# Regression guard for the 2026-05-14 timezone fix (Codex P2 review on #488).
# Same shape as the guard in tests/gcp/test_fetch_earnings_history.py.
# ────────────────────────────────────────────────────────────────────────────

class TestTickersReportingInWindowTimezone:
    def test_query_uses_america_new_york_not_naked_current_date(self, monkeypatch):
        """Window query must anchor in ET, not DB session timezone.
        During EST (Nov–Mar) 7:30 PM ET = 00:30 UTC next day, so a bare
        CURRENT_DATE returns tomorrow's reporters and skips just-released
        reactions. Dormant during EDT but the ET anchor fixes both."""
        from gcp.fetchers import compute_earnings_reactions as cer
        import pandas as pd

        captured = {}

        def fake_qdf(sql, params=None):
            captured['sql'] = sql
            return pd.DataFrame({'ticker': ['NVDA']})

        monkeypatch.setattr(cer, 'query_to_dataframe', fake_qdf)
        out = cer._tickers_reporting_in_window(0)

        assert out == {'NVDA'}
        sql = captured['sql']
        assert "AT TIME ZONE 'America/New_York'" in sql, (
            "Window query must anchor in ET (Codex P2 #488). "
            "During EST (Nov–Mar), 7:30 PM ET is 00:30 UTC next day, so a "
            "bare CURRENT_DATE on UTC-set Cloud SQL Postgres returns "
            "tomorrow's reporters and reactions for tonight's AMC names "
            "get skipped."
        )
        assert 'BETWEEN CURRENT_DATE' not in sql, (
            "Naked CURRENT_DATE re-introduces the timezone bug (Codex P2 #488)."
        )


class TestProductionEventTimingContract:
    def test_calendar_keys_include_event_date_and_do_not_borrow_later_session(self, monkeypatch):
        import gcp.fetchers.compute_earnings_reactions as mod
        seen = []
        rows = pd.DataFrame([
            {'ticker': 'TEST', 'earnings_date': date(2026, 3, 4), 'earnings_time': 'premarket', 'c': 1},
            {'ticker': 'TEST', 'earnings_date': date(2026, 6, 4), 'earnings_time': 'postmarket', 'c': 2},
        ])
        monkeypatch.setattr(mod, 'query_to_dataframe', lambda sql, *args: (seen.append(sql) or rows))
        actual = mod.fetch_calendar_timing_map(['TEST'])
        assert actual[('TEST', date(2026, 3, 4))] == 'premarket'
        assert actual[('TEST', date(2026, 6, 4))] == 'postmarket'
        assert 'GROUP BY ticker, earnings_date, earnings_time' in seen[0]

    def test_calendar_query_binds_every_ticker_once_in_order(self, monkeypatch):
        import re
        import gcp.fetchers.compute_earnings_reactions as mod
        seen = []
        monkeypatch.setattr(mod, 'query_to_dataframe',
                            lambda sql, params: (seen.append((sql, params)) or pd.DataFrame()))
        assert mod.fetch_calendar_timing_map(['AAA', 'BBB', 'CCC']) == {}
        sql, params = seen[0]
        names = re.search(r'WHERE ticker IN \(([^)]*)\)', sql).group(1).split(',')
        assert [n.lstrip(':') for n in names] == list(params)
        assert [params[n.lstrip(':')] for n in names] == ['AAA', 'BBB', 'CCC']
        # A bind name must not read as a table name to the generated inventory.
        assert not any(n.lstrip(':').startswith('ticker_') for n in names)

    def test_same_event_calendar_tie_is_unavailable(self, monkeypatch):
        import gcp.fetchers.compute_earnings_reactions as mod
        rows = pd.DataFrame([
            {'ticker': 'TEST', 'earnings_date': date(2026, 3, 4), 'earnings_time': 'premarket', 'c': 1},
            {'ticker': 'TEST', 'earnings_date': date(2026, 3, 4), 'earnings_time': 'postmarket', 'c': 1},
        ])
        monkeypatch.setattr(mod, 'query_to_dataframe', lambda *args: rows)
        assert mod.fetch_calendar_timing_map(['TEST'])[('TEST', date(2026, 3, 4))] is None

    @pytest.mark.parametrize('basis', [None, 'unknown', 'before_open'])
    def test_pure_compute_cannot_treat_unrecognized_basis_as_amc(self, basis):
        bars = TestComputeReactionAMC()._build_bars()
        assert compute_reaction(_eps(date(2026, 3, 4)), bars, basis) is None

    def test_actual_producer_unknown_timing_never_overwrites_prior_row(self, monkeypatch):
        from copy import deepcopy
        import gcp.fetchers.compute_earnings_reactions as mod
        eps = _eps(date(2026, 3, 4))
        prior = {**eps, 'reaction_basis': 'BMO', 'reaction_gap_pct': 5.0,
                 'sustain_5d_pct': 3.0, 'daily_path_v1': {
                     'status': 'observed', 'computed_at': '2026-03-12T21:01:00Z',
                     'observation_ts': '2026-03-12T21:00:00Z', 'censored': False}}
        stored = deepcopy(prior)
        writes = []
        monkeypatch.setattr(mod, 'fetch_earnings_history_for_tickers', lambda _: pd.DataFrame([eps]))
        monkeypatch.setattr(mod, 'fetch_calendar_timing_map', lambda _: {})
        monkeypatch.setattr(mod, 'fetch_daily_windows_for_ticker_dates', lambda *args: {
            eps['reported_date']: TestComputeReactionAMC()._build_bars()})
        monkeypatch.setattr(mod, 'fetch_splits', lambda t, k: mod.Splits.of(t, ()))
        monkeypatch.setattr(mod, 'is_cloud_sql_configured', lambda: True)
        def persist(frame, *args, **kwargs):
            writes.append(frame.to_dict('records'))
            stored.update(frame.to_dict('records')[0])
            return len(frame)
        monkeypatch.setattr(mod, '_upsert_reaction_frame', persist)
        assert mod.populate_for_tickers(['TEST']) == 0
        assert writes == []
        assert stored == prior

    def test_actual_producer_uses_matching_calendar_event_for_native_math(self, monkeypatch):
        import gcp.fetchers.compute_earnings_reactions as mod
        eps = _eps(date(2026, 3, 4))
        rows = pd.DataFrame([
            {'ticker': 'TEST', 'earnings_date': date(2026, 3, 4), 'earnings_time': 'premarket', 'c': 1},
            {'ticker': 'TEST', 'earnings_date': date(2026, 6, 4), 'earnings_time': 'postmarket', 'c': 2},
        ])
        writes = []
        monkeypatch.setattr(mod, 'fetch_earnings_history_for_tickers', lambda _: pd.DataFrame([eps]))
        monkeypatch.setattr(mod, 'query_to_dataframe', lambda *args: rows)
        monkeypatch.setattr(mod, 'fetch_daily_windows_for_ticker_dates', lambda *args: {
            eps['reported_date']: TestComputeReactionAMC()._build_bars()})
        monkeypatch.setattr(mod, 'fetch_splits', lambda t, k: mod.Splits.of(t, ()))
        monkeypatch.setattr(mod, 'is_cloud_sql_configured', lambda: True)
        monkeypatch.setattr(mod, '_upsert_reaction_frame', lambda df, *args, **kwargs: (writes.extend(df.to_dict('records')) or len(df)))
        assert mod.populate_for_tickers(['TEST']) == 1
        assert writes[0]['reaction_basis'] == 'BMO'
        # BMO110.5open vs110previousclose; never AMC120open vs111close.
        assert writes[0]['reaction_gap_pct'] == pytest.approx((110.5 / 110 - 1) * 100)


def test_native_pre10_prefix_is_qualified_by_actual_producer_not_short_path(monkeypatch):
    from gcp.fetchers import compute_earnings_reactions as module
    from lib.earnings_reactions import earnings_session_schedule
    from datetime import date
    schedule=earnings_session_schedule(date(2026,1,1),date(2026,2,20))
    days=[x.date() for x in schedule.index];d=days.index(date(2026,2,2))
    rows=[]
    for i,day in enumerate(days[d-12:d+6]):
        rows.append(dict(date=day,open=100.+i,high=102.+i,low=99.+i,close=101.+i,
                         data_source='alphavantage_daily'))
    frame=pd.DataFrame(rows)
    frame.loc[frame['date']==date(2026,2,2),['open','high']]=[114.,115.]
    eps=dict(ticker='SYNTH',fiscal_date_ending=date(2025,11,30),reported_date=date(2026,2,2),report_time='BMO')
    monkeypatch.setattr(module,'fetch_earnings_history_for_tickers',lambda *a:pd.DataFrame([eps]))
    monkeypatch.setattr(module,'fetch_calendar_timing_map',lambda *a:{})
    monkeypatch.setattr(module,'fetch_splits',lambda t,k:module.Splits.of(t,()))
    monkeypatch.setattr(module,'is_cloud_sql_configured',lambda:True)
    captured=[]
    monkeypatch.setattr(module,'_upsert_reaction_frame',lambda f,*a,**k:(captured.extend(f.to_dict('records')) or len(f)))
    for candidate in (frame,frame[frame['date']!=date(2026,1,23)].copy()):
        monkeypatch.setattr(module,'fetch_daily_windows_for_ticker_dates',lambda *a:{eps['reported_date']:candidate})
        assert module.populate_for_tickers(['SYNTH'])==1
    full,missing=captured
    native=full['daily_path_v1']['per_metric']['native_classifier_inputs']
    refused=missing['daily_path_v1']['per_metric']['native_classifier_inputs']
    assert native['available'] and native['input_identity']
    assert not refused['available'] and refused['reason']=='missing_native_prefix_session'
    assert missing['pre_earnings_drift_10d_pct'] is None
    assert full['daily_path_v1']['input_identity']==missing['daily_path_v1']['input_identity']
    assert full['daily_path_v1']['status']==missing['daily_path_v1']['status']=='complete'
    changed=frame.copy()
    start=date.fromisoformat(native['prefix_start_session'])
    changed.loc[changed['date']==start,['close','high']]=[104.,105.]
    monkeypatch.setattr(module,'fetch_daily_windows_for_ticker_dates',lambda *a:{eps['reported_date']:changed})
    module.populate_for_tickers(['SYNTH'])
    corrected=captured[-1]
    assert corrected['daily_path_v1']['per_metric']['native_classifier_inputs']['input_identity']!=native['input_identity']
    assert corrected['daily_path_v1']['input_identity']==full['daily_path_v1']['input_identity']
    # Future malformed non-session bars are removed before validation.
    future=pd.concat([frame,pd.DataFrame([dict(date=date(2026,2,14),open=float('nan'),high=0,low=0,close=0,data_source='unknown')])],ignore_index=True)
    for sample in (frame,future):
        monkeypatch.setattr(module,'fetch_daily_windows_for_ticker_dates',lambda *a:{eps['reported_date']:sample})
        assert module.populate_for_tickers(['SYNTH'],observation_ts='2026-02-09T21:01:00Z')==1
    before,after=captured[-2:]
    assert before['daily_path_v1']['input_identity']==after['daily_path_v1']['input_identity']
    assert before['daily_path_v1']['per_metric']['native_classifier_inputs']['input_identity']==after['daily_path_v1']['per_metric']['native_classifier_inputs']['input_identity']
    assert before['pre_earnings_drift_10d_pct']==after['pre_earnings_drift_10d_pct']


def test_refusal_receipt_pages_are_bounded_and_unknown_timing_is_event_keyed(monkeypatch):
    from gcp.fetchers import compute_earnings_reactions as module
    import json
    events=[module._event_receipt(dict(ticker='SYNTH',fiscal_date_ending='2025-11-30',reported_date='2026-01-05'),
        'legacy_fields','unavailable_replacement:legacy_fields','retained') | {'metrics':['x'*50]*45} for _ in range(120)]
    pages=[];module._emit_event_receipts(events,pages.append)
    assert sum(len(p['events']) for p in pages)==120
    assert all(len(json.dumps(p,separators=(',',':')).encode())<=65536 for p in pages)
    eps=_eps(date(2026,3,4));eps['report_time']=None;eps['yahoo_report_time']=None
    monkeypatch.setattr(module,'fetch_earnings_history_for_tickers',lambda *a:pd.DataFrame([eps]))
    monkeypatch.setattr(module,'fetch_calendar_timing_map',lambda *a:{})
    monkeypatch.setattr(module,'fetch_daily_windows_for_ticker_dates',lambda *a:{})
    monkeypatch.setattr(module,'fetch_splits',lambda t,k:module.Splits.of(t,()))
    pages=[]
    assert module.populate_for_tickers(['TEST'],receipt_sink=pages.append)==0
    item=pages[0]['events'][0]
    assert item['event_id']==f"TEST:{eps['fiscal_date_ending']}:2026-03-04"
    assert item['metric_group']=='reaction_basis' and item['reason']=='unknown_event_timing'
    assert item['disposition']=='write_skipped' and item['retained_computed_at'] is None


@pytest.mark.parametrize('table, writer, readers', [
    ('earnings_reactions', 'gcp/fetchers/compute_earnings_reactions.py',
     {'gcp/earnings_reactions_brief.py', 'lib/earnings_reactions.py'}),
    ('earnings_upcoming_with_history', 'gcp/refresh_earnings_views.py', set()),
])
def test_generated_inventory_attributes_each_owned_write_to_its_producer_only(table, writer, readers):
    # The table inventory behind docs/product/infrastructure/05-c reads writers
    # from source text; a reflected-table insert it cannot see would publish
    # the table as having no writer at all.
    import importlib.util
    from pathlib import Path
    root = Path(__file__).resolve().parents[2]
    spec = importlib.util.spec_from_file_location(
        'doc_inventory_for_reactions', root / 'scripts/maintenance/doc_inventory.py')
    inventory = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(inventory)
    refs = inventory.table_refs(root, [table])[table]
    writers = {hit['file'] for hit in refs['writes']}
    assert writers == {writer}
    assert readers <= {hit['file'] for hit in refs['reads']}
    assert not writers & readers


@pytest.mark.parametrize('table', ['ticker_calibration', 'ticker_info'])
def test_generated_inventory_does_not_read_bind_names_as_tables(table):
    # `ticker_{i}` bind keys once matched these table names, so 05-c drew a
    # compute-earnings-reactions read of each; the query reads earnings_calendar.
    import importlib.util
    from pathlib import Path
    root = Path(__file__).resolve().parents[2]
    spec = importlib.util.spec_from_file_location(
        'doc_inventory_for_bind_names', root / 'scripts/maintenance/doc_inventory.py')
    inventory = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(inventory)
    producer = 'gcp/fetchers/compute_earnings_reactions.py'
    for refs in (inventory.table_refs(root, [table])[table],
                 inventory.table_refs_dynamic(root, [table])[table]):
        assert producer not in {hit['file'] for hit in refs['reads'] + refs['writes']}
    calendar = inventory.table_refs(root, ['earnings_calendar'])['earnings_calendar']
    assert producer in {hit['file'] for hit in calendar['reads']}


# ── FEAT-DATA-001 no-adjusted: split evidence from AlphaVantage SPLITS ──────


class _SplitsReply:
    def __init__(self, payload, http_error=False):
        self._payload = payload
        self._http_error = http_error

    def raise_for_status(self):
        if self._http_error:
            import requests
            raise requests.HTTPError('503 Service Unavailable')

    def json(self):
        return self._payload


def test_fetch_splits_request_and_reply(monkeypatch):
    """One SPLITS request per call, the listed share class as its symbol; the
    reply's dated factors with a digest that names the evidence. A vendor
    refusal, an HTTP error, a reply without a data list or an unparseable
    row is SplitsUnavailable (EXTERNAL, CLAUDE.md 3.7), never "no split"."""
    from gcp.fetchers import compute_earnings_reactions as module
    from gcp.fetchers.compute_earnings_reactions import Splits, SplitsUnavailable, fetch_splits

    sent = []
    answer = {}

    def get(url, params=None, timeout=None):
        sent.append(dict(params))
        return answer['reply']

    monkeypatch.setattr(module.requests, 'get', get)

    answer['reply'] = _SplitsReply({'symbol': 'BF-B', 'data': []})
    fetch_splits('BF.B', 'k')
    assert sent == [{'function': 'SPLITS', 'symbol': 'BF-B', 'apikey': 'k'}]

    nvda = [{'effective_date': '2024-06-10', 'split_factor': '10.0000'},
            {'effective_date': '2021-07-20', 'split_factor': '4.0000'}]
    answer['reply'] = _SplitsReply({'symbol': 'NVDA', 'data': nvda})
    splits = fetch_splits('NVDA', 'k')
    assert isinstance(splits, Splits)
    assert splits.events == ((date(2021, 7, 20), 4.0), (date(2024, 6, 10), 10.0))
    assert len(splits.digest) == 64 and int(splits.digest, 16) >= 0
    answer['reply'] = _SplitsReply({'symbol': 'NVDA', 'data': list(reversed(nvda))})
    assert fetch_splits('NVDA', 'k').digest == splits.digest
    answer['reply'] = _SplitsReply({'symbol': 'NVDA', 'data': [
        {'effective_date': '2024-06-10', 'split_factor': '2.0000'}, nvda[1]]})
    assert fetch_splits('NVDA', 'k').digest != splits.digest

    answer['reply'] = _SplitsReply({'symbol': 'SPY', 'data': []})
    assert fetch_splits('SPY', 'k').events == ()

    for reply in (_SplitsReply({'Information': 'x'}), _SplitsReply({'Note': 'x'}),
                  _SplitsReply({'Error Message': 'x'}), _SplitsReply({'symbol': 'X'}),
                  _SplitsReply({'symbol': 'X', 'data': []}, http_error=True),
                  _SplitsReply({'data': [{'effective_date': '2024-13-40', 'split_factor': '10'}]}),
                  _SplitsReply({'data': [{'effective_date': '2024-06-10', 'split_factor': 'ten'}]})):
        answer['reply'] = reply
        with pytest.raises(SplitsUnavailable):
            fetch_splits('X', 'k')

    # No key is a misconfiguration of this job (INTERNAL), not a vendor answer.
    sent.clear()
    with pytest.raises(ValueError) as excinfo:
        fetch_splits('SPY', '')
    assert not isinstance(excinfo.value, SplitsUnavailable)
    assert sent == []


def test_a_splits_failure_never_carries_the_api_key(monkeypatch):
    """requests puts the request URL, apikey included, in the text of an
    HTTPError and of a transport error, and populate_for_tickers logs the
    reason (Codex on #2047). The reason names the failure by HTTP status or
    exception class only, and the original exception is not chained, so a
    printed traceback carries no key either."""
    import requests
    from gcp.fetchers import compute_earnings_reactions as module
    from gcp.fetchers.compute_earnings_reactions import SplitsUnavailable, fetch_splits

    key = 'SECRETKEY1234567'
    url = f'https://www.alphavantage.co/query?function=SPLITS&symbol=SPY&apikey={key}'

    def http_503(u, params=None, timeout=None):
        resp = requests.Response()
        resp.status_code = 503
        resp.reason = 'Service Unavailable'
        resp.url = url
        return resp

    def refused(u, params=None, timeout=None):
        raise requests.ConnectionError(
            "HTTPSConnectionPool(host='www.alphavantage.co', port=443): Max retries "
            f"exceeded with url: /query?function=SPLITS&symbol=SPY&apikey={key}")

    for get, reason in ((http_503, 'request_failed: HTTP 503'),
                        (refused, 'request_failed: ConnectionError')):
        monkeypatch.setattr(module.requests, 'get', get)
        with pytest.raises(SplitsUnavailable) as excinfo:
            fetch_splits('SPY', key)
        assert excinfo.value.reason == reason
        assert key not in str(excinfo.value)
        assert excinfo.value.__cause__ is None and excinfo.value.__suppress_context__


def _synth_window(**extra):
    """18 sessions from D-12 for SYNTH reporting BMO on 2026-02-02, as traded."""
    from lib.earnings_reactions import earnings_session_schedule
    schedule = earnings_session_schedule(date(2026, 1, 1), date(2026, 2, 20))
    days = [x.date() for x in schedule.index]
    d = days.index(date(2026, 2, 2))
    rows = [dict(date=day, open=100. + i, high=102. + i, low=99. + i, close=101. + i,
                 data_source='alphavantage_daily', **extra)
            for i, day in enumerate(days[d - 12:d + 6])]
    return schedule, pd.DataFrame(rows)


def test_price_basis_is_as_traded_and_split_checked():
    """The gate admits an AlphaVantage daily window on its writer tag and an
    explicit split check, reads no adjusted close, and names the evidence it
    used. On main the first window refused with
    missing_database_price_basis_metadata and the dividend-shaded one with
    unresolved_adjustment_or_corporate_action."""
    from lib.earnings_reactions import (
        Splits, SplitsUnavailable, database_daily_price_evidence)

    schedule, frame = _synth_window()
    event = dict(ticker='SYNTH', fiscal_date_ending=date(2025, 11, 30),
                 reported_date=date(2026, 2, 2), reaction_basis='BMO')
    observed = pd.Timestamp('2026-02-20T21:01:00Z')
    none = Splits.of('SYNTH', ())

    def gate(rows, splits, native):
        return database_daily_price_evidence(event, rows, schedule=schedule,
                                             observed_at=observed, splits=splits,
                                             native=native)

    for native in (False, True):
        first = gate(frame, none, native)
        assert first['available'], first
        receipt = first['receipt']
        assert receipt['price_basis_id'] == 'av-as-traded-no-split-v1'
        assert receipt['source_id'].startswith('current-db-projection:')
        assert receipt['source_id'].endswith(':splits:' + none.digest)
        assert receipt['evidence_grade'] == 'current_db_writer_declaration_only'

        old = gate(frame, Splits.of('SYNTH', ((date(2010, 1, 4), 2.0),)), native)
        assert old['available']
        assert old['receipt']['source_id'] != receipt['source_id']

        # A stored adjusted close is outside the projection: same receipt.
        _, shaded = _synth_window()
        shaded['adjusted_close'] = shaded['close'] * 0.99
        assert gate(shaded, none, native) == first

        inside = gate(frame, Splits.of('SYNTH', ((date(2026, 2, 2), 2.0),)), native)
        assert not inside['available'] and inside['reason'] == 'split_in_window'

        down = gate(frame, SplitsUnavailable('Information'), native)
        assert not down['available'] and down['reason'] == 'split_status_unavailable'

        for tag in (None, 'yfinance'):
            odd = frame.copy()
            odd.loc[odd.index[-3], 'data_source'] = tag
            refused = gate(odd, none, native)
            assert not refused['available']
            assert refused['reason'] == 'unrecognized_database_price_writer'

    # A split effective on the first required session leaves every required
    # bar after it: admitted for the reaction (D-1 first), refused for the
    # native prefix, whose required sessions start at D-10.
    on_first = Splits.of('SYNTH', ((date(2026, 1, 30), 2.0),))
    assert gate(frame, on_first, False)['available']
    native_first = gate(frame, on_first, True)
    assert not native_first['available'] and native_first['reason'] == 'split_in_window'


def _two_ticker_run(monkeypatch, splits_for):
    """populate_for_tickers wired for AAA (BMO 2026-02-02 and 2025-11-03) and
    BBB (BMO 2026-02-02), each window D-12 to D+5 of as-traded bars.
    `splits_for(ticker)` answers fetch_splits. Returns the recorders."""
    import gcp.fetchers.compute_earnings_reactions as module
    from lib.earnings_reactions import earnings_session_schedule

    schedule = earnings_session_schedule(date(2025, 9, 1), date(2026, 3, 1))
    days = [x.date() for x in schedule.index]

    def window(reported):
        d = days.index(reported)
        return pd.DataFrame([dict(date=day, open=100. + i, high=102. + i, low=99. + i,
                                  close=101. + i, volume=1000, atr_14=1.5,
                                  data_source='alphavantage_daily')
                             for i, day in enumerate(days[d - 12:d + 6])])

    def event(ticker, reported, fiscal):
        return dict(_eps(reported, ticker=ticker), fiscal_date_ending=fiscal,
                    report_time='BMO')

    eps = pd.DataFrame([event('AAA', date(2026, 2, 2), date(2025, 12, 31)),
                        event('AAA', date(2025, 11, 3), date(2025, 9, 30)),
                        event('BBB', date(2026, 2, 2), date(2025, 12, 31))])
    rec = {'splits': [], 'upserts': [], 'pages': [], 'sleeps': [], 'history': 0}

    def history(tickers):
        rec['history'] += 1
        return eps[eps['ticker'].isin(tickers)].reset_index(drop=True)

    def fetch_splits(ticker, api_key):
        rec['splits'].append(ticker)
        return splits_for(ticker)

    monkeypatch.setattr(module, 'fetch_earnings_history_for_tickers', history)
    monkeypatch.setattr(module, 'fetch_calendar_timing_map', lambda *a: {})
    monkeypatch.setattr(module, 'fetch_daily_windows_for_ticker_dates',
                        lambda ticker, dates: {d: window(d) for d in dates})
    monkeypatch.setattr(module, 'fetch_splits', fetch_splits)
    monkeypatch.setattr(module, 'is_cloud_sql_configured', lambda: True)
    monkeypatch.setattr(module, '_upsert_reaction_frame',
                        lambda f, *a, **k: (rec['upserts'].extend(f.to_dict('records')) or len(f)))
    monkeypatch.setattr(module.time, 'sleep', rec['sleeps'].append)
    return module, rec


def _skips(pages):
    return {(e['event_id'], e['reason']) for page in pages for e in page['events']
            if e['disposition'] == 'write_skipped'}


def test_split_in_loaded_window_skips_the_event(monkeypatch, caplog):
    """A split inside an event's loaded window (after its first bar, on or
    before its last) skips the event by name: the ATR fallback and the
    pre-report fields read bars as far back as the window goes. A split on
    the first loaded bar leaves every bar after it and is admitted. One
    ticker's SPLITS outage refuses its own events by name only."""
    import logging

    from lib.config import AlphaVantageConfig
    from lib.earnings_reactions import Splits, SplitsUnavailable

    straddle = 'AAA:2025-12-31:2026-02-02'
    clock = '2026-02-20T21:01:00Z'

    # Case 1: 2026-01-20 is inside AAA's 2026-02-02 loaded window and outside
    # the reaction's required sessions (D-1 to D+5).
    module, rec = _two_ticker_run(monkeypatch, lambda t: Splits.of(
        t, ((date(2026, 1, 20), 2.0),) if t == 'AAA' else ()))
    with caplog.at_level(logging.INFO, logger=module.log.name):
        written = module.populate_for_tickers(['AAA', 'BBB'], observation_ts=clock,
                                              receipt_sink=rec['pages'].append, api_key='k')
    assert rec['splits'] == ['AAA', 'BBB']
    assert rec['sleeps'] == [AlphaVantageConfig().delay_between_calls]
    assert (straddle, 'split_in_window') in _skips(rec['pages'])
    keys = {(r['ticker'], str(r['reported_date'])) for r in rec['upserts']}
    assert keys == {('AAA', '2025-11-03'), ('BBB', '2026-02-02')} and written == 2
    for row in rec['upserts']:
        assert row['daily_path_v1']['basis_id'] == 'av-as-traded-no-split-v1'
    assert 'ticker=AAA splits=1 processed=1/2' in caplog.text
    assert 'ticker=BBB splits=0 processed=2/2' in caplog.text
    assert 'splits_unavailable=0' in caplog.text

    # Case 2: a split effective on the first loaded bar (D-12, 2026-01-14).
    module, rec = _two_ticker_run(monkeypatch, lambda t: Splits.of(
        t, ((date(2026, 1, 14), 2.0),) if t == 'AAA' else ()))
    module.populate_for_tickers(['AAA', 'BBB'], observation_ts=clock,
                                receipt_sink=rec['pages'].append, api_key='k')
    assert not any(reason == 'split_in_window' for _, reason in _skips(rec['pages']))
    keys = {(r['ticker'], str(r['reported_date'])) for r in rec['upserts']}
    assert ('AAA', '2026-02-02') in keys and len(keys) == 3

    # Case 3: BBB's SPLITS reply held Information.
    def outage(ticker):
        if ticker == 'BBB':
            raise SplitsUnavailable('Information')
        return Splits.of(ticker, ())

    caplog.clear()
    module, rec = _two_ticker_run(monkeypatch, outage)
    with caplog.at_level(logging.INFO, logger=module.log.name):
        module.populate_for_tickers(['AAA', 'BBB'], observation_ts=clock,
                                    receipt_sink=rec['pages'].append, api_key='k')
    assert ('BBB:2025-12-31:2026-02-02', 'split_status_unavailable') in _skips(rec['pages'])
    assert {r['ticker'] for r in rec['upserts']} == {'AAA'}
    assert len(rec['upserts']) == 2
    assert 'splits_unavailable=1' in caplog.text


def test_every_splits_request_failing_fails_the_run(monkeypatch, caplog):
    """The job's entry point exits non-zero when no ticker's split evidence
    could be read, and 0 when at least one could; without an API key it
    fails before reading anything. On main it printed the count and exited
    0 when nothing was written."""
    import logging
    import sys

    from lib.earnings_reactions import Splits, SplitsUnavailable

    def none_available(ticker):
        raise SplitsUnavailable('Information')

    argv = ['compute_earnings_reactions', '--tickers', 'AAA,BBB', '--force']
    monkeypatch.setattr(sys, 'argv', argv)
    monkeypatch.setenv('ALPHA_VANTAGE_API_KEY', 'k')

    module, rec = _two_ticker_run(monkeypatch, none_available)
    with caplog.at_level(logging.INFO, logger=module.log.name):
        assert module.main() == 1
    assert rec['upserts'] == []
    assert 'splits_unavailable=2' in caplog.text

    def aaa_only(ticker):
        if ticker == 'BBB':
            raise SplitsUnavailable('Information')
        return Splits.of(ticker, ())

    module, rec = _two_ticker_run(monkeypatch, aaa_only)
    assert module.main() == 0
    assert {r['ticker'] for r in rec['upserts']} == {'AAA'}

    monkeypatch.delenv('ALPHA_VANTAGE_API_KEY')
    module, rec = _two_ticker_run(monkeypatch, aaa_only)
    assert module.main() == 1
    assert rec['history'] == 0 and rec['splits'] == []


# ────────────────────────────────────────────────────────────
# FEAT-DEPLOY-001 spec C r2: lazy SPLITS, the vendor request budget and the
# stop. requests.get is stubbed, so the real fetch_splits and
# _request_failure run.
# ────────────────────────────────────────────────────────────

import ast
import functools
import logging
import sys

import requests


@functools.lru_cache(maxsize=1)
def _session_days():
    from lib.earnings_reactions import earnings_session_schedule
    return tuple(x.date() for x in earnings_session_schedule(date(2025, 6, 1),
                                                             date(2026, 3, 1)).index)


def _window(reported):
    """The D-12 to D+5 as-traded window _two_ticker_run builds."""
    days = list(_session_days())
    d = days.index(reported)
    return pd.DataFrame([dict(date=day, open=100. + i, high=102. + i, low=99. + i,
                              close=101. + i, volume=1000, atr_14=1.5,
                              data_source='alphavantage_daily')
                         for i, day in enumerate(days[d - 12:d + 6])])


def _bmo(ticker, reported, report_time='BMO'):
    """An earnings_history row of fiscal 2025-12-31."""
    return dict(_eps(reported, ticker=ticker), fiscal_date_ending=date(2025, 12, 31),
                report_time=report_time)


def _reaction_run(monkeypatch, events, windows, reply):
    """populate_for_tickers over `events` (earnings_history rows), with
    `windows(ticker, reported)` answering the daily windows and
    `reply(symbol, n)` answering the n-th SPLITS request (from 1) with a
    _SplitsReply or an exception. Returns the module and the recorders:
    `requests` (symbols in order), `windows` (tickers whose windows were
    read, in order), `upserts`, `pages`, `sleeps` and `history`."""
    import gcp.fetchers.compute_earnings_reactions as module

    eps = pd.DataFrame(events)
    rec = {'requests': [], 'windows': [], 'upserts': [], 'pages': [], 'sleeps': [], 'history': 0}

    def history(tickers):
        rec['history'] += 1
        return eps[eps['ticker'].isin(tickers)].reset_index(drop=True)

    def daily_windows(ticker, dates):
        rec['windows'].append(ticker)
        return {d: windows(ticker, d) for d in dates}

    def get(url, params=None, timeout=None):
        rec['requests'].append(params['symbol'])
        return reply(params['symbol'], len(rec['requests']))

    monkeypatch.setattr(module, 'fetch_earnings_history_for_tickers', history)
    monkeypatch.setattr(module, 'fetch_calendar_timing_map', lambda *a: {})
    monkeypatch.setattr(module, 'fetch_daily_windows_for_ticker_dates', daily_windows)
    monkeypatch.setattr(module.requests, 'get', get)
    monkeypatch.setattr(module, '_emit_event_receipts',
                        lambda items, receipt_sink=None: rec['pages'].append({'events': list(items)}))
    monkeypatch.setattr(module, 'is_cloud_sql_configured', lambda: True)
    monkeypatch.setattr(module, '_upsert_reaction_frame',
                        lambda f, *a, **k: (rec['upserts'].extend(f.to_dict('records')) or len(f)))
    monkeypatch.setattr(module.time, 'sleep', rec['sleeps'].append)
    return module, rec


def _main_argv(monkeypatch, tickers):
    monkeypatch.setattr(sys, 'argv', ['compute_earnings_reactions', '--tickers',
                                      ','.join(tickers), '--force'])
    monkeypatch.setenv('ALPHA_VANTAGE_API_KEY', 'k')


def test_splits_requested_only_for_a_checkable_window(monkeypatch, caplog):
    """A ticker's SPLITS is requested at the first of its events that reaches
    the split check (spec C r2 Design 1). On main it was requested for all
    four tickers before any event was looked at."""
    events = [_bmo('AAA', date(2026, 2, 2)), _bmo('NOB', date(2026, 2, 2)),
              _bmo('UNK', date(2026, 2, 2), report_time=None), _bmo('SES', date(2026, 2, 1))]
    module, rec = _reaction_run(monkeypatch, events,
                                lambda t, d: _window(d) if t == 'AAA' else pd.DataFrame(),
                                lambda s, n: _SplitsReply({'symbol': s, 'data': []}))
    counts = {}
    with caplog.at_level(logging.INFO, logger=module.log.name):
        written = module.populate_for_tickers(['AAA', 'NOB', 'UNK', 'SES'],
                                              observation_ts='2026-02-20T21:01:00Z',
                                              api_key='k', counts=counts)
    assert rec['requests'] == ['AAA'] and rec['sleeps'] == []
    assert rec['windows'] == ['AAA', 'NOB', 'UNK', 'SES']  # one window query a ticker, as on main (CLAUDE.md 0.3)
    assert written == 1 and {r['ticker'] for r in rec['upserts']} == {'AAA'}
    assert _skips(rec['pages']) == {('NOB:2025-12-31:2026-02-02', 'insufficient_surrounding_daily_bars'),
                                    ('UNK:2025-12-31:2026-02-02', 'unknown_event_timing'),
                                    ('SES:2025-12-31:2026-02-01', 'report_date_is_not_exchange_session')}
    assert (counts['split_tickers'], counts['splits_unavailable']) == (1, 0)
    assert 'splits_unavailable=0 of 1 tickers' in caplog.text
    assert 'ticker=NOB splits=not_requested' in caplog.text


def test_a_failed_splits_request_is_held_for_the_tickers_later_events(monkeypatch, caplog):
    """One request a ticker: a failed SPLITS refuses every later event of the
    ticker that reaches the split check, never a second request, while an
    event refused earlier keeps its own reason (plan Review Focus 1). On main
    all three events were refused split_status_unavailable."""
    events = [dict(_bmo('BBB', date(2025, 11, 3)), fiscal_date_ending=date(2025, 9, 30)),
              _bmo('BBB', date(2026, 2, 2)),
              dict(_bmo('BBB', date(2025, 8, 4), report_time=None),
                   fiscal_date_ending=date(2025, 6, 30))]
    module, rec = _reaction_run(monkeypatch, events, lambda t, d: _window(d),
                                lambda s, n: _SplitsReply({'Information': 'x'}))
    counts = {}
    with caplog.at_level(logging.INFO, logger=module.log.name):
        written = module.populate_for_tickers(['BBB'], observation_ts='2026-02-20T21:01:00Z',
                                              api_key='k', counts=counts)
    assert rec['requests'] == ['BBB']
    assert written == 0 and rec['upserts'] == []
    assert _skips(rec['pages']) == {('BBB:2025-09-30:2025-11-03', 'split_status_unavailable'),
                                    ('BBB:2025-12-31:2026-02-02', 'split_status_unavailable'),
                                    ('BBB:2025-06-30:2025-08-04', 'unknown_event_timing')}
    assert (counts['split_tickers'], counts['splits_unavailable']) == (1, 1)
    assert 'ticker=BBB splits=unavailable' in caplog.text


def test_a_run_needing_no_split_list_exits_0(monkeypatch):
    """A run none of whose events reaches the split check makes no SPLITS
    request and is not an all-failed run (spec C r2 Design 1, last bullet).
    On main both tickers were requested."""
    events = [_bmo('NOB', date(2026, 2, 2)), _bmo('UNK', date(2026, 2, 2), report_time=None)]
    module, rec = _reaction_run(monkeypatch, events, lambda t, d: pd.DataFrame(),
                                lambda s, n: _SplitsReply({'symbol': s, 'data': []}))
    _main_argv(monkeypatch, ['NOB', 'UNK'])
    assert module.main() == 0
    assert rec['requests'] == []


def test_vendor_request_budget_counts_every_request_kind(monkeypatch):
    """One budget for every vendor request the run makes, the consecutive
    count kept per request kind (spec C r2 Design 2, change (b); #2083). The
    daily-series kind is the shape r2 plan Task 10 gives DailySeriesUnavailable.
    On main the module has no VendorRequestBudget."""
    from gcp.fetchers import compute_earnings_reactions as module
    from gcp.fetchers.compute_earnings_reactions import SplitsUnavailable, VendorRequestBudget, is_request_failure

    class SeriesUnavailable(Exception):  # the shape r2 plan Task 10 gives DailySeriesUnavailable
        def __init__(self, reason):
            super().__init__(reason)
            self.reason = reason

    def splits_down(): raise SplitsUnavailable(module._request_failure(requests.ConnectTimeout()))
    def series_down(): raise SeriesUnavailable(module._request_failure(requests.ReadTimeout()))
    def series_refused(): raise SeriesUnavailable('Information: limit')
    def ok(): return 'ok'
    sleeps = []
    monkeypatch.setattr(module.time, 'sleep', sleeps.append)

    S, D = 'fetch_splits', 'fetch_daily_series'

    # #2083 bullet 1, at the budget: three daily-series transport failures in a row spend it
    b = VendorRequestBudget(0.4)
    for _ in range(3):
        with pytest.raises(SeriesUnavailable):
            b.call(D, series_down)
    assert (b.requests, b.consecutive[D], b.total, b.spent) == (3, 3, 3, True)
    with pytest.raises(RuntimeError):
        b.call(S, ok)
    assert b.requests == 3 and sleeps == [0.4, 0.4]

    # spec C r2 (b): a SPLITS brownout stops after three although the daily series answers between
    b = VendorRequestBudget(0.0)
    for i in range(3):
        assert not b.spent and b.call(D, ok) == 'ok' and b.consecutive[S] == i
        with pytest.raises(SplitsUnavailable):
            b.call(S, splits_down)
    assert (b.consecutive[S], b.consecutive[D], b.total, b.spent) == (3, 0, 3, True)

    # #2083 bullet 2: a success of a kind resets that kind only; the total counts both kinds
    b = VendorRequestBudget(0.0)
    for round_ in range(5):
        with pytest.raises(SeriesUnavailable):
            b.call(D, series_down)
        with pytest.raises(SplitsUnavailable):
            b.call(S, splits_down)
        if round_ < 4:
            assert b.call(S, ok) == 'ok' and b.consecutive == {D: 1, S: 0}
            assert b.call(D, ok) == 'ok' and b.consecutive == {D: 0, S: 0} and not b.spent
    assert (b.total, b.longest_run, b.spent) == (10, 1, True)

    # a refusal is neither a failure nor a success
    b = VendorRequestBudget(0.0)
    for fetch in (series_down, series_refused, series_down):
        with pytest.raises(SeriesUnavailable):
            b.call(D, fetch)
    assert (b.consecutive[D], b.total) == (2, 2)
    assert is_request_failure(SplitsUnavailable('request_failed: HTTP 503'))
    for not_counted in (SplitsUnavailable('Note: x'), SplitsUnavailable('reply_not_json: x'), ValueError('x')):
        assert not is_request_failure(not_counted)


# Every function of the module that sends a vendor request, with a transport
# failure named by _request_failure, its answer for a ticker, and the reason
# its failed ticker's events are refused with. A new vendor request function
# (r2's fetch_daily_series) adds its row here: the guard below requires it
# (#2083).
def _splits_failure():
    from gcp.fetchers.compute_earnings_reactions import SplitsUnavailable, _request_failure
    return SplitsUnavailable(_request_failure(requests.ConnectTimeout()))


def _splits_success(ticker):
    from gcp.fetchers.compute_earnings_reactions import Splits
    return Splits.of(ticker, ())


_STOP_CASES = {
    'fetch_splits': {'failure': _splits_failure, 'success': _splits_success,
                     'reason': 'split_status_unavailable'},
}


def _stop_lines(text):
    return [line for line in text.splitlines() if 'vendor_requests_stopped' in line]


def test_vendor_failures_stop_the_run(monkeypatch, caplog):
    """Three consecutive request failures of one kind, or ten in a run, stop
    the vendor requests: the rows already computed are upserted, every event
    of every ticker not yet requested is refused by name, one ERROR line
    names them, and the run fails (spec C r2 Design 2, done_when[1]). On main
    every ticker was requested and the run exited 0 when any SPLITS answered."""
    def run(tickers, reply):
        module, rec = _reaction_run(monkeypatch, [_bmo(t, date(2026, 2, 2)) for t in tickers],
                                    lambda t, d: _window(d), reply)
        _main_argv(monkeypatch, tickers)
        caplog.clear()
        with caplog.at_level(logging.INFO, logger=module.log.name):
            rc = module.main()
        stops = [l for l in caplog.text.splitlines() if 'vendor_requests_stopped' in l]
        return rc, rec, stops
    def empty(s): return _SplitsReply({'symbol': s, 'data': []})
    def raise_(exc): raise exc('x')
    T = [f'T{i:02d}' for i in range(1, 21)]

    rc, rec, stops = run(T[:12], lambda s, n: raise_(requests.ConnectTimeout) if n in (3, 4, 5) else empty(s))
    assert rc == 1 and rec['requests'] == T[:5] and rec['windows'] == T[:5]  # no window query after the stop
    assert sorted({r['ticker'] for r in rec['upserts']}) == T[:2]
    assert {e for e, r in _skips(rec['pages']) if r == 'split_status_unavailable'} == \
        {f'{t}:2025-12-31:2026-02-02' for t in T[2:12]}
    assert len(stops) == 1 and 'consecutive=3' in stops[0] and stops[0].endswith('tickers=' + ','.join(T[5:12]))

    rc, rec, stops = run(T, lambda s, n: raise_(requests.ReadTimeout) if n % 2 else empty(s))
    assert rc == 1 and len(rec['requests']) == 19 and len(stops) == 1 and 'total=10' in stops[0]

    rc, rec, stops = run(T[:12], lambda s, n: _SplitsReply({'Information': 'x'}))
    assert rc == 1 and len(rec['requests']) == 12 and stops == []

    rc, rec, stops = run(T[:3], lambda s, n: raise_(requests.ConnectTimeout) if n == 2 else empty(s))
    assert rc == 0 and len(rec['requests']) == 3 and stops == []


def test_a_budget_spent_by_the_last_request_still_fails_the_run(monkeypatch, caplog):
    """No ticker is left when the third consecutive failure spends the
    budget: the stop line still names the stop, with remaining=0, and the
    run fails although one ticker's split list was read (plan Review Focus 2;
    main's all-failed rule alone exits 0)."""
    tickers = ['T01', 'T02', 'T03', 'T04']

    def reply(s, n):
        if n >= 2:
            raise requests.ConnectTimeout('x')
        return _SplitsReply({'symbol': s, 'data': []})

    module, rec = _reaction_run(monkeypatch, [_bmo(t, date(2026, 2, 2)) for t in tickers],
                                lambda t, d: _window(d), reply)
    _main_argv(monkeypatch, tickers)
    with caplog.at_level(logging.INFO, logger=module.log.name):
        assert module.main() == 1
    stops = _stop_lines(caplog.text)
    assert len(stops) == 1 and 'remaining=0' in stops[0] and stops[0].endswith('tickers=')
    assert rec['requests'] == tickers
    assert {r['ticker'] for r in rec['upserts']} == {'T01'}


class _Records(logging.Handler):
    def __init__(self):
        super().__init__(logging.DEBUG)
        self.records = []

    def emit(self, record):
        self.records.append(record)


def test_a_stopped_run_writes_no_api_key_to_the_log(monkeypatch):
    """requests puts the request URL, apikey included, in a transport error's
    text; a run that stops logs more lines, and none of them carries the key
    (plan Review Focus 3, #2085)."""
    key = 'SECRETKEY7654321'
    tickers = [f'T{i:02d}' for i in range(1, 13)]

    def reply(s, n):
        if n >= 3:
            raise requests.ConnectionError(
                "HTTPSConnectionPool(host='www.alphavantage.co', port=443): Max retries "
                f"exceeded with url: /query?function=SPLITS&symbol={s}&apikey={key}")
        return _SplitsReply({'symbol': s, 'data': []})

    module, rec = _reaction_run(monkeypatch, [_bmo(t, date(2026, 2, 2)) for t in tickers],
                                lambda t, d: _window(d), reply)
    _main_argv(monkeypatch, tickers)
    monkeypatch.setenv('ALPHA_VANTAGE_API_KEY', key)
    handler = _Records()
    root = logging.getLogger()
    old_level = root.level
    root.addHandler(handler)
    root.setLevel(logging.DEBUG)
    try:
        assert module.main() == 1
    finally:
        root.removeHandler(handler)
        root.setLevel(old_level)
    assert rec['requests'] == tickers[:5]
    assert any('vendor_requests_stopped' in r.getMessage() for r in handler.records)
    for r in handler.records:
        blob = ' '.join([r.getMessage(), str(r.msg), repr(r.args),
                         repr(r.exc_info), str(r.exc_text), str(r.stack_info)])
        assert key not in blob, f'key in log record: {r.getMessage()!r}'


@pytest.mark.parametrize('kind', sorted(_STOP_CASES))
def test_a_brownout_of_any_request_kind_stops_the_run(monkeypatch, caplog, kind):
    """For every function of the module that sends a vendor request, a
    brownout of that kind alone stops the run after its third failure in a
    row, whatever the other kinds answer (spec C r2 Design 2, #2083 bullet 1):
    the request cutoff, the retained writes, the unavailable receipts, exit 1."""
    tickers = [f'T{i:02d}' for i in range(1, 21)]
    module, rec = _reaction_run(monkeypatch, [_bmo(t, date(2026, 2, 2)) for t in tickers],
                                lambda t, d: _window(d),
                                lambda s, n: _SplitsReply({'symbol': s, 'data': []}))
    calls = {name: [] for name in _STOP_CASES}

    def stub(name):
        case = _STOP_CASES[name]

        def fetch(ticker, *args):
            calls[name].append(ticker)
            if name == kind and ticker not in ('T01', 'T02'):
                raise case['failure']()
            return case['success'](ticker)
        return fetch

    for name in _STOP_CASES:
        monkeypatch.setattr(module, name, stub(name))
    _main_argv(monkeypatch, tickers)
    with caplog.at_level(logging.INFO, logger=module.log.name):
        assert module.main() == 1
    stops = _stop_lines(caplog.text)
    assert len(stops) == 1 and 'consecutive=3' in stops[0]
    assert len(calls[kind]) == 5
    assert sorted({r['ticker'] for r in rec['upserts']}) == ['T01', 'T02']
    skips = _skips(rec['pages'])
    failed = [t for t in calls[kind] if t not in ('T01', 'T02')]
    assert {e for e, r in skips if r == _STOP_CASES[kind]['reason']} >= \
        {f'{t}:2025-12-31:2026-02-02' for t in failed}
    stopped = stops[0].split('tickers=', 1)[1].split(',')
    assert stopped == [t for t in tickers if not any(t in c for c in calls.values())]
    assert {f'{t}:2025-12-31:2026-02-02' for t in stopped} <= \
        {e for e, r in skips if r == 'split_status_unavailable'}


def test_every_vendor_request_goes_through_the_budget():
    """Every module function that calls requests.* is called only as
    budget.call('<fn>', <fn>, ...), and has a _STOP_CASES row, so no vendor
    request bypasses the stop (#2083: r2's fetch_daily_series cannot reach
    main outside the budget or without its end-to-end case)."""
    import gcp.fetchers.compute_earnings_reactions as module
    from pathlib import Path

    tree = ast.parse(Path(module.__file__).read_text())
    requesters = {node.name for node in tree.body if isinstance(node, ast.FunctionDef)
                  and any(isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute)
                          and isinstance(n.func.value, ast.Name) and n.func.value.id == 'requests'
                          for n in ast.walk(node))}
    assert 'fetch_splits' in requesters
    calls = [n for n in ast.walk(tree) if isinstance(n, ast.Call)]
    direct = [n.func.id for n in calls if isinstance(n.func, ast.Name) and n.func.id in requesters]
    assert direct == [], f'called outside the vendor request budget: {direct}'
    through = set()
    for n in calls:
        if not (isinstance(n.func, ast.Attribute) and n.func.attr == 'call'):
            continue
        named = [a for a in n.args if isinstance(a, ast.Name) and a.id in requesters]
        if not named:
            continue
        assert len(n.args) >= 2 and isinstance(n.args[1], ast.Name) and n.args[1].id in requesters, \
            ast.unparse(n)
        assert isinstance(n.args[0], ast.Constant) and n.args[0].value == n.args[1].id, ast.unparse(n)
        through.add(n.args[1].id)
    assert through == requesters, f'never requested through the budget: {requesters - through}'
    assert set(_STOP_CASES) == requesters, (
        '#2083: every module function that sends a vendor request needs its _STOP_CASES '
        f'row, so its brownout is tested end to end; rows {sorted(_STOP_CASES)}, '
        f'request functions {sorted(requesters)}')


def test_a_reply_that_is_not_json_is_not_a_request_failure(monkeypatch):
    """requests' JSONDecodeError subclasses both RequestException and
    ValueError, so a 200 reply whose body is not JSON was named
    request_failed: JSONDecodeError and counted toward the stop. It is the
    vendor's answer for that ticker, reply_not_json, and counts nothing
    (spec C r2 Design 2; reviewer's M1). Through the real fetch_splits and a
    real requests.Response."""
    from gcp.fetchers import compute_earnings_reactions as module

    def html(url, params=None, timeout=None):
        resp = requests.Response()
        resp.status_code = 200
        resp._content = b'<html>'
        resp.url = url
        return resp

    monkeypatch.setattr(module.requests, 'get', html)
    monkeypatch.setattr(module.time, 'sleep', lambda seconds: None)
    budget = module.VendorRequestBudget(0.0)
    reasons = []
    for _ in range(3):
        with pytest.raises(module.SplitsUnavailable) as excinfo:
            budget.call('fetch_splits', module.fetch_splits, 'SPY', 'k')
        reasons.append(excinfo.value.reason)
    assert [r.split(':', 1)[0] for r in reasons] == ['reply_not_json'] * 3, reasons
    assert (budget.requests, budget.total, budget.consecutive['fetch_splits'], budget.spent) == (3, 0, 0, False)


def test_the_summary_line_counts_the_stopped_tickers_apart(monkeypatch, caplog):
    """The run's summary line names the failed requests against the requests
    made (done_when[0]'s denominator) and the tickers the stop refused
    separately, so it never reads `splits_unavailable=10 of 5 tickers`
    (reviewer's L1 on spec C)."""
    tickers = [f'T{i:02d}' for i in range(1, 13)]

    def reply(s, n):
        if n in (3, 4, 5):
            raise requests.ConnectTimeout('x')
        return _SplitsReply({'symbol': s, 'data': []})

    module, rec = _reaction_run(monkeypatch, [_bmo(t, date(2026, 2, 2)) for t in tickers],
                                lambda t, d: _window(d), reply)
    counts = {}
    with caplog.at_level(logging.INFO, logger=module.log.name):
        module.populate_for_tickers(tickers, observation_ts='2026-02-20T21:01:00Z',
                                    api_key='k', counts=counts)
    assert ('splits_unavailable=3 of 5 tickers requested, '
            '7 tickers not requested after the stop') in caplog.text
    assert counts['split_tickers'] == 5 and counts['splits_unavailable'] == 10  # spec Design 2
