from pathlib import Path
import numpy as np
import pandas as pd
from reconstruct import ROOT

def bootstrap(frame):
    temp=frame[['day','aligned','always_up_wins']].copy()
    temp['advantage']=temp.aligned.astype(int)-temp.always_up_wins.astype(int)
    cluster=temp.groupby('day').advantage.agg(['size','sum'])
    rng=np.random.default_rng(1618)
    idx=rng.integers(0,len(cluster),size=(10000,len(cluster)))
    draws=cluster['sum'].to_numpy()[idx].sum(axis=1)/cluster['size'].to_numpy()[idx].sum(axis=1)
    return dict(n=len(frame),days=cluster.shape[0],diff=float(temp.advantage.mean()),ci_lo=float(np.quantile(draws,.025)),ci_hi=float(np.quantile(draws,.975)))

def main():
    full=pd.read_csv(ROOT/'bias_intraday_path.csv').query("horizon_min==30 and state=='ok'")
    intervals=[{'scope':label,**bootstrap(g)} for label,g in [('whole_period',full),*list(full.groupby('block'))]]
    pd.DataFrame(intervals).to_csv(ROOT/'bias_cluster_intervals.csv',index=False)
    d=pd.read_csv(ROOT.parent/'paths/leg_paths.csv').merge(pd.read_csv(ROOT/'bias.csv')[['day','symbol','bias']],on=['day','symbol'])
    d['group']='counterbias'
    d.loc[((d.bias=='bullish')&(d.side=='CALL'))|((d.bias=='bearish')&(d.side=='PUT')),'group']='aligned'
    d.loc[d.bias.eq('mixed')|d.bias.isna(),'group']='mixed_or_unknown'
    a=d.query("state=='eligible' and policy in ['nearest','spaced','guide']")
    result=a.groupby(['block','horizon','policy','group']).agg(n=('day','size'),mean_netR=('net_2bp_lo','mean'),mean_grossR=('r_lo','mean')).reset_index()
    result.to_csv(ROOT/'bias_leg_outcomes.csv',index=False)


if __name__=='__main__': main()
