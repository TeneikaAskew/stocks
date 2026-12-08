"""Paired and standalone summaries across horizons; the initial all-side denominator is retained."""
from itertools import combinations
from pathlib import Path
import sys
import numpy as np
import pandas as pd

from score import HERE, LAST, KEY, SPACING
sys.path.insert(0,str(LAST/'paths'))
from summarize import paired_interval

UNQUALIFIED={'missing_ladder_inputs','incomplete_or_duplicate_minutes','missing_minute_file','invalid_trigger_stop','missing_stop',
             'price_basis_unverified','invalid_ohlc','unqualified_gap_or_atr'}

def strata(w):
    for block,y in [('all',w),*w.groupby('block')]:
        for side,u in [('both',y),*y.groupby('side')]:
            for name,x in [('all',u),('gap',u[u.large_gap.eq(True)]),('non_gap',u[u.large_gap.eq(False)])]:
                if len(x):yield dict(block=block,side=side,gap_group=name),x

def make_wide(frame):
    w=(frame.drop_duplicates(KEY).set_index(KEY)[['block','large_gap','session_minutes_left','full_window']])
    joins=frame.set_index(KEY+['spacing'])[['state','outcome','net_r','net_r_hi','r_lo','target_R','entry_to_window_close_R','mfe_R','mae_R','target']].unstack('spacing')
    joins.columns=[f'{metric}_{arm}' for metric,arm in joins.columns]
    return w.join(joins,validate='one_to_one').reset_index()

def stats(x,arm):
    n=len(x);result=x[f'outcome_{arm}']
    return dict(n=n,days=x.day.nunique(),target_hits=int(result.eq('target').sum()),ambiguous=int(result.eq('ambiguous').sum()),
        stopped=int(result.eq('stop').sum()),timed=int(result.eq('timed').sum()),net_positive=int((x[f'net_r_{arm}']>0).sum()),
        mean_gross_r=x[f'r_lo_{arm}'].mean(),mean_net_r=x[f'net_r_{arm}'].mean(),mean_net_r_upper=x[f'net_r_hi_{arm}'].mean(),
        median_net_r=x[f'net_r_{arm}'].median(),mean_target_R=x[f'target_R_{arm}'].mean(),
        mean_directional_terminal_R=x[f'entry_to_window_close_R_{arm}'].mean(),mean_mfe_R=x[f'mfe_R_{arm}'].mean(),mean_mae_R=x[f'mae_R_{arm}'].mean())

def main():
    frame=pd.read_csv(HERE/'scored_paths.csv.gz')
    daily=[]; matched=[]; base=[]
    frame.groupby(['confirmation','horizon','spacing','block','side','state'],dropna=False).size().rename('n').reset_index().to_csv(HERE/'eligibility.csv',index=False)
    for (tf,h),sub in frame.groupby(['confirmation','horizon']):
        w=make_wide(sub)
        for group,g in strata(w):
            eligible={a:g[f'state_{a}'].eq('eligible') for a in SPACING}
            all_ok=np.logical_and.reduce([eligible[a] for a in SPACING])
            known=~g['state_0'].isin(UNQUALIFIED)
            for label in ('full','capped'):
                if label=='capped' and h=='EOD':continue
                full=g.full_window.eq(True) if label=='full' else pd.Series(True,index=g.index)
                base_cols=dict(**group,confirmation=tf,horizon=h,window=label)
                for arm in SPACING:
                    qualified=g[eligible[arm] & full]
                    both=g[all_ok & full]
                    for scope,x in [('standalone',qualified),('all_four',both)]:
                        daily.append(dict(**base_cols,scope=scope,spacing=arm,**stats(x,arm),
                            requested=len(g),known_sides=int(known.sum()),right_censored=int((eligible[arm]&~full).sum()),
                            all4_right_censored=int((all_ok & ~full).sum())))
                    if h=='60' and label=='full':
                        qualified_days=g[known][['day','symbol']].drop_duplicates().shape[0]
                        base.append(dict(**base_cols,spacing=arm,known_ticker_days=qualified_days,eligible=len(qualified),
                            net_r_per_known_day=qualified[f'net_r_{arm}'].sum()/qualified_days if qualified_days else None))
                for a,b in combinations(SPACING,2):
                    x=g[eligible[a]&eligible[b]&full]
                    higher=x[f'net_r_{b}'];lower=x[f'net_r_{a}']
                    delta=higher-lower
                    ci=(None,None)
                    if h=='60' and label=='full' and group['side']=='both' and len(x):
                        ci=paired_interval(pd.DataFrame({'day':x.day,'diff':delta}),'diff')
                    matched.append(dict(**base_cols,lower=a,higher=b,n=len(x),distinct_dates=x.day.nunique(),same_target=int((x[f'target_{b}']==x[f'target_{a}']).sum()),
                        lower_hits=int(x[f'outcome_{a}'].eq('target').sum()),higher_hits=int(x[f'outcome_{b}'].eq('target').sum()),
                        mean_network_lower=lower.mean(),mean_network_higher=higher.mean(),mean_higher_minus_lower=delta.mean(),
                        ci_lower95=ci[0],ci_upper95=ci[1],right_censored=int((eligible[a]&eligible[b]&~full).sum())))
    pd.DataFrame(daily).to_csv(HERE/'horizon_policy.csv',index=False)
    pd.DataFrame(matched).rename(columns={'mean_network_lower':'mean_net_r_lower','mean_network_higher':'mean_net_r_higher'}).to_csv(HERE/'horizon_pairs.csv',index=False)
    pd.DataFrame(base).to_csv(HERE/'opportunity_net_r.csv',index=False)

if __name__=='__main__':main()
