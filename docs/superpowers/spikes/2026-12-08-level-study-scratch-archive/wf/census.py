"""Full level census per (ticker, day): every level the 09:25 builder knows, plus current-period and open levels it does not emit, plus all ATR rungs. Weekly params fit on prior data only."""
import sys,json,time,inspect,traceback
import numpy as np,pandas as pd
R='/tmp/claude-0/-home-user/674fad29-d811-528f-8976-b7d04f682c32/scratchpad/run2-scratch'; WF='/tmp/claude-0/-home-user/674fad29-d811-528f-8976-b7d04f682c32/scratchpad/wf'
sys.path[:0]=[f'{R}/intraday_study/rebuild',f'{R}/intraday_followup/late_rebuild',f'{R}/intraday_followup/spacing',WF]
import reconstruct as src
from reconstruct import level_calibration,strat_levels as SL,ET_NAME,session_schedule
import late_reconstruct as late
from pathlib import Path
sym=sys.argv[1]; START=sys.argv[2] if len(sys.argv)>2 else '2017-01-03'; CAP=int(sys.argv[3]) if len(sys.argv)>3 else 565; TAG=sys.argv[4] if len(sys.argv)>4 else 'census'
src.PREVIOUS=Path(f'{WF}/private'); src.SCHEDULE=session_schedule('2015-01-01',src.END.date())
code=inspect.getsource(src.market).replace("if di>=pd.Timestamp('2026-02-01'):","if True:"); exec(code,src.__dict__)
pol=src.read_policy(); daily,minute=src.market(sym); print(sym,'daily',len(daily),'minutes',len(minute),'cap',CAP,flush=True)
bank=level_calibration.HistoryCalibrator(sym,daily,minute,before=src.END)
pm=minute.copy(); pm['timestamp']=pm.timestamp.dt.tz_convert(ET_NAME).dt.tz_localize(None); mod=pm.timestamp.dt.hour*60+pm.timestamp.dt.minute
pm_sessions=dict(tuple(pm[(mod>=240)&(mod<570)].groupby(pm.timestamp.dt.normalize())))
# current-period and open levels (same construction as wf.py extra_levels), computed from history only
def extra_levels(df,analysis_date):
    out={}; d=df.copy(); d['_date']=pd.to_datetime(d.index); cols={c.lower():c for c in d.columns}; O,H,L=cols['open'],cols['high'],cols['low']; ad=pd.Timestamp(analysis_date)
    if d['_date'].dt.tz is not None: d['_date']=d['_date'].dt.tz_localize(None)
    out['PDO']=dict(name='PDO',price=float(d[O].iloc[-1]),family='prior_open')
    for key,freq,ppre,cpre in [('week','W','PW','CW'),('month','M','PM','CM'),('quarter','Q','PQ','CQ'),('year','Y','PY','CY')]:
        per=d['_date'].dt.to_period(freq); cur=ad.to_period(freq); prev=d[per<cur]; curr=d[per==cur]
        if not prev.empty:
            lastp=per[per<cur].iloc[-1]; pp=d[per==lastp]; out[ppre+'O']=dict(name=ppre+'O',price=float(pp[O].iloc[0]),family='prior_open')
        if not curr.empty:
            for nm,val in [(cpre+'H',curr[H].max()),(cpre+'L',curr[L].min()),(cpre+'O',curr[O].iloc[0])]: out[nm]=dict(name=nm,price=float(val),family='current_period')
    return out
def fam(name):
    if name in ('PMK_H','PMK_L'): return 'premarket'
    if name.startswith('GAP_'): return 'gap'
    if name[:1]=='P' and name[-1]=='O': return 'prior_open'
    if name[:1]=='P': return 'prior_struct'
    if name[:1]=='C': return 'current_period'
    return 'other'
days=src.SCHEDULE.loc[START:src.LAST].index; weeks={}; out=open(f'{WF}/{TAG}-{sym}.jsonl','w'); t0=time.time(); fails=0; n_ok=0
for n,day in enumerate(days):
    if n%300==0: print(sym,n,'/',len(days),day.date(),'ok',n_ok,'fails',fails,round(time.time()-t0),'s',flush=True)
    try:
        wr=day.to_period('W-SUN'); eff=src.SCHEDULE.loc[wr.start_time:wr.end_time].index[0]
        if eff not in weeks: weeks[eff]=src.calibrated(sym,bank,eff,pol)
        params=weeks[eff]; pred=src.SCHEDULE.index[src.SCHEDULE.index.get_loc(day)-1]
        if pred not in daily.index: continue
        prior=daily.loc[pred]; hist=daily[daily.index<day]; atrs={k:float(prior[k]) for k in ('atr_14','atr_5')}
        pmd=pm_sessions.get(day)
        if pmd is None or pmd.empty: continue
        snap,meta=late.cutoff_snapshot(day,pmd,prior,params,CAP)
        base=SL.build_session_levels(sym,day.date(),hist,atrs,snap,params); bb=base.to_basis()
        levels=[dict(name=lv['name'],price=float(lv['price']),level_type=lv.get('level_type'),timeframe=lv.get('timeframe'),family=fam(lv['name'])) for lv in bb['levels']]
        extra=[v for v in extra_levels(hist,day.date()).values()]
        atr_rungs=[dict(price=float(r['price']),name=r.get('name') or 'ATR') for r in (getattr(base,'atr_rungs',None) or [])]
        rec=dict(symbol=sym,day=day.date().isoformat(),calibration=eff.date().isoformat(),cap=CAP,atr=base.atr,reference=base.reference,prior_close=base.prior_close,
            pre_high=snap['pre_high'],pre_low=snap['pre_low'],cleared_above=base.cleared_above,cleared_below=base.cleared_below,levels=levels,extra=extra,atr_rungs=atr_rungs,
            guides={k:[float(x['price']) for x in (bb.get('atr_levels') or {}).get(k,[]) ] for k in ('up','down')} if isinstance(bb.get('atr_levels'),dict) else base.to_level_map().atr_levels and {k:[float(x['price']) for x in (base.to_level_map().atr_levels.get(k) or [])] for k in ('up','down')},
            sides={})
        for side,key in [('CALL','long'),('PUT','short')]:
            sd=bb[key]
            rec['sides'][side]=dict(trigger=(sd['trigger']['price'] if sd.get('trigger') else None),stop=(sd['stop']['price'] if sd.get('stop') else None),reason=sd.get('reason'),window=(sd.get('window') or {}).get('value'),window_status=(sd.get('window') or {}).get('status'),
                candidates=[dict(name=c['name'],price=float(c['price']),broken=bool(c['broken']),in_window=bool(c['in_window'])) for c in (sd.get('candidates') or [])],
                targets=[dict(name=x.get('name'),price=float(x['price'])) for x in (sd.get('targets') or [])],gate_targets=[dict(name=x.get('name'),price=float(x['price'])) for x in (sd.get('gate_targets') or [])],
                skipped=[dict(name=x.get('name'),price=float(x['price'])) for x in (sd.get('skipped') or []) if x.get('price') is not None])
        out.write(json.dumps(rec)+'\n'); n_ok+=1
    except Exception as e:
        fails+=1
        if fails<=3: traceback.print_exc()
out.close(); print(sym,'DONE days',n_ok,'fails',fails,round(time.time()-t0),'s',flush=True)
