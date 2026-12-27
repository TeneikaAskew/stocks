"""What the level study's ten-minute and clusters commands share
(FEAT-STRAT-001): the touch source, period statistics and the manifest.

``touch_values`` is the one place these two commands decide what a bar
touched. ``raw`` is the stored high and low; ``touch-extremes-v1`` is
``lib.bar_prints.touch_extremes`` over the session's regular-session bars, so
a print the rule flags is never walked on its stored value. A bar the rule
leaves unjudged or a flagged one-price bar holds NaN, which no comparison
satisfies: such a bar touches nothing (the resolver's reading of the same
rule) and is counted, not filled.

No costs, no slippage, no clock: a manifest written here names the commit,
the arguments and the sha256 of every input and output, and a second run over
the same inputs writes the same bytes.
"""
from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Iterable, Optional, Sequence

import numpy as np
import pandas as pd

from lib.bar_prints import TOUCH_RULE_VERSION, touch_extremes
from scripts.analysis.level_study.maps import sha256_file

TOUCH_RAW = "raw"
TOUCH_SOURCES = (TOUCH_RAW, TOUCH_RULE_VERSION)

ALL_SYMBOLS = "ALL"
ALL_YEARS = "all years"


def touch_values(session: pd.DataFrame, source: str) -> tuple[pd.DataFrame, int, int]:
    """One session's regular-session bars with ``touch_high`` and ``touch_low``
    filled from *source*, the count of flagged bar-sides and the count of bars
    the rule left unjudged (both 0 under ``raw``)."""
    if source not in TOUCH_SOURCES:
        raise ValueError(f"touch source must be one of {TOUCH_SOURCES}, got {source!r}")
    out = session.copy()
    if source == TOUCH_RAW:
        out["touch_high"] = session["high"].to_numpy(dtype=float)
        out["touch_low"] = session["low"].to_numpy(dtype=float)
        return out, 0, 0
    judged = touch_extremes(session)
    out["touch_high"] = judged["touch_high"].to_numpy(dtype=float)
    out["touch_low"] = judged["touch_low"].to_numpy(dtype=float)
    flagged = int(judged["high_flagged"].sum() + judged["low_flagged"].sum())
    unjudged = int((~judged["judged"].to_numpy(dtype=bool)).sum())
    return out, flagged, unjudged


def period_mask(years: pd.Series, first: Optional[int], last: Optional[int]) -> pd.Series:
    """Rows whose year is in [first, last]; every row when both are None."""
    if first is None and last is None:
        return pd.Series(True, index=years.index)
    return (years >= first) & (years <= last)


def mean_se(values: Iterable[float]) -> tuple[int, float, float]:
    """(n, mean, standard error) of the finite values: the sample standard
    deviation over the square root of n. The mean is NaN with no value and
    the standard error NaN under two."""
    array = np.asarray(list(values), dtype=float)
    array = array[np.isfinite(array)]
    n = int(len(array))
    mean = float(array.mean()) if n else math.nan
    se = float(array.std(ddof=1) / math.sqrt(n)) if n >= 2 else math.nan
    return n, mean, se


def rate(flags: Sequence[bool]) -> float:
    """The share of true values; NaN, never 0, for an empty sequence."""
    array = np.asarray(list(flags), dtype=bool)
    return float(array.mean()) if len(array) else math.nan


def json_ready(obj):
    """JSON-ready: numpy scalars to Python, a NaN or infinite float to None
    (an unavailable value is null in the file, never a number)."""
    if isinstance(obj, dict):
        return {str(k): json_ready(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [json_ready(v) for v in obj]
    if isinstance(obj, (np.bool_, bool)):
        return bool(obj)
    if isinstance(obj, (np.integer, int)):
        return int(obj)
    if isinstance(obj, (np.floating, float)):
        value = float(obj)
        return value if math.isfinite(value) else None
    return obj


def write_json(path: Path, obj) -> None:
    """Strict JSON (allow_nan=False): a NaN that reaches the file is a bug."""
    path.write_text(json.dumps(json_ready(obj), indent=1, allow_nan=False) + "\n")


def write_manifest(out_dir: Path, *, command: str, arguments: dict, git: dict, inputs: list[Path],
                   outputs: list[str], extra: dict) -> dict:
    """``manifest.json`` in the maps command's style: the module, its
    arguments (without the output directory), the commit read when the run
    started, the sha256 of every input file and of every output, and no clock."""
    manifest = {
        "command": command,
        "arguments": arguments,
        "git_commit": git["commit"],
        "git_tracked_changes": git["tracked_changes"],
        **extra,
        "inputs": {"files": [{"path": str(path), "sha256": sha256_file(path)} for path in inputs]},
        "outputs": {name: {"sha256": sha256_file(out_dir / name)} for name in outputs},
    }
    write_json(out_dir / "manifest.json", manifest)
    return manifest
