# Handoff: SPY, QQQ and IWM data and brief work, state at 2026-12-28 11:20Z

Keep this note current: whoever finishes a task updates its row in section 2 and its part of
section 3 in the same PR or a docs PR right after (owner, 2026-11-16).

Written for whoever continues this work (another model session or a person). Everything below was
true when written. Before acting on any line, re-read the PR or branch it names: several things were
in flight.


## 0. Update, 2026-12-28 11:20Z: spec C deployed, replay merged

This section supersedes section 0p below (2026-12-27 19:50Z) where they differ.

### 0.1 Landed and run since 2026-12-27 19:50Z

- #2085 closed: the owner wrote that the AlphaVantage key does not need rotating.
- Spec C, #2278 (FEAT-DEPLOY-001, plan #2271), merged as `15c4a3ee4`. Codex's code and security
  reviews of `4b4f99c77` were clean. The renderer change it needed was reverted and filed as #2277.
  - Close-out step 1, `./gcp/deploy.sh fetchers` from a clean checkout of `15c4a3ee4`, exit 0:
    `compute-earnings-reactions` generation 39 (19800 s, 0 retries, 2Gi), `earnings-sunday-chain`
    generation 1 (18000 s, 0 retries, 512Mi). It also shipped #2047, #2084 and #2150.
  - Close-out step 2, `./gcp/deploy.sh schedulers`, exit 0: `earnings-sunday-chain` at
    `30 19 * * 0` America/New_York, ENABLED; the five Sunday entries it replaces are gone; the
    live list went from 67 entries to 63. Results on #2060 (comment 8140540203).
- FEAT-REPLAY-001, #2282 (plan #2265), merged as `40f58d29c` at 10:48Z on the owner's
  "Do replay and spec c" (comment 8147747100).
  - Codex code review round one (`b9cde8281`): 5 P2, all fixed (`b99b76a8e`, `36dfdd5cf`,
    `28492259f`, `689ba31c9`, `27f3bfaa2`). Round two (`dd1c1edd4`): 2 P2, both classified missed
    and filed as #2283 and #2284. The security review of `b9cde8281` was clean.
  - Before the merge: `make test` 12258 passed, 80 skipped on `dd1c1edd4`; CI green.
  - Close-out step 1 (comment 8148137312): schema `replay` holds its 12 tables; the three live
    sequences did not move (`premarket_analysis_id_seq` 1067, `premarket_analysis_history_id_seq`
    1228, `insight_reports_history_id_seq` 1778); `apply-schema-on-change` and
    `deploy-solyra-api-staging` both succeeded.
  - Identity record: verified on main `40f58d29c` from a full fresh clone, `identity-matched`,
    route `declared-note`, source identity `3449f3d54efbb640ca092d4e807c88ebb5a8e8b6723cbf0a969640bbac7c4508`.
    The sidecar still says rollout pending until the separate DOC close-out.
