# Level study delivery program (brief levels, signal replay, card odds)

> **For agentic workers:** this is a program plan (a dated record under `docs/plans/`), not a gated implementation plan. It names the specs and the implementation plans that carry each piece; the gate reads those, not this file. Every code change below goes through `product-delivery` (spec approved, plan ready, one branch, one PR, two review rounds).

**Owner:** TBD. **Written:** 2026-11-30, from the level study record (`docs/research/2026-11-29-intraday-brief-level-study/`, PR #2158), the misprint-aware consumers spec (#2159, r2), Codex's findings on both, and the owner's amendments of 2026-11-30.

**Goal:** a brief that shows, at 09:25, the prices a trader can act on and the odds the map implies; a signal that reassesses the move as it develops; and checking tools (replay, resolver, study harness) that agree with live on identical inputs, so every number the record states can be reproduced from the repository.

**What the record established and this program does not reopen.** The brief's trigger, structural stop and ladder each beat the alternatives tried (record E1 to E5, E12 to E14). The win rate is the reach of the first target: 36% of confirmed entries under the structural stop, stable between 22% and 42% by ticker-year. The one predictor of reaching T1 is the distance to it; nothing known before entry adds to it (record sections 8 to 10). Premarket drift toward a side predicts which trigger prints (r = +0.29 out of sample), not whether the trade pays. Ten minutes after entry the momentum readings restate the trade's own progress (+0.002 AUC beyond the updated distance over 3,799 open trades; the warning exit +0.003 R per trade). The prior-month 50% cluster mornings are the one directional signal that held out of sample (+15.9 points, z 3.9). No costs anywhere, by design.

**Corrections carried into this plan (not yet in the record; the record gets a dated correction after #2158 merges):**

- Card-time reach rates on the 4,128 study trades, by trigger-to-T1 distance: 63% under 0.30 ATR (n=540), 44% between (2,152), 15% over 0.60 (1,436), all conditional on entering. By entry-to-T1 distance: 60% (1,167) / 36% (1,741) / 11% (1,175); the 45 remaining trades filled at or beyond T1 on the confirming bar and count as hits.
- Filling blank cards with the ATR guide ladder earns +0.002 R on that cohort alone (E13); it is not cost-free against the +0.064 R main cohort.
- The replay harness produces no exits (`simulate_exit` is defined and never called); the production monitor's entries are the mean-reversion and momentum strategies, not a wick touch.
- IWM 2026-11-17, PUT side (verified on the stored bars): CALL trigger 272.94 touched 09:46; PUT trigger 270.74 touched 10:36; first five-minute close below it ends 10:39; fill at the 10:40 open, 270.64; stop 271.97 (risk 1.33 from the fill, 1.23 from the trigger); structural T1 blank; prior-month low 269.875 touched 10:42; ATR guide 268.28 touched 10:51. The study's day-type filter skips this PUT because the CALL printed first. The published plan, in the owner's reconstruction, entered at 10:36 and held three unassigned legs to the close for +1.398 R, so the day is scored today; what is missing is the record of which rungs it reached.

## Phase 1: repair the checking tools

| Item | Spec / plan | What changes | Proof |
|---|---|---|---|
| 1a. Terminal minute and fixtures (r3, #2161, superseding #2159) | `docs/superpowers/specs/2026-11-30-feat-signal-001-misprint-aware-consumers-r3.md` | A bar is complete when a later bar is buffered or the poll clock is at or past the end of its minute; the close-minute bar completes when the clock is at or past `lib.eastern_time.session_close` (16:00, 13:00 on a half day), never on arrival. Replay gets an explicit end-of-session step that sets the clock to the session close and folds, so the last three bars are judged in replay as they are live. Leg trackers record the touch minute and the judged minute. The two fire-test fixtures may add completed followers and a clock, keeping every assertion. | Normal close, half day, and a last bar revised while forming give identical fire and touch minutes across single-bar replay, overlapping live snapshots and a whole-session fold; no decision on a forming bar; the actual replay loop run on terminal-minute crossings. |
| 1b. Replayable signal exits | a FEAT-SIGNAL-001 spec after 1a merges | The replay registers each captured fire as a position, runs the monitor's exit check per completed bar, and records exit minute, reason, price and R against the original risk. The signal exit policy moves to one function shared by the monitor, the replay and the signal EOD resolver. The playbook's first-target and thirds policies keep their own behaviour. | Replay of 2026-10 for SPY, QQQ, IWM diffed against `signal_alerts` on identical frozen inputs, matched by signal identity (ticker, direction, fire minute): zero mismatches. Missing intraminute inputs and unmatched historical alerts reported separately, never folded into the match count. |
| 1c. The four QQQ prints (FEAT-DATA-001) | issue first, spec if the detector changes | Pull QQQ 2026-10-15 10:50, 11-05 10:10, 11-12 09:54, 11-16 10:11 from AlphaVantage and Webull; establish whether the feeds are independent and on the same session and price basis; compare against ten genuine wide-range bars and a wider sample of real wide wicks before any general rule. Only then decide whether `isolated-print-v1` gets a second test. | The independent-source table posted on the issue. If a rule change follows: the four flagged, the controls not, and the record's E6 (bad prints) re-run to reconcile its 32 changed outcomes against the production flag, difference by difference. |
| 1d. The study in the repository (FEAT-STRAT-001, #2162 maps and #2163 rules) | `docs/superpowers/specs/2026-11-30-feat-strat-001-level-study-maps.md` and `docs/superpowers/specs/2026-11-30-feat-strat-001-level-study-rules.md` | Maps: one command rebuilds the 09:25 map for any date range through the production calibrator, premarket snapshot and level builder, with the cutoff declared. Rules: the study's entry, stop, filter and exit rules become versioned variants in the playbook scorer beside `cross-fill-t1-v1`, so no bar loop is hand-rolled (REQ-REPLAY-001, REQ-REPLAY-002). Inputs pinned by hash; the expected row ledger (4,128 trades) committed. | One command reproduces the entry count, the T1 hits and the price R, reconciled by date, ticker and side, with every difference against the scratch ledger explained (the touch rule of 1a replacing the scratch clip is the expected source). Runs in parallel with 1a to 1c. |

## Phase 2: experiments, each with its decision rule frozen before the run

All walk-forward: choose or fit on 2017 to 2022, score 2023 to 2025 and 2026 separately. Each writes a dated CSV and one figure under the research record.

| Experiment | Needs | Question | Frozen decision rule |
|---|---|---|---|
| E-A. The real monitor against the confirmed-close entry | 1b, 1d | Same ticker-days 2022 to 2026, the monitor's actual mean-reversion and momentum fires with their exits, against the confirmed five-minute close with the day-type filter; R per trade and R per day including zero-trade days | The variant ships behind a flag only if ahead on R per day in 2023 to 2025 and in 2026, with at least 200 trades in each |
| E-B. The ten-minute status line | 1d | Reproduce from the repository: +0.002 AUC from momentum beyond the updated distance, +0.003 R from the warning exit, 17% against 35% reach for warned against unwarned, on the 3,799 trades open at ten minutes (record section 10, scratch `tenmin.py`); the owner's 2026 packet (0.761 to 0.780 AUC, +0.0075 R, 2 of 8 against 33 of 83) reproduced under its own definitions beside it | Informational only, whatever the numbers: the line ships, no exit rule does |
| E-C. Prior-month 50% cluster tracker | 1d | Walk-forward from the repository copy: continuation after a morning touch of a prior-month midpoint within 0.10 ATR of another level | Log-only tracker if +8.2 in-sample and positive out of sample reproduce; nothing trades on it |
| E-D. Card rates | 1d | The two bucket tables above, from the repository command | Shown on the card only when the command's counts equal the record's |
| E-E. Blank cards | 1d | Blank-card cohort scored alone and the combined cohort on each split | Guides are labelled on the card; a blank structural T1 stays blank; no pooled claim |
| E-F. Exit parity | 1b | The 1b diff as a standing test | Zero mismatches or the replay is not an arbiter |

## Phase 3: finalize

- **Card at 09:25** (FEAT-STRAT-001, brief job and solyra card): prices first. Both sides: trigger, structural stop, nearest structural checkpoint, original structural T1 (visibly blank when none), nearest ATR guide, in price order; the checkpoint and the guide labelled independently. Odds only after E-D reproduces, labelled conditional on entering. Session 50% lines as reference only.
- **Card at confirmation**: distance to each rung from the actual fill and the confirmation-time rate.
- **Ten minutes in**: one status line from E-B (progress toward T1, next rung, momentum held or faded, warned-trade reach rate). No exit.
- **Resolver**: records which rung was reached, the fraction of the way to T1, and how the trade ended, for both the first-target and the thirds policies, so "T1 missed" stops being the only label.
- **Record**: dated correction appended to the level study record after #2158 merges (the four rows, the reconciled buckets, the ten-minute test, the IWM example); issues #815 and #915 closed or re-cut against section 7's ledger.
- **Evidence per change** (CLAUDE.md definition of done and AGENTS.md Browser proof): spec and plan under the gate; pytest; for a stocks change that alters a response, an API test of the changed response in that PR (solyra's hermetic suite intercepts every `/api` call and cannot prove a stocks change); for a solyra change, the hermetic Playwright suite with screenshots saved by the test; runs against the deployed site before the merge and once staging has deployed it are the owner's close-out steps posted on the PR, not boxes the PR ticks; the resolver's SQL rows; all on the PR.

## Order and dependencies

```
1a (r3 spec -> impl -> deploy)  ──►  1b (exits) ──► E-A, E-F
1d (maps spec, rules spec -> impl) ─► E-B, E-C, E-D, E-E ──► Phase 3 card and resolver
1c (issue -> evidence -> maybe spec) ─► E6 reconciliation
#2158 merge ─► dated correction (docs branch)
```

1a and 1d start now, in parallel. 1b opens when 1a is on main. Phase 3 card work opens when E-D reproduces.

## Governance

Two review rounds per PR; a PR that needs a third is split, re-cut or discarded, never stacked. Codex first-review receipts and missed/new classification per CLAUDE.md 2.5 on every PR. The research record is a dated record (DOC_REGISTRY class C): corrections are appended and dated, never rewritten. No production write without the owner's yes; re-resolution of stored rows runs only through the playbook resolver's bounded path, one ticker-date per invocation, after the merge.

## Correction, 2026-12-02, E-D (appended; nothing above is rewritten)

E-D's rule above, "shown on the card only when the command's counts equal the record's", cannot be met and is replaced. The reconciliation in #2180 shows the repository command and the record's simulator differ in five named ways (536 opened-through entries among them), so their counts are not equal and are not meant to be. The rule that decides whether the card shows reach rates is the one frozen in `docs/superpowers/specs/2026-12-02-feat-strat-001-level-study-variants.md`, Design 4, Rule 1: the three buckets keep their order in every period and hold within stated bounds between 2017 to 2022 and the later periods, on clean bars.

## Correction, 2026-12-02 (appended; nothing above is rewritten)

**Item 1b, the proof.** "Replay of 2026-10 diffed against `signal_alerts` on identical frozen inputs, zero mismatches" cannot be met and is withdrawn. Measured on 2026-12-02 with the deployed replay (executions signal-monitor-vpxn7 and signal-monitor-hh2rb, nothing written):

- On 2026-12-01, under the same code and exit terms as live, the replay and the live monitor each fired 15 times and 7 fires share a minute and a direction. The live monitor decides on the bar still forming when it polls; only the final bar is stored.
- A replay of 2026-10-15 run today fires 15 PUTs where live fired 5 PUTs and 7 CALLs: the gates and settings have changed since, and the per-ticker exit terms went past their 180-day limit after 2026-11-04.

The 1b spec (`docs/superpowers/specs/2026-12-02-feat-signal-001-replayable-signal-exits.md`) restates the proof in two parts: zero differences between the replay's exit and the EOD resolver's exit for the same fire on the same stored bars, and a reported, ungated count of how replayed fires line up with live alerts.

**Item 1b, "R against the original risk".** A signal alert has a target and a time stop and no stop, so it has no R. The replay records exit price and return percent, as production does.

**E-A and E-F.** E-A compares against the monitor's recorded live alerts for the months that have them (live rows exist from 2026-05); a final-bar replay stands in only for earlier years and is labelled as the monitor's rules on final bars, not as what the monitor did. E-F's standing test is the first part of the restated proof.
