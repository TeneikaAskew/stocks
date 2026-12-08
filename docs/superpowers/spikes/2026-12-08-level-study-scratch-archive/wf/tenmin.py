"""Ten minutes after entry: same trade measured at entry and at +10 bars. Excludes trades that touched T1 or the stop within the first 10 bars. Structural stop, final rule, 4,128 trades."""
import json,sys,numpy as np,pandas as pd
WF='/tmp/claude-0/-home-user/674fad29-d811-528f-8976-b7d04f682c32/scratchpad/wf'; ET='America/New_York'
sys.path.insert(0,'/home/user/stocks'); from lib.indicators import calculate_rsi
t=sys.argv[1]; K=10
T=pd.read_csv(f'{WF}/miss_anatomy.csv'); T=T[T.symbol==t].copy()
m=json.load(open(f'{WF}/private/{t}-manifest.json'))['months']
x=pd.concat([pd.read_parquet(f'{WF}/private/{t}-{mo}.parquet',columns=['ts','open','high','low','close','volume']) for mo in sorted(m) if mo>='2016-10']).set_index('ts').tz_convert(ET).sort_index()
x['day']=x.index.normalize(); rth=x.between_time('09:30','15:59').copy(); pre=x.between_time('04:00','09:29')
rth['minute']=(rth.index.hour-9)*60+rth.index.minute-30
volmin=rth.pivot_table(index='day',columns='minute',values='volume'); medvol=volmin.rolling(20,min_periods=10).median().shift(1)
days={d:g for d,g in rth.groupby('day')}; pres={d:g for d,g in pre.groupby('day')}
def ema(a,n): return pd.Series(a).ewm(span=n,adjust=False).mean().values
rows=[]
for tr in T.itertuples():
    d=pd.Timestamp(tr.day,tz=ET); g=days.get(d)
    if g is None: continue
    e=int(tr.entry_min); sg=tr.sg; atr=tr.atr; o,h,l,c,v=g.open.values,g.high.values,g.low.values,g.close.values,g.volume.values; n=len(c)
    if e+K>=n: continue
    pm=pres.get(d); pmc=pm.close.values if pm is not None else np.array([])
    # resolved within first K bars?
    hh,ll=h[e:e+K],l[e:e+K]; hitK=(hh>=tr.T1).any() if sg==1 else (ll<=tr.T1).any(); stopK=(ll<=tr.stop).any() if sg==1 else (hh>=tr.stop).any()
    risk=abs(tr.entry-tr.stop)
    def feats(j,tag):   # readings using closes through bar j-1 (j = bar whose open is 'now')
        cl=np.concatenate([pmc,c[:j]]); f={}
        f[f'dist_left_{tag}']=sg*(tr.T1-c[j-1])/atr if j>0 else sg*(tr.T1-tr.entry)/atr
        f[f'move_since_entry_{tag}']=sg*(c[j-1]-tr.entry)/atr if j>e else 0.0
        f[f'last5_{tag}']=sg*(c[j-1]-c[j-6])/atr if j>=6 else np.nan
        if len(cl)>=21: f[f'ema9_20_{tag}']=sg*(ema(cl,9)[-1]-ema(cl,20)[-1])/atr
        if len(cl)>=15: r=float(calculate_rsi(pd.Series(cl),14).iloc[-1]); f[f'rsi14_{tag}']=r if sg==1 else 100-r
        w=list(range(max(0,j-5),j)); mv=medvol.loc[d,w].sum() if d in medvol.index and j>0 else np.nan; f[f'relvol5_{tag}']=v[w].sum()/mv if mv and mv>0 else np.nan
        vw=(c[:j]*v[:j]).sum()/v[:j].sum() if j>0 and v[:j].sum() else np.nan; f[f'vwap_dist_{tag}']=sg*(c[j-1]-vw)/atr if j>0 else np.nan
        return f
    row=dict(symbol=t,day=tr.day,year=tr.year,side=tr.side,entry_min=e,risk_atr=tr.risk_atr,hit=tr.hit,exit_L1=tr.exit_L1,ratchet=tr.ratchet,hold=tr.hold,resolved_by_K=bool(hitK or stopK),hitK=bool(hitK),stopK=bool(stopK))
    row.update(feats(e,'e')); row.update(feats(e+K,'k'))
    row['R_exit_at_k']=sg*(o[e+K]-tr.entry)/risk   # full exit at the open of bar e+K
    rows.append(row)
F=pd.DataFrame(rows); F.to_csv(f'{WF}/tenmin-{t}.csv',index=False); print(t,len(F),'trades, resolved by 10:',int(F.resolved_by_K.sum()))
