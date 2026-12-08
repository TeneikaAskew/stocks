"""Why does T1 go unreached? Per-trade features for every printed side, both entries, spaced T1 (brief) and unspaced first rung (signal side)."""
import json,sys,numpy as np,pandas as pd
WF='/tmp/claude-0/-home-user/674fad29-d811-528f-8976-b7d04f682c32/scratchpad/wf'; ET='America/New_York'
import os; sys.path.insert(0,WF); from cleanbars import clean
def tape(t):
    m=json.load(open(f'{WF}/private/{t}-manifest.json'))['months']
    x=pd.concat([pd.read_parquet(f'{WF}/private/{t}-{mo}.parquet',columns=['ts','open','high','low','close']) for mo in sorted(m) if mo>='2016-12'])
    x=x.set_index('ts').tz_convert(ET).sort_index()
    if os.environ.get('CLEAN'):
        atr={json.loads(l)['day']:json.loads(l)['atr'] for l in open(f'{WF}/census-{t}.jsonl')}; x=clean(x,atr)
    return x
rows=[]; TICKS=sys.argv[1:] or ['IWM','QQQ','SPY']
for t in TICKS:
    x=tape(t); rth=x.between_time('09:30','15:59'); days={d:(g.open.values,g.high.values,g.low.values,g.close.values) for d,g in rth.groupby(rth.index.normalize())}
    dlist=sorted(days); prev_close={dlist[i]:days[dlist[i-1]][3][-1] for i in range(1,len(dlist))}
    recs=[json.loads(l) for l in open(f'{WF}/ladder-{t}.jsonl')]
    byday={}
    for r in recs: byday.setdefault(r['day'],{})[r['side']]=r
    for day,sides in byday.items():
        d=pd.Timestamp(day,tz=ET)
        if d not in days or d not in prev_close: continue
        o,h,l,c=days[d]; n=len(c); atr=next(iter(sides.values()))['atr']
        trigs={s:r['trigger'] for s,r in sides.items() if r['trigger'] is not None}
        pm_range=(trigs['CALL']-trigs['PUT'])/atr if ('CALL' in trigs and 'PUT' in trigs) else np.nan
        printed={s:bool(((h>=trigs[s]).any()) if s=='CALL' else ((l<=trigs[s]).any())) for s in trigs}
        both=sum(printed.values())==2
        day_range=(h.max()-l.min())/atr; gap=(o[0]-prev_close[d])/atr
        for side,r in sides.items():
            if r['trigger'] is None or r['stop'] is None: continue
            sg=1 if side=='CALL' else -1; trig,stop=r['trigger'],r['stop']
            lad={'spaced T1 (brief)':[x['price'] for x in r['targets'] if sg*(x['price']-trig)>0],'unspaced first rung (signal side)':[x['price'] for x in r['gate_targets'] if sg*(x['price']-trig)>0]}
            names={'spaced T1 (brief)':[x['name'] for x in r['targets'] if sg*(x['price']-trig)>0],'unspaced first rung (signal side)':[x['name'] for x in r['gate_targets'] if sg*(x['price']-trig)>0]}
            open_through=sg*(o[0]-trig)>=0; tt=np.where((h>=trig) if sg==1 else (l<=trig))[0]
            entries=[]
            if len(tt) and not open_through: entries.append(('A brief',tt[0],trig,stop))
            c5=[e for e in range(5,n+1,5) if sg*(c[e-1]-trig)>0]
            if c5 and c5[0]<n:
                e=c5[0]; w=slice(e-5,e); entries.append(('C signal',e,o[e],l[w].min() if sg==1 else h[w].max()))
            # null travel: max favorable excursion beyond the trigger after first print, ignoring stops
            if len(tt):
                k0=tt[0]; trav=((h[k0:].max()-trig) if sg==1 else (trig-l[k0:].min()))/atr
            else: trav=np.nan
            for ename,k,entry,st0 in entries:
                risk=sg*(entry-st0)
                if risk<=0: continue
                for lname,L in lad.items():
                    if not L: continue
                    t1=L[0]; dist=sg*(t1-entry)/atr
                    th=np.where((h[k:]>=t1) if sg==1 else (l[k:]<=t1))[0]; ts_=np.where((l[k:]<=st0) if sg==1 else (h[k:]>=st0))[0]
                    if len(th) and (not len(ts_) or th[0]<ts_[0]): out='reach'; tend=th[0]
                    elif len(ts_): out='stop'; tend=ts_[0]
                    else: out='none'; tend=n-1-k
                    seg=slice(k,k+tend+1); fav=(h[seg].max() if sg==1 else l[seg].min()); prog=sg*(fav-entry)/(sg*(t1-entry)) if sg*(t1-entry)>0 else np.nan
                    first5=np.sign(c[4]-o[0])*sg if n>5 else np.nan
                    rows.append(dict(symbol=t,day=day,year=day[:4],side=side,entry=ename,ladder=lname,out=out,minutes_to_outcome=tend,entry_min=k,t1_dist_atr=dist,stop_dist_atr=risk/atr,offered_R=sg*(t1-entry)/risk,progress=min(prog,1.0) if prog==prog else np.nan,
                        t1_name=names[lname][0],day_range_atr=day_range,gap_atr=gap,pm_range_atr=pm_range,both_sides_printed=both,first5_agrees=first5,travel_atr=trav,n_rungs=len(L),hours_left=(n-k)/60))
D=pd.DataFrame(rows); D.to_csv(f'{WF}/diag-clean-{"-".join(TICKS)}.csv',index=False); print('rows',len(D))
