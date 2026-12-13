"""The stored live alerts of the signal monitor, scored in R (prereg.md, experiments 7a and 8).

No fire decision is simulated: the alerts, their prices and their exits are
the rows production stored. This file only gives each alert the study's
five-minute stop at the moment it fired (``rules.stop_five_minute_floored``)
so its stored move can be read in stop distances, and checks with
``rules.exit_hold`` whether clean bars touch that stop before the stored exit.

    python3 docs/superpowers/spikes/2026-12-13-untested-pathways/monitor_r.py \
        --alerts <signal_alerts_live.csv> --maps <maps dir> --bars-dir <bars dir> \
        --baseline <trades.csv> --out <dir>
"""
from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path

import numpy as np
import pandas as pd

REPO = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(REPO))

from lib import playbook_rules as rules  # noqa: E402
from scripts.analysis.level_study import trades  # noqa: E402

ET = "America/New_York"
SE_BAR = 2.58
NEAR, FAR = 0.10, 0.25
CATALYST = ("imminent", "pre", "during", "post")


def score(alerts: pd.DataFrame, maps_path: Path, bars_dir: Path) -> pd.DataFrame:
    alerts = alerts.copy()
    ts = pd.to_datetime(alerts["alert_ts"], utc=True, format="mixed").dt.tz_convert(ET)
    xs = pd.to_datetime(alerts["exit_ts"], utc=True, format="mixed").dt.tz_convert(ET)
    alerts["day"] = ts.dt.strftime("%Y-%m-%d")
    alerts["minute"] = ts.dt.hour * 60 + ts.dt.minute - rules.SESSION_OPEN_MINUTE
    alerts["exit_day"] = xs.dt.strftime("%Y-%m-%d")
    alerts["exit_minute"] = xs.dt.hour * 60 + xs.dt.minute - rules.SESSION_OPEN_MINUTE
    out = []
    for symbol, group in alerts.groupby("ticker"):
        maps = trades.read_maps(maps_path / f"maps-{symbol}.jsonl")[symbol]
        days = sorted(d for d in group["day"].unique() if d in maps and trades.map_status(maps[d]) == trades.MAP_OK)
        months = sorted({d[:7] for d in days})
        have = {f.stem[len(symbol) + 1:] for f in trades.bars_files(bars_dir, symbol)}
        sessions = (trades.sessions_by_day(trades.read_symbol_bars(bars_dir, symbol, months=[m for m in months
                                                                                             if m in have]), days)
                    if days else {})
        cache: dict[str, rules.SideBars] = {}
        for row in group.itertuples(index=False):
            rec = {"ticker": symbol, "alert_ts": row.alert_ts, "day": row.day, "direction": row.direction,
                   "minute": row.minute, "exit_reason": row.exit_reason, "level_state": row.level_state,
                   "proximity_bucket": row.proximity_bucket, "catalyst_session": row.catalyst_session,
                   "fire_seq": row.fire_seq, "exit_return_pct": row.exit_return_pct, "scored": False,
                   "why_not": ""}
            out.append(rec)
            if row.day not in maps:
                rec["why_not"] = "no map for the day (after the export or not a study session)"
                continue
            if trades.map_status(maps[row.day]) != trades.MAP_OK:
                rec["why_not"] = f"map status {trades.map_status(maps[row.day])}"
                continue
            if row.day not in sessions:
                rec["why_not"] = "no session bars in the export"
                continue
            if row.minute < 1:
                rec["why_not"] = "fired before 09:31 ET: no completed regular-session bar"
                continue
            if row.day not in cache:
                touched, _ = trades.touch_columns(sessions[row.day], "touch-extremes-v1")
                cache[row.day] = rules.SideBars.from_frame(touched)
            bars = cache[row.day]
            record = maps[row.day]
            atr = float(record["atr"])
            side = row.direction
            sign = rules.direction_sign(side)
            k = int(np.searchsorted(bars.minute, row.minute, side="left"))   # bars completed before the alert
            if k < 1 or k >= len(bars):
                rec["why_not"] = "no bar before or after the alert in the session"
                continue
            price = float(row.price_at_signal)
            group_bars = slice(max(0, k - rules.PARAMS["group_bars"]), k)
            adverse = (bars.touch_low if sign == 1 else bars.touch_high)[group_bars]
            extreme = float(adverse.min() if sign == 1 else adverse.max())
            stop = rules.stop_five_minute_floored(side, fill=price, group_extreme=extreme, atr=atr)
            if stop.status != "ok":
                rec["why_not"] = stop.status
                continue
            risk = sign * (price - stop.stop)
            move = sign * (float(row.exit_price) - price)
            r_stored = move / risk
            # The stop applied: clean bars from the alert's bar to the stored exit's bar.
            same_day = row.exit_day == row.day
            last = (int(np.searchsorted(bars.minute, row.exit_minute, side="right")) - 1) if same_day else len(bars) - 1
            last = min(max(last, k), len(bars) - 1)
            window = rules.SideBars(open=bars.open[:last + 1], close=bars.close[:last + 1],
                                    touch_high=bars.touch_high[:last + 1], touch_low=bars.touch_low[:last + 1],
                                    minute=bars.minute[:last + 1])
            held = rules.exit_hold(window, side, fill_bar=k, fill=price, stop=stop.stop, targets=[])
            stopped = held.exit_reason == "stop"
            levels = [float(lv["price"]) for lv in record.get("levels") or [] if lv.get("price") is not None]
            levels += [float(record[key]) for key in ("pre_high", "pre_low") if record.get(key) is not None]
            dist = min(abs(price - lv) for lv in levels) / atr if levels else math.nan
            rec.update(scored=True, atr=atr, risk_atr=risk / atr, bars_in_stop_group=k - group_bars.start,
                       r_stored=r_stored, r_with_stop=held.r if stopped else r_stored, stopped_first=stopped,
                       move_atr=move / atr, pct_check=sign * (float(row.exit_price) - price) / price * 100,
                       level_dist_atr=dist)
    return pd.DataFrame(out)


