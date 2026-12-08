"""Paired conditional ladders and full-window intraday exit outcomes by snapshot clock."""
from pathlib import Path
import json,sys,gzip,hashlib,io
import numpy as np
import pandas as pd
HERE=Path(__file__).resolve().parent
STUDY=HERE.parents[1]/'intraday_study'
sys.path.insert(0,str(STUDY/'paths'))
import study
from summarize import paired_interval
K=study.KEY
H={'1m':1,'5m':5,'10m':10,'15m':15,'30m':30,'60m':60,'eod':390}
E='early_0821'; L='late_0920'; S='late_0921_sensitivity'
def read_parts(what):
    return pd.concat([pd.read_csv(HERE/(sym+'_'+what+'.csv'),float_precision='round_trip') for sym in study.SYMBOLS],ignore_index=True)
def geom(a,b,keys,f):
    x=a.merge(b,on=keys,validate='one_to_one',suffixes=('_a','_b'))
    av=x[f+'_a'];bv=x[f+'_b']
    present=av.notna()&bv.notna()
    same=av.eq(bv) if av.dtype==object else (av-bv).abs().lt(1e-8)
    return dict(original_rows=len(x),both_available=present.sum(),unchanged_present=(present&same).sum(),changed_present=(present&~same).sum(),
                gained=(av.isna()&bv.notna()).sum(),lost=(av.notna()&bv.isna()).sum(),both_missing=(av.isna()&bv.isna()).sum(),
                changed_including_availability=(present&~same|av.isna()^bv.isna()).sum())
def render_geometry(alllegs):
    supp=[]
    for a,b in [(E,L),(L,S)]:
        left=alllegs[alllegs.edition==a];right=alllegs[alllegs.edition==b]
        fs=['trigger','stop','spaced','nearest','guide','structural_ladder','spaced_ladder','guide_ladder']
        for name,x in [('ALL',left),*left.groupby('side')]:
            if name=='ALL':y=right
            else:y=right[right.side==name]
            for f in fs:supp.append(dict(first=a,second=b,side=name,field=f,**geom(x,y,K,f)))
    pd.DataFrame(supp).to_csv(HERE/'geometry_comparison.csv',index=False)