- This docs PR sets both plans (#2271's and #2265's) to `status: done`.

### 0.2 Owner direction, 2026-12-27

"Key doesn't need rotating. Mark that complete. Do replay and spec c". That covered closing
#2085, building and merging spec C with its deploy and scheduler swap, and building and merging
the replay with its production schema. It did not cover the replay's Close-out steps 2 to 5.

### 0.3 Open, in this order

1. Replay Close-out steps 2 to 5, each on its own yes or spec: step 2, create `replay_writer` and
   apply `gcp/queries/replay_role_grants.sql`; step 3, a FEAT-DEPLOY-001 spec for the replay job
   and the brief and insight wiring; step 4, the week 2026-11-09 to 11-16, after #2283 and #2284
   are fixed; step 5, the report on #2282.
2. Spec C Close-out step 3 (the first chained Sunday, 2027-01-03), step 4
   (`./gcp/deploy.sh retire-weekday-earnings`, in the session of r2's close-out after its
   fetchers deploy), step 5 (the fleet counts, closing #2060).
3. Spec B implementation (plan #2089): not started.
4. #1916's SITE close-out on a `docs/` branch (unchanged from 0p.3 item 4).
5. #2277: the renderer reads invocation arguments only from scheduler entries, so 05-c shows
   the Sunday sweep without its insights writes. A FEAT-CICD-001 change; it needs its own spec.
6. #2273: the API service logs the AlphaVantage key through httpx. Open.

### 0.4 Do not run

No 09:20 scheduler entries, backfill or history job without a merged spec the owner names; no
data change in place; no replay run (pull, fix, brief or insight under `REPLAY_RUN_ID`) until
Close-out steps 2 and 3 land and #2283 and #2284 are fixed. The 0p.5 hold on
`./gcp/deploy.sh fetchers` is lifted: spec C is deployed.

### 0.5 Issues opened

#2273, #2277, #2283, #2284.

### 0.6 Scheduled

- 2026-12-29 00:50Z: read the first weekday bounded reaction run's `splits_unavailable=` and
  `vendor_requests_stopped` lines and check `refresh-earnings-views-daily` of 12-28; post on #2060.
- 2027-01-04 05:00Z: spec C Close-out step 3, the first chained Sunday's five `step=` lines; post
  on #2060.


## 0p. Update, 2026-12-27 19:50Z: #1916 deployed, replay and spec C plans landed

This section supersedes section 0a below (2026-11-17 22:30Z) where they differ. The session
resumed on 2026-12-27 in a new container after a gap since 2026-11-18. Every branch had been
pushed, so nothing was lost.

### 0p.1 Landed since 2026-11-17 22:30Z

- #2087 (#2084's plan close) and #2089 (spec B's plan, FEAT-DATA-001 drop `adjusted_close`, binds
  `feature/feat-data-001-drop-adjusted-close`) merged on 2026-11-17. Spec B's implementation is not
  started.
- #2090 (FEAT-REPLAY-001 r2 spec, supersedes #2054, declares its `site_source_notes`): Claude
  reviewed it in place of Codex (comment 8126168581), merged as `0c9805a2e`.
- #2265 (FEAT-REPLAY-001 plan, 14 tasks, bound to r2): merged as `406bf884f`. Codex round 1 on
  `6073022` raised four P2 findings, all fixed in `94105dcb6` (the plan's Choices 19 to 22). Round 2
  raised one P2, classified missed (`6073022ddd`) and filed as #2266; no push after round 2.
- #1916 (FEAT-OPTION-001, partial chains unavailable through lib and every options route): re-synced
  under the owner's yes, merged as `063f4bd68` at 18:30Z.
  - The re-sync merged main in twice (`985f1a651`, `e02d792da`) and rebound OPTIONS-01, 02 and 05's
    source notes to `8aa6e342d7222ddd2f70d07fe63d8cc2e9d8022fe3703e1f6054aebe846ab9e8`. It also
    moved FEAT-OPTION-001's Last reviewed to 2026-12-27 and regenerated the sidecar.
  - Checks before merge: the full suite gave 11,943 passed, 80 skipped and 0 failed; the docs audit
    gave 270 findings against main's 270. Codex's code review of `a8c2ccb` came back clean.
  - The live site carries solyra #351: the OptionsFlowPage chunk contains "Chain completeness".
  - Staging deploy: Cloud Build `fe9a0dab-ed38-4e83-8809-deea389e59df` passed every step.
    `apply-schema-migrations-9zvdc` succeeded and applied nothing: `schema.sql` is unchanged from the
    newest applied revision. `solyra-api-staging` serves `solyra-api-staging-00101-mbl`, and
    `/api/health` answers 200 (comment on #1916).
  - Identity record: verified on main `78a4a6844` from an independent full clone:
    `identity-matched`, route `declared-note`, source identity unchanged. The sidecar still says
    "rollout pending" until the separate DOC close-out.
- #2267 (registry cells: the `:362` cell names MODEL-BRIEF-001 and the `:401` row MODEL-EARN-001),
  merged as `03bf387fa`.
- #2268 (FEAT-DEPLOY-001 spec C r2, supersedes #2082), merged as `78a4a6844`.
  - It names MODEL-EARN-001, MODEL-WATCH-001 and MODEL-BRIEF-001.
  - It counts vendor failures per request kind: the run stops at 3 consecutive failures of one kind
    or 10 in total.
  - It bounds each Sunday consumer's wait at its task timeout plus 300 s, so the brief starts by
    23:45 ET at the latest.
  - Codex raised one P2: done_when[3] did not test those deadlines. Fixed in `57157926b`, and the
    second review was clean.
- #2269 (#1916's plan close, `status: done`) merged as `c8818fa86`. #2270, opened by another
  session with the same one-line change, merged 27 seconds later as `804da7333`, an empty commit.
- #2271 (spec C plan, 13 tasks, bound to r2, closes #2083 through its tests), merged as
  `8fdd84992`. Its Task 5 carries the two deadline cases r2's done_when[3] gained. Its commit-mode
  gate refused the second commit to a new plan on its own branch (the known limitation); PR mode
  passed.

### 0p.2 Owner direction, 2026-12-27

"Yes, re-sync 1916 and do the rest". That covered: #1916's merge with its production migration,
landing #2090, opening the replay plan PR, and restarting the spec C plan.

### 0p.3 Open, in this order

1. Spec C implementation (plan #2271) on `feature/feat-deploy-001-earnings-timeout`. The deploy and
   the scheduler swap are the owner's Close-out steps.
2. FEAT-REPLAY-001 implementation (plan #2265 on main), with #2266: the replay brief takes its
   tickers from the run. The experiment files Task 1 needs are on
   `spike/fullpull-replay-experiment-2026-11-17` at `8f237f9d2` (section 0a.3 item 4 named an
   earlier commit). Merging the implementation creates schema `replay` in production, so that merge
   needs the owner's yes.
3. Spec B implementation (plan #2089). Its prerequisite `docs/` PR lands just before the
   implementation PR is marked ready.
4. #1916's SITE close-out on a `docs/` branch: replace "rollout pending" with the deployed evidence
   above, then retire the sidecar under the trunk close-out route.

### 0p.4 Waiting on the owner

1. **#2085, security:** rotate the AlphaVantage key (owner only). No new leak entries since
   2026-11-29 (read 2026-12-27: none). #2150's fix is deployed for six fetchers. Two paths still
   log raw exception text: `gcp/fetchers/fetch_alphavantage_intraday.py:184` and
   `gcp/fetchers/_av_realtime_collector.py`. #2091 holds the two approved specs for them; it has been open since
   2026-11-18 in another lane.
2. The FEAT-REPLAY-001 implementation merge (production schema `replay`).
3. Spec C's Close-out steps: deploy, the Sunday scheduler swap, the first Sunday read and the
   weekday retirement.

### 0p.5 Do not run

Unchanged from 0b.3: no `./gcp/deploy.sh fetchers` from a main containing #2047 until spec C is
deployed (spec C's Close-out step 1); no 09:20 scheduler entries, backfill or history job without
a merged spec the owner names; no data change in place.

### 0p.6 Issues opened

#2266 (above).

### 0p.7 Scheduled

The 2026-11-18 03:10Z bar-flags check (section 0a.7) was delivered on 2026-12-27, 39 days late.
Its logs are past the 30-day retention, so it cannot be done as written, and it was not re-armed.


## 0a. Update, 2026-11-17 22:30Z: owner decisions taken, specs and re-cuts landed

This section supersedes section 0b below (16:30Z) where they differ.

### 0.1 Landed since 16:30Z

- stocks: #2066 (plans of #2047, #1985 and #1670 marked done), #1671 (zero whole-job retries on the
  three news jobs) and its plan close #2070, #2053 (quarter targets r3 spec), #2054 (FEAT-REPLAY-001
  full-pull replay spec, approved with all ten decisions on the recommended option), #2079
  (reference inputs r2, the re-cut of #1520), #2080 (quarter targets r3 build plan), #2082 (spec C,
  FEAT-DEPLOY-001: bounded earnings reaction run and the Sunday chain), #2081 (spec B,
  FEAT-DATA-001: drop `adjusted_close` after a clear and a writer probe) and #2084 (the re-cut of
  #1914: retire the EW scorer, keep the NYSE calendar shim; main `379ad19d0`, its identity record
  verified from an independent full clone after the squash). From the owner's main chat: #1937
  (web watchlist write routes answer 410, stage B) and its docs, #2071, #2072 and #2073.
- solyra: #350 (spec), #351 (FEAT-OPTION-001: a one-sided options chain renders as unavailable
  with a badge, never as `+0`, and Profiles no longer throws on a null put/call ratio) and #352
  (its plan close and six restamped docs; solyra main `60daa4b`).
- #1916 carries the one push the owner allowed (`383eda8d1`): `merge_asof` with a 6-day tolerance,
  so a stalled writer's gamma context is NaN past that age, with tests for a weeks-long gap and for
  D minus 2 across a holiday weekend. Claude reviewed the whole diff in place of a further Codex
  round (comment of 19:52Z on #1916).

### 0.2 Owner direction, 2026-11-17 evening

"Overcome all blockers": the recommended option is taken on every pending decision and recorded on
each PR. Anything that writes to production (a deploy, a schema apply, a data change, the #1916
migration, a key rotation) still needs the owner's yes at the time.

- #2054: approved with the ten decisions settled; three gaps Codex found go to its plan (#2077).
- #1520: closed unmerged, re-cut as #2079 (merged), with its four round-2 findings closed.
- #1914: closed unmerged, re-cut as #2084 (merged).
- #1700 and #1430: closed unmerged; each binds a spec that is superseded on main.
- #1860: closed unmerged (discarded), well past the review cap.
- Spec B plan: `docs/BRIEFING_DECK.md:1090` is reworded with 05-i:1052 and 05-j:508 in the
  prerequisite docs PR, so the implementation adds no audit finding; `backfill-ticker` (writes
  `market_data_daily`, no schedule) is covered at Close-out step 4 by its image digest, so no
  backfill job runs for the probe.

### 0.3 Open, in this order

1. #2087: #2084's plan close (`status: done`). Codex code review clean on `2029a99`; security
   review and CI running; auto-merge on.
2. Spec B plan (FEAT-DATA-001 drop `adjusted_close`, 6 tasks, binds
   `feature/feat-data-001-drop-adjusted-close`): branch `docs/plan-feat-data-001-drop-adjusted-close`
   pushed at `7ce28aaf0`, no PR yet. Reviewed; both choices above recorded in it; gate ok in PR
   mode (commit mode refuses a second commit to a new plan on its own branch, the known limitation).
   Next: rerun the docs audit against main, open the PR from the body draft in the session
   scratchpad (`plan_spec_b_body.md`), auto-merge. r2's plan Task 13 says "spec B removes both
   allowances"; spec B keeps the drop line's allowance and governs: whoever builds r2 keeps spec B's
   file and allowance if spec B merged first.
3. Spec C plan (FEAT-DEPLOY-001, covers #2083): being written in `/tmp/plan-spec-c`, uncommitted
   at 22:27Z, branch `docs/plan-feat-deploy-001-earnings-timeout`. Lost if the container restarts
   before it is pushed; redo from the same brief if so.
4. FEAT-REPLAY-001: the plan is committed locally (`/tmp/plan-replay`, branch
   `docs/plan-feat-replay-001-full-pull-replay`, `00050f9bd`, 14 tasks), not pushed. The merged
   spec declares no `site_source_notes`, so the implementation could never clear its SITE audit
   findings. Fix, as #1953 and #1898 did: an r2 spec that supersedes #2054's, keeps every decision
   and declares the notes, plus the plan's spec corrections (D2's test path is
   `tests/agents/test_agent_model_routing.py`; `BRIEF_RUN_SLOT=late` selects `refresh_0920` under a
   run; Decision 9's reach is unavailable under a run; the `doc_inventory` row per #2086). Being
   drafted in `/tmp/spec-replay-r2` (branch `docs/spec-feat-replay-001-full-pull-replay-r2`); the
   r2 spec merges first, then the plan, retargeted to r2. The experiment files Task 1 needs are on
   origin: `spike/fullpull-replay-experiment-2026-11-17` (`2ce5cd608`, with `SHA256SUMS`).
   Merging the implementation creates schema `replay` in production (`apply-schema-on-change`),
   so that merge needs the owner's yes.
5. Spec B's prerequisite `docs/` PR (the three reworded script paths) lands just before spec B's
   implementation PR is marked ready, not earlier: it names the script as retired.
6. #2062 (hit rates r2 build) belongs to the owner's main chat; the quarters build waits on it.

### 0.4 Waiting on the owner

1. **#2085, security:** the AlphaVantage key was written to Cloud Logging twice on 2026-10-22 by
   `fetch-av-options-realtime` (execution `-9x5d6`, a vendor 503: `requests` puts the full URL,
   `apikey` included, in its error text). The `_Default` bucket keeps 30 days, so the entries stay
   until about 2026-11-21. `fetch_month` in `gcp/fetchers/fetch_alphavantage_intraday.py` still logs
   that text on any 5xx or transport error. Recommended: rotate the key (owner only), then a spec to
   stop logging request exception text, with a guard test.
2. #1916 merges only after both: (a) the owner publishes solyra main (`60daa4b` or later) in
   Lovable, so the live site carries #351 (checked earlier on 2026-11-17: the live OptionsFlowPage
   chunk did not contain "Chain completeness"); (b) the owner's explicit yes for the production
   migration, because `apply-schema-migrations` runs on every merge to main. Then main is merged
   in, the sidecar regenerated, and it merges.
3. Spec C's Decision 6: lift the `fetchers` hold at its Close-out step 1 (recommended) or keep it
   until r2's Close-out step 1.

### 0.5 Do not run

Unchanged from 0b.3: no `./gcp/deploy.sh fetchers` from a main containing #2047 until spec C is
deployed; no 09:20 scheduler entries, backfill or history job without a merged spec the owner
names; no data change in place.

### 0.6 Issues opened today

#2061 (registry DOC-24 lines moved), #2064 (05-INFRASTRUCTURE job inventory), #2074 (the gamma
backfill SQL carries a snapshot forward with no age limit), #2075 (`GEX_nan_VEX_nan` regime label),
#2077 and #2083 (gaps for the replay and spec C plans), #2085 (above) and #2086 (`doc_inventory`
reads `replay.runs` as one table named `replay`).

### 0.7 Scheduled

- 2026-11-18 03:10Z: the first bar-flags nightly check, recorded on #2001.


## 0b. Update, 2026-11-17 16:30Z: review unblocked, sidecar queue landing

This section supersedes section 0c below (12:55Z) where they differ.

### 0.1 Landed since 12:55Z

- Merged: #2047 (no adjusted prices anywhere, plus the SPLITS request failure that could carry the
  API key in its reason: it now carries only the HTTP status or the exception class), #1985
  (catalyst upcoming refresh binds INTEGER columns as integers), #1670 (keyword-only
  `implied_move_invalid` guard), #2055 (this note), #2056 (hit rates r2 plan) and, from the
  owner's main chat, #2051 (hit rates r2 spec).
