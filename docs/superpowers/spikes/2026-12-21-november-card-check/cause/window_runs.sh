#!/bin/bash
cd /tmp/claude-0/-home-user/674fad29-d811-528f-8976-b7d04f682c32/scratchpad/wt-exp
COMMON="--start 2025-07-01 --end 2026-12-07 --history-start 2022-06-01 --bars-dir /tmp/claude-0/-home-user/674fad29-d811-528f-8976-b7d04f682c32/scratchpad/bars-1208 --policy tests/fixtures/level_study/level_param_policy.json --cutoff 09:25"
for T in IWM QQQ SPY; do
  (python3 -W ignore -m scripts.analysis.level_study.maps --tickers $T $COMMON --daily-dir /tmp/claude-0/-home-user/674fad29-d811-528f-8976-b7d04f682c32/scratchpad/nov/daily --out /tmp/claude-0/-home-user/674fad29-d811-528f-8976-b7d04f682c32/scratchpad/nov/w-daily-$T > /tmp/claude-0/-home-user/674fad29-d811-528f-8976-b7d04f682c32/scratchpad/nov/w-daily-$T.log 2>&1; echo "daily $T $?") &
done
wait
