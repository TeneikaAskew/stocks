"""The exit policy of a signal alert, in one place.

Three callers decide or price an alert's exit and must not drift apart:
``SignalMonitor._check_exits`` (live, and the replay that drives it),
``EODResolver._detect_exit`` (the nightly reconciliation) and
``scripts/replay_signal_monitor.py`` (the end-of-session close). They all
call the functions below; none spells out a target, time-stop, RSI or
horizon rule of its own (tests/meta/test_signal_exit_single_source.py).

The rules are the live monitor's as they stood before this module existed.
Pure functions: no clock, no database, and no bar high or low is read here
(an exit compares the bar's close). Price only: no cost or fee enters any
number this module returns.
"""
from __future__ import annotations

import math
from datetime import timedelta
from typing import Optional

# An ``eod_close`` is priced only when the stored bars reach this far before
# the session close. A day whose bars stop earlier has no known closing price.
EOD_CLOSE_REACH = timedelta(minutes=5)


def _usable_rsi(rsi) -> Optional[float]:
    """The RSI as a float, or None when the bar has none (None, NaN, NA).
    Never 0: a missing reading must not look like the most extreme one a PUT
    can have (CLAUDE.md 3.7)."""
    if rsi is None:
        return None
    try:
        value = float(rsi)
    except (TypeError, ValueError):
        return None
    return None if math.isnan(value) else value


def exit_reason(direction, price, rsi, elapsed_min, target_price,
                time_stop_minutes, exit_cfg) -> Optional[str]:
    """The exit this bar triggers for an open position, or None.

    ``direction`` is 'CALL' or 'PUT'; ``price`` the bar's close; ``rsi`` the
    bar's RSI or None when it has none; ``elapsed_min`` the minutes since the
    alert; ``exit_cfg`` a ``lib.config.ExitConfig``.

    In a direction's 'fixed_horizon' mode the position is held exactly that
    direction's horizon: 'fixed_horizon' at or past it, None before it,
    whatever the price and the RSI. Otherwise ('target_stop'), in this order
    of precedence: 'target_hit' when a CALL's price is at or above its target
    or a PUT's at or below; 'time_stop' when ``elapsed_min`` is at or past
    ``time_stop_minutes``; 'rsi_extreme' when the RSI is at or above
    ``call_rsi_exit`` for a CALL or at or below ``put_rsi_exit`` for a PUT.
    A missing RSI never exits; a real RSI of 0.0 exits a PUT.
    """
    is_call = direction == 'CALL'
    mode = exit_cfg.call_exit_mode if is_call else exit_cfg.put_exit_mode
    if mode == 'fixed_horizon':
        horizon = (exit_cfg.call_fixed_horizon_minutes if is_call
                   else exit_cfg.put_fixed_horizon_minutes)
        return 'fixed_horizon' if elapsed_min >= horizon else None

    at_target = price >= target_price if is_call else price <= target_price
    if at_target:
        return 'target_hit'
    if elapsed_min >= time_stop_minutes:
        return 'time_stop'
    current_rsi = _usable_rsi(rsi)
    if current_rsi is None:
        return None
    extreme = (current_rsi >= exit_cfg.call_rsi_exit if is_call
               else current_rsi <= exit_cfg.put_rsi_exit)
    return 'rsi_extreme' if extreme else None


def exit_return_pct(direction, entry_price, exit_price):
    """The direction-aware underlying move in percent: positive when a CALL's
    price rose or a PUT's fell. Price only."""
    if direction == 'CALL':
        return (exit_price - entry_price) / entry_price * 100.0
    return (entry_price - exit_price) / entry_price * 100.0


def eod_close(last_bar_ts, last_close, close_utc) -> Optional[tuple]:
    """The exit of a position nothing closed before the session ended.

    ``last_bar_ts`` and ``last_close`` are the stamp and close of the last
    bar before the session close ``close_utc`` (all three in one frame).
    Returns ``(close_utc, last_close)``: the session close as the exit time,
    priced at that last bar. Returns None when there is no bar before the
    close, or when the last one is more than ``EOD_CLOSE_REACH`` before it:
    the closing price is not known from bars that stop early.
    """
    if last_bar_ts is None or last_bar_ts != last_bar_ts:      # None or NaT
        return None
    if last_bar_ts >= close_utc or last_bar_ts < close_utc - EOD_CLOSE_REACH:
        return None
    return close_utc, float(last_close)
