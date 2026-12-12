# Level study program: state at 2026-12-08 (updated 2026-12-10)

One page that says what is implemented, what runs, what is waiting and why.
Read with `docs/plans/2026-11-30-level-study-delivery-program.md` (the program)
and `2026-12-08-level-study-experiments.md` (the Phase 2 results). Every line
below was read from git, GitHub or GCP on 2026-12-08, or says it was not
checked.

## 1. On main and deployed

| Piece | PR | Deployed | Runs |
|---|---|---|---|
| Misprint-aware monitor, playbook resolver and replay (program 1a) | #2178 | 2026-12-08, `signal-monitor` digest `409a818f`, `premarket-playbook-resolver` digest `c8aac5bc` | Monitor weekdays 09:25 ET; resolver weekdays 21:15 ET |
| Misprint flags in the 1-minute bars | #2001 | 2026-11-17 | `av-intraday-nightly`, Monday to Saturday 21:00 ET |
| Brief says what the data says; prior-close print rule; unknown rule version refused; late 09:20 refresh and brief | #2010, #2046, #2043, #2020 | `premarket-brief` last deployed 2026-11-17 12:28Z, after all four merged. The image's commit was not read back today | Brief weekdays 08:30 and 09:20 ET |

Done since first written (2026-12-10): the resolver's first scheduled run on
the new image resolved 2026-12-08 with the misprint rule recorded; the five
stored outcomes the fix was written for (IWM and SPY 2026-10-16, SPY
2026-11-04, SPY and QQQ 2026-11-27) were re-resolved through the resolver's own
path, before and after rows kept in the archive under `reresolve-2026-12-10/`;
issue #2209 is closed. Auto-merge (squash) is set on #2191, #2192, #2193 and
#2196, so they merge when the gate runs. The replayable-exits build (1b) is
under way as a spike on `spike/feat-signal-001-replayable-exits`.

Deploy check for 2026-12-08: replay of 2026-12-07 on the new monitor image gave
the same 15 alerts as the live run; the resolver on the new image read
2026-12-07 and wrote nothing. Evidence on issue #2209.

## 2. On main, run on demand (no schedule)

| Piece | PR | Command |
|---|---|---|
| The 09:25 map for any date range (program 1d) | #2179 | `python -m scripts.analysis.level_study.maps` |
| Entry, stop, filter and exit rules as versioned variants, with `trades` and `aggregate` (program 1d) | #2180 | `python -m scripts.analysis.level_study.trades`, `.aggregate` |
| The research record with its corrections | #2158, #2165, #2167 | `docs/research/2026-11-29-intraday-brief-level-study/` |
| The program plan | #2160 | `docs/plans/2026-11-30-level-study-delivery-program.md` |

## 3. Done, pushed, not on main

Everything here is on GitHub, so none of it is lost, but none of it is part of
the codebase until it merges.