def thirds(days: list[str]) -> dict[str, str]:
    days = sorted(days)
    size = len(days) // 3
    kept = days[len(days) - size * 3:]
    return {d: f"T{i // size + 1}" for i, d in enumerate(kept)}


def per_date(frame: pd.DataFrame, column: str, days: list[str]) -> pd.Series:
    return frame.groupby("day")[column].sum().reindex(days, fill_value=0.0)


def mean_se(values: pd.Series) -> dict:
    n = len(values)
    return {"n": int(n), "mean": float(values.mean()) if n else math.nan,
            "se": float(values.std(ddof=1) / math.sqrt(n)) if n > 1 else math.nan}


def group_table(frame: pd.DataFrame, by) -> dict:
    out = {}
    for key, part in frame.groupby(by, dropna=False):
        out[str(key)] = {"alerts": int(len(part)), "r_stored": float(part["r_stored"].mean()),
                         "se": float(part["r_stored"].std(ddof=1) / math.sqrt(len(part))) if len(part) > 1 else math.nan,
                         "r_with_stop": float(part["r_with_stop"].mean()),
                         "move_atr": float(part["move_atr"].mean()),
                         "positive": float((part["r_stored"] > 0).mean()),
                         "sum_r_stored": float(part["r_stored"].sum())}
    return out


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--alerts", required=True)
    p.add_argument("--maps", required=True)
    p.add_argument("--bars-dir", required=True)
    p.add_argument("--baseline", required=True)
    p.add_argument("--out", required=True)
    a = p.parse_args()
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    scored_all = score(pd.read_csv(a.alerts), Path(a.maps), Path(a.bars_dir))
    scored_all.to_csv(out / "alerts_scored.csv", index=False)
    s = scored_all[scored_all["scored"]].copy()
    result: dict = {"alerts": int(len(scored_all)), "scored": int(len(s)),
                    "not_scored": scored_all[~scored_all["scored"]]["why_not"].value_counts().to_dict(),
                    "first": s["day"].min(), "last": s["day"].max(),
                    "pct_check_max_abs_diff": float((s["pct_check"] - s["exit_return_pct"]).abs().max()),
                    "stop_group_under_five_bars": int((s["bars_in_stop_group"] < 5).sum()),
                    "median_risk_atr": float(s["risk_atr"].median())}
    days = sorted(s["day"].unique())
    block = thirds(days)
    kept_days = sorted(block)
    s["third"] = s["day"].map(block)
    s["month"] = s["day"].str[:7]
    s["dist_bucket"] = pd.cut(s["level_dist_atr"], [-1, NEAR, FAR, 1e9],
                              labels=["within 0.10 ATR", "0.10 to 0.25 ATR", "beyond 0.25 ATR"])
    result["thirds"] = {t: {"first": min(d for d in kept_days if block[d] == t),
                            "last": max(d for d in kept_days if block[d] == t),
                            "dates": sum(1 for d in kept_days if block[d] == t)} for t in ("T1", "T2", "T3")}

    result["overall"] = {"per_alert_r_stored": mean_se(s["r_stored"]),
                         "per_alert_r_with_stop": mean_se(s["r_with_stop"]),
                         "per_alert_move_atr": mean_se(s["move_atr"]),
                         "stopped_before_stored_exit": float(s["stopped_first"].mean()),
                         "positive": float((s["r_stored"] > 0).mean())}
    daily = per_date(s, "r_stored", days)
    daily_kept = daily.reindex(kept_days)
    by_third = {t: mean_se(daily_kept[[block[d] == t for d in kept_days]]) for t in ("T1", "T2", "T3")}
    overall = mean_se(daily)
    result["rule_m"] = {
        "per_date_sum_r_stored": overall, "needed": SE_BAR * overall["se"], "by_third": by_third,
        "per_date_sum_r_with_stop": mean_se(per_date(s, "r_with_stop", days)),
        "kept": bool(overall["mean"] >= SE_BAR * overall["se"] and all(v["mean"] > 0 for v in by_third.values()))}

    for name, by in (("by_month", "month"), ("by_exit_reason", "exit_reason"), ("by_level_state", "level_state"),
                     ("by_level_distance", "dist_bucket"), ("by_proximity_bucket", "proximity_bucket"),
                     ("by_catalyst_session", "catalyst_session"), ("by_ticker_direction", ["ticker", "direction"]),
                     ("by_third", "third")):
        result[name] = group_table(s, by)
    first = s.sort_values("alert_ts").groupby(["ticker", "direction", "day"], as_index=False).head(1)
    result["first_alert_of_ticker_direction_day"] = {
        "per_alert": mean_se(first["r_stored"]), "per_date_sum": mean_se(per_date(first, "r_stored", days)),
        "per_alert_with_stop": mean_se(first["r_with_stop"])}

    # Near a level against far from every level.
    near, far = s[s["dist_bucket"] == "within 0.10 ATR"], s[s["dist_bucket"] == "beyond 0.25 ATR"]
    diff = near["r_stored"].mean() - far["r_stored"].mean()
    se = math.sqrt(near["r_stored"].var(ddof=1) / len(near) + far["r_stored"].var(ddof=1) / len(far))
    by_t = {t: {"near": mean_se(near[near["third"] == t]["r_stored"]), "far": mean_se(far[far["third"] == t]["r_stored"])}
            for t in ("T1", "T2", "T3")}
    result["near_level_label"] = {
        "near": mean_se(near["r_stored"]), "far": mean_se(far["r_stored"]), "difference": float(diff),
        "needed": SE_BAR * se, "by_third": by_t,
        "kept": bool(diff >= SE_BAR * se and all(v["near"]["mean"] > v["far"]["mean"] for v in by_t.values()))}

    # 7a: skip alerts in a catalyst window. The per-date difference is minus the skipped alerts' R.
    skipped = s[s["proximity_bucket"].isin(CATALYST)]
    d = -per_date(skipped, "r_stored", days)
    d_kept = d.reindex(kept_days)
    by_t = {t: mean_se(d_kept[[block[x] == t for x in kept_days]]) for t in ("T1", "T2", "T3")}
    overall = mean_se(d)
    result["rule_7a"] = {"alerts_skipped": int(len(skipped)), "per_date_difference": overall,
                         "needed": SE_BAR * overall["se"], "by_third": by_t,
                         "kept": bool(overall["mean"] >= SE_BAR * overall["se"]
                                      and all(v["mean"] > 0 for v in by_t.values()))}

    # The study baseline's trades on the same dates.
    base = pd.read_csv(a.baseline)
    base = base[base["traded"].astype(bool) & (base["day"] >= days[0]) & (base["day"] <= days[-1])]
    all_days = sorted(set(days) | set(base["day"]))
    result["study_baseline_same_dates"] = {
        "trades": int(len(base)), "per_trade_ratchet_r": mean_se(base["ratchet_r"]),
        "t1_reach": float((base["ratchet_max_rung"] >= 1).mean()),
        "per_date_sum_ratchet_r": mean_se(base.groupby("day")["ratchet_r"].sum().reindex(all_days, fill_value=0.0)),
        "monitor_per_date_sum_r_stored_same_dates": mean_se(per_date(s, "r_stored", all_days)),
        "dates": len(all_days)}
    (out / "monitor.json").write_text(json.dumps(result, indent=1, default=str) + "\n")
    print(json.dumps(result, indent=1, default=str))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
