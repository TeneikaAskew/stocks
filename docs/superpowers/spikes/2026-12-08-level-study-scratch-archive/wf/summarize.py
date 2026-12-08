import pandas as pd,numpy as np,glob
WF='/tmp/claude-0/-home-user/674fad29-d811-528f-8976-b7d04f682c32/scratchpad/wf'
A=pd.concat([pd.read_csv(f) for f in glob.glob(f'{WF}/wf-*.csv')],ignore_index=True); A['year']=A.day.str[:4]
pd.set_option('display.width',260); pd.set_option('display.max_rows',500)
print('== coverage: baseline rows by status per year =='); print(A[A.variant=='baseline'].groupby(['year','status']).size().unstack(fill_value=0).to_string())
B=A[A.status=='ok'].copy()
def summ(g):
    p=g[g.printed.astype(bool)&g.t1.notna()]; h=p[p.reach=='reached before stop']
    return pd.Series(dict(sides=len(g),with_T1=int(g.t1.notna().sum()),printed_T1=len(p),reached=len(h),reach_rate=round(len(h)/max(len(p),1),3),held5=int(h.held5.astype(bool).sum()),stop_first=int((p.reach=='stop first').sum()),
        med_dist_atr=round(p.t1_dist_atr.median(),3),med_R=round(p.offered_R.median(),2),R_total=round(h.offered_R.sum()-(p.reach=='stop first').sum(),1),R_held_only=round(h[h.held5.astype(bool)].offered_R.sum()-(p.reach=='stop first').sum(),1)))
order=['baseline','spacing off','guide fallback','spacing off + guides','all']
print('\n== all tickers, by year (walk-forward blocks) x variant =='); S=B.groupby(['year','variant']).apply(summ,include_groups=False); S=S.reindex(pd.MultiIndex.from_product([sorted(B.year.unique()),order],names=['year','variant'])); print(S.to_string())
print('\n== per ticker, all years =='); print(B.groupby(['symbol','variant']).apply(summ,include_groups=False).reindex(pd.MultiIndex.from_product([['IWM','QQQ','SPY'],order])).to_string())
print('\n== per side, all years =='); print(B.groupby(['side','variant']).apply(summ,include_groups=False).reindex(pd.MultiIndex.from_product([['CALL','PUT'],order])).to_string())
# year-by-year sign consistency: spacing off vs baseline, R_total and reach_rate
base=S.xs('baseline',level='variant'); 
for v in ['spacing off','spacing off + guides','all']:
    x=S.xs(v,level='variant'); d=pd.DataFrame({'dR':(x.R_total-base.R_total).round(1),'dReach':(x.reach_rate-base.reach_rate).round(3),'dStopFirst':(x.stop_first-base.stop_first),'dRheld':(x.R_held_only-base.R_held_only).round(1)})
    print(f'\n== {v} minus baseline, per year ==\n'+d.to_string()); print('years with higher R_total:',int((d.dR>0).sum()),'of',len(d),'| years with higher held-only R:',int((d.dRheld>0).sum()),'| years with lower stop-first:',int((d.dStopFirst<0).sum()))
# per ticker-year matrix for spacing off vs baseline (R_total)
T=B.groupby(['symbol','year','variant']).apply(summ,include_groups=False)
for v in ['spacing off','all']:
    m=(T.xs(v,level='variant').R_total-T.xs('baseline',level='variant').R_total).unstack(0).round(1); print(f'\n== {v} minus baseline R_total by ticker x year ==\n'+m.to_string()); print('positive cells',int((m>0).sum().sum()),'of',m.notna().sum().sum())
