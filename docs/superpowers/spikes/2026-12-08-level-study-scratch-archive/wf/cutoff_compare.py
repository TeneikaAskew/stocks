"""Compare 09:25 (cap 565), 09:29 (569) and 09:30 (570) maps on identical days, 2023+: did the trigger/stop/T1/guides move, and did the outcome change?"""
import json,numpy as np,pandas as pd
WF='/tmp/claude-0/-home-user/674fad29-d811-528f-8976-b7d04f682c32/scratchpad/wf'; ET='America/New_York'
pd.set_option('display.width',250)
def tape(t):
    m=json.load(open(f'{WF}/private/{t}-manifest.json'))['months']
    x=pd.concat([pd.read_parquet(f'{WF}/private/{t}-{mo}.parquet',columns=['ts','open','high','low','close']) for mo in sorted(m) if mo>='2022-12'])
    return x.set_index('ts').tz_convert(ET).sort_index().between_time('09:30','15:59')
def load(tag,t): return {json.loads(l)['day']:json.loads(l) for l in open(f'{WF}/{tag}-{t}.jsonl')}
def outcome(o,h,l,c,side,trig,stop,t1):
    sg=1 if side=='CALL' else -1
    if trig is None: return 'no trigger'
    if sg*(o[0]-trig)>=0: return 'open through'
    tt=np.where((h>=trig) if sg==1 else (l<=trig))[0]
    if not len(tt): return 'never printed'
    if t1 is None or stop is None: return 'printed, no T1'
    k=tt[0]; th=np.where((h[k:]>=t1) if sg==1 else (l[k:]<=t1))[0]; ts_=np.where((l[k:]<=stop) if sg==1 else (h[k:]>=stop))[0]
    if len(th) and (not len(ts_) or th[0]<ts_[0]): return 'reach'
    return 'stop' if len(ts_) else 'neither'
rows=[]
for t in ['IWM','QQQ','SPY']:
    x=tape(t); days={d:(g.open.values,g.high.values,g.low.values,g.close.values) for d,g in x.groupby(x.index.normalize())}
    A=load('census',t); B=load('cap569',t); C=load('cap570',t)
    for day in sorted(set(A)&set(B)&set(C)):
        d=pd.Timestamp(day,tz=ET)
        if d not in days or day<'2023-01-01': continue
        o,h,l,c=days[d]; atr=A[day]['atr']
        for side in ['CALL','PUT']:
            sg=1 if side=='CALL' else -1; rec=dict(symbol=t,day=day,side=side)
            for tag,M in [('0925',A),('0929',B),('0930',C)]:
                sd=M[day]['sides'][side]; t1=sd['targets'][0]['price'] if sd['targets'] else None
                rec[f'trig_{tag}']=sd['trigger']; rec[f'stop_{tag}']=sd['stop']; rec[f't1_{tag}']=t1; rec[f'out_{tag}']=outcome(o,h,l,c,side,sd['trigger'],sd['stop'],t1)
                rec[f'guide_{tag}']=(sorted(M[day]['guides']['up' if side=='CALL' else 'down'],reverse=(sg<0))[0] if M[day]['guides'].get('up' if side=='CALL' else 'down') else None)
            rec['atr']=atr; rows.append(rec)
D=pd.DataFrame(rows); D.to_csv(f'{WF}/cutoff_compare.csv',index=False); print('sides',len(D))
def moved(a,b): return (a.notna()&b.notna()&((a-b).abs()>0.004))|(a.isna()^b.isna())
for tag in ['0929','0930']:
    print(f'\n==== 09:25 map vs {tag[:2]}:{tag[2:]} map ====')
    tm=moved(D.trig_0925,D[f'trig_{tag}']); print('trigger moved:',f"{tm.mean():.1%}",'| median move when moved (ATR):',round(((D.trig_0925-D[f'trig_{tag}']).abs()/D.atr)[tm].median(),3))
    print('stop changed:',f"{moved(D.stop_0925,D[f'stop_{tag}']).mean():.1%}",'| T1 changed:',f"{moved(D.t1_0925,D[f't1_{tag}']).mean():.1%}",'| first guide changed:',f"{moved(D.guide_0925,D[f'guide_{tag}']).mean():.1%}")
    print('outcome distribution 09:25 vs',tag); print(pd.concat([D.out_0925.value_counts(normalize=True).rename('0925'),D[f'out_{tag}'].value_counts(normalize=True).rename(tag)],axis=1).round(3).to_string())
    ch=D[D.out_0925!=D[f'out_{tag}']]; print('sides whose outcome changed:',f"{len(ch)/len(D):.1%}"); print(pd.crosstab(ch.out_0925,ch[f'out_{tag}']).to_string())
    pr=D[D.out_0925.isin(['reach','stop','neither'])]; pr2=D[D[f'out_{tag}'].isin(['reach','stop','neither'])]
    print('reach rate among printed-with-T1: 09:25',f"{(pr.out_0925=='reach').mean():.1%}",f'| {tag}',f"{(pr2[f'out_{tag}']=='reach').mean():.1%}")
    print('per ticker reach 09:25 vs',tag,D.groupby('symbol').apply(lambda g: f"{(g[g.out_0925.isin(['reach','stop','neither'])].out_0925=='reach').mean():.1%} -> {(g[g[f'out_{tag}'].isin(['reach','stop','neither'])][f'out_{tag}']=='reach').mean():.1%}").to_dict())
