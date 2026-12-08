#!/bin/bash
cd /tmp/claude-0/-home-user/674fad29-d811-528f-8976-b7d04f682c32/scratchpad/wf
for t in IWM QQQ SPY; do env TAG=-base-ladders2 MINRISK=0.10 python3 -I exp3.py $t > exp3h-$t.log 2>&1 & done
for t in IWM QQQ SPY; do env MINSEP=0.10 TAG=-sep10 python3 -I legs50.py $t > legs50-$t.log 2>&1 & done
wait; echo ALLDONE
