"""Bar fixtures shared by the misprint-aware consumer tests (FEAT-SIGNAL-001).

Spec: docs/superpowers/specs/2026-11-30-feat-signal-001-misprint-aware-consumers-r3.md.

Two kinds of session live here: hand-written flat sessions whose every price
is a literal in the test that uses them, and the four named stored sessions
under ``tests/fixtures/misprint_sessions/`` (SPY 2026-10-16, SPY 2026-11-04,
SPY 2026-11-05, IWM 2026-10-16), each one Eastern day's regular-session bars
copied from the level study's pinned parquet copies of
``market_data_intraday`` (see that directory's ``sources.json``). Nothing
here changes a stored price: the frames carry stored prices, and
``with_followers`` only adds one-price follower bars to a frame the rule could
not otherwise judge.
"""

from __future__ import annotations

import json
from pathlib import Path

import pandas as pd

from lib.bar_prints import touch_extremes
from lib.eastern_time import session_close

# tests/lib/ is two levels below the repo root.
FIXTURES = Path(__file__).resolve().parents[2] / "tests" / "fixtures" / "misprint_sessions"
BAR_COLUMNS = ["ts", "open", "high", "low", "close"]

# A full session (Wednesday) and a half day (the Friday after Thanksgiving),
# both in Eastern standard time.
FULL_DAY = "2026-11-04"
HALF_DAY = "2026-11-27"


def minutes(day: str, start: str, end: str) -> pd.DatetimeIndex:
    """Every minute from ``start`` inclusive to ``end`` exclusive on Eastern
    day ``day``, as UTC instants."""
    idx = pd.date_range(f"{day} {start}", f"{day} {end}", freq="1min",
                        tz="America/New_York", inclusive="left")
    return idx.tz_convert("UTC")


def flat(ts: pd.DatetimeIndex, price: float = 100.0, bar_range: float = 0.05) -> pd.DataFrame:
    """One bar per instant: open and close at ``price``, low at ``price``,
    high ``bar_range`` above it."""
    return pd.DataFrame({
        "ts": ts,
        "open": float(price),
        "high": float(price) + bar_range,
        "low": float(price),
        "close": float(price),
    })


def regular_session(day: str, price: float = 100.0, bar_range: float = 0.05) -> pd.DataFrame:
    """The whole regular session of ``day`` (09:30 to the exchange's close,
    13:00 on a half day), flat."""
    close = pd.Timestamp(session_close(day)).tz_convert("America/New_York")
    return flat(minutes(day, "09:30", close.strftime("%H:%M")), price, bar_range)


def set_bar(bars: pd.DataFrame, day: str, hhmm: str, **prices: float) -> pd.DataFrame:
    """A copy of ``bars`` with the named prices of the bar at ``hhmm`` ET
    replaced. Raises when no bar sits at that minute."""
    at = pd.Timestamp(f"{day} {hhmm}", tz="America/New_York").tz_convert("UTC")
    where = bars.index[bars["ts"] == at]
    if len(where) != 1:
        raise ValueError(f"no bar at {day} {hhmm} ET in the fixture")
    out = bars.copy()
    for name, value in prices.items():
        out.loc[where[0], name] = float(value)
    return out


def terminal_crossing_session(day: str, hhmm: str, high: float, price: float = 100.0) -> pd.DataFrame:
    """A flat regular session of ``day`` whose only bar above ``price`` is
    the one at ``hhmm`` ET, with the stored high ``high``."""
    return set_bar(regular_session(day, price), day, hhmm, high=high)


def load_misprint_session(ticker: str, day: str) -> pd.DataFrame:
    """One named stored session: ts (tz-aware UTC), open, high, low, close,
    volume, ascending, regular session only."""
    bars = pd.read_csv(FIXTURES / f"{ticker}_{day}.csv")
    bars["ts"] = pd.to_datetime(bars["ts"], utc=True)
    return bars


def misprint_sources() -> dict:
    return json.loads((FIXTURES / "sources.json").read_text())


