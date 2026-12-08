"""Offline replay of the complete deployed target walk under four frozen minimum spacings."""
import ast
from copy import deepcopy
from dataclasses import replace
import json
from pathlib import Path
import sys
from unittest.mock import patch

import numpy as np
import pandas as pd

HERE=Path(__file__).resolve().parent
LAST=HERE.parents[1]/'intraday_study'
sys.path.insert(0,str(LAST/'rebuild'))
import reconstruct as src
levels=src.strat_levels
SPACINGS={0:0.,10:.10,15:.15,25:.25}


def get_params(symbol,week,records):
    g=records[(records.symbol==symbol)&(records.calibration==week.date().isoformat())]
    if g.empty:
        raise ValueError(f'No archived prior effective policy {symbol} {week}')
    pars={}
    for raw in g.to_dict('records'):
        row={k:v for k,v in raw.items() if pd.notna(v)}
        if 'extra' in row: row['extra']=ast.literal_eval(row['extra'])
        pars[row['key']]=levels.LevelParam.from_basis(row['key'],row,symbol)
    assert pars[levels.TARGET_SPACING_KEY].value==.25
    return levels.LevelParams(symbol,week.date(),'atr_14','2015-01-02',pars)


def single_pass(symbol):
    old=pd.read_csv(LAST/'rebuild'/'ladders.csv',float_precision='round_trip')
    original=old[old.symbol==symbol].set_index(['day','side'])
    records=pd.read_csv(LAST/'rebuild'/'parameter_receipts.csv',float_precision='round_trip')
    daily,minute=src.market(symbol)
    pm=minute.copy()
    pm['timestamp']=pm.timestamp.dt.tz_convert(src.ET_NAME).dt.tz_localize(None)
    clock=pm.timestamp.dt.hour*60+pm.timestamp.dt.minute
    pm=pm[clock.between(240,500)]
    groups=dict(tuple(pm.groupby(pm.timestamp.dt.normalize())))
    result=[]
    orig_walk=levels._plan_targets
    for day in src.SCHEDULE.loc[src.FIRST:src.LAST].index:
        ds=day.date().isoformat()
        week=day.to_period('W-SUN')
        effective=src.SCHEDULE.loc[week.start_time:week.end_time].index[0]
        pars=get_params(symbol,effective,records)
        prior_day=src.SCHEDULE.index[src.SCHEDULE.index.get_loc(day)-1]
        prior=daily.loc[prior_day]
        pre,_=src.premarket(day,groups.get(day),prior,pars)
        capture={}
        def observed_walk(out,rungs,ref,atr,params,prior_close,extra=None):
            # The deployed selector already performed side, window, broken and
            # allowed plan-extra (gap edge) checks before passing the complete walk here.
            direction=out.side
            pool=list(rungs[1:])+list(extra or [])
            pool.sort(key=lambda item:item['cents'],reverse=direction=='short')
            record={'candidate_pool':json.dumps([[c['name'],float(c['price']),int(c['cents'])] for c in pool],separators=(',',':')),
                    'eligible_source_rungs':len(rungs)-1,'eligible_extra_rungs':len(extra or []),
                    'trigger_decision_cents':rungs[0]['cents']}
            for label,spacing in SPACINGS.items():
                adjusted=dict(params.params)
                adjusted[levels.TARGET_SPACING_KEY]=replace(params.param(levels.TARGET_SPACING_KEY),value=spacing)
                settings=replace(params,params=adjusted)
                side=deepcopy(out)
                orig_walk(side,rungs,ref,atr,settings,prior_close,extra=extra)
                target=side.targets[0] if side.targets else None
                record[f't{label}']=float(f"{target['price']:.2f}") if target else np.nan
                record[f'level{label}']=target['name'] if target else None
                record[f'spacing_cents{label}']=side.plan.get('spacing_price')
                if record[f'spacing_cents{label}'] is not None:
                    record[f'spacing_cents{label}']=round(record[f'spacing_cents{label}']*100)
            capture[direction]=record
            return orig_walk(out,rungs,ref,atr,params,prior_close,extra=extra)
        with patch.object(levels,'_plan_targets',side_effect=observed_walk):
            s=levels.build_session_levels(symbol,day.date(),daily[daily.index<day],{'atr_14':float(prior.atr_14),'atr_5':float(prior.atr_5)},pre,pars)
        for side,sd in [('long','CALL'),('short','PUT')]:
            row=original.loc[(ds,sd)]
            output=dict(day=ds,symbol=symbol,side=sd,**capture.get(side,{'candidate_pool':'[]','eligible_source_rungs':0,'eligible_extra_rungs':0}))
            for label in SPACINGS:output.setdefault('t'+str(label),np.nan)
            def same(a,b):
                return (pd.isna(a) and pd.isna(b)) or (pd.notna(a) and pd.notna(b) and abs(a-b)<1e-8)
            projection=src.projection(s.to_basis(),side,s.to_level_map().atr_levels or {})
            for k in ['trigger','stop','nearest','spaced']:
                if not same(projection[k],row[k]):
                    raise ValueError((ds,symbol,sd,k,projection[k],row[k]))
            if not same(output['t0'],row['nearest']) or not same(output['t25'],row['spaced']):
                raise ValueError(('Frozen T1 disagreement',ds,symbol,sd,output['t0'],row['nearest'],output['t25'],row['spaced']))
            result.append(output)
    pd.DataFrame(result).to_csv(HERE/(symbol+'_targets.csv'),index=False)
    print(symbol,len(result),flush=True)


if __name__=='__main__':
    for symbol in sys.argv[1:]:
        single_pass(symbol)
