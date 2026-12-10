"""Per-ticker exit-config overrides reader.

Resolves per-ticker target/stop/time-stop values from the
`exit_config_overrides` Cloud SQL table (seeded by PR-E1, refreshed
quarterly by PR-E7), with fallback to the universal Tier-B defaults in
`lib/config.py:ExitConfig` when overrides are absent, stale, or have
NULL columns.

Resolution chain (highest priority first):
  Tier A  exit_config_overrides.<col> for the latest snapshot per ticker.
  Tier B  ExitConfig defaults from lib/config.py.

This file mirrors `lib/strategies/calibration.py` exactly — same cache
strategy, same NaN-aware fallback. Diverging the patterns would risk a
subtle "Tier-A returned NaN, downstream computed `entry × (1 + NaN) =
NaN`" bug, exactly the failure mode `_is_usable_number` defends.

The audit (Track E, 2026-05-08) found the universal ExitConfig values
(target=0.003 / stop=0.0015) are 1.5–2× too wide for SPY/IWM/QQQ. With
per-ticker targets sized to actual MFE/MAE distributions, QQQ's mean
per-trade return flips from −0.0005% to +0.0127% (counterfactual replay
over 50 days of cached intraday).
"""
from __future__ import annotations

import logging
import math
from datetime import date, datetime
from functools import lru_cache
from typing import Optional

from lib.config import ExitConfig, SignalConfig
from lib.eastern_time import market_today

log = logging.getLogger(__name__)

_STALE_DAYS = 180


def _is_usable_number(v) -> bool:
    """True iff `v` is a non-None, non-NaN finite number.

    pd.read_sql materializes SQL NULL as NaN for DOUBLE PRECISION
    columns. A bare `is not None` would let NaN through and the
    downstream `entry × (1 + target)` becomes NaN, silently corrupting
    every alert for that ticker. Mirror calibration.py's defense.
    """
    if v is None:
        return False
    try:
        f = float(v)
    except (TypeError, ValueError):
        return False
    return math.isfinite(f)


def _is_usable_int(v) -> bool:
    """For INTEGER columns (call_time_stop / put_time_stop): None or
    NaN both invalid; positive int required."""
    if v is None:
        return False
    try:
        f = float(v)
    except (TypeError, ValueError):
        return False
    return math.isfinite(f) and f > 0


class OverridesUnavailable(RuntimeError):
    """The override row could not be READ.

    Distinct from "there is no usable row", which is ``None`` and is a
    legitimate answer meaning Tier-B. Collapsing the two is what made the
    kill switch fail OPEN: this helper caught every exception from the
    Cloud SQL read and returned ``None``, so ``get_disabled_directions``
    saw "no row", answered "nothing is disabled", and the fail-closed
    handler one level up never ran. The swallow underneath defeated the
    strict caller above it — CLAUDE.md 3.7.1, and the C-04 incident shape
    (Codex on #1022).

    Callers that may legitimately degrade use
    ``_latest_overrides_or_default``, which turns this back into ``None``
    at their own call site. Kill-switch readers let it propagate.
    """


# The date the getters answer for. None, the default and the only value on the
# live path, is today: the newest row, aged against market_today(). A replay
# sets it to each session's Eastern date (set_as_of), so a session is read
# under the row that was in force on it.
_AS_OF: Optional[date] = None


def set_as_of(day: Optional[date]) -> None:
    """Answer every getter of this module as of ``day``.

    With a date set, the row read for a ticker is the one with the latest
    ``calibration_date`` at or before ``day``, and its age is measured
    against ``day`` instead of today. ``set_as_of(None)`` restores today's
    behaviour.

    Module state, for a replay only (scripts/replay_signal_monitor.py sets it
    to each session's Eastern date and clears it in a ``finally``). The live
    monitor, the brief, the insight and the API never call it
    (tests/lib/test_exit_config_overrides_as_of.py).
    """
    global _AS_OF
    if day is not None and (isinstance(day, datetime) or not isinstance(day, date)):
        raise TypeError(
            f"set_as_of takes a datetime.date or None, got {type(day).__name__} {day!r}")
    _AS_OF = day


def as_of() -> Optional[date]:
    """The date set by ``set_as_of``, or None when the getters answer for today."""
    return _AS_OF


@lru_cache(maxsize=64)
def _ticker_rows(ticker: str) -> Optional[tuple]:
    """Every exit_config_overrides row of ``ticker``, newest first.

    One query a ticker a process. None when Cloud SQL is not configured, an
    empty tuple when the ticker has no row. RAISES ``OverridesUnavailable``
    when the rows could not be read at all; ``lru_cache`` does not cache an
    exception, so a failed read is retried on the next call.
    """
    try:
        from gcp.database import get_engine, is_cloud_sql_configured
    except ImportError:
        return None

    if not is_cloud_sql_configured():
        return None

    import pandas as pd
    from sqlalchemy import text

    # Every dated row of the ticker, not the newest alone: a replay reads the
    # one in force on each session's date from this single read. A ticker
    # holds one row a calibration (three seeded 2026-05-08; a sweep adds one).
    sql = text(
        """
        SELECT calibration_date, call_target, put_target,
               call_stop, put_stop, call_time_stop, put_time_stop,
               consecutive_periods,
               disabled_conditions, disabled_directions,
               blue_sky_atr_offset, notes
          FROM exit_config_overrides
         WHERE ticker = :ticker
         ORDER BY calibration_date DESC
        """
    )
    try:
        df = pd.read_sql(sql, get_engine(), params={"ticker": ticker.upper()})
    except Exception as e:
        # Table missing (UndefinedTable), no creds, network blip, etc.
        # The caller decides: the exit-target getters degrade to Tier-B via
        # _latest_overrides_or_default, the kill-switch readers fail closed.
        raise OverridesUnavailable(
            f"exit_config_overrides: query failed for {ticker} "
            f"({type(e).__name__}: {e})"
        ) from e
    return tuple(df.to_dict("records"))