| Piece | Where | State |
|---|---|---|
| Phase 2 experiment code: clean-bar touches, any-open entry, guide ladders, cohorts and frozen decisions, `ten_minute`, `clusters`, with tests (7,345 lines) | branch `ccr-e0977f99-a442vm` | Spike code. 133 study and rule tests pass. Not reviewed. Needs specs #2193 and #2196 merged, then plans and two feature PRs |
| Phase 2 results on the full history and the forward window; `forward.sh` | same branch, `docs/superpowers/spikes/2026-12-08-level-study-experiments*` | Results note written from the spike code |
| The scratch harness that made the record | same branch, `docs/superpowers/spikes/2026-12-08-level-study-scratch-archive/` | Archived for traceability, not to be run |
| Spike build of replayable signal exits (program 1b) | same branch, merged at `030590e8e`; note `docs/superpowers/spikes/2026-12-10-replayable-signal-exits.md` | Spike code, 5,612 lines. 220 of its tests pass; `make test` stops at one pin test from #2180 that the implementation PR must edit. Not reviewed. Needs the spec merged, then a plan and one feature PR |
| Spec: replayable signal exits (program 1b) | PR #2226 (re-cut of #2192, plus one appended section naming four existing checks the spike showed the implementation must change; no decision or `done_when` item changed) | Approved by the owner 2026-12-08. Codex clean; merged 2026-12-10 15:59Z (`5dfd21c6a`) |
| Spec: Phase 2 variants and their frozen rules | PR #2222 (re-cut of #2193, same content) | Merged 2026-12-10 15:23Z (`cff099f7b`). The spec is on main |
| Spec: ten-minute readings and the cluster tracker | PR #2223 (re-cut of #2196, same content) | Merged 2026-12-10 15:24Z. The spec is on main. One P2 finding from #2196 is tracked in #2216 and goes to the implementation PR |
| Mark the three delivery plans done | PR #2191 | Merged 2026-12-10 13:47Z (`e91f587a6`) |
| Fix for the red `Run Tests` on main (OpenAPI snapshot) | PR #2220, issue #2202 | Merged 2026-12-10 14:27Z (`8d4784da3`): pins fastapi 0.165.0 and pydantic 2.13.5, the pair the committed snapshot was generated from, in `requirements.txt` only. Codex reviewed it clean; auto-merge is on. #2208 (another session's PR, pins 0.165.1 and regenerates the snapshot) fails the gate on its branch name and file scope |

## 4. Only in the session, now archived

| Piece | Where it is now |
|---|---|
| Scratch scripts (57 files) | This branch, `2026-12-08-level-study-scratch-archive/` |
| Scratch outputs and all other session scratch (616 MB packed) | `gs://adept-mountain-474619-d4-trading-data/research-archive/2026-12-08-level-study-session/` |
| The nightly forward run | A scheduled task of the Claude session, weekdays 21:47 ET. It is not a production job: it stops if the session is archived. Each night's table is committed to this branch. It trails by one session: the 21:00 ET bar export marks a session usable only once its daily bar exists, and `fetch-market-data-daily` writes that at 23:00 ET, so each night scores the previous session (measured 2026-12-08) |

## 5. Not built

