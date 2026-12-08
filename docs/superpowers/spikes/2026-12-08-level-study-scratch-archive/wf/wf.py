"""Walk-forward test of target-rule variants: weekly parameters fit only on prior data (production calibration), 09:25 maps, scored per side."""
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
pol=src.read_policy(); daily,minute=src.market(sym); print(sym,'daily sessions',len(daily),daily.index.min().date(),daily.index.max().date(),'minutes',len(minute),flush=True)
bank=level_calibration.HistoryCalibrator(sym,daily,minute,before=src.END)
pm=minute.copy(); pm['timestamp']=pm.timestamp.dt.tz_convert(ET_NAME).dt.tz_localize(None); mod=pm.timestamp.dt.hour*60+pm.timestamp.dt.minute
pm_sessions=dict(tuple(pm[(mod>=240)&(mod<565)].groupby(pm.timestamp.dt.normalize())))
rth=minute.copy(); rth['timestamp']=rth.timestamp.dt.tz_convert(ET_NAME).dt.tz_localize(None); rth=rth.set_index('timestamp'); rr=rth.between_time('09:30','15:59'); rth_sessions=dict(tuple(rr.groupby(rr.index.normalize())))
ORIG_PREV=SL._compute_previous_levels; ORIG_PRIO=dict(SL._CANDIDATE_PRIORITY)
def extra_levels(df,analysis_date):
    out={}; d=df.copy(); d['_date']=pd.to_datetime(d.index); cols={c.lower():c for c in d.columns}; O,H,L=cols['open'],cols['high'],cols['low']; ad=pd.Timestamp(analysis_date)
    if d['_date'].dt.tz is not None: d['_date']=d['_date'].dt.tz_localize(None)
    for key,freq,ppre,cpre in [('week','W','PW','CW'),('month','M','PM','CM'),('quarter','Q','PQ','CQ'),('year','Y','PY','CY')]:
        per=d['_date'].dt.to_period(freq); cur=ad.to_period(freq); prev=d[per<cur]; curr=d[per==cur]
        if not prev.empty:
            lastp=per[per<cur].iloc[-1]; pp=d[per==lastp]; out[ppre+'O']=SL.StratLevel(name=ppre+'O',price=float(pp[O].iloc[0]),timeframe=key,level_type='open',strat_class='',is_current=False,period_label=str(lastp))
        if not curr.empty:
            for nm,val,lt in [(cpre+'H',curr[H].max(),'high'),(cpre+'L',curr[L].min(),'low'),(cpre+'O',curr[O].iloc[0],'open')]:
                out[nm]=SL.StratLevel(name=nm,price=float(val),timeframe=key,level_type=lt,strat_class='',is_current=True,period_label=str(cur))
    return out
def install(on):
    SL._compute_previous_levels=ORIG_PREV; SL._CANDIDATE_PRIORITY.clear(); SL._CANDIDATE_PRIORITY.update(ORIG_PRIO)
    if not on: return
    def wrapped(daily_df,analysis_date):
        lv=ORIG_PREV(daily_df,analysis_date)
        for k,v in extra_levels(daily_df,analysis_date).items(): lv.setdefault(k,v)
        return lv
    SL._compute_previous_levels=wrapped; n=len(SL._CANDIDATE_PRIORITY)
    for i,nm in enumerate(['PDO','PWO','PMO','PQO','PYO','CWO','CMO','CWH','CWL','CMH','CML','CQH','CQL','CQO','CYH','CYL','CYO']): SL._CANDIDATE_PRIORITY.setdefault(nm,n+i)
def with_spacing(params,val):
    p=params.params[SL.TARGET_SPACING_KEY]; return dataclasses.replace(params,params={**params.params,SL.TARGET_SPACING_KEY:dataclasses.replace(p,value=val)})
def guide_beyond(guides,side,trig):
    sg=1 if side=='CALL' else -1; g=[x['price'] for x in (guides.get('up' if sg==1 else 'down') or []) if sg*(x['price']-trig)>0]; return (sorted(g,reverse=sg<0)[0] if g else None)