- Live checks from 12:55Z's list, all done: the 13:30Z brief ran on v5 with IWM's prior-close drop
  recorded; the premarket refresh wrote its as-read objects; the 09:20 ET late run applied.
- Open: #2066 marks the plans of #2047, #1985 and #1670 `done`. #1671 (zero retries on the three
  news jobs) is pushed as `affb3f284`, synced with main, sidecar identity-matched, docs audit 313
  against 313; it waits for Codex's code review of that head and CI, then its done_when 5 is ticked
  and it merges. It is the last sidecar PR in the queue.
- Issues opened: #2061 (MODEL-REGISTRY DOC-24 points at moved lines; a feature branch may edit only
  the registry rows its spec names, so it is fixed on its own branch) and #2064 (05-INFRASTRUCTURE.md
  still shows the news jobs at retries 1; a `docs/` fix after #1671 merges).

### 0.2 Owner direction, 2026-11-17 afternoon

- While Codex was out of credits, Claude reviewed in its place: #2047, #1985, #1916, #1670 and
  #1671. None found anything at or above the merge threshold. The owner then reset Codex, so it can
  be tagged with `@codex review` again; a push to a PR open for review also triggers it.
- #2050 merged without a Codex review of its last push, by the owner's call.

### 0.3 Do not run

- `./gcp/deploy.sh fetchers` from any main that contains #2047 (main does now) before spec C is
  deployed: #2047 gives `compute-earnings-reactions` one SPLITS call per ticker with a 30 s timeout
  and no early stop, so a transport brownout reaches the job's 1,800 s timeout at about 60 tickers
  and the end-of-run upsert loses every row. Spec C raises that timeout to at least 16,800 s (#2060,
  with three fix options). The other deploy targets are unaffected.