| Piece | Waits on |
|---|---|
| Replayable exits (1b), then E-A (monitor against confirmed close) and E-F (exit parity) | Code is on main: #2230 merged 2026-12-10 21:23Z as `5cb06c465` (Codex reviews clean on both heads, two independent reviews clean, one boundary case filed as issue #2231); its plan reads done since #2236 merged 2026-12-10 22:08Z as `0d8db1133`. Not deployed: the owner's deploy of `signal-monitor` and the EOD resolver job comes next, then replay runs of the monitor job. E-A also needs its own spec for a common unit |
| The four QQQ prints (1c) | Issue #2164 is open with the independent-feed evidence; no rule change decided |
| Phase 3: the 09:25 card (prices in order, labelled checkpoint and guide, odds from E-D), the confirmation card, the ten-minute status line, the resolver recording the rung reached | Phase 2 code is on main since 2026-12-10 (#2227, #2228); each piece needs its own spec. Two specs are drafted and open as draft PRs for the owner's approval (2026-12-10): the 09:25 card, #2233 (nine decisions, no schema change by default), and the resolver rung record, #2234 (five decisions; storing the record is a schema change that needs an explicit yes). The confirmation card and the ten-minute status line are one spec, the live playbook tracker, #2235 (eleven decisions; hosted in the signal monitor's loop by default, no new job; builds on the two drafts above) |
| A production job for the forward table | Phase 2 code is on main; needs a FEAT-DEPLOY-001 change |
| Dated correction to the record with the Phase 2 results | Done: #2232 merged 2026-12-10 20:36Z as `38c5cc1df`; the addendum is on main and both Phase 2 plans read done |
| Trigger definitions (E3), re-entry (E8) and denser ladders (E13) rerun under production's rules | Spec approved by the owner 2026-12-12 and merged (#2238, `5cd1ba8ab`). Implemented and run 2026-12-12; PR #2239 merged the same day as `31fd09363` after one review finding was fixed (the earlier `--decide` now refuses a ledger of second attempts; no reported number changed). The outcomes are in the research record's 2026-12-12 addendum and the plan reads `done` (docs PR #2240, merged the same day). Ten comparisons against the clean baseline under the frozen rule, from code at `c44ae77cb`. No candidate: the three alternative triggers and the five ladders are `not a candidate`; re-entry under the structural stop is `not evaluable` (72 second attempts in ten years, 36 / 26 / 10 by period); re-entry under the five-minute stop is `not a candidate` (829 second attempts; paired per-date gain +0.098 R against the +0.119 needed, and R per trade lower in 2017-2022 and 2026). The reconciliation with the record's archived outputs closes with 0 unexplained rows and found a defect in the record's ladder script (guide and midpoint ladders on CALL rows built from the PUT trigger; 68 and 1,971 of 4,128 rows). Tables and the ten `comparison.json` files are on the PR. |
| Stop rules and the ticker and direction split under production's rules | Run 2026-12-11 from main's commands: `docs/superpowers/spikes/2026-12-08-level-study-experiments/stops-and-cohorts-2026-12-11.md`. 3,609 trades, ratchet +0.058 R (0.020), hold +0.069 (0.021); SPY and QQQ carry it, IWM is flat; the structural stop is the steadier of the two |
| Census and cutoff comparison as repository commands | Not specified. Results are in the record; scripts are in the archive |

## 6. The blockers, in the order they cleared

1. Cleared 2026-12-10 about 13:42Z. `spec-gate.yml` did not start on any pull
   request while the repository was public (GitHub blocks
   `pull_request_target` on public repositories from 2026-12-02). The gate
   now starts and passes: runs at 13:42Z and 13:43Z completed, and #2191
   merged at 13:47Z.
2. Cleared 2026-12-10 14:27Z. `Run Tests` is a required check and fails on every pull request on
   one test, `tests/api/test_openapi_snapshot.py`, because CI resolves fastapi
   0.165.1 or later and the committed snapshot was generated under 0.165.0
   (measured on `e91f587a6`: `export_openapi.py --check` passes under 0.165.0
   and reports stale under 0.165.1, pydantic 2.13.5 both times). #2220 pins the
   older pair and merged at 14:27Z. Re-running the failed job on #2192 re-tested
   the old merge commit and failed again, so the three spec PRs, each past its
   second review round, are re-cut onto current main with unchanged content.

## 7. Order once the gate opens

1. Done 2026-12-10: #2220, #2191, #2222, #2223 and #2226 are merged; all three specs are on main.
2. Done 2026-12-10: the variants merged as #2227 (`9c88b6664`, 17:32Z) and the trackers as #2228 (`83cc06653`, 19:21Z; closes issue #2216). E-B, E-C, E-D and E-E are reproducible from main. Outcomes under the frozen rules: card rates met; opened-through sessions met on a thin 2017-2022 (a proposal for the owner, no production change); guides on blank cards not met; ten-minute status line met (no exit rule); prior-month 50% cluster met under both fills, at 169 entries and +0.297 R in 2023-2026 on main's own maps against the record's 151 at +0.396 R, because the `maps` command writes none of the census's `extra` levels. The record's dated addendum is PR #2232.
3. 1b: #2230 merged 2026-12-10 21:23Z as `5cb06c465`. Deploying the changed monitor and EOD resolver is a production step for the owner and has not happened; E-A and E-F run through the deployed replay after it.
4. Phase 3 specs: the card (#2233) and the resolver rung record (#2234) are drafted and wait for the owner's approval; no code for either starts before its spec is approved on main. The confirmation card and the status line are drafted as one spec, the live playbook tracker (#2235), also waiting for approval; its implementation follows the card's. Still to draft: the forward table as a production job.

5. Possible separate spec: make the `maps` command write the twelve current-period and prior-open levels the census carried, so a tracker on main sees the record's level set.