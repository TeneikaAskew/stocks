"""At 09:25, for every side with a trigger: features known then, and three outcomes: printed (trigger touched in RTH), confirmed (5-minute close beyond it), reached T1 (for confirmed entries, structural stop). No look-ahead."""
import json,sys,numpy as np,pandas as pd
WF='/tmp/claude-0/-home-user/674fad29-d811-528f-8976-b7d04f682c32/scratchpad/wf'; ET='America/New_York'
sys.path.insert(0,'/home/user/stocks'); from lib.indicators import calculate_rsi
t=sys.argv[1]
m=json.load(open(f'{WF}/private/{t}-manifest.json'))['months']
x=pd.concat([pd.read_parquet(f'{WF}/private/{t}-{mo}.parquet',columns=['ts','open','high','low','close','volume']) for mo in sorted(m) if mo>='2016-10']).set_index('ts').tz_convert(ET).sort_index()
x['day']=x.index.normalize(); rth=x.between_time('09:30','15:59'); pre=x.between_time('04:00','09:24')
D=rth.groupby('day').agg(o=('open','first'),h=('high','max'),l=('low','min'),c=('close','last'),v=('volume','sum'))
D['rsi14']=calculate_rsi(D.c,14); D['ret1']=D.c.pct_change(); D['ret5']=D.c.pct_change(5); D['rng']=D.h-D.l; D['atr5']=D.rng.rolling(5).mean(); D['atr14']=D.rng.rolling(14).mean()
D['pos20']=(D.c-D.l.rolling(20).min())/(D.h.rolling(20).max()-D.l.rolling(20).min()); D['vol_med20']=D.v.rolling(20).median().shift(1)
D['pre_vol']=pre.groupby('day').volume.sum().reindex(D.index); D['pre_vol_med20']=D.pre_vol.rolling(20,min_periods=10).median().shift(1)
days={d:g for d,g in rth.groupby('day')}; pres={d:g for d,g in pre.groupby('day')}
H=pd.concat([pd.read_csv(f'{WF}/exp3-struct2-{t}.csv')]); H=H[H.ladder=='spaced'].set_index(['day','side'])
rows=[]
for l in open(f'{WF}/census-{t}.jsonl'):
    r=json.loads(l); d=pd.Timestamp(r['day'],tz=ET); g=days.get(d)
    if g is None or len(D.loc[:d])<22: continue
    prior=D.loc[:d].iloc[-2]; pm=pres.get(d); atr=r['atr']; o,h,l_,c=g.open.values,g.high.values,g.low.values,g.close.values; n=len(c)
    for side,sg in [('CALL',1),('PUT',-1)]:
        sd=r['sides'][side]; tg=sd['trigger']
        if tg is None or sd['stop'] is None: continue
        T=[v['price'] for v in sd['targets'] if sg*(v['price']-tg)>0]
        tt=np.where((h>=tg) if sg==1 else (l_<=tg))[0]; open_through=sg*(o[0]-tg)>=0
        printed=bool(len(tt)) and not open_through; c5=[e for e in range(5,n+1,5) if sg*(c[e-1]-tg)>0]; confirmed=bool(c5) and c5[0]<n and not open_through
        hit=np.nan
        if (r['day'],side) in H.index:
            hr=H.loc[(r['day'],side)]; hit=float(hr.max_rung>=1) if np.ndim(hr.max_rung)==0 else float(hr.max_rung.iloc[0]>=1)
        f=dict(symbol=t,day=r['day'],year=int(r['day'][:4]),side=side,printed=printed,confirmed=confirmed,hit=hit,open_through=open_through,has_T1=bool(T),
               trig_dist_atr=sg*(tg-r['reference'])/atr, t1_dist_atr=(sg*(T[0]-tg)/atr if T else np.nan), stop_dist_atr=sg*(tg-sd['stop'])/atr,
               pm_range_atr=(r['pre_high']-r['pre_low'])/atr, gap_dir_atr=sg*(r['reference']-r['prior_close'])/atr if r.get('prior_close') else np.nan,
               rsi14_daily_dir=(prior.rsi14 if sg==1 else 100-prior.rsi14), ret1_dir=sg*prior.ret1*prior.c/atr, ret5_dir=sg*prior.ret5*prior.c/atr, atr5_over_atr14=prior.atr5/prior.atr14, pos20_dir=(prior.pos20 if sg==1 else 1-prior.pos20), prior_range_atr=prior.rng/atr,
               prior_vol_rel=prior.v/D.loc[d,'vol_med20'] if D.loc[d,'vol_med20'] else np.nan, dow=d.dayofweek)
        if pm is not None and len(pm):
            f['pre_vol_rel']=pm.volume.sum()/D.loc[d,'pre_vol_med20'] if D.loc[d,'pre_vol_med20'] else np.nan
            pv=(pm.close*pm.volume).sum()/pm.volume.sum() if pm.volume.sum() else np.nan; f['pre_vwap_dist_dir']=sg*(r['reference']-pv)/atr
            f['pre_trend_dir']=sg*(pm.close.iloc[-1]-pm.open.iloc[0])/atr; f['pre_last30_dir']=sg*(pm.close.iloc[-1]-pm.close.iloc[-31])/atr if len(pm)>31 else np.nan
        rows.append(f)
pd.DataFrame(rows).to_csv(f'{WF}/sides0925-{t}.csv',index=False); print(t,len(rows))
