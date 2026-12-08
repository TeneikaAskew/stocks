import glob,json,numpy as np,pandas as pd
WF='/tmp/claude-0/-home-user/674fad29-d811-528f-8976-b7d04f682c32/scratchpad/wf'; ET='America/New_York'
A=pd.concat([pd.read_csv(f) for f in glob.glob(f'{WF}/wf-*.csv')],ignore_index=True)
A=A[(A.status=='ok')&A.trigger.notna()&A.t1.notna()&A.stop.notna()].copy(); A['year']=A.day.str[:4]
def tape(t):
    m=json.load(open(f'{WF}/private/{t}-manifest.json'))['months']
    x=pd.concat([pd.read_parquet(f'{WF}/private/{t}-{mo}.parquet',columns=['ts','open','high','low','close']) for mo in sorted(m) if mo>='2016-12'])
    x=x.set_index('ts').tz_convert(ET).sort_index(); return x.between_time('09:30','15:59')
EXITS=['E0_t1','E1_be_after_t1','E2_trail5m_after_t1','E3_chand_after_t1','E4_hold_close','E5_trail5m_from_entry']
def sim(o,h,l,c,k,entry,stop0,t1,sg,atr):
    n=len(c); risk=sg*(entry-stop0)
    if risk<=0 or k>=n: return None
    stops={e:stop0 for e in EXITS}; alive={e:True for e in EXITS}; R={}
    reached=False; ext=h[k] if sg==1 else l[k]; t1_i=None
    for i in range(k,n):
        for e in EXITS:
            if not alive[e] or e=='E0_t1': continue
            s=stops[e]
            if (l[i]<=s) if sg==1 else (h[i]>=s):
                fill = min(s,o[i]) if sg==1 else max(s,o[i])
                if i==k: fill=s   # entry bar: fill at the stop itself
                R[e]=sg*(fill-entry)/risk; alive[e]=False
        if not reached and ((h[i]>=t1) if sg==1 else (l[i]<=t1)):
            if alive['E1_be_after_t1'] or True: reached=True; t1_i=i
        ext=max(ext,h[i]) if sg==1 else min(ext,l[i])
        w=slice(max(k,i-4),i+1); w5=l[w].min() if sg==1 else h[w].max()
        up=(lambda a,b: max(a,b)) if sg==1 else (lambda a,b: min(a,b))
        if reached:
            stops['E1_be_after_t1']=up(stops['E1_be_after_t1'],entry)
            stops['E2_trail5m_after_t1']=up(stops['E2_trail5m_after_t1'],w5)
            stops['E3_chand_after_t1']=up(stops['E3_chand_after_t1'],ext-sg*0.5*atr)
        stops['E5_trail5m_from_entry']=up(stops['E5_trail5m_from_entry'],w5)
        if not any(alive[e] for e in EXITS if e!='E0_t1'): break
    for e in EXITS:
        if e!='E0_t1' and alive[e]: R[e]=sg*(c[-1]-entry)/risk
    # E0: first target vs original stop, ties to stop (same as before)
    hh=np.where((h[k:]>=t1) if sg==1 else (l[k:]<=t1))[0]; ss=np.where((l[k:]<=stop0) if sg==1 else (h[k:]>=stop0))[0]
    if len(hh) and (not len(ss) or hh[0]<ss[0]): R['E0_t1']=sg*(t1-entry)/risk
    elif len(ss): R['E0_t1']=-1.0
    else: R['E0_t1']=sg*(c[-1]-entry)/risk
    R['reached_t1']=reached; R['risk']=risk; R['mfe_atr']=sg*(ext-entry)/atr
    return R
