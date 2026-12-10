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
| Spec: replayable signal exits (program 1b) | PR #2192 | Approved by the owner 2026-12-08. Blocked by the merge gate |
| Spec: Phase 2 variants and their frozen rules | PR #2193 | Approved 2026-12-08. Blocked by the merge gate |
| Spec: ten-minute readings and the cluster tracker | PR #2196 | Approved 2026-12-08. One P2 finding tracked in #2216. Blocked by the merge gate |
| Mark the three delivery plans done | PR #2191 | Ready. Blocked by the merge gate |
| Fix for the red `Run Tests` on main (OpenAPI snapshot) | PR #2208, issue #2202 | Blocked by the merge gate |

## 4. Only in the session, now archived

| Piece | Where it is now |
|---|---|
| Scratch scripts (57 files) | This branch, `2026-12-08-level-study-scratch-archive/` |
| Scratch outputs and all other session scratch (616 MB packed) | `gs://adept-mountain-474619-d4-trading-data/research-archive/2026-12-08-level-study-session/` |
| The nightly forward run | A scheduled task of the Claude session, weekdays 21:47 ET. It is not a production job: it stops if the session is archived. Each night's table is committed to this branch. It trails by one session: the 21:00 ET bar export marks a session usable only once its daily bar exists, and `fetch-market-data-daily` writes that at 23:00 ET, so each night scores the previous session (measured 2026-12-08) |

## 5. Not built

| Piece | Waits on |
|---|---|
| Replayable exits (1b), then E-A (monitor against confirmed close) and E-F (exit parity) | #2192 merged, a plan, then replay runs of the monitor job (billable) |
| The four QQQ prints (1c) | Issue #2164 is open with the independent-feed evidence; no rule change decided |
| Phase 3: the 09:25 card (prices in order, labelled checkpoint and guide, odds from E-D), the confirmation card, the ten-minute status line, the resolver recording the rung reached | Phase 2 code on main; each needs its own spec |
| A production job for the forward table | Phase 2 code on main, then a FEAT-DEPLOY-001 change |
| Dated correction to the record with the Phase 2 results | Phase 2 code on main (the record cites repository commands) |
| Census, cutoff comparison and trigger-definition tests as repository commands | Not specified. Results are in the record; scripts are in the archive |

## 6. The one blocker

`spec-gate.yml` has not started on any pull request since the repository
became public: GitHub blocks `pull_request_target` on public repositories from
2026-12-02, and the gate is a required check, so every PR shows blocked. A
Claude session cannot change it (the Actions settings API is refused). The
owner's choices, any one of which opens the queue:

1. Add the Actions policy in issue #2008 (Settings, Actions, Policies). Other public repositories report the same `startup_failure` since 2026-12-02 and report this policy, scoped to the workflow file, as the fix (search of GitHub issues, 2026-12-10); it has not been tried on this repository.
2. Make the repository private again. The gate ran normally while it was private.
3. Merge the queued PRs with the admin override.

## 7. Order once the gate opens

1. Merge #2208 (main goes green), #2191, #2192, #2193, #2196.
2. Plans for variants and trackers; move the spike code to two feature branches; two PRs. Then E-B, E-C, E-D, E-E are reproducible from main and the record gets its dated correction.
3. Plan and build 1b; run E-A and E-F.
4. Phase 3 specs: card, status line, resolver rung record. Forward table as a production job.