- No 09:20 scheduler entries, backfill or history job unless a merged spec covers it and the owner
  names it. No data change in place anywhere (0c.2).

### 0.4 Waiting on the owner

1. #1916: may its one remaining push also carry the gamma staleness limit (`merge_asof` tolerance of
   about 6 days, plus a test with a gap of several weeks)? Recommended yes. Its merge is also held
   until solyra ships the Profiles-tab null fix. Merged with main locally in `/tmp/conflict-1916`.
2. #2054 (FEAT-REPLAY-001 full-pull replay): ten decisions before it can be approved. A second-round
   fix commit is local (`856c3d3c5`), to push with the approval.
3. #2053 (quarter targets r3, the re-cut of #2052, Codex clean on `b65dae82f`): approval. The
   quarters build (`/tmp/build-quarters`, 13 of 15 tasks, nothing pushed) is re-planned against r3
   and opened only after #2053 merges. Hit rates r2 is being built in the main chat (#2062, draft).
4. Older: #1520, #1700 and #1430 questions; whether to re-cut #1914 and #1860.

### 0.5 Scheduled

- 2026-11-18 03:10Z: the first bar-flags nightly check, recorded on #2001.


## 0c. Update, 2026-11-17 12:55Z: deployed, replay redirected, review blocked

This section supersedes section 0d (05:20Z) and sections 1 to 7 where they differ.

### 0.1 Landed and deployed since 05:20Z

- Merged: #2043 (refuse an unknown rule version), #2046 (prior-close prints, rule v5), #2044
  (premarket reads as read), #2045 and #2048 (records for the no-adjusted change), #2036, #2039 and
  #2041 (plans and this handoff).
- Deployed with the owner's approval ("Deploy and replay anything waiting"), from main 862c5e2ea,
  one chain stopping at the first failure, each exit 0: playbook-resolver 11:44Z, monitor 11:57Z,
  insights 12:09Z, premarket 12:20Z (brief image live 12:32Z), fetchers 12:32Z to 12:48Z. Every
  reader knew v5 before the brief that writes it. The API took both through its own trigger (build
  eebd3b13 of f3b2344c4, revision 00085, serving since 09:54:59Z). Digests before and after are on
  #2043, #2046 and #2044. Not deployed: `backfill-ticker`, an on-demand writer outside these targets
  (#2046).
- The brief spec's 2026-11-16 replay with no write ran on the new image (execution
  `premarket-brief-mdhf8`): v5 gives SPY 752.90 / 747.96, QQQ 675.49 / 668.33, IWM 276.97 / 275.74;
  RVOL 0.80 / 0.83 / 0.73; TF bias -0.75; before and after reads identical. Recorded on #2010.

### 0.2 Owner decisions, 2026-11-17

- No data changes in place anywhere. The one-time overwrite of the 2026-11-16 brief rows (#2046
  close-out step 2) is dropped. As written it could not recompute from bars and would have stamped
  v5 on the stored 754.3772.
- Instead: a full-pull replay into a separate store. Draft spec #2054 (FEAT-REPLAY-001), ten
  decisions for the owner. The code cannot do it today: every replay path that writes, writes live
  rows. Local experiment, Nov 9 to 16: a fresh Alpha Vantage pull equals the stored bars exactly;
  the 08:20 read the brief used is not reproducible from any pull in 11 of 12 ticker-sessions (the
  vendor revised the early bars), so an as-live morning replay needs the as-read objects (#2044,
  from today).
- Found and checked: the canonical 2026-11-10 brief rows are `run_kind` replay (a replay_refresh
  run at 22:30:46Z that day replaced the published rows; the originals are only in
  `premarket_analysis_history`), and run `fetch-market-data-686d7` recomputed 447 stored premarket
  rows on 2026-11-15 06:02Z (sessions 2026-04-14 to 11-13).
- #2050 (52 merged plans to `done`) merges without a Codex review of its last push, by the owner's
  call. Two verifier plans stay `ready`: the verifier's suite copies one as its template.

### 0.3 Blocked: Codex usage limit

