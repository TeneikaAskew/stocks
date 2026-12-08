"""Walk-forward map dump with the FULL ladder per side: spaced targets, gate_targets (unspaced first three), all in-window rungs, ATR guides. Weekly params fit on prior data only; 09:25 snapshot."""
import sys,json,time,dataclasses,inspect,traceback
import numpy as np,pandas as pd
R='/tmp/claude-0/-home-user/674fad29-d811-528f-8976-b7d04f682c32/scratchpad/run2-scratch'; WF='/tmp/claude-0/-home-user/674fad29-d811-528f-8976-b7d04f682c32/scratchpad/wf'
sys.path[:0]=[f'{R}/intraday_study/rebuild',f'{R}/intraday_followup/late_rebuild',f'{R}/intraday_followup/spacing']
import reconstruct as src
from reconstruct import level_calibration,strat_levels as SL,indicators,ET_NAME,session_schedule
import late_reconstruct as late
from pathlib import Path
sym=sys.argv[1]; START=sys.argv[2] if len(sys.argv)>2 else '2017-01-03'
src.PREVIOUS=Path(f'{WF}/private'); src.SCHEDULE=session_schedule('2015-01-01',src.END.date())
code=inspect.getsource(src.market).replace("if di>=pd.Timestamp('2026-02-01'):","if True:"); exec(code,src.__dict__)
pol=src.read_policy(); daily,minute=src.market(sym); print(sym,'daily',len(daily),'minutes',len(minute),flush=True)
bank=level_calibration.HistoryCalibrator(sym,daily,minute,before=src.END)
pm=minute.copy(); pm['timestamp']=pm.timestamp.dt.tz_convert(ET_NAME).dt.tz_localize(None); mod=pm.timestamp.dt.hour*60+pm.timestamp.dt.minute
pm_sessions=dict(tuple(pm[(mod>=240)&(mod<565)].groupby(pm.timestamp.dt.normalize())))
def with_spacing(params,val):
    p=params.params[SL.TARGET_SPACING_KEY]; return dataclasses.replace(params,params={**params.params,SL.TARGET_SPACING_KEY:dataclasses.replace(p,value=val)})
def ladder(lst): return [dict(price=float(x['price']),name=x.get('name')) for x in (lst or []) if x.get('price') is not None]
days=src.SCHEDULE.loc[START:src.LAST].index; weeks={}; out=open(f'{WF}/ladder-{sym}.jsonl','w'); t0=time.time(); fails=0; n_ok=0
for n,day in enumerate(days):
    if n%200==0: print(sym,n,'/',len(days),day.date(),'ok',n_ok,'fails',fails,round(time.time()-t0),'s',flush=True)
    try:
        wr=day.to_period('W-SUN'); eff=src.SCHEDULE.loc[wr.start_time:wr.end_time].index[0]
        if eff not in weeks: weeks[eff]=src.calibrated(sym,bank,eff,pol)
        params=weeks[eff]; pred=src.SCHEDULE.index[src.SCHEDULE.index.get_loc(day)-1]
        if pred not in daily.index: continue
        prior=daily.loc[pred]; hist=daily[daily.index<day]; atrs={k:float(prior[k]) for k in ('atr_14','atr_5')}
        pmd=pm_sessions.get(day)
        if pmd is None or pmd.empty: continue
        snap,_=late.cutoff_snapshot(day,pmd,prior,params,565)
        base=SL.build_session_levels(sym,day.date(),hist,atrs,snap,params); nosp=SL.build_session_levels(sym,day.date(),hist,atrs,snap,with_spacing(params,0.0))
        gb=base.to_level_map().atr_levels or {}
        bb=base.to_basis(); nb=nosp.to_basis()
        for side,key in [('CALL','long'),('PUT','short')]:
            sd=bb[key]; sn=nb[key]
            rec=dict(symbol=sym,day=day.date().isoformat(),side=side,calibration=eff.date().isoformat(),atr=base.atr,
                trigger=(sd['trigger']['price'] if sd.get('trigger') else None),stop=(sd['stop']['price'] if sd.get('stop') else None),
                reason=sd.get('reason'),window=(sd.get('window') or {}).get('status'),
                targets=ladder(sd.get('targets')),gate_targets=ladder(sd.get('gate_targets')),
                rungs=[dict(price=float(c['price']),name=c.get('name')) for c in (sd.get('candidates') or []) if not c.get('broken') and c.get('in_window')],
                targets_nosp=ladder(sn.get('targets')),
                guides=sorted([float(x['price']) for x in (gb.get('up' if side=='CALL' else 'down') or [])]))
            out.write(json.dumps(rec)+'\n'); n_ok+=1
    except Exception as e:
        fails+=1
        if fails<=3: traceback.print_exc()
out.close(); print(sym,'DONE sides',n_ok,'fails',fails,round(time.time()-t0),'s',flush=True)