@lru_cache(maxsize=4096)
def _overrides_as_of(ticker: str, day: Optional[date]) -> Optional[dict]:
    """The usable row of ``ticker`` as of ``day`` (None: today), or None.

    Cached per (ticker, day), so today's answer is resolved once a process
    as it was before the as-of date existed.
    """
    rows = _ticker_rows(ticker)
    if rows is None:
        return None
    if day is None:
        # Today: the newest row whatever its date, aged against the exchange's
        # date.
        in_force, against = rows[:1], market_today()
    else:
        in_force = tuple(r for r in rows if r["calibration_date"] <= day)[:1]
        against = day
    if not in_force:
        log.info("exit_config_overrides: no row for %s%s — Tier-B fallback",
                 ticker, "" if day is None else f" at or before {day}")
        return None

    row = in_force[0]
    age_days = (against - row["calibration_date"]).days
    if age_days > _STALE_DAYS:
        log.warning(
            "exit_config_overrides: stale for %s (%dd old%s) — Tier-B fallback",
            ticker, age_days, "" if day is None else f" on {day}",
        )
        return None
    return row


def _latest_overrides(ticker: str) -> Optional[dict]:
    """Fetch the exit_config_overrides row in force for `ticker`.

    The most recent row, or with an as-of date set (``set_as_of``, replay
    only) the most recent at or before that date.

    Returns None — meaning "no usable override, use Tier-B" — when:
      * Cloud SQL is not configured
      * No row exists for the ticker (at or before the as-of date)
      * The row is older than _STALE_DAYS, measured from today or from the
        as-of date

    RAISES ``OverridesUnavailable`` when the row could not be read at all:
    the table is missing, the engine cannot be created, the query fails.
    Those are not "nothing is disabled"; they are "I do not know", and the
    safe reading of an unknown risk control is CLOSED.

    Cached per-process via lru_cache (the ticker's rows are read once, and
    each date's answer resolved once); force a refresh with
    ``_latest_overrides.cache_clear()``. ``lru_cache`` does not cache
    exceptions, which matters here: the swallowed ``None`` WAS cached, so
    one transient failure disabled the kill switch for the remaining ~390
    bars of the session. A raise is retried on the next bar.
    """
    return _overrides_as_of(ticker, _AS_OF)


def _clear_overrides_cache() -> None:
    _ticker_rows.cache_clear()
    _overrides_as_of.cache_clear()


_latest_overrides.cache_clear = _clear_overrides_cache


def _latest_overrides_or_default(ticker: str) -> Optional[dict]:
    """The override row, or None when it cannot be read.

    The exit-target getters below are deliberately lenient: Tier-B defaults
    are the documented answer when no usable override exists, and a read
    failure must not take fire_alert down with it. That leniency now lives
    HERE, at the call sites that want it, instead of inside the fetch where
    it also silenced the kill-switch readers (Codex on #1022).
    """
    try:
        return _latest_overrides(ticker)
    except OverridesUnavailable as exc:
        log.warning("%s — Tier-B fallback for this knob", exc)
        return None


# Single instance of the Tier-B defaults (cheap; ExitConfig is a small
# dataclass). Constructed lazily so import-time order doesn't matter.
def _defaults() -> ExitConfig:
    return ExitConfig()


def get_call_target(ticker: str) -> float:
    """Resolve the CALL target return for `ticker`. Tier A → Tier B fallback."""
    row = _latest_overrides_or_default(ticker)
    if row and _is_usable_number(row.get("call_target")):
        return float(row["call_target"])
    return _defaults().call_target


def get_put_target(ticker: str) -> float:
    row = _latest_overrides_or_default(ticker)
    if row and _is_usable_number(row.get("put_target")):
        return float(row["put_target"])
    return _defaults().put_target


def get_call_stop(ticker: str) -> float:
    row = _latest_overrides_or_default(ticker)
    if row and _is_usable_number(row.get("call_stop")):
        return float(row["call_stop"])
    return _defaults().call_stop


def get_put_stop(ticker: str) -> float:
    row = _latest_overrides_or_default(ticker)
    if row and _is_usable_number(row.get("put_stop")):
        return float(row["put_stop"])
    return _defaults().put_stop