def summary(records):
    qual=records[records.data_qualified].copy()
    key=['day','symbol','side','policy','horizon']
    summed=[]; activation=[]; perday=[]
    for a,b in [(E,L),(L,S)]:
        d=qual[qual.edition==a].merge(qual[qual.edition==b],on=key,suffixes=('_a','_b'),validate='one_to_one')
        for (policy,h),g in d.groupby(['policy','horizon'],sort=False):
            for section,sub in [('ALL',g),*g.groupby('side'),*g.groupby('block_a')]:
                active_a=sub.entry_at_a.notna();active_b=sub.entry_at_b.notna()
                ea=sub.state_a.eq('eligible');eb=sub.state_b.eq('eligible')
                fa=sub.full_window_a.eq(True);fb=sub.full_window_b.eq(True)
                paired=sub[ea&eb&fa&fb].copy()
                paired['delta']=paired.net_2bp_lo_b-paired.net_2bp_lo_a
                same=(paired.entry_at_a.eq(paired.entry_at_b)&paired.entry_price_a.eq(paired.entry_price_b)&paired.stop_a.eq(paired.stop_b)&paired.target_a.eq(paired.target_b))
                paired['delta_lo']=np.where(same,0,paired.net_2bp_lo_b-paired.net_2bp_hi_a)
                paired['delta_hi']=np.where(same,0,paired.net_2bp_hi_b-paired.net_2bp_lo_a)
                entry_a=sub[ea&fa]; entry_b=sub[eb&fb]
                row=dict(first=a,second=b,section=section,horizon=h,policy=policy,qualified_legs=len(sub),a_active=int(active_a.sum()),
                     b_active=int(active_b.sum()),a_eligible=int(ea.sum()),b_eligible=int(eb.sum()),a_full=len(entry_a),b_full=len(entry_b),
                     a_all_hits=entry_a.result_a.eq('target').sum(),b_all_hits=entry_b.result_b.eq('target').sum(),
                     a_all_mean_net=entry_a.net_2bp_lo_a.mean(),b_all_mean_net=entry_b.net_2bp_lo_b.mean(),
                     paired_full=len(paired),different_model_entry_times=(~paired.entry_at_a.eq(paired.entry_at_b)).sum(),
                     a_paired_hits=paired.result_a.eq('target').sum(),b_paired_hits=paired.result_b.eq('target').sum(),
                     a_paired_mean=paired.net_2bp_lo_a.mean(),b_paired_mean=paired.net_2bp_lo_b.mean(),paired_mean_difference=paired.delta.mean(),
                     a_paired_stops=paired.result_a.eq('stop').sum(),b_paired_stops=paired.result_b.eq('stop').sum())
                if h=='60m':
                    lo=paired_interval(paired,'delta_lo')[0];hi=paired_interval(paired,'delta_hi')[1]
                    row.update(ci_lo=lo,ci_hi=hi)
                summed.append(row)
                if h=='60m' and policy=='spaced':
                    activation.append(dict(first=a,second=b,section=section,qualified_legs=len(sub),both_entries=(active_a&active_b).sum(),
                        gained=(~active_a&active_b).sum(),lost=(active_a&~active_b).sum(),neither=(~active_a&~active_b).sum(),
                        different_entry_minute=(active_a&active_b&~sub.entry_at_a.eq(sub.entry_at_b)).sum()))
                if h=='60m' and section=='ALL':
                    # Match the previously frozen horizon: flatten any remaining position at the closing bell.
                    one=sub.copy()
                    one['a']=one.net_2bp_lo_a.where(ea,0);one['b']=one.net_2bp_lo_b.where(eb,0)
                    z=one.groupby(['day','symbol'],as_index=False)[['a','b']].sum();z['delta']=z.b-z.a
                    low,high=paired_interval(z,'delta')
                    perday.append(dict(first=a,second=b,policy=policy,qualified_ticker_days=len(z),a_net=z.a.mean(),b_net=z.b.mean(),delta=z.delta.mean(),ci_lo=low,ci_hi=high,
                        eligible_both=(ea&eb).sum(),hits_a_both=(sub.result_a.eq('target')&ea&eb).sum(),hits_b_both=(sub.result_b.eq('target')&ea&eb).sum(),
                        a_matched_net=sub.loc[ea&eb,'net_2bp_lo_a'].mean(),b_matched_net=sub.loc[ea&eb,'net_2bp_lo_b'].mean()))
    pd.DataFrame(summed).to_csv(HERE/'paired_horizons.csv',index=False)
    pd.DataFrame(activation).to_csv(HERE/'activation.csv',index=False)
    pd.DataFrame(perday).to_csv(HERE/'qualified_ticker_days.csv',index=False)
def main():
    legs=read_parts('ladders'); assert len(legs)==3*768 and not legs.duplicated(K+['edition']).any()
    legs[legs.edition==L].sort_values(K).to_csv(HERE/'late_ladders.csv',index=False)
    parts=read_parts('parity');parts.to_csv(HERE/'late_published_parity.csv',index=False)
    read_parts('attribution').to_csv(HERE/'input_attribution.csv',index=False)
    tapes=study.read_tapes([Path('/workspace/scratch/brief_evaluation/private'),STUDY/'archive'])
    legs['data_qualified']=[r.status=='ok' and tapes[(r.day,r.symbol)][1]=='ok' for r in legs.itertuples()]
    render_geometry(legs[legs.data_qualified])
    study.HORIZONS=H
    study.POLICIES=('nearest','spaced','guide')
    rows=[]
    for row in legs.to_dict('records'):
        for result in study.score(row,tapes[(row['day'],row['symbol'])]):
            got=result.get('horizon_bars',0)
            result['full_window']=bool(got and (result['horizon']=='eod' or got==H[result['horizon']]))
            result['edition']=row['edition'];result['data_qualified']=row['data_qualified'];rows.append(result)
    scored=pd.DataFrame(rows)
    assert len(scored)==3*768*len(study.POLICIES)*len(H)
    subset=scored[scored.edition.eq(E)&scored.horizon.isin(['30m','60m','eod'])]
    earlier=pd.read_csv(STUDY/'paths'/'leg_paths.csv',float_precision='round_trip')
    p=earlier[earlier.policy.isin(study.POLICIES)].merge(subset,on=K+['horizon','policy'],suffixes=('_old','_new'),validate='one_to_one')
    assert len(p)==len(subset) and p.state_old.eq(p.state_new).all() and np.allclose(p.net_2bp_lo_old,p.net_2bp_lo_new,atol=1e-9,equal_nan=True)
    scored.to_csv(HERE/'all_editions_scored.csv.gz',index=False)
    summary(scored)
    print('baseline parity',len(p),'qualified',len(legs[legs.data_qualified])/3,'score rows',len(scored))
if __name__=='__main__': main()
