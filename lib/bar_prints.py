"""A print isolated from its own minute, in stored 1-minute bars (FEAT-DATA-001).

Spec: docs/superpowers/specs/2026-11-16-feat-data-001-bar-misprint-flags-r2.md
(Design 1).

``print_geometry`` is the one place a bar's wick is measured against the bars
around it. ``isolated_prints`` calls it, then applies the scale and the
threshold. Pure: pandas and numpy only, no I/O, no clock. Neither changes a
bar or fills a value: a bar that cannot be measured is not judged and holds
NaN, and a NaN price in the input raises.

Every parameter is read from ``PARAMS``. A changed value is a new
``RULE_VERSION``, and the whole history is judged again under it.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

RULE_VERSION = "isolated-print-v1"
PARAMS = {"neighbours": 2, "scale_bars": 61, "scale_multiple": 6.0, "floor_bp": 50.0}

_BP = 10_000.0  # basis points in 1

_PRICE_COLUMNS = ("open", "high", "low", "close")
_GEOMETRY_COLUMNS = (
    "ts", "reference_high", "excess_high", "reference_low", "excess_low", "judged",
)
_FLAG_COLUMNS = (
    "ts", "side", "print_kind", "observed", "reference", "bound", "scale", "excess_bp",
)


def _checked_prices(bars: pd.DataFrame) -> dict[str, np.ndarray]:
    """The four price columns as float arrays. Raises ValueError, naming the
    ts, when ts is not strictly increasing or a price is NaN."""
    ts = bars["ts"].reset_index(drop=True)
    step = ts.diff().iloc[1:]
    out_of_order = step <= pd.Timedelta(0)
    if out_of_order.any():
        at = ts[out_of_order.idxmax()]
        raise ValueError(f"ts is not strictly increasing at {at}")
    prices = {
        name: bars[name].to_numpy(dtype=float, na_value=np.nan) for name in _PRICE_COLUMNS
    }
    for name, values in prices.items():
        missing = np.isnan(values)
        if missing.any():
            at = ts[int(np.argmax(missing))]
            raise ValueError(f"{name} is NaN in the bar at {at}")
    return prices


def _shifted(values: np.ndarray, offset: int) -> np.ndarray:
    """values[i + offset] at position i, NaN where that bar is not in the input."""
    out = np.full(len(values), np.nan)
    if offset > 0:
        out[:-offset] = values[offset:]
    else:
        out[-offset:] = values[:offset]
    return out


def print_geometry(bars: pd.DataFrame) -> pd.DataFrame:
    """One row per input bar, in input order: ts, reference_high, excess_high,
    reference_low, excess_low (price units, no threshold) and judged.
    NaN references and excesses where a bar is not judged.

    bars: one ticker's stored 1-minute bars, ts ascending, with open, high,
    low and close.

    Low side: the reference is the lowest open or close of the two bars on
    each side, together with whichever of the bar's own open and close is
    above its low; the excess is the reference minus the low. The high side
    mirrors it. A bar's own open or close is left out only when it is the
    extreme itself. A bar is judged when the input holds two bars on each
    side of it.
    """
    n = len(bars)
    if n == 0:
        out = pd.DataFrame({"ts": bars["ts"].reset_index(drop=True)})
        for name in _GEOMETRY_COLUMNS[1:-1]:
            out[name] = np.array([], dtype=float)
        out["judged"] = np.array([], dtype=bool)
        return out[list(_GEOMETRY_COLUMNS)]

    prices = _checked_prices(bars)
    o, h, lo, c = (prices[name] for name in _PRICE_COLUMNS)
    body_hi = np.maximum(o, c)
    body_lo = np.minimum(o, c)

    neighbours = PARAMS["neighbours"]
    position = np.arange(n)
    judged = (position >= neighbours) & (position < n - neighbours)

    reference_high = np.where(o < h, o, np.nan)
    reference_high = np.fmax(reference_high, np.where(c < h, c, np.nan))
    reference_low = np.where(o > lo, o, np.nan)
    reference_low = np.fmin(reference_low, np.where(c > lo, c, np.nan))
    for distance in range(1, neighbours + 1):
        for offset in (-distance, distance):
            reference_high = np.fmax(reference_high, _shifted(body_hi, offset))
            reference_low = np.fmin(reference_low, _shifted(body_lo, offset))
    reference_high = np.where(judged, reference_high, np.nan)
    reference_low = np.where(judged, reference_low, np.nan)

    return pd.DataFrame({
        "ts": bars["ts"].reset_index(drop=True),
        "reference_high": reference_high,
        "excess_high": h - reference_high,
        "reference_low": reference_low,
        "excess_low": reference_low - lo,
        "judged": judged,
    })


def isolated_prints(bars: pd.DataFrame) -> tuple[pd.DataFrame, np.ndarray]:
    """bars: one ticker's stored 1-minute bars, ts ascending, with open, high,
    low, close. Returns (flags, judged).

    flags: one row per flagged (bar, side), ts ascending and the high side
    before the low side of one bar, with ts, side ('high' or 'low'),
    print_kind ('wick', 'open', 'close' or 'open_and_close'), observed (the
    stored high or low), reference, bound, scale and excess_bp. judged: one
    boolean per input bar, print_geometry's.

    The scale is the median of high - low over the scale_bars stored bars
    centred on the bar, fewer at the two ends of the input. The threshold is
    the larger of scale_multiple times the scale and floor_bp of the
    reference; the bound is the reference minus it (low) or plus it (high);
    a side is flagged when the bar is judged and its low is strictly below,
    or its high strictly above, the bound.
    """
    geometry = print_geometry(bars)
    judged = geometry["judged"].to_numpy(dtype=bool)
    if len(bars) == 0:
        flags = pd.DataFrame({"ts": geometry["ts"]})
        for name in ("side", "print_kind"):
            flags[name] = np.array([], dtype=object)
        for name in _FLAG_COLUMNS[3:]:
            flags[name] = np.array([], dtype=float)
        return flags[list(_FLAG_COLUMNS)], judged

    ts = geometry["ts"]
    o, h, lo, c = (bars[name].to_numpy(dtype=float) for name in _PRICE_COLUMNS)
    scale = (
        pd.Series(h - lo)
        .rolling(PARAMS["scale_bars"], center=True, min_periods=1)
        .median()
        .to_numpy()
    )

    sides = []
    for order, (side, observed, sign) in enumerate((("high", h, 1.0), ("low", lo, -1.0))):
        reference = geometry[f"reference_{side}"].to_numpy()
        excess = geometry[f"excess_{side}"].to_numpy()
        threshold = np.maximum(
            PARAMS["scale_multiple"] * scale, PARAMS["floor_bp"] / _BP * reference
        )
        bound = reference + sign * threshold
        # A bar that is not judged has a NaN bound, and no comparison with NaN holds.
        flagged = judged & (sign * (observed - bound) > 0)
        at_open = o == observed
        at_close = c == observed
        kind = np.select(
            [at_open & at_close, at_open, at_close],
            ["open_and_close", "open", "close"],
            default="wick",
        )
        sides.append(pd.DataFrame({
            "ts": ts[flagged],
            "side": side,
            "print_kind": kind[flagged],
            "observed": observed[flagged],
            "reference": reference[flagged],
            "bound": bound[flagged],
            "scale": scale[flagged],
            "excess_bp": excess[flagged] / reference[flagged] * _BP,
            "_order": order,
        }))
    flags = (
        pd.concat(sides)
        .sort_values(["ts", "_order"], kind="stable")
        .drop(columns="_order")
        .reset_index(drop=True)
    )
    return flags[list(_FLAG_COLUMNS)], judged


# ── The consumer rule: touch-extremes-v1 (FEAT-SIGNAL-001) ──────────────────
#
# Spec: docs/superpowers/specs/2026-11-30-feat-signal-001-misprint-aware-consumers-r3.md
# (Design 1). ``touch_extremes`` is the one place a consumer learns what a
# bar's high and low touched. The stored rule above rests on a scale centred
# on the bar, which a live consumer two bars after the fact cannot know, so
# this rule is the stored rule with a causal scale: the median of high minus
# low over the up-to-61 regular-session bars ending at the bar that judges
# it. Its reference, threshold and flag test are ``print_geometry``'s and
# ``isolated_prints``'s. A flagged side walks the bar's own nearest price inside
# its minute, never the print. Every consumer (the live monitor, the playbook
# resolver, a replay) feeds it the same input, the day's regular-session
# bars, and reaches the same decision on the same bar by construction.

TOUCH_RULE_VERSION = "touch-extremes-v1"
TOUCH_PARAMS = {"neighbours": 2, "scale_bars": 61, "scale_multiple": 6.0, "floor_bp": 50.0}

_TOUCH_COLUMNS = ("ts", "touch_high", "touch_low", "high_flagged", "low_flagged", "judged")


def _session_minutes_to_close(ts: pd.Series) -> np.ndarray:
    """Whole regular-session minutes that follow each bar before its day's
    close (0 for the close-minute bar). Raises ValueError when ts is naive,
    spans more than one session, holds a bar before the open or at or after
    the close, or falls on a day that is not an NYSE session."""
    from lib.eastern_time import session_close, session_schedule  # noqa: PLC0415  (lazy, like eastern_time's own pandas imports)

    idx = pd.DatetimeIndex(ts)
    if idx.tz is None:
        raise ValueError("touch_extremes expects tz-aware instants in ts; got a naive column")
    eastern = idx.tz_convert("America/New_York")
    days = sorted(set(eastern.date))
    if len(days) != 1:
        raise ValueError(
            f"touch_extremes takes one session's bars; got {len(days)} Eastern dates "
            f"({days[0]} .. {days[-1]})"
        )
    close = pd.Timestamp(session_close(days[0]))   # raises for a day that is not a session
    remaining = np.asarray((close - idx) / pd.Timedelta(minutes=1), dtype=float)
    if (remaining <= 0).any():
        at = eastern[int(np.argmax(remaining <= 0))]
        raise ValueError(
            f"bar at {at.strftime('%Y-%m-%d %H:%M')} ET is at or after the session's close "
            f"{close.tz_convert('America/New_York').strftime('%H:%M')} ET; "
            "touch_extremes takes regular-session bars only"
        )
    opened = pd.Timestamp(session_schedule(days[0], days[0])["market_open"].iloc[0])
    if opened.tzinfo is None:
        opened = opened.tz_localize("UTC")
    if (idx < opened).any():
        at = eastern[int(np.argmax(idx < opened))]
        raise ValueError(
            f"bar at {at.strftime('%Y-%m-%d %H:%M')} ET is before the session's open "
            f"{opened.tz_convert('America/New_York').strftime('%H:%M')} ET; "
            "touch_extremes takes regular-session bars only"
        )
    return np.ceil(remaining).astype(int) - 1


def touch_extremes(bars: pd.DataFrame) -> pd.DataFrame:
    """One row per input bar, in input order: ts, touch_high, touch_low,
    high_flagged, low_flagged, judged. Rule ``TOUCH_RULE_VERSION``.

    bars: one ticker's regular-session bars of one day, ts ascending and
    tz-aware, with open, high, low and close, and nothing from outside the
    regular session.

    A bar is judged once the lesser of ``neighbours`` and the number of
    regular-session minutes that follow it before that day's close
    (``lib.eastern_time.session_close``: 16:00 ET, 13:00 ET on a half day)
    have arrived in the input: in the body of the session two following
    bars, the bar before the close minute when the close bar arrives, the
    close-minute bar on its own arrival. The reference on each side is
    ``print_geometry``'s (the opens and closes of the up-to-two bars on each
    side and the bar's own open or close where that is not the extreme); the
    scale is the median of high minus low over the up-to-``scale_bars`` input
    bars ending at the last bar that judges it, fewer at the start of the
    input; the threshold is the larger of ``scale_multiple`` times the scale
    and ``floor_bp`` of the reference. A judged bar's touch_high is its stored
    high unless the high is strictly above the bound (the side is flagged),
    in which case it is the largest of the bar's own open, close and low that
    lies below the high: the top of the body for a wick, the close when the
    open is the print, the open when the close is the print, the low when
    both are, and NaN when none does (a one-price bar). touch_low mirrors it
    with the smallest of the bar's own open, close and high that lies above
    the low. So a flagged side never walks its stored value, and a
    neighbour's price is never a touch value. An unjudged bar has NaN touch
    values and judged False. The input is not written.
    """
    n = len(bars)
    if n == 0:
        out = pd.DataFrame({"ts": bars["ts"].reset_index(drop=True)})
        for name in ("touch_high", "touch_low"):
            out[name] = np.array([], dtype=float)
        for name in ("high_flagged", "low_flagged", "judged"):
            out[name] = np.array([], dtype=bool)
        return out[list(_TOUCH_COLUMNS)]

    prices = _checked_prices(bars)
    ts = bars["ts"].reset_index(drop=True)
    o, h, lo, c = (prices[name] for name in _PRICE_COLUMNS)
    body_hi = np.maximum(o, c)
    body_lo = np.minimum(o, c)

    neighbours = TOUCH_PARAMS["neighbours"]
    position = np.arange(n)
    required = np.minimum(neighbours, _session_minutes_to_close(ts))
    followers = n - 1 - position
    judged = followers >= required
    # The bar that judges each judged bar: its last required follower.
    judge_at = np.minimum(position + required, n - 1)

    reference_high = np.where(o < h, o, np.nan)
    reference_high = np.fmax(reference_high, np.where(c < h, c, np.nan))
    reference_low = np.where(o > lo, o, np.nan)
    reference_low = np.fmin(reference_low, np.where(c > lo, c, np.nan))
    for distance in range(1, neighbours + 1):
        for offset in (-distance, distance):
            reference_high = np.fmax(reference_high, _shifted(body_hi, offset))
            reference_low = np.fmin(reference_low, _shifted(body_lo, offset))

    # Causal scale: the trailing median of the range, read at the judging bar.
    trailing = (
        pd.Series(h - lo)
        .rolling(TOUCH_PARAMS["scale_bars"], min_periods=1)
        .median()
        .to_numpy()
    )
    scale = trailing[judge_at]

    # What a flagged side walks instead of its print: the bar's own nearest
    # price inside the minute. For the high, the largest of the open, close
    # and low strictly below the high; for the low, the smallest of the open,
    # close and high strictly above the low. NaN when the bar has none (one
    # price), so the flagged side touches nothing.
    inside_high = np.fmax(np.fmax(np.where(o < h, o, np.nan), np.where(c < h, c, np.nan)),
                          np.where(lo < h, lo, np.nan))
    inside_low = np.fmin(np.fmin(np.where(o > lo, o, np.nan), np.where(c > lo, c, np.nan)),
                         np.where(h > lo, h, np.nan))

    touch = {}
    flagged = {}
    for side, observed, reference, sign, collapse in (
        ("high", h, reference_high, 1.0, inside_high),
        ("low", lo, reference_low, -1.0, inside_low),
    ):
        threshold = np.maximum(
            TOUCH_PARAMS["scale_multiple"] * scale,
            TOUCH_PARAMS["floor_bp"] / _BP * reference,
        )
        bound = reference + sign * threshold
        # A NaN bound (no reference at all) holds no comparison: unflagged.
        is_flagged = judged & (sign * (observed - bound) > 0)
        flagged[side] = is_flagged
        touch[side] = np.where(judged, np.where(is_flagged, collapse, observed), np.nan)

    return pd.DataFrame({
        "ts": ts,
        "touch_high": touch["high"],
        "touch_low": touch["low"],
        "high_flagged": flagged["high"],
        "low_flagged": flagged["low"],
        "judged": judged,
    })


def judging_minute(bars: pd.DataFrame) -> pd.Series:
    """The instant at which each input bar's judgement under
    ``touch_extremes`` becomes final: the end of the minute of the last bar
    that judges it (in the body of the session, two bars after it; at the
    close, the close itself), as tz-aware UTC. NaT for a bar the input does
    not judge. Same input contract as ``touch_extremes``.

    A consumer records this beside the bar's own minute as ``judged_ts``:
    it is the first clock at which any poll could have confirmed the touch,
    so a live poll, a whole-session fold and a replay record the same value
    for the same bar.
    """
    n = len(bars)
    if n == 0:
        return pd.Series(pd.DatetimeIndex([], tz="UTC"), name="judged_at")
    _checked_prices(bars)
    utc = pd.DatetimeIndex(bars["ts"]).tz_convert("UTC")
    position = np.arange(n)
    required = np.minimum(TOUCH_PARAMS["neighbours"], _session_minutes_to_close(bars["ts"]))
    judged = (n - 1 - position) >= required
    judge_at = np.minimum(position + required, n - 1)
    out = utc[judge_at] + pd.Timedelta(minutes=1)
    return pd.Series(out.where(judged, pd.NaT), name="judged_at").reset_index(drop=True)
