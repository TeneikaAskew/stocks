"""Entry-time feature table for the 4,128 final-rule trades (structural stop). Every feature uses only bars before the entry bar, the day's premarket, or prior sessions. No look-ahead."""
import json,sys,numpy as np,pandas as pd
WF='/tmp/claude-0/-home-user/674fad29-d811-528f-8976-b7d04f682c32/scratchpad/wf'; ET='America/New_York'
sys.path.insert(0,'/home/user/stocks'); from lib.indicators import calculate_rsi
t=sys.argv[1]
T=pd.read_csv(f'{WF}/miss_anatomy.csv'); T=T[T.symbol==t].copy()
m=json.load(open(f'{WF}/private/{t}-manifest.json'))['months']
x=pd.concat([pd.read_parquet(f'{WF}/private/{t}-{mo}.parquet',columns=['ts','open','high','low','close','volume']) for mo in sorted(m) if mo>='2016-10']).set_index('ts').tz_convert(ET).sort_index()
x['day']=x.index.normalize(); rth=x.between_time('09:30','15:59'); pre=x.between_time('04:00','09:29')
# daily RTH frame
D=rth.groupby('day').agg(o=('open','first'),h=('high','max'),l=('low','min'),c=('close','last'),v=('volume','sum'))
D['rsi14']=calculate_rsi(D.c,14); D['ret1']=D.c.pct_change(); D['ret5']=D.c.pct_change(5)
D['rng']=D.h-D.l; D['atr5']=D.rng.rolling(5).mean(); D['atr14']=D.rng.rolling(14).mean()
D['pos20']=(D.c-D.l.rolling(20).min())/(D.h.rolling(20).max()-D.l.rolling(20).min())
D['pre_vol']=pre.groupby('day').volume.sum().reindex(D.index); D['pre_vol_med20']=D.pre_vol.rolling(20).median()
# cumulative RTH volume by minute, 20-day median
rth=rth.copy(); rth['minute']=(rth.index.hour-9)*60+rth.index.minute-30
cum=rth.groupby('day').volume.cumsum(); rth['cumvol']=cum
piv=rth.pivot_table(index='day',columns='minute',values='cumvol'); medcum=piv.rolling(20,min_periods=10).median().shift(1)   # prior 20 days, excluding today
volmin=rth.pivot_table(index='day',columns='minute',values='volume'); medvol=volmin.rolling(20,min_periods=10).median().shift(1)
days={d:g for d,g in rth.groupby('day')}; pres={d:g for d,g in pre.groupby('day')}
census={}
for l in open(f'{WF}/census-{t}.jsonl'):
    r=json.loads(l); census[r['day']]=r
rows=[]
for tr in T.itertuples():
    d=pd.Timestamp(tr.day,tz=ET); g=days.get(d); r=census[tr.day]
    if g is None: continue
    e=int(tr.entry_min); sg=tr.sg; atr=tr.atr; o,h,l,c,v=g.open.values,g.high.values,g.low.values,g.close.values,g.volume.values
    prior=D.loc[:d].iloc[-2] if len(D.loc[:d])>=2 else None   # prior session
    pm=pres.get(d)
    f=dict(symbol=t,day=tr.day,side=tr.side,hit=tr.hit,max_rung=tr.max_rung,ratchet=tr.ratchet,mfe_frac_of_T1=tr.mfe_frac_of_T1,t1_from_entry_atr=tr.t1_from_entry_atr,risk_atr=tr.risk_atr,entry_min=e,year=tr.year,null=tr.null,gap_atr=tr.gap_atr,pm_range_atr=tr.pm_range_atr,range_so_far_atr=tr.range_so_far_atr)
    # daily context (prior sessions only)
    if prior is not None:
        f['rsi14_daily']=prior.rsi14; f['prior_day_ret_dir']=sg*prior.ret1/ (atr/prior.c); f['ret5_dir']=sg*prior.ret5/(atr/prior.c); f['atr5_over_atr14']=prior.atr5/prior.atr14 if prior.atr14 else np.nan; f['pos20_dir']=(prior.pos20 if sg==1 else 1-prior.pos20); f['prior_day_range_atr']=prior.rng/atr
    # premarket
    if pm is not None and len(pm):
        f['pre_vol_rel']=pm.volume.sum()/D.loc[d,'pre_vol_med20'] if D.loc[d,'pre_vol_med20'] else np.nan
        pv=(pm.close*pm.volume).sum()/pm.volume.sum() if pm.volume.sum() else np.nan; f['pre_vwap_dist_dir']=sg*(o[e]-pv)/atr
        f['pre_bars']=len(pm)
    # intraday before entry
    if e>0:
        cv=v[:e].sum(); mc=medcum.loc[d,e-1] if (d in medcum.index and (e-1) in medcum.columns) else np.nan; f['vol_to_entry_rel']=cv/mc if mc and mc>0 else np.nan
        w=slice(max(0,e-5),e); mv=medvol.loc[d,list(range(max(0,e-5),e))].sum() if d in medvol.index else np.nan; f['confirm_vol_rel']=v[w].sum()/mv if mv and mv>0 else np.nan
        vw=(c[:e]*v[:e]).sum()/v[:e].sum() if v[:e].sum() else np.nan; f['vwap_dist_dir']=sg*(o[e]-vw)/atr
        f['confirm_strength_atr']=sg*(c[e-1]-tr.trigger)/atr; f['confirm_bar_range_atr']=(h[w].max()-l[w].min())/atr
        f['open5_range_atr']=(h[:5].max()-l[:5].min())/atr if e>=5 else np.nan
        f['open_to_entry_move_dir']=sg*(o[e]-o[0])/atr
        tt=np.where((h[:e]>=tr.trigger) if sg==1 else (l[:e]<=tr.trigger))[0]; f['touch_to_confirm_min']=(e-int(tt[0])) if len(tt) else np.nan
        # RSI on 1-minute closes (premarket + RTH through e-1)
        closes=np.concatenate([pm.close.values if pm is not None else np.array([]),c[:e]])
        f['rsi14_1m']=float(calculate_rsi(pd.Series(closes),14).iloc[-1]) if len(closes)>=15 else np.nan
        f['rsi14_1m_dir']=f['rsi14_1m'] if sg==1 else (100-f['rsi14_1m'])
    # map clutter between entry and T1
    lv=[v_['price'] for v_ in r['levels']+r['extra']]+[p for gg in r['guides'].values() for p in gg]
    f['levels_between']=sum(1 for p in lv if sg*(p-o[e])>1e-9 and sg*(tr.T1-p)>1e-9)
    rows.append(f)
F=pd.DataFrame(rows); F.to_csv(f'{WF}/features-{t}.csv',index=False); print(t,len(F),'trades,',F.shape[1],'columns')
