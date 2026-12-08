#!/bin/bash
cd /tmp/claude-0/-home-user/674fad29-d811-528f-8976-b7d04f682c32/scratchpad/wf
run(){ for t in IWM QQQ SPY; do env "$@" python3 -I exp3.py $t > exp3-log-$t-$TAGX.log 2>&1 & done; wait; }
TAGX=base;      run TAG=-base MINRISK=0.10
TAGX=noclean;   run TAG=-noclean MINRISK=0.10 NOCLEAN=1
TAGX=floor25;   run TAG=-floor25 MINRISK=0.25
TAGX=struct;    run TAG=-struct STOP=structural MINRISK=0.10
TAGX=wider;     run TAG=-wider STOP=wider MINRISK=0.10
TAGX=reentry;   run TAG=-reentry MINRISK=0.10 MAXATT=2
echo ALLDONE
