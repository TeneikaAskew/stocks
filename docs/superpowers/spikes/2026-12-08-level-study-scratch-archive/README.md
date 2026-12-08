# Level study scratch harness, archived 2026-12-08

These are the scripts that produced the level study record
(`docs/research/2026-11-29-intraday-brief-level-study/`, experiments E1 to E14, the
level-hit census, the cutoff comparison, the trigger-definition test and the
ten-minute test) before the study moved into the repository as
`scripts/analysis/level_study/`. They ran in a session scratch folder and were
never in the repository. They are kept here so the record's figures can be
traced to the code that made them.

**They are not production code and are not meant to be run from here.** They
hard-code scratch paths, patch the level builder in memory to add levels the
production builder does not emit, and read a private copy of the 1-minute bars.
Under CLAUDE.md 3.6 nothing new is built on them: the supported path is the
`level_study` commands (`maps`, `trades`, `aggregate`, and on this branch
`ten_minute` and `clusters`). No costs appear in any of them.

## What is where

| Folder | From | What it holds |
|---|---|---|
| `wf/` | scratch `wf/` | The walk-forward harness and every experiment script (34 files) |
| `rebuild/` | scratch `run2-scratch/intraday_study/rebuild/` | `reconstruct.py`, the offline rebuild of the level engine that `wf/` imports |
| `late_rebuild/` | scratch `run2-scratch/intraday_followup/late_rebuild/` | The 09:20 and 09:25 snapshot rebuild that `wf/` imports |
| `spacing/` | scratch `run2-scratch/intraday_followup/spacing/` | The target-spacing replay and its protocol |

The outputs (ledgers, census dumps, charts, logs: about 700 MB unpacked, bars
excluded) and the rest of the session's scratch are in one archive:

```
gs://adept-mountain-474619-d4-trading-data/research-archive/2026-12-08-level-study-session/level-study-session-scratch-2026-12-08.tar.gz
sha256 130c345d779af4a37fa24c0b8f0a45f8564c07f6d4a61b4102633b6a6bd33cf7   (616,253,160 bytes)
```

The 1-minute bars are not in the archive. They are the production export at
`gs://adept-mountain-474619-d4-trading-data/intraday-bars/v1/1min/`.

## Which script answers which question

| Script | Question | Replaced in the repository by |
|---|---|---|
| `wf/wf.py`, `wf/wf_ladder.py` | Rebuild the 09:25 map for every day with weekly parameters fit on prior data | `level_study maps` (on main) |
| `wf/ratchet.py`, `wf/ratchet2.py`, `wf/exp2.py`, `wf/exp3.py` | Entry, stop, day-type filter and exit variants | `level_study trades` and `aggregate` (on main; more variants on this branch) |
| `wf/cleanbars.py`, `wf/bar_prints_main.py`, `wf/charts4.py` | Bad prints and what they change | `lib/bar_prints.py` and the misprint-aware consumers (on main, deployed) |
| `wf/tenmin.py`, `wf/features.py` | Does anything known ten minutes in add to the distance | `level_study ten_minute` (this branch) |
| `wf/pm50.py`, `wf/legs50.py` | The prior-month 50% cluster | `level_study clusters` (this branch) |
| `wf/census.py`, `wf/census_score.py` | Which levels price touches after the open, in what order | Nothing yet |
| `wf/cutoff_compare.py` | Does a 09:29 or 09:30 map differ from the 09:25 map | Nothing yet (`maps` takes a cutoff, the comparison is not a command) |
| `wf/trigger_defs.py`, `wf/hybrid.py` | Alternative triggers and first rungs from the full level set | Nothing yet |
| `wf/diag.py`, `wf/why.py`, `wf/decompose.py`, `wf/sides0925.py`, `wf/corr0925.py` | Why T1 goes unreached; what predicts print, confirm and reach at 09:25 | Nothing yet (results are in the record) |
| `wf/legs.py`, `wf/runpast.py`, `wf/strategy_pack.py` | Level-to-level legs and run-past accounting | Nothing yet |
| `wf/charts*.py` | The record's figures | Nothing yet (figures are committed in the record) |
