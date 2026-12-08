"""The intraday brief level study, run from inside the repository
(FEAT-STRAT-001, docs/research/2026-11-29-intraday-brief-level-study/).

``maps`` rebuilds the brief's premarket map for any session from the
production level code with a declared cutoff and writes a ledger; the trade
rules are the sibling spec's command. Nothing here computes a level, a
trigger, a stop, a target, an ATR, a premarket extreme or a calibration
value: tests/scripts/test_level_study_maps.py::test_production_functions_only
holds that by AST over every module in this package.

``ten_minute`` reads a trades ledger's rows at the fill bar and ten bars
later, with RSI, EMA, VWAP and the volume baseline from ``lib.indicators``.
``clusters`` merges a map's levels into clusters and walks the touches; the
one thing it adds to a map is the four range midpoints, (high + low) / 2 of
values the map already holds. Both report R on price alone, with no costs.
"""
