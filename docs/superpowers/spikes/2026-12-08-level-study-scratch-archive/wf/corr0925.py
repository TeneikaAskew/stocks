import numpy as np,pandas as pd,warnings; warnings.filterwarnings('ignore')
from sklearn.linear_model import LogisticRegression; from sklearn.metrics import roc_auc_score; from sklearn.preprocessing import StandardScaler; from sklearn.pipeline import make_pipeline
WF='/tmp/claude-0/-home-user/674fad29-d811-528f-8976-b7d04f682c32/scratchpad/wf'
d=pd.concat([pd.read_csv(f'{WF}/sides0925-{t}.csv') for t in ['IWM','QQQ','SPY']])
d=d[~d.open_through]  # open already through trigger: no print question
feats=['trig_dist_atr','t1_dist_atr','stop_dist_atr','pm_range_atr','gap_dir_atr','rsi14_daily_dir','ret1_dir','ret5_dir','atr5_over_atr14','pos20_dir','prior_range_atr','prior_vol_rel','pre_vol_rel','pre_vwap_dist_dir','pre_trend_dir','pre_last30_dir','dow']
d['printed']=d.printed.astype(float); d['confirmed']=d.confirmed.astype(float)
# confirmed given printed; hit given confirmed (hit from the struct2 trade table; NaN where no entry under the final rule)
P=d; C=d[d.printed==1]; H=d[d.hit.notna()]
print('rows: sides',len(d),'printed',int(d.printed.sum()),f'{d.printed.mean():.3f}','confirmed|printed',int(C.confirmed.sum()),f'{C.confirmed.mean():.3f}','entered(final rule)',len(H),'hit',f'{H.hit.mean():.3f}')
def pb(df,y,ins):
    out={}
    for f in feats:
        s=df[[f,y]].dropna(); 
        if ins is not None: s=s[(s.index.isin(df[df.year<=2022].index)) if ins else (s.index.isin(df[df.year>=2023].index))]
        out[f]=np.corrcoef(s[f],s[y])[0,1] if len(s)>100 else np.nan
    return pd.Series(out)
d=d.reset_index(drop=True); P=d; C=d[d.printed==1]; H=d[d.hit.notna()]
M=pd.DataFrame({'printed_all':pb(P,'printed',None),'printed_IS':pb(P,'printed',True),'printed_OOS':pb(P,'printed',False),
                'confirmed_all':pb(C,'confirmed',None),'confirmed_IS':pb(C,'confirmed',True),'confirmed_OOS':pb(C,'confirmed',False),
                'hit_all':pb(H,'hit',None),'hit_IS':pb(H,'hit',True),'hit_OOS':pb(H,'hit',False)})
M['n_sides']=[P[f].notna().sum() for f in feats]
pd.set_option('display.width',250); print(M.round(3).sort_values('hit_all',key=abs,ascending=False)); M.round(4).to_csv(f'{WF}/corr0925-matrix.csv')
# feature-feature
FF=d[feats].corr(); FF.round(2).to_csv(f'{WF}/corr0925-features.csv'); 
big=[(a,b,FF.loc[a,b]) for i,a in enumerate(feats) for b in feats[i+1:] if abs(FF.loc[a,b])>0.3]; print('\nfeature pairs |r|>0.3:',[(a,b,round(c,2)) for a,b,c in big])
# walk-forward AUC: train<=2022 test>=2023
def wf(df,y,fs,label):
    s=df[fs+[y,'year']].dropna(); tr=s[s.year<=2022]; te=s[s.year>=2023]
    m=make_pipeline(StandardScaler(),LogisticRegression(max_iter=2000,C=1.0)).fit(tr[fs],tr[y]); p=m.predict_proba(te[fs])[:,1]
    print(f'{label:34s} train {len(tr):5d} test {len(te):5d} AUC {roc_auc_score(te[y],p):.3f}  base rate test {te[y].mean():.3f}')
    return m
geo_print=['trig_dist_atr','pm_range_atr','gap_dir_atr','prior_range_atr']; ind=[f for f in feats if f not in geo_print+['t1_dist_atr','stop_dist_atr']]
print('\nWALK-FORWARD AUC (0.5 = coin flip)')
wf(P,'printed',['trig_dist_atr'],'printed: trigger distance only'); wf(P,'printed',geo_print,'printed: geometry'); wf(P,'printed',geo_print+ind,'printed: geometry+indicators'); wf(P,'printed',ind,'printed: indicators only')
wf(C,'confirmed',['trig_dist_atr'],'confirmed|printed: trig dist'); wf(C,'confirmed',geo_print,'confirmed|printed: geometry'); wf(C,'confirmed',geo_print+ind,'confirmed|printed: geo+ind'); wf(C,'confirmed',ind,'confirmed|printed: indicators')
geo_hit=['t1_dist_atr','stop_dist_atr','trig_dist_atr','pm_range_atr']
wf(H,'hit',['t1_dist_atr'],'hit|entered: T1 distance only'); wf(H,'hit',geo_hit,'hit|entered: geometry'); wf(H,'hit',geo_hit+ind,'hit|entered: geometry+indicators'); wf(H,'hit',ind,'hit|entered: indicators only')
# quintiles for the strongest ones, OOS only
te=P[P.year>=2023]
for f in ['trig_dist_atr','pm_range_atr','gap_dir_atr']:
    q=pd.qcut(te[f],5,duplicates='drop'); print(f'\nprinted rate OOS by {f} quintile:'); print(te.groupby(q).printed.agg(['mean','size']).round(3).to_string())
teH=H[H.year>=2023]
for f in ['t1_dist_atr','pre_vol_rel','rsi14_daily_dir','pre_trend_dir']:
    q=pd.qcut(teH[f],5,duplicates='drop'); print(f'\nhit rate OOS by {f} quintile:'); print(teH.groupby(q).hit.agg(['mean','size']).round(3).to_string())
