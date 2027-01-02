#!/usr/bin/env bash
# The level study's forward run: every session from START to the newest one in
# the production bar export, through the study commands on this branch.
# Read-only: it downloads the export and writes under WORK. No database, no costs.
#
#   bash docs/superpowers/spikes/2026-12-08-level-study-experiments/forward.sh WORK [START] [END]
#
# END defaults to today (Eastern). Give the last trading day when the export's manifest lists a month
# that has no bars yet (the first of a month on a holiday, as on 2027-01-01): the maps command needs a
# file for every manifest month through END's month and stops on a month listed with no file.
#
# Run from the repository root. gcloud must be authenticated (in a Claude Code
# session the script drops the placeholder CLOUDSDK_AUTH_ACCESS_TOKEN itself).
set -euo pipefail
WORK=${1:?usage: forward.sh WORK [START] [END]}
START=${2:-2026-11-19}
END=${3:-$(TZ=America/New_York date +%F)}
BUCKET=gs://adept-mountain-474619-d4-trading-data/intraday-bars/v1/1min
HERE=$(cd "$(dirname "$0")" && pwd)
export PYTHONPATH=.
unset CLOUDSDK_AUTH_ACCESS_TOKEN

mkdir -p "$WORK/bars" "$WORK/dl"
for T in IWM QQQ SPY; do
  mkdir -p "$WORK/dl/$T"
  gcloud storage cp --no-user-output-enabled "$BUCKET/$T/*" "$WORK/dl/$T/"
  for f in "$WORK/dl/$T"/*.parquet; do cp "$f" "$WORK/bars/$T-$(basename "$f")"; done
  cp "$WORK/dl/$T/manifest.json" "$WORK/bars/$T-manifest.json"
done

python -m scripts.analysis.level_study.maps --tickers IWM,QQQ,SPY --start "$START" --end "$END" \
  --cutoff 09:25 --history-start 2015-01-01 --bars-dir "$WORK/bars" \
  --policy tests/fixtures/level_study/level_param_policy.json --out "$WORK/maps"

trades() {  # name, then the switches that differ
  local name=$1; shift
  python -m scripts.analysis.level_study.trades --maps "$WORK/maps" --bars-dir "$WORK/bars" \
    --filter day-type-v1 --stop structural-v1 --exits t1-or-loss-v1,ratchet-v1,hold-v1 "$@" --out "$WORK/$name"
}
trades raw     --entry confirmed-close-v1          --touch raw
trades clean   --entry confirmed-close-v1          --touch touch-extremes-v1
trades anyopen --entry confirmed-close-any-open-v1 --touch touch-extremes-v1
trades guides  --entry confirmed-close-v1          --touch touch-extremes-v1 --ladder guides-on-blank-v1

python -m scripts.analysis.level_study.ten_minute --trades "$WORK/clean/trades.csv" --bars-dir "$WORK/bars" \
  --touch touch-extremes-v1 --out "$WORK/ten-minute" > /dev/null
for FILL in touch next-open; do
  python -m scripts.analysis.level_study.clusters --maps "$WORK/maps" --bars-dir "$WORK/bars" \
    --touch touch-extremes-v1 --fill "$FILL" --out "$WORK/clusters-$FILL" > /dev/null
done

python "$HERE/forward_summary.py" "$WORK" "$START" | tee "$WORK/forward.md"

# The Strat lead beside production (owner's request of 2026-12-13): appended to the report, and the
# cumulative summary and trade list beside the T1 reach study are rewritten from this run.
LEAD="$HERE/../2026-12-13-t1-reach"
python "$LEAD/forward_strat.py" "$WORK" "$START" --write "$LEAD" | tee -a "$WORK/forward.md"