def get_call_time_stop(ticker: str) -> int:
    row = _latest_overrides_or_default(ticker)
    if row and _is_usable_int(row.get("call_time_stop")):
        return int(float(row["call_time_stop"]))
    return _defaults().call_time_stop


def get_put_time_stop(ticker: str) -> int:
    row = _latest_overrides_or_default(ticker)
    if row and _is_usable_int(row.get("put_time_stop")):
        return int(float(row["put_time_stop"]))
    return _defaults().put_time_stop


def get_consecutive_periods(ticker: str) -> int:
    """Resolve the per-ticker consecutive-bar-pressure window.

    Tier A: `exit_config_overrides.consecutive_periods` — written by the
    walk-forward calibration sweep. Tier B: the `SignalConfig` default.
    Unlike the target/stop knobs (Tier-B = ExitConfig), this one's
    universal default lives in SignalConfig.
    """
    row = _latest_overrides_or_default(ticker)
    if row and _is_usable_int(row.get("consecutive_periods")):
        return int(float(row["consecutive_periods"]))
    return SignalConfig().consecutive_periods


_DIRECTIONS = frozenset({"CALL", "PUT"})


def get_disabled_directions(ticker: str) -> set[str]:
    """Return the set of upper-cased disabled directions for `ticker`.

    Reads `exit_config_overrides.disabled_directions` (JSONB list, e.g.
    `["PUT"]` or `["CALL", "PUT"]`) and normalises to a set of
    upper-case strings. Empty set on a missing row or NULL (nothing is
    disabled). A value that cannot be parsed RAISES ValueError: it is
    operator config we own, and reading it as "nothing is disabled" is
    how the C-04 incident fired a side that had been switched off
    (docs/audits/FALLBACK_AUDIT_2026-05-13.md P1-#3). Callers fail
    closed on the exception.

    Mirrors the resolution logic inlined inside
    `lib.signals.evaluate_signal` so any new fire path (#369
    stand-alone momentum) honors the same kill switch as
    mean-reversion. Without this, a `["PUT"]`-disabled side could be
    silently bypassed by the momentum-only path. Per Codex P2 review
    on PR #371.
    """
    row = _latest_overrides(ticker)
    if not row:
        return set()
    # Only NULL and an empty list mean "nothing is disabled". `or []` also
    # swallowed `{}`, `0`, `""` and `False` — malformed payloads that then
    # read as an empty set and failed open before the type check below
    # could see them (Codex on #1022).
    dd = row.get("disabled_directions")
    if dd is None:
        return set()
    if isinstance(dd, str):
        import json as _json
        try:
            dd = _json.loads(dd)
        except ValueError as exc:
            raise ValueError(
                f"{ticker}: exit_config_overrides.disabled_directions is not valid JSON: {dd!r}"
            ) from exc
    # An actual list, not merely something iterable: `hasattr(__iter__)` is
    # true for a dict, so `{"PUT": false}` iterated to {"PUT"} — disabling
    # the side that object switched OFF — and `{}` became an empty set,
    # failing open without reaching the callers' suppression (Codex on
    # #1022).
    if not isinstance(dd, (list, tuple)):
        raise ValueError(
            f"{ticker}: exit_config_overrides.disabled_directions must be a list, got {dd!r}"
        )
    out = {str(d).upper() for d in dd}
    # A typo like ["PUTS"] would disable nothing at all. The set of sides
    # is closed and this is operator config we own, so an unknown name is
    # INTERNAL and fails closed at the caller.
    unknown = out - _DIRECTIONS
    if unknown:
        raise ValueError(
            f"{ticker}: exit_config_overrides.disabled_directions names "
            f"{sorted(unknown)}, which are not directions; expected any of "
            f"{sorted(_DIRECTIONS)}"
        )
    return out


def get_blue_sky_atr_offset(ticker: str) -> Optional[float]:
    """Resolve the per-ticker blue-sky synthetic-trigger ATR offset.

    Used by ``lib/agents/trade_planner.select_trigger_and_regime`` when
    every historical level has been cleared by pre-market and a synthetic
    trigger is projected past pre_high/pre_low. Returns ``None`` when no
    per-ticker calibration exists — caller falls back to the global
    default ``_BLUE_SKY_ATR_OFFSET``.

    Audit 2026-05-08 G.P1.4 follow-up: SPY/IWM seeded at 0.15, QQQ at 0.20.
    """
    row = _latest_overrides_or_default(ticker)
    if row and _is_usable_number(row.get("blue_sky_atr_offset")):
        return float(row["blue_sky_atr_offset"])
    return None


def get_resolution_tier(ticker: str, knob: str) -> str:
    """Return 'A' or 'B' for audit-trail logging on each fired alert.

    `knob` is one of: 'call_target', 'put_target', 'call_stop',
    'put_stop', 'call_time_stop', 'put_time_stop', 'blue_sky_atr_offset'.
    Mirrors the convention in calibration.get_resolution_tier.
    """
    row = _latest_overrides_or_default(ticker)
    if not row:
        return "B"
    val = row.get(knob)
    if knob in ("call_time_stop", "put_time_stop", "consecutive_periods"):
        return "A" if _is_usable_int(val) else "B"
    return "A" if _is_usable_number(val) else "B"
