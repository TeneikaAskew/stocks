---
feat_id: FEAT-CATALYST-001
req_ids: [REQ-DATA-001, REQ-DATA-002]
issues: [2241]
canvases: []
done_when:
  - "tests/gcp/test_fetch_economic_events.py holds a test that feeds the FRED parser the eleven listed release names next to 'Debt to Gross Domestic Product Ratios', 'Research Consumer Price Index', 'Gross Domestic Product by State', 'State Unemployment Insurance Weekly Claims Report', 'Chicago Fed Advance Retail Trade Summary' and 'FOMC Press Release', and asserts that only the eleven are kept, each with the importance and Eastern release time in this spec's table. The same test fails on the merge base."
  - "A test runs the history mode over a three-month range with stubbed HTTP and asserts exactly three FRED requests and one Federal Reserve list request, include_release_dates_with_no_data=false on each FRED request, no weekend row, and one write call."
  - "A test asserts that a FRED request failure, a Federal Reserve list failure, a list that parses to no FOMC statement in a year the range covers, and a range that ends on or after the market's current date each end the history mode with a non-zero exit and no write call."
  - "A test gives the history mode a stubbed set of existing (event_date, event_name) keys and asserts those keys are absent from the written frame, so a ForexFactory row's forecast and previous values are never replaced."
  - "A test parses a committed sample of the Federal Reserve list and asserts the 2025 statement days are 2025-01-29, 03-19, 05-07, 06-18, 07-30, 09-17, 10-29 and 12-10 at 14:00, and that 2020 has ten statements with the times 10:00, 17:00 and 08:00 on 2020-03-03, 03-15 and 03-23."
  - "The daily mode's ForexFactory path and every reader of economic_events are unchanged: git diff against the merge base shows no change outside gcp/fetchers/fetch_economic_events.py, its test file, the sample fixture, the plan, and this capability's own catalog and traceability records."
  - "The PR body's Capacity section carries the measured Volume, Velocity, Wall-clock and cost from this spec, and the runbook in the PR names the owner-approved data step as a separate step that the merge does not perform."
status: draft
supersedes: null
---

# The economic calendar's history comes from its sources, and FRED releases are matched by exact name

## Problem

Issue #2241 holds the measurements, all read on 2026-12-13.

1. **History.** 2,652 of the 3,180 rows in `economic_events` were loaded once, on 2026-04-12, from `data/economic_events/market_events.json`, a file whose generator was retired in #211. Their names are upper snake case (`FOMC`, `OTHER`, `GDP`). In 2024 `FOMC` (high) sits on 366 of 366 calendar days and in 2025 on 349, weekends included; `GDP` (high) sits on 108 and 87 days; 2023 has no rows; 21 of the 2,652 have a time. The loader is gone from main, so nothing corrects them.
2. **Live FRED classification.** `fetch_fred_releases` keeps a release when a keyword is a substring of its name. `'Gross Domestic Product'` therefore keeps `Debt to Gross Domestic Product Ratios` and `Gross Domestic Product by County` as high impact, and `'Consumer Price Index'` keeps `Research Consumer Price Index`. 92 such rows are in the table today. Over FRED's release dates from 2017-01-01 to 2026-12-12 the same rules keep 330 high rows that are not one of the five headline releases, next to 620 that are.

Readers that take these rows as true: the magnitude engine's event features (`gcp/research/magnitude_engine/mag_dataset.py`, every `importance = 'high'` row in range), `scripts/check_event_window_concentration.py`, the catalyst label on each signal alert (`lib/strategies/catalyst_proximity.py`, by substring of `event_name`, live and replay), and `/api/catalysts` for past ranges.

## Non-goals

- No change to any reader, to the ForexFactory path, to the table's schema or to the job's schedule.
- No new column for the row's source. The table has none today; adding one is its own change.
- No Fed speech history. The legacy `FED_SPEECH` and `FED_CHAIR_SPEECH` rows have no times and no living source; they are removed with the rest and not replaced.
- No retraining or re-scoring of any model. Whether a stored magnitude model used the event features over 2024 to 2025 is not checked here (the deployed `magnitude-recal` job runs `--phase=phase0`); #2241 records that.
- No change to how the daily FRED path reports a failed request (it logs and stops paging today). That behaviour is marked with the audit comment and left for its own change.
- No removal of rows by the merge. The data step below is run once by hand after the owner approves it.

## Approaches considered

- **Delete the legacy rows and leave history empty.** Honest, but 2017 to April 2026 would then hold no calendar at all, and the two history readers would see no event days.
- **Commit a hand-made list of dates.** Reviewable, but it is a second copy of what the sources already publish and it goes stale.
- **Rebuild history from the sources the daily job already trusts, by exact name (chosen).** FRED returns actual past publication dates, and the Federal Reserve's own press release list gives every FOMC statement with its time. Both were read on 2026-12-13 and checked against known days.

## Design

All code is in `gcp/fetchers/fetch_economic_events.py`.

### One table of FRED releases, matched by exact name

`FRED_RELEASES` replaces the `IMPACT_KEYWORDS` substring lists and the name blacklist inside `fetch_fred_releases`. A release is kept only when its `release_name` equals a key. These are the eleven names the daily job already writes that are the headline release itself.