rows=[]
for t in ['IWM','QQQ','SPY']:
    x=tape(t); days={d:(g.open.values,g.high.values,g.low.values,g.close.values) for d,g in x.groupby(x.index.normalize())}
    for r in A[A.symbol==t].itertuples():
        d=pd.Timestamp(r.day,tz=ET)
        if d not in days: continue
        o,h,l,c=days[d]; sg=1 if r.side=='CALL' else -1; trig,stop,t1,atr=r.trigger,r.stop,r.t1,r.atr
        base=dict(symbol=t,day=r.day,year=r.year,side=r.side,variant=r.variant,t1_dist_atr=abs(t1-trig)/atr,t1_dist_usd=abs(t1-trig),t1_dist_pct=abs(t1-trig)/trig*100,stop_dist_atr=abs(trig-stop)/atr,offered_R_A=abs(t1-trig)/abs(trig-stop))
        open_through=sg*(o[0]-trig)>=0
        tt=np.where((h>=trig) if sg==1 else (l<=trig))[0]
        if len(tt) and not open_through:
            k=tt[0]; s=sim(o,h,l,c,k,trig,stop,t1,sg,atr)
            if s: rows.append({**base,'rule':'A wick entry, structural stop',**s})
        c5=[e for e in range(5,len(c)+1,5) if sg*(c[e-1]-trig)>0]
        if c5 and c5[0]<len(c):
            e=c5[0]; en=o[e]; w=slice(e-5,e); s5=l[w].min() if sg==1 else h[w].max()
            s=sim(o,h,l,c,e,en,s5,t1,sg,atr)
            if s: rows.append({**base,'rule':'C confirmed entry, 5m stop',**s,'offered_R_C':sg*(t1-en)/(sg*(en-s5)) if sg*(en-s5)>0 else np.nan,'entry_to_t1_atr':sg*(t1-en)/atr})
        # T1 as the entry: first 5m close beyond T1, entry next open, stop at the trigger (the level behind)
        c5t=[e for e in range(5,len(c)+1,5) if sg*(c[e-1]-t1)>0]
        if c5t and c5t[0]<len(c):
            e=c5t[0]; en=o[e]; s=sim(o,h,l,c,e,en,trig,t1,sg,atr)   # t1 already passed; E0 degenerates, ignore it
            if s: rows.append({**base,'rule':'T1 as entry, stop at trigger',**s})
D=pd.DataFrame(rows); D.to_csv(f'{WF}/runpast.csv',index=False)
pd.set_option('display.width',260); pd.set_option('display.max_columns',30)
print('== How far T1 sits from the trigger (baseline vs spacing off; all sides with a T1) ==')
for v,g in A.groupby('variant'):
    d=(g.t1-g.trigger).abs()/g.atr; usd=(g.t1-g.trigger).abs(); R=(g.t1-g.trigger).abs()/(g.trigger-g.stop).abs()
    print(f"{v:22s} n={len(g):5d} | T1-trigger ATR: p10 {d.quantile(.1):.2f} p25 {d.quantile(.25):.2f} med {d.median():.2f} p75 {d.quantile(.75):.2f} | <0.10 ATR {(d<0.10).mean():.0%} <0.25 {(d<0.25).mean():.0%} >0.50 {(d>0.5).mean():.0%} | $ med {usd.median():.2f} | offered R (struct stop) med {R.median():.2f}")
C=D[D.rule.str.startswith('C')]
print('\n== Rule C: T1 distance from the actual entry (next open after confirmed close) ==')
for v,g in C.groupby('variant'):
    d=g.entry_to_t1_atr; print(f"{v:22s} n={len(g):5d} | entry->T1 ATR: p10 {d.quantile(.1):.2f} med {d.median():.2f} p75 {d.quantile(.75):.2f} | already past T1 at entry {(d<=0).mean():.0%} | within 0.10 ATR {((d>0)&(d<0.10)).mean():.0%} | offered R med {g.offered_R_C.median():.2f}")
print('\n== R per side by exit (mean R; years positive of 10) ==')
out=[]
for (rule,v),g in D.groupby(['rule','variant']):
    for e in EXITS:
        if rule.startswith('T1') and e=='E0_t1': continue
        s=g[e].dropna(); yp=int((g.groupby('year')[e].mean()>0).sum())
        out.append(dict(rule=rule,variant=v,exit=e,n=len(s),mean_R=round(s.mean(),3),median_R=round(s.median(),2),win=f"{(s>0).mean():.0%}",p90_R=round(s.quantile(.9),2),years_pos=yp))
O=pd.DataFrame(out); print(O.to_string(index=False))
print('\n== mean favorable excursion after entry, in ATR ==')
print(D.groupby(['rule','variant']).mfe_atr.describe()[['count','25%','50%','75%']].round(2).to_string())
