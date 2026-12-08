"""Paired structural T1 vs displayed ATR guide on opening gaps >= 0.50 prior daily ATR."""
from pathlib import Path
import sys
import numpy as np
import pandas as pd
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parents[1]/'intraday_study'/'paths'))
from summarize import paired_interval
K=['day','symbol','side']
def run():
    scored=pd.read_csv(HERE/'all_editions_scored.csv.gz',low_memory=False)
    base=scored[(scored.data_qualified==True)&(scored.large_gap==True)&(scored.horizon=='60m')]
    fields=K+['block','state','full_window','net_2bp_lo','net_2bp_hi','result','target','entry_at','entry_price','stop']
    arms={}
    for edition,b in base.groupby('edition'):
        a=b[b.policy.eq('spaced')][fields]
        g=b[b.policy.eq('guide')][fields]
        pair=a.merge(g,on=K+['block'],suffixes=('_spaced','_guide'),validate='one_to_one')
        both=pair[pair.state_spaced.eq('eligible') & pair.state_guide.eq('eligible')].copy()
        assert both.entry_at_spaced.eq(both.entry_at_guide).all() and both.entry_price_spaced.eq(both.entry_price_guide).all() and both.stop_spaced.eq(both.stop_guide).all()
        assert both.net_2bp_lo_spaced.eq(both.net_2bp_hi_spaced).all() and both.net_2bp_lo_guide.eq(both.net_2bp_hi_guide).all()
        both['delta']=both.net_2bp_lo_spaced-both.net_2bp_lo_guide
        arms[edition]=both
    common=set.intersection(*(set(x[K].itertuples(index=False,name=None)) for label,x in arms.items() if label in ['early_0821','late_0920']))
    rows=[]
    for edition,ab in arms.items():
        for eligibility,sample in [('per_edition',ab),('common_early_late_sides',ab[[k in common for k in ab[K].itertuples(index=False,name=None)]])]:
            for horizon_policy,total in [('through_60_or_close',sample),('full_60',sample[sample.full_window_spaced & sample.full_window_guide])]:
                for section,grp in [('ALL',total),*total.groupby('block'),*total.groupby('side')]:
                    if grp.empty:continue
                    lo,hi=paired_interval(grp,'delta')
                    rows.append(dict(edition=edition,sample=eligibility,horizon_policy=horizon_policy,section=section,paired_entries=len(grp),dates=grp.day.nunique(),spaced_hits=grp.result_spaced.eq('target').sum(),
                        guide_hits=grp.result_guide.eq('target').sum(),spaced_net=grp.net_2bp_lo_spaced.mean(),guide_net=grp.net_2bp_lo_guide.mean(),spaced_minus_guide=grp.delta.mean(),ci_lo=lo,ci_hi=hi))
    result=pd.DataFrame(rows);result.to_csv(HERE/'gap_structural_vs_guide.csv',index=False)
    print(result[result.section.eq('ALL')&result.horizon_policy.eq('full_60')].to_string(index=False))
    print(result[result.section.eq('ALL')&result.horizon_policy.eq('through_60_or_close')].to_string(index=False))
if __name__=='__main__':run()