Codex reviews fail with "reached your Codex usage limits" since about 12:03Z (#2047, #2050, #2054).
Until the owner adds credits:
- #2047 (no adjusted prices) is ready, CI green on 62b49fd91, all 15 done_when items ticked, and
  waits for its first Codex review. It holds the sidecar, so it lands before the others.
- #1985, #1916, #1670 and #1671 are merged with main locally (`/tmp/conflict-<n>`), not pushed: each
  needs its site note rebound and the sidecar regenerated at push time, and its one allowed Codex
  round would be lost to the limit. #1916 must first merge its 3 remote commits from 06:03Z.
  #1985 and #1670 both edit the CATALYSTS-04 note: the second to land combines them.
- ATR quarter targets: built locally (`/tmp/build-quarters`, 13 of 15 tasks, nothing pushed). Held:
  the owner's main chat is revising the quarters spec as r3 (#2052) and hit rates as r2 (#2051);
  the build PR opens only after the owner decides r3.

### 0.4 Still to check today

- 13:30Z: the first live brief on v5 (`confirmed.prior_close_prints` in `pre_filter_params`, #2046
  step 3); 13:50Z check-in records it.
- The premarket refresh's as-read objects under `premarket-as-read/v1/<date>/` (#2044).
- 14:40Z: the first 09:20 ET late run (#2020). 2026-11-18 03:10Z: the first bar-flags nightly
  (#2001).

## 0d. Update, 2026-11-17 05:20Z: what landed, and the order from here

Sections 1 to 7 below were written at 01:50Z. This section supersedes them where they differ. The
order below was read from each spec's own order section on main (not from memory) and confirmed by
the owner on 2026-11-17.

### 0.1 Landed and deployed

- #2010 (brief, rule v4) merged as 6243496db. #2020 (09:20 ET late refresh and brief) merged as
  94e902fc2. Deployed with the owner's approval from main e5bd59eba, in this order, each exit 0:
  playbook-resolver, monitor, insights, premarket, market-data, schedulers (03:40Z to 04:41Z). Job
  digests before and after are on #2010; the two 09:20 schedulers, read back, are on #2020. Not yet
  verified: the first live v4 brief (08:30 ET) and the first late run (09:20 ET); session check-ins
  are set for 13:50Z and 14:40Z.
- #2001 (bad-print flags) merged as a92a93692 after a schema pin fix (the schema test #2010 added
  pinned the pre-#2001 schema). Its close-out is the owner's yes, given: confirm the schema apply,
  deploy fetchers, the history dry run, then report to the owner before any committed history write.
- Specs merged: #2025 (unknown rule version), #2026 (premarket reads as read), #2009 (conviction).
  Plans merged: #2032 (no adjusted prices), #2033 (SPY, QQQ and IWM only), #2034 (admin editor).

### 0.2 The level rule chain, in this order

1. Refuse a rule version the reader does not know. Plan PR #2039. Build, merge, then deploy every
   reader of a stored basis (resolver, API, signal monitor, insight pipeline, brief). Its spec
   (Design 5): this deploy comes before any writer of v5.
2. Prior-close prints (rule v5). Built on `feature/feat-playbook-001-prior-close-prints`, not yet
   pushed. Its PR stays a draft until step 1 has merged; its brief is deployed only after step 1 is
   deployed; then the one-time replay of 2026-11-16, on the owner's yes.
3. ATR quarter targets, entry plus T1 to T4 (rule v6). Its plan refuses to start until v5 is on
   main. The owner chose on 2026-11-17 that this goes before the insight work.
4. Insight one plan one voice. r2 spec #2038 (figures from the brief row's own plan, and the
   owner's 2026-11-16 bare-number decision written into D6) is held as a draft: re-check its
   examples against four-target briefs first. Then its build (the r1 branch's four local commits
   carry over by merge, per the r2 plan), then conviction (plan #2037, held as a draft).
5. After quarters (owner, 2026-11-17): target hit rates (plan on main, not built) and signals carry
   their plan r2 with its history attach (specs approved, no plans). Each is written for T1 to T3
   and is re-checked against T1 to T4, with any change brought to the owner, before it is built.

### 0.3 The data chain

- No adjusted prices: building now (not pushed). Its branch was cut before #2001 merged; both edit
  `gcp/fetchers/fetch_alphavantage_intraday.py`, so the main merge must keep #2001's flags. Its
  Task 1 needs a records PR first (two retired scripts' citations in `docs/product/`). It can merge,
  but its deploy waits on the SPY, QQQ and IWM only spec's companion specs B (drop
  `adjusted_close`) and C (retire the weekday earnings schedulers, set the reaction job's timeout),
  which are not written yet.
- Then SPY, QQQ and IWM only, then the admin watchlist editor (its order section also names #1937).
- Premarket reads as read: plan PR #2036 (fixed for the columnless empty fetch Codex found); build
  after it merges.

### 0.4 Older open PRs (owner, 2026-11-17)

- #1985, #1916, #1886 (after its spec #2029), #1670, #1671: one extra push and one extra Codex round
  each, only to clear conflicts with main; they land one at a time because each carries the site
  snapshot.
- #1430, #1478, #1520, #1700, #1831, #1860, #1914: close the ones replaced or superseded; for the
  ones stuck on the review cap, first establish whether the change is still needed.
- #2022 (job count) had a main merge pushed; #1581 marked ready. Draft specs #1645, #1828, #1965,
  #2029, #2035 and #1528 wait on the owner, who gets a short summary of each.
- Records to fix: the plans for the superseded three-targets spec and for watched-tickers deploy r2
  (#1963 closed unmerged) still read `status: ready`.

## 1. The goal and the owner's standing rules

The owner (TeneikaAskew) wants the SPY, QQQ and IWM data clean and the brief correct, and the work
finished properly, with no open items left behind.

Rules the owner set for this work. They are not optional:

- Production is read-only unless the owner approves a write in chat. Database reads go through
  `./scripts/db_query_cr.sh` without `--commit`. Never put a pipe or caret character in SQL sent
  through it. Prefix `gcloud` and that script with `env -u CLOUDSDK_AUTH_ACCESS_TOKEN`.
- No trading costs anywhere. Scope is SPY, QQQ and IWM.
- No AI attribution in commits. No em or en dashes in specs, plans, code or commits.
- Never rewrite pushed history. Merge main into a branch; do not rebase or amend pushed commits.
- Review findings are fixed on the PR they were raised on. A security finding's thread stays open
  until the owner decides.
- On each PR, post `First Codex code review: Completed on <sha>, N findings.` and the matching
  security line when each row first reads Completed.
- Specs and plans: mark ready and enable auto-merge (owner, 2026-11-16: "Mark specs ready if they
  are ready and resolve any conflicts. Keep the work moving. Auto merge.").
- Never enable auto-merge on a PR that changes `gcp/schema.sql`. Merging that file applies it to
  production (`gcp/cloudbuild/apply-schema-cloudbuild.yaml`). Those merges need the owner's yes.
- Deploys, scheduler changes, policy rows, recomputes and overwrites are the owner's steps, each on
  the owner's yes at the time.

## 2. Every open PR and what it waits on

**Resolved 2026-11-17 about 01:45Z (owner made the repository public): GitHub Actions had stopped starting jobs from 00:51Z.** The refused runs on #2010, #2001, #2023 and #2025 were re-run once at 01:49Z and started. The record of the outage follows. Every check on #2025's push
855227c1c ended in two seconds with no step run; the annotation reads "The job was not started because
recent account payments have failed or your spending limit needs to be increased. Please check the
'Billing & plans' section in your settings." Jobs already running then finished. Only the owner can fix
it (billing). Until then: no new CI on any PR, so hold pushes that would turn a green PR red, and the
manual workflows (`deploy-staging.yml` is manual-only) cannot run. The routine staging API deploy is
not an Actions job: the Cloud Build trigger `deploy-solyra-api-staging` fires on a push to main touching
`platform/`, `lib/`, `requirements.txt` or `gcp/database.py`
(`gcp/cloudbuild/deploy-solyra-api-staging-cloudbuild.yaml:1-8`), so a merge such as #2010 (which
changes `lib/`) still deploys the API to staging during the outage. Whether a given Cloud Build run
succeeded was not read. After billing is fixed, re-run #2025's and #2023's checks.

**Separate CI noise:** three wall-clock tests failed on PRs that do not touch them (issue #2030); each
was explained on its PR and re-run once.

| PR | What | State | Next action |
|---|---|---|---|
| #2010 | Brief build (FEAT-PLAYBOOK-001) | Ready, auto-merge on. Main (af5c605c4) merged in 2026-11-17 to clear #2020's snapshot conflict; head a30f684bf (Last reviewed 2026-11-17, note re-bound, snapshot regenerated, verify identity-matched); body updated. Codex reviewed a30f684bf, nothing new; the earlier P2 is tracked in #2024. CI re-run at 01:49Z after the Actions outage. | Wait for CI and the merge (the Cloud Build staging deploy follows on its own since it changes `lib/`). Then the owner's steps in the body. See 3.1. |
| #2001 | Bad-print flags build (FEAT-DATA-001) | Ready, auto-merge OFF on purpose. Main merged in 2026-11-17 (head 6cd182c3a, snapshot regenerated, verify identity-matched); body updated. Codex reviewed 6cd182c3a, no findings. CI re-run at 01:49Z after the Actions outage. | When CI is green: waits only on the owner's "merge 2001" (it changes `gcp/schema.sql`). See 3.2. |
| #2020 | 09:20 schedule build (FEAT-DEPLOY-001) | Merged 2026-11-17 00:24Z; plan set `status: done` on this branch. Nothing runs at 09:20 until deployed. | The owner's three deploys, each on the owner's yes, as the PR body lists. Then check the first 09:20 run. See 3.3. |
| #2019 | Targets spec r2 (FEAT-STRAT-001) | Merged (f8f6c6996). | Done. |
| #2018 | Targets plan | Merged 2026-11-17 00:55Z, bound to r2. | Done. The build waits on 3.1 and 3.5 being on main. See 3.4. |
| #2021 | Prior-close spec r2 (FEAT-PLAYBOOK-001) | Merged 2026-11-17 00:14Z. | Done. Next: the prior-close plan PR. See 3.5. |
| #2028 | Prior-close plan (FEAT-PLAYBOOK-001) | Merged 2026-11-17 01:01Z, bound to r2. | Done. Build after #2010 is on main. See 3.5. |
| #2009 | Conviction spec (FEAT-INSIGHT-001) | Draft, head 2801e3f45: main merged in, and the measurement's outcome named as the first-target surrogate `cross-fill-t1-v1`, never plan performance (no decision or done_when outcome moved). | Needs the owner's word on one decision. Decision 1's line still says "R earned by the brief's own plan"; rewording it needs the owner. See 3.6. |
| #2025 | Unknown rule version spec (FEAT-STRAT-001) | Draft. A reviewer asked for recovery tests through the resolver's scheduled run; added as U7b in 855227c1c (refusal leaves the row unstamped and exits non-zero; a compatible image resolves it without force; lookback boundary; explicit-date recovery after age-out; rows stamped by an older reader need explicit date plus force as an owner-approved repair). U4 and U7 now say zero write statements. CI on 855227c1c never started (billing, below). | Re-run its checks once Actions runs again. Needs the owner's approval and six decisions. Build and deploy before the first v5 writer. |
| #2026 | Premarket reads as read spec (FEAT-DATA-001) | Draft, opened 2026-11-17. `fetch-premarket-refresh` keeps the bars it read, one gzip object a ticker a run in the existing bucket, plus a compare tool; R1 to R9. | Needs the owner's approval and seven decisions (in the PR body). Build after #2010 merges. |

Merged today, for reference: #1990, #1992, #1993, #1994, #1995, #1998, #1999 (specs); #2002, #2003,
#2004 (plans); #2013 (targets spec r1, now superseded by r2 once #2019 merges); #2016 (prior-close
spec r1, superseded once #2021 merges); #2017 (schedule plan); #2011 (another lane: the 16 MiB
verifier ceiling).

## 3. Each piece of work, in the order it should land

### 3.1 Brief build, PR #2010

Branch `feature/feat-playbook-001-brief-says-what-the-data-says`. Plan
`docs/superpowers/plans/2026-11-16-feat-playbook-001-brief-says-what-the-data-says.md`, 13 tasks.

Task 13 (close) done and pushed 2026-11-17: main merged in (`4c49671aa`, no conflict), catalog
record and traceability (`0b0d15ef2`), DASHBOARD-01 site note (`26eea7a21`), snapshot regenerated
(`1d92570d2`, verify printed `identity-matched`), docs audit equal to main's, `spec_gate.py --pr
origin/main` ok locally with the final body. The body (63,798 characters, under GitHub's 65,536
limit) lives on the PR; its draft was the session scratch file `pr2010_body.md`. Three ticks rest on
a stated reading: B2 (a raising gamma read does not propagate today and the code keeps that), B7b
(ticked on its second half, `lib/bar_prints.py` not on the merge base) and B8 (SPY raw high
754.3772, the item writes 754.377). Any further commit dated 2026-11-17 makes the gate want Last
reviewed 2026-11-17 in the catalog record.

After it merges, the owner's steps: deploy with readers of the rule version before or with the brief
job; then the one-time replay of 2026-11-16. The owner approved overwriting that day's row once,
after the fixed code is deployed. Do the prior-close build (3.5) first so the replay is right for
QQQ.

Known and stated limit: this build fixes IWM's one-share 278.92 print. It does not fix QQQ and SPY,
whose premarket high stays at or near the prior close. That is 3.5.

### 3.2 Bad-print flags, PR #2001

Branch `feature/feat-data-001-bar-misprint-flags`. All 14 tasks done. The site-note verification
passes now that main has the 16 MiB ceiling. The PR body is complete except three boxes that wait on
CI (the two real-Postgres test files and the whole suite on the head) and the last box.

Done 2026-11-17 00:05Z: boxes ticked with the run links, marked ready, auto-merge left off. Do NOT
enable auto-merge. Ask the owner for the merge. After the merge the owner's steps are in the PR body
(apply schema, deploy fetchers, the history dry run, the committed history).

An open difference, recorded on the PR and not explained: the shipped rule gives 16,439 flags over
the stored history against the prototype's 16,441. The likely cause is the last stored bar of SPY
and IWM, which the rule does not judge (it needs two bars after a bar).

### 3.3 The 09:20 run, PR #2020

The owner asked where the 09:20 update is. Read from the project on 2026-11-16: the design was
approved (#1929) and the brief's late slot is on main (#1961), but the two scheduler entries were
never wired, so nothing runs at 09:20. Only `premarket-refresh-daily` (08:20) and
`premarket-brief-daily` (08:30) exist.

Plan `docs/superpowers/plans/2026-11-16-feat-deploy-001-premarket-late-run.md`, 5 tasks. Tasks 1 to
3 are pushed. Tasks 4 and 5 are the site note and the close. The spec lists a report-only canvas, so
the PR body must carry the line the gate names (`Canvas check pending (report-only): <url>`).

After it merges, the owner runs three deploys in order (`premarket`, `market-data`, `schedulers`).
Creating the entries is a production change. Expected arrival of the late brief: about 09:22 to
09:23 ET (the refresh takes about 65 s and the brief 55 to 80 s), inside the 09:20 to 09:25 the
owner asked for.

### 3.4 Targets: quarters at ATR marks

Owner's decision, final: targets at 25, 50, 75 and 100 percent of ATR(14) from the entry trigger,
four sales of a quarter each, levels printed as waypoints between the targets. Entry trigger and
stop unchanged.

The owner chose this knowing the experiment's result. Over 3,463 trades from 2022-01-03 to
2026-11-10 with no costs: today's level plan +176.7 R, quarters +152.5 R, difference -24.3 with a
90 percent range of -71.8 to +21.8. Quarters reached its first target on 52.3 percent of trades
against 22.2 percent, and was fully stopped on 34.7 percent against 41.7 percent. No blended variant
did better than plain quarters. The outputs are on the pushed branch `spike/atr-quarter-targets`
under `docs/superpowers/spikes/2026-11-16-atr-quarter-targets/`.

Sequence:

1. #2019 (spec r2) merged as f8f6c6996.
2. Done 2026-11-17: #2018's plan re-pointed at r2 (cd7bdf779), threads resolved, auto-merge on.
3. Build on `feature/feat-strat-001-atr-quarter-targets`, 15 tasks, only after 3.1 and 3.5 are on
   main (the plan's first task checks this). The marks rule takes version `feat-strat-001.v6`.
4. The build PR changes `gcp/schema.sql`. Never auto-merge it. Its merge changes no target: the
   marks row is seeded empty. The switch to quarters is two later-dated rows through their own small
   PR, on the owner's yes.

The earlier plan `docs/superpowers/plans/2026-11-16-feat-strat-001-plan-always-three-targets-full-ladder.md`
stays on main as `status: ready`. The gate refuses every edit of it and refuses code against it,
because its spec is superseded. Leave it.

### 3.5 Prior-close prints

Found on 2026-11-16: premarket bars carry the prior session's close as their open or close while the
market trades elsewhere. Over 2,650 sessions a ticker it is rare before 2023 and the norm now (in
2026, 52 percent of SPY sessions, 65 percent of QQQ and 66 percent of IWM have at least one). The
rule: a price within 5 cents of the prior close is not an extreme candidate when the bar's other
prices are all more than 0.25 percent away. It always takes rule version `feat-strat-001.v5`.

Sequence:

1. #2021 (spec r2) merges.
2. Done 2026-11-17: the plan is bound to r2 (2a077ff85, checked against PC1 (ii), PC1b, PC2, PC4
   and the deploy order) and is PR #2028, ready, auto-merge on.
3. Build on `feature/feat-playbook-001-prior-close-prints` after #2010 is on main.
4. Deploy order: anything that reads the rule version deploys before or with the brief job. Code
   that knows only v3 and v4 rebuilds a v5 row under the v2 rule, silently.

### 3.6 Conviction, PR #2009

The spec makes "high conviction" reachable (today 0 of 387 reports in 180 days are high). The owner
decided on 2026-11-16 that the under-1.5R check reads the average of the plan's targets, and agreed
with the spec's recommendations. It is still a draft because one decision has no recommendation:
what to do with the two stop-distance warnings (N1 and C1). The table that decides it comes from a
measurement the spec's own build runs first.

Ask the owner one question: may that decision stand as "chosen inside the build, on the
measurement"? On yes: set `status: approved`, mark ready, enable auto-merge. Its build comes after
the insight build (3.7).

### 3.7 Not started

- Insight build: plan merged (#2003,
  `docs/superpowers/plans/2026-11-16-feat-insight-001-insight-one-plan-one-voice.md`, 12 tasks). The
  branch `feature/feat-insight-001-insight-one-plan-one-voice` is pushed and holds one commit
  (36a91999c) recording the owner's decision to drop the bare "999" clause. No PR yet.
- Plans not written: no adjusted prices (spec #1990), SPY, QQQ and IWM only (spec #1977 line), the
  admin watchlist editor (spec #1999).
- The three other approved FEAT-STRAT-001 specs that describe the level rule (thirds, ATR levels as
  display only, gap edges): the owner said to update them after the experiments and the target
  build are final.

## 4. Things found today that are not yet in any spec

1. **The vendor revises the day's bars after the close.** The owner asked for an issue (opened
   2026-11-17 as issue #2027, with a Webull comparison; its data is on the pushed branch
   `spike/premarket-sources-2026-11-16`) and said saving the bars each premarket run reads is likely
   needed. The draft spec for that is PR #2026 (not approved). #2027's main finding: the 08:20 brief
   read the in-session bars (it reproduces the brief's recorded IWM volume 32,653 and VWAP exactly),
   the stored bars are a later revision (the QQQ revision appeared between about 14:55 and 17:05 ET),
   and Webull matches the in-session read, not the revised one.
   Details as first found: Compared bar by bar on 2026-11-16, a read
   at about 15:00 ET against the stored bars: 322 of 327 SPY premarket bars differ in a price or the
   volume, 330 of 330 QQQ, 183 of 199 IWM. Volumes during the session are several times smaller. So
   the 08:20 brief reads thinner data than anything stored, every measurement made today describes
   the revised bars, and a replay cannot reproduce a morning. One day's evidence. Recommended next:
   save the bars exactly as the 08:20 and 09:20 runs read them, then re-check the 100 share thin-bar
   line and the prior-close numbers against a few weeks of saved reads. The owner has not yet said
   yes to this.
2. **An unknown newer rule version is rebuilt under an old rule with no error** (draft spec PR
   #2025, not approved) (3.5, step 4). A
   guard that refuses, or marks unavailable, a version newer than the code knows would make deploy
   order safe by construction. Recommended as its own small item. The owner has not yet said yes.
3. **One-bar junk prints not near the prior close** (QQQ 2026-11-16 08:35, high 680.40 with the
   market at 670.84) set the nightly-stored high under every current rule. That is what the
   bad-print flags (#2001) are for, once something reads them. No consumer spec exists yet.
4. **GitHub Actions policy**: issue #2008 holds the steps only the owner can do in repo settings.
5. **The brief's from-bars dry run reads the daily row's filter record** instead of the copy frozen
   in the brief (Codex P2 on #2010, below the merge threshold). Issue #2024 holds the fix and its
   test; no effect on the 2026-11-16 replay, whose two records agree.

## 5. Lessons from today that save a review round

- Run the test values before a spec goes up. Two approved specs needed an r2 the same day because
  their test cases were written from reading, not from running.
- An approved spec is never edited in place and a plan binds one spec. A contract item that cannot be
  met means a superseding spec first, then the plan.
- Every commit that moves lines in `gcp/`, `lib/` or `scripts/` must re-run the inventory render
  (`scripts/maintenance/doc_inventory.py`) and keep
  `tests/scripts/test_check_generated_docs.py` and `tests/meta/test_model_registry_consistency.py`
  green. `docs/models/MODEL-BRIEF-001.md` cites line numbers in `gcp/premarket_brief.py`.
- `.gitignore` ignores `*.csv`: fixtures need `git add -f`, and a clean clone is the only proof.
- CI's test job checks out one commit with no `origin/main`. No test may read it.
- A PR body's Capacity lines must each start with a number. Every `done_when` item is its own box
  line starting with the item's exact text; generate them by script from the spec.
- `tests/lib/test_movement_statement.py` fails alone on a missing `lightgbm` locally. Run it with
  the research set or leave it to CI.
- The local `spec_gate.py --commit` refuses a second edit of an approved spec or a ready plan on its
  own docs branch; `--pr origin/main` is what CI runs and what gates the merge.
- Merging main into a build branch after its close-out makes the site-source snapshot stale
  ("historical record does not equal complete current MAIN source/body"). Re-run produce, commit, and
  verify with `--max-input-bytes 16777216`. Expect this whenever several PRs land close together.
- The nightly intraday job needs the scheduler's arguments (`--symbol=ALL --force`). Without them it
  skips every ticker.

## 6. Where the work that has no PR yet is

Pushed to origin, with no PR open:

  Eight tasks: preconditions; the constants, the rule and its record; the calibrated filter on and
  through `premarket_snapshot`; the three writers' rows; the 2026-11-16 session; rule version v5;
  the measurement and the whole suite; the close. Its `spec:` still names r1 and must be re-pointed
  at the r2 file before a PR is opened (3.5, step 2).
- Branch `feature/feat-insight-001-insight-one-plan-one-voice`, commit 36a91999c: one plan commit.
- Branch `spike/premarket-sources-2026-11-16`: issue #2027's three-source data and compare script.
- Branch `spike/atr-quarter-targets`: the experiment harness, its reports and result files, and the
  prior-close measurement's scripts and report. A spike branch never becomes a PR.

Only on the session machine, lost if it is reclaimed:

- `/tmp/build-brief`, `/tmp/build-late-run`: both close-outs are pushed (2026-11-17); anything
  committed later and not pushed would be here. Check `git log origin/<branch>..HEAD` in each. If the directories
  are gone, redo the close task from the plan; nothing else is lost.
- The session's scratch directory held the PR body drafts (`pr2010_body.md`, `pr2020_body.md`,
  `pr2010_b11_evidence.md`). If they are gone, regenerate them from the spec's `done_when` list and
  the test runs.

## 7. What "done" looks like

In this order: #2010 merged and deployed; the prior-close build merged and deployed; the 2026-11-16
replay run once and checked for all three tickers; #2001 merged, schema applied, history run; #2020
merged and the two 09:20 entries created; the targets build merged, the experiment re-run on the
built code, and the switch rows applied on the owner's yes; the insight and conviction builds; then
the three plans not yet written. Each production step is the owner's, on the owner's yes.