| FRED release name | importance | Eastern time |
|---|---|---|
| Consumer Price Index | high | 08:30 |
| Employment Situation | high | 08:30 |
| Gross Domestic Product | high | 08:30 |
| Personal Income and Outlays | high | 08:30 |
| Producer Price Index | high | 08:30 |
| Advance Monthly Sales for Retail and Food Services | medium | 08:30 |
| Unemployment Insurance Weekly Claims Report | medium | 08:30 |
| New Residential Construction | medium | 08:30 |
| Advance Economic Indicators | medium | 08:30 |
| G.17 Industrial Production and Capacity Utilization | medium | 09:15 |
| Existing Home Sales | medium | 10:00 |

The daily path keeps its request (`include_release_dates_with_no_data=true`, today forward) and its weekend filter. `lookup_canonical_release_time` stays for other callers. A release name FRED renames later simply stops matching; the history test's fixture and the daily log line `FRED: N high/medium-impact events after filtering` are where that shows.

`FOMC Press Release` is not in the table. FRED lists it on every day (3,169 rows since 2017), which is where the legacy `FOMC` rows came from.

### History mode

`python -m gcp.fetchers.fetch_economic_events --history-start YYYY-MM-DD --history-end YYYY-MM-DD`

- Both flags are required together. `--history-end` must be before `market_today()`; otherwise the run exits non-zero and writes nothing. The daily mode ignores neither flag silently: giving one without the other is an argument error.
- **FRED.** One request per calendar month of the range (paged at 1,000, which no month since 2017 reached), with `include_release_dates_with_no_data=false` so only actual publications return. Rows are kept by the table above, country `US`.
- **FOMC.** One request for `https://www.federalreserve.gov/json/ne-press.json`. A row whose title is exactly `Federal Reserve issues FOMC statement` becomes `FOMC Statement`, importance high, with the date and Eastern time the list gives. A row whose title starts `Minutes of the Federal Open Market Committee` becomes `FOMC Meeting Minutes`, importance high. Both names and the country `USD` are the ones the ForexFactory path writes for the same events, so one event has one name before and after April 2026.
- **Failures are loud (Rule 3.7, EXTERNAL).** Any failed request, a list that will not parse, or a covered year with no FOMC statement ends the run non-zero before any write. The whole range is built in memory first (about 2,000 rows), then written once, so a failed run leaves the table as it was.
- **Existing rows win.** Before writing, the mode reads the `(event_date, event_name)` keys already present in the range with one query and drops them from its frame. A ForexFactory row with forecast and previous values is never replaced by a row without them, and a second run of the same range writes nothing new.
- Progress is logged per month (`history month=2025-09 fred_rows=18`) and once for the Federal Reserve list.

### The data step (run once, by hand, after the owner approves it)

1. **Archive.** Export every row the next two statements would remove to `gs://adept-mountain-474619-d4-trading-data/migrations/economic-events-legacy-2026-12/` as CSV.
2. **Remove the legacy load:** rows where `event_name ~ '^[A-Z_]+$'`. Measured 2026-12-13: 2,652 rows, all inserted 2026-04-12, none on any other day.
3. **Remove mislabelled live FRED rows:** rows where `country = 'US'`, the name is not upper snake case and is not one of the eleven. Measured: 92 rows (80 inserted since 2026-04-13, 12 on 2026-04-12).
4. **Fill.** Run the history mode from 2017-01-01 to the day before the run.
5. **Verify.** No upper-snake-case name remains; `FOMC Statement` has 8 days in each year from 2017 to 2025 and 10 in 2020; the share of calendar days with a high row is between 15% and 25% in every year from 2017 to 2025 (expected from the sources: 18.4% to 21.4%; today 2024 reads 100%); 2023 has rows; ForexFactory rows from 2026-04-14 on are byte-identical to the archive taken before step 2.

Each count is measured again immediately before its statement, and a count that differs from this spec stops the step.

### Capacity

- **Volume.** 1,717 FRED rows for 2017-01-01 to 2026-12-11 (620 high), 82 statements and 79 minutes: about 1,880 rows of under 200 bytes.
- **Velocity.** 120 FRED requests (one per month), 1 Federal Reserve request, 1 key read and 1 batched upsert.
- **Wall-clock.** Measured from the sandbox on 2026-12-13: 120 FRED requests with 0.6 s spacing took about 8 minutes; the Federal Reserve list is 1 MB. The job's task timeout must be at least 2,400 s for this one run; the plan checks the deployed value and passes `--task-timeout` on the execution if it is lower.
- **Cost.** One execution of a 512 MiB job for under ten minutes: under $0.01. No new scheduled job.

## Risks

- **A wanted release is dropped from the daily brief.** The eleven names are the headline releases among the 22 FRED names written since April; the eleven dropped are sub-reports (state claims, GDP by state, research CPI, Chicago Fed retail summary, monthly retail trade, PCE cuts, debt to GDP). The first `done_when` item pins both lists.
- **The Federal Reserve list changes shape.** It is unversioned. The history mode fails loudly on a parse failure or a year without statements, and it is run once; the daily path does not depend on it.
- **History rows overwrite better live rows.** The existing-keys rule and its test prevent it.
- **A reader depended on the legacy names.** `catalyst_proximity` matches `FOMC` by substring, which `FOMC Statement` and `FOMC Meeting Minutes` still satisfy; no reader on main matches `OTHER`, `SPECIAL` or the other legacy names (checked by grep on 2026-12-13).
- **Replays change.** A signal-monitor replay of a 2024 or 2025 date will label fewer alerts as near a catalyst, because the calendar no longer says every day is an FOMC day. That is the intended correction; stored `signal_alerts` rows are not rewritten.
