"""The intraday brief level study, run from inside the repository
(FEAT-STRAT-001, docs/research/2026-11-29-intraday-brief-level-study/).

``maps`` rebuilds the brief's premarket map for any session from the
production level code with a declared cutoff and writes a ledger; the trade
rules are the sibling spec's command. Nothing here computes a level, a
trigger, a stop, a target, an ATR, a premarket extreme or a calibration
value: tests/scripts/test_level_study_maps.py::test_production_functions_only
holds that by AST over every module in this package.
"""
