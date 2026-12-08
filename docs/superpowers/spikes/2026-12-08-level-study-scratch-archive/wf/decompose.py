import sys,glob,numpy as np,pandas as pd
WF='/tmp/claude-0/-home-user/674fad29-d811-528f-8976-b7d04f682c32/scratchpad/wf'; ET='America/New_York'
A=pd.concat([pd.read_csv(f) for f in glob.glob(f'{WF}/wf-*.csv')],ignore_index=True); A=A[(A.status=='ok')&A.variant.isin(['baseline','spacing off'])].copy(); A['year']=A.day.str[:4]
import json
def tape(t):
    m=json.load(open(f'{WF}/private/{t}-manifest.json'))['months']
    fs=[pd.read_parquet(f'{WF}/private/{t}-{mo}.parquet',columns=['ts','open','high','low','close']) for mo in sorted(m) if mo>='2016-12']
    x=pd.concat(fs).set_index('ts').tz_convert(ET).sort_index(); return x.between_time('09:30','15:59')
rows=[]
for t in ['IWM','QQQ','SPY']:
    x=tape(t); days=dict(tuple(x.groupby(x.index.normalize())))
    sub=A[A.symbol==t]
    for r in sub.itertuples():
        d=pd.Timestamp(r.day,tz=ET); z=days.get(d)
        if z is None or pd.isna(r.trigger): continue
        sg=1 if r.side=='CALL' else -1; trig,stop,t1=r.trigger,r.stop,r.t1
        o=z.open.iloc[0]; open_through=sg*(o-trig)>=0
        tt=z[(z.high>=trig)] if sg==1 else z[(z.low<=trig)]
        rec=dict(symbol=t,day=r.day,year=r.year,side=r.side,variant=r.variant,t1=t1,stop=stop,trigger=trig,open_through=open_through,printed=len(tt)>0,touch_bar=(z.index.get_loc(tt.index[0]) if len(tt) else None))
        def path(k_entry,entry,stp,tgt,limit=None):
            if tgt is None or pd.isna(tgt) or k_entry is None or k_entry>=len(z): return None,np.nan
            zz=z.iloc[k_entry:(limit if limit else len(z))]; th=zz[(zz.high>=tgt)] if sg==1 else zz[(zz.low<=tgt)]; ts_=zz[(zz.low<=stp)] if sg==1 else zz[(zz.high>=stp)]
            risk=sg*(entry-stp)
            if risk<=0: return 'invalid',np.nan
            if len(th) and (not len(ts_) or th.index[0]<ts_.index[0]): return 'reach',sg*(tgt-entry)/risk
            if len(ts_): return 'stop',-1.0
            return 'none',sg*(zz.close.iloc[-1]-entry)/risk   # mark the open position at the close instead of zero
        # A: brief literal (wick entry at trigger, structural stop)
        if len(tt):
            k=z.index.get_loc(tt.index[0]); rec['A_out'],rec['A_R']=path(k,trig,stop,t1)
            # B: same entry, five-minute-extreme stop (adverse extreme of the 5 bars before the touch bar, or opening bar on k<5)
            w=z.iloc[max(0,k-5):k] if k>0 else z.iloc[:1]; s5=(w.low.min() if sg==1 else w.high.max()); rec['B_out'],rec['B_R']=path(k,trig,s5,t1)
        # C: confirmed entry: first completed 5-minute close beyond trigger, entry next open, five-minute-extreme stop
        c5=[e for e in range(5,len(z)+1,5) if sg*(z.close.iloc[e-1]-trig)>0]
        if c5:
            e=c5[0]
            if e<len(z):
                en=z.open.iloc[e]; w=z.iloc[e-5:e]; s5=(w.low.min() if sg==1 else w.high.max()); rec['C_entry_bar']=e; rec['C_out'],rec['C_R']=path(e,en,s5,t1)
        rows.append(rec)
D=pd.DataFrame(rows); D.to_csv(f'{WF}/decompose.csv',index=False)
pd.set_option('display.width',250)
P=D[D.printed]
print('== how the trigger printed (baseline rows) =='); b=P[P.variant=='baseline']; print('printed sides',len(b),'| open already through trigger (brief: no entry)',int(b.open_through.sum()),f'({b.open_through.mean():.0%})','| touched in the 09:30 bar but open not through',int(((b.touch_bar==0)&~b.open_through).sum()),'| touched later',int((b.touch_bar>0).sum()))
def tab(df,col,lab):
    out=[]
    for (v),g in df.groupby('variant'):
        gg=g.dropna(subset=[col+'_R']); gg=gg[gg[col+'_out']!='invalid']
        out.append(dict(rule=lab,variant=v,n=len(gg),reach=f"{(gg[col+'_out']=='reach').mean():.0%}",stop=f"{(gg[col+'_out']=='stop').mean():.0%}",neither=f"{(gg[col+'_out']=='none').mean():.0%}",mean_R=round(gg[col+'_R'].mean(),3),CALL_R=round(gg[gg.side=='CALL'][col+'_R'].mean(),3),PUT_R=round(gg[gg.side=='PUT'][col+'_R'].mean(),3),years_pos=int((gg.groupby('year')[col+'_R'].mean()>0).sum())))
    return pd.DataFrame(out)
print('\n== R per side under three execution rules (open position marked at the close, not zero) ==')
print(pd.concat([tab(P,'A','A brief literal: wick entry, structural stop'),tab(P[~P.open_through],'A','A excluding open-through days'),tab(P[~P.open_through],'B','B wick entry, 5-minute stop, excl open-through'),tab(D,'C','C confirmed 5m close, next open, 5-minute stop')]).to_string(index=False))
print('\n== rule C by year (mean R per side) =='); print(D.dropna(subset=['C_R']).groupby(['year','variant']).C_R.mean().unstack().round(3).to_string())
print('\n== rule C: offered R and reach rate =='); 
for v,g in D.dropna(subset=['C_R']).groupby('variant'):
    rr=g[g.C_out=='reach']; print(v,'n',len(g),'reach',f"{(g.C_out=='reach').mean():.0%}",'median R on reach',round(rr.C_R.median(),2),'stop',f"{(g.C_out=='stop').mean():.0%}")
