"""Score the ladder ratchet: reach L1 -> stop to entry; reach L2 -> stop to L1; reach Lk -> stop to L(k-1); hold past the last rung to the close.
Entries: A = brief literal (wick touch at trigger, structural stop, open-through days excluded); C = confirmed 5m close through trigger, next open, 5-minute stop.
Ladders: spaced targets (brief), gate_targets (signal side, unspaced first three), all in-window rungs, spaced targets merged with ATR guides.
Comparators on the same trades: exit at L1, breakeven at L1 then hold, hold to close with the original stop. Costs: round-trip $/share subtracted, converted to R."""
import json,glob,sys,numpy as np,pandas as pd
WF='/tmp/claude-0/-home-user/674fad29-d811-528f-8976-b7d04f682c32/scratchpad/wf'; ET='America/New_York'; COST=0.02
def tape(t):
    m=json.load(open(f'{WF}/private/{t}-manifest.json'))['months']
    x=pd.concat([pd.read_parquet(f'{WF}/private/{t}-{mo}.parquet',columns=['ts','open','high','low','close']) for mo in sorted(m) if mo>='2016-12'])
    x=x.set_index('ts').tz_convert(ET).sort_index(); return x.between_time('09:30','15:59')
def run(o,h,l,c,k,entry,stop0,rungs,sg,mode):
    """mode: 'ratchet' (user rule), 'ratchet_tight' (stop to the rung just reached), 'exit_L1', 'be_L1_hold', 'hold', 'exit_last'. Returns (R, rungs_reached, exit_kind)."""
    n=len(c); risk=sg*(entry-stop0)
    if risk<=0 or k>=n: return None
    up=(lambda a,b: max(a,b)) if sg==1 else (lambda a,b: min(a,b))
    stop=stop0; reached=0; L=len(rungs)
    for i in range(k,n):
        # stop first (ties go to the stop), fill at the worse of stop and open
        if (l[i]<=stop) if sg==1 else (h[i]>=stop):
            fill=stop if i==k else (min(stop,o[i]) if sg==1 else max(stop,o[i]))
            return sg*(fill-entry)/risk, reached, 'stop'
        # rungs reached this bar
        while reached<L and ((h[i]>=rungs[reached]) if sg==1 else (l[i]<=rungs[reached])):
            reached+=1
            if mode=='exit_L1' and reached==1: return sg*(rungs[0]-entry)/risk, 1, 'target'
            if mode=='exit_last' and reached==L: return sg*(rungs[-1]-entry)/risk, L, 'target'
        # new stop applies from the next bar
        if reached>0:
            if mode=='ratchet': stop=up(stop, entry if reached==1 else rungs[reached-2])
            elif mode=='ratchet_tight': stop=up(stop, rungs[reached-1])
            elif mode in ('be_L1_hold','exit_L1'): stop=up(stop, entry)
            elif mode=='exit_last': stop=up(stop, entry if reached==1 else rungs[reached-2])
    return sg*(c[-1]-entry)/risk, reached, 'close'
rows=[]
TICKS=sys.argv[1:] or ['IWM','QQQ','SPY']
for t in TICKS:
    x=tape(t); days={d:(g.open.values,g.high.values,g.low.values,g.close.values) for d,g in x.groupby(x.index.normalize())}
    for line in open(f'{WF}/ladder-{t}.jsonl'):
        r=json.loads(line)
        if r['trigger'] is None or r['stop'] is None: continue
        d=pd.Timestamp(r['day'],tz=ET)
        if d not in days: continue
        o,h,l,c=days[d]; sg=1 if r['side']=='CALL' else -1; trig,stop,atr=r['trigger'],r['stop'],r['atr']
        beyond=lambda ps: sorted([p for p in ps if sg*(p-trig)>0], reverse=(sg<0))
        ladders={'spaced targets (brief)':beyond([x['price'] for x in r['targets']]),
                 'gate_targets (signal side, unspaced first 3)':beyond([x['price'] for x in r['gate_targets']]),
                 'all in-window rungs':beyond([x['price'] for x in r['rungs']]),
                 'spaced targets + ATR guides':beyond(sorted(set([x['price'] for x in r['targets']]+r['guides'])))}
        entries=[]
        open_through=sg*(o[0]-trig)>=0; tt=np.where((h>=trig) if sg==1 else (l<=trig))[0]
        if len(tt) and not open_through: entries.append(('A wick entry, structural stop',tt[0],trig,stop))
        c5=[e for e in range(5,len(c)+1,5) if sg*(c[e-1]-trig)>0]
        if c5 and c5[0]<len(c):
            e=c5[0]; w=slice(e-5,e); entries.append(('C confirmed 5m entry, 5m stop',e,o[e],l[w].min() if sg==1 else h[w].max()))
        for ename,k,entry,st0 in entries:
            risk=sg*(entry-st0)
            if risk<=0: continue
            for lname,rungs in ladders.items():
                if not rungs: continue
                for mode in ['exit_L1','be_L1_hold','hold','ratchet','ratchet_tight','exit_last']:
                    res=run(o,h,l,c,k,entry,st0,rungs,sg,mode)
                    if res is None: continue
                    R,reached,kind=res
                    rows.append(dict(symbol=t,day=r['day'],year=r['day'][:4],side=r['side'],entry=ename,ladder=lname,mode=mode,n_rungs=len(rungs),R=R,R_net=R-COST/risk,reached=reached,exit=kind,risk=risk,atr=atr))
D=pd.DataFrame(rows); D.to_csv(f'{WF}/ratchet-{"-".join(TICKS)}.csv',index=False); print('rows',len(D)); sys.exit(0) if len(TICKS)==1 else None
pd.set_option('display.width',320); pd.set_option('display.max_columns',40)
def summ(g):
    return pd.Series(dict(n=len(g),mean_R=g.R.mean(),mean_R_net=g.R_net.mean(),win=(g.R>0).mean(),median_R=g.R.median(),p90=g.R.quantile(.9),years_pos=int((g.groupby('year').R.mean()>0).sum()),stopped=(g.exit=='stop').mean(),mean_rungs=g.reached.mean()))
print('\n== ALL tickers: by entry, ladder, mode =='); print(D.groupby(['entry','ladder','mode']).apply(summ).round(3).to_string())
for t in ['IWM','QQQ','SPY']:
    print(f'\n== {t} =='); print(D[D.symbol==t].groupby(['entry','ladder','mode']).apply(summ).round(3).to_string())