def score(z,side,trig,stop,t1):
    sg=1 if side=='CALL' else -1; r=dict(printed=False,reach=None,held5=None)
    if trig is None: return r
    tt=z[(z.high>=trig)] if sg==1 else z[(z.low<=trig)]
    if not len(tt): return r
    r['printed']=True
    if t1 is None or stop is None: return r
    after=z.loc[tt.index[0]:]; th=after[(after.high>=t1)] if sg==1 else after[(after.low<=t1)]; ts_=after[(after.low<=stop)] if sg==1 else after[(after.high>=stop)]
    if len(th) and (not len(ts_) or th.index[0]<ts_.index[0]):
        r['reach']='reached before stop'; i=z.index.get_loc(th.index[0]); j=min(i+5,len(z)-1); r['held5']=bool(sg*(z.close.iloc[j]-t1)>=0)
    else: r['reach']='stop first' if len(ts_) else 'not reached'
    return r
days=src.SCHEDULE.loc[START:src.LAST].index; weeks={}; rows=[]; t0=time.time(); fails=0
for n,day in enumerate(days):
    if n%100==0: print(sym,n,'/',len(days),day.date(),'rows',len(rows),'fails',fails,round(time.time()-t0),'s',flush=True)
    try:
        wr=day.to_period('W-SUN'); eff=src.SCHEDULE.loc[wr.start_time:wr.end_time].index[0]
        if eff not in weeks: weeks[eff]=src.calibrated(sym,bank,eff,pol)
        params=weeks[eff]; pred=src.SCHEDULE.index[src.SCHEDULE.index.get_loc(day)-1]
        if pred not in daily.index or day not in rth_sessions: continue
        prior=daily.loc[pred]; hist=daily[daily.index<day]; atrs={k:float(prior[k]) for k in ('atr_14','atr_5')}
        pmd=pm_sessions.get(day)
        if pmd is None or pmd.empty: continue
        snap,_=late.cutoff_snapshot(day,pmd,prior,params,565)
        z=rth_sessions[day]
        builds={}
        install(False); builds['base']=SL.build_session_levels(sym,day.date(),hist,atrs,snap,params); builds['nosp']=SL.build_session_levels(sym,day.date(),hist,atrs,snap,with_spacing(params,0.0))
        install(True); builds['all']=SL.build_session_levels(sym,day.date(),hist,atrs,snap,with_spacing(params,0.0)); install(False)
        bb=builds['base'].to_basis(); gb=builds['base'].to_level_map().atr_levels or {}
        for side,key in [('CALL','long'),('PUT','short')]:
            sd=bb[key]; trig=sd['trigger']['price'] if sd.get('trigger') else None; stop=sd['stop']['price'] if sd.get('stop') else None
            if trig is None:
                rows.append(dict(symbol=sym,day=day.date().isoformat(),side=side,variant='baseline',status=sd.get('reason') or 'no_trigger',window_status=(sd.get('window') or {}).get('status'))); continue
            for variant,src_b,gfb in [('baseline','base',False),('spacing off','nosp',False),('guide fallback','base',True),('spacing off + guides','nosp',True),('all','all',True)]:
                s2=builds[src_b].to_basis()[key]; t1=s2['targets'][0]['price'] if s2.get('targets') else None; t1n=s2['targets'][0]['name'] if s2.get('targets') else None; srcn='structure'
                if t1 is None and gfb:
                    g=guide_beyond(gb,side,trig)
                    if g is not None: t1,t1n,srcn=g,'ATR guide','guide'
                r=score(z,side,trig,stop,t1); r.update(symbol=sym,day=day.date().isoformat(),side=side,variant=variant,status='ok',window_status=(sd.get('window') or {}).get('status'),calibration=eff.date().isoformat(),
                    trigger=trig,stop=stop,t1=t1,t1_name=t1n,t1_source=srcn,atr=builds['base'].atr,offered_R=(abs(t1-trig)/abs(trig-stop)) if (t1 is not None and stop) else np.nan,t1_dist_atr=(abs(t1-trig)/builds['base'].atr) if t1 is not None else np.nan)
                rows.append(r)
    except Exception as e:
        fails+=1
        if fails<=5: traceback.print_exc()
        rows.append(dict(symbol=sym,day=day.date().isoformat(),side='',variant='baseline',status='error:'+type(e).__name__))
    if n%100==0: print(sym,n,'/',len(days),day.date(),'rows',len(rows),'fails',fails,round(time.time()-t0),'s',flush=True)
pd.DataFrame(rows).to_csv(f'{WF}/wf-{sym}.csv',index=False); print(sym,'DONE rows',len(rows),'fails',fails,round(time.time()-t0),'s',flush=True)