def to_monitor_frame(bars: pd.DataFrame) -> pd.DataFrame:
    """The monitor's bar shape (``Time``, ``Open``, ``High``, ``Low``,
    ``Close``, ``Volume``) from a lower-case frame; ``Time`` keeps the
    frame's tz-aware UTC instants."""
    out = pd.DataFrame({
        "Time": pd.to_datetime(bars["ts"], utc=True),
        "Open": bars["open"].to_numpy(dtype=float),
        "High": bars["high"].to_numpy(dtype=float),
        "Low": bars["low"].to_numpy(dtype=float),
        "Close": bars["close"].to_numpy(dtype=float),
    })
    out["Volume"] = bars["volume"].to_numpy() if "volume" in bars.columns else 1000
    return out


def fixed_clock(instant):
    """A ``datetime`` stand-in whose ``now`` / ``utcnow`` read the aware
    ``instant``, for ``patch('gcp.signal_monitor.datetime', fixed_clock(...))``:
    the live monitor's wall clock, pinned so a test that stamps bars on a
    session day is the same test on a weekend. Everything else is the real
    class (``isinstance`` included)."""
    from datetime import datetime as _real, timezone

    if instant.tzinfo is None:
        raise ValueError("fixed_clock needs an aware instant")

    class _Clock(_real):
        @classmethod
        def now(cls, tz=None):
            if tz is None:
                return instant.astimezone(timezone.utc).replace(tzinfo=None)
            return instant.astimezone(tz)

        @classmethod
        def utcnow(cls):
            return instant.astimezone(timezone.utc).replace(tzinfo=None)

    return _Clock


def with_followers(bars: pd.DataFrame) -> pd.DataFrame:
    """``bars`` (time, open, high, low, close) plus the follower bars rule
    touch-extremes-v1 needs to judge each of the frame's own regular-session
    bars (FEAT-SIGNAL-001 misprint-aware consumers r3, Design 1: a bar is
    judged once the lesser of two and the regular-session minutes left before
    the close have followed it, and an unjudged bar walks as no touch).
    Fixtures written for a walk on the stored high and low often end, or jump
    straight to the 15:59 bar, before their last bar has two bars after it.

    A follower is a one-price bar at the close of the bar before it, one
    minute after that bar and never at or past the session's close: it holds
    no price the fixture does not, and the rule leaves it unjudged (NaN touch
    values: no fill, touch, target or stop) unless it lands in the session's
    last two minutes. Only the last two regular-session bars of a frame can be
    short of followers, so at most two are added: after the last bar, or,
    when the last bar is the close minute, after the bar before it. Bars
    after the close are kept as they are. Raises when the fixture's own bars
    are still not all judged.
    """
    df = bars.copy()
    df['time'] = pd.to_datetime(df['time'], utc=True)
    close = pd.Timestamp(session_close(df['time'].iloc[0].tz_convert('America/New_York').date()))
    after = df[df['time'] >= close]
    df = df[df['time'] < close].assign(_own=True).reset_index(drop=True)

    def _judged(frame):
        return touch_extremes(frame.drop(columns='_own').rename(columns={'time': 'ts'}))['judged']

    for _ in range(2):
        short = df.index[df['_own'].to_numpy() & ~_judged(df).to_numpy()]
        if not len(short):
            break
        at = int(short[-1]) if df['time'].iloc[-1] + pd.Timedelta(minutes=1) == close else len(df) - 1
        price = df['close'].iloc[at]
        follower = pd.DataFrame([{'time': df['time'].iloc[at] + pd.Timedelta(minutes=1), 'open': price,
                                  'high': price, 'low': price, 'close': price, '_own': False}])
        df = pd.concat([df.iloc[:at + 1], follower, df.iloc[at + 1:]], ignore_index=True)
    if not _judged(df)[df['_own'].to_numpy()].all():
        raise ValueError('the fixture still holds bars rule touch-extremes-v1 cannot judge')
    return pd.concat([df.drop(columns='_own'), after], ignore_index=True)
