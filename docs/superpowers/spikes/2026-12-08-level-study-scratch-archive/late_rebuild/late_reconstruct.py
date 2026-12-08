"""Offline fixed-November-vintage 09:20 paired reconstruction on the same archived evidence."""
from pathlib import Path
import gzip
import hashlib
import io
import json
import sys
import numpy as np
import pandas as pd
HERE=Path(__file__).resolve().parent
STUDY=HERE.parents[1]/'intraday_study'
sys.path[:0]=[str(STUDY/'rebuild'),str(HERE.parent/'spacing')]
import reconstruct as src
from candidates import get_params
K=['day','symbol','side']
CUTS={'early_0821':501, 'late_0920':560, 'late_0921_sensitivity':561}
CHECK=['trigger','stop','nearest','spaced','guide','reference','pre_high','pre_low']
COMPARE=['trigger','stop','nearest','spaced','guide']
def cutoff_snapshot(day, pm, prior, params, cap):
    # Reuse the unchanged builder's premarket formula, shifting only timestamp
    # selection. All timestamps passed to its indicator remain original local ET.
    date_cap=day+pd.Timedelta(minutes=cap)
    b=pm[pm.timestamp<date_cap].reset_index(drop=True)
    assert len(b) and b.timestamp.is_monotonic_increasing and b.timestamp.iloc[-1]+pd.Timedelta(minutes=1)<=date_cap
    atrs={k:float(prior[k]) for k in ('atr_14','atr_5')}
    conf=src.strat_levels.premarket_filter_inputs(params,atrs)
    v=src.indicators.calculate_premarket_context(times=b.timestamp,open_=b.open,high=b.high,low=b.low,close=b.close,volume=b.volume,
      prev_close=prior.Close,prev_open=prior.Open,atr=conf['atr'],stale_print_atr=conf['stale_print_atr'],spike_atr=conf['spike_atr'])
    assert v['bar_count']
    snap=dict(date=day.date(),pre_high=v['pre_high'],pre_low=v['pre_low'],pre_vwap=v['pre_vwap'],gap_pct=v['gap_pct'],
              excluded_stale_prints=v.get('excluded_prior_close_prints'),excluded_spikes=v.get('excluded_spike_prints'),
              pre_filter_status='ok' if v.get('filtered') else conf['status'] if conf['status']!='ok' else 'atr_unavailable')
    return snap,dict(pre_n=int(v['bar_count']),pre_last=b.timestamp.iloc[-1].isoformat(),cutoff_et=date_cap.tz_localize(src.ET_NAME).isoformat())
def eq(a,b):
    if pd.isna(a) and pd.isna(b): return True
    return pd.notna(a) and pd.notna(b) and abs(a-b)<1e-8
def late_originals():
    out={}
    for execution in ['bnhbc','8rpcz']:
        for sym,v in json.loads((src.PREVIOUS/f'premarket-brief-{execution}-structured.json').read_text()).items():
            basis=v['level_basis']
            out[(basis['session_date'],sym)]=(execution,basis)
    return out
def run(symbol):
    source=pd.read_csv(STUDY/'rebuild'/'ladders.csv',float_precision='round_trip')
    source=source[source.symbol==symbol].set_index(['day','side'])
    frozen=pd.read_csv(STUDY/'rebuild'/'parameter_receipts.csv',float_precision='round_trip')
    daily,minutes=src.market(symbol); pm=minutes.copy()
    pm['timestamp']=pm.timestamp.dt.tz_convert(src.ET_NAME).dt.tz_localize(None)
    clocks=pm.timestamp.dt.hour*60+pm.timestamp.dt.minute
    pm=pm[(clocks>=240)&(clocks<561)]
    grouped=dict(tuple(pm.groupby(pm.timestamp.dt.normalize())))
    actual=late_originals()
    out=[]; parity=[]; basis_rows=[]; realtime=[]
    for day in src.SCHEDULE.loc[src.FIRST:src.LAST].index:
        ds=str(day.date()); week=day.to_period('W-SUN')
        effective=src.SCHEDULE.loc[week.start_time:week.end_time].index[0]
        params=get_params(symbol,effective,frozen)
        prior_idx=src.SCHEDULE.index[src.SCHEDULE.index.get_loc(day)-1]
        hist=daily[daily.index<day]; assert hist.index.max()==prior_idx
        prior=daily.loc[prior_idx]
        atr={k:float(prior[k]) for k in ('atr_14','atr_5')}
        for edition,cap in CUTS.items():
            pre,cov=cutoff_snapshot(day,grouped[day],prior,params,cap)
            session=src.strat_levels.build_session_levels(symbol,day.date(),hist,atr,pre,params)
            b=session.to_basis(); guides=session.to_level_map().atr_levels or {}
            assert b['last_bar_date']==str(prior_idx.date())
            status=session.status if session.status!='ok' else session.premarket_status if session.premarket_status!='ok' else 'ok' if prior.full else 'prior_RTH_incomplete'
            for direction,side in [('long','CALL'),('short','PUT')]:
                row=source.loc[(ds,side)].to_dict()
                p=src.projection(b,direction,guides)
                if edition=='early_0821':
                    assert all(eq(row[k],p[k]) for k in COMPARE),(ds,side,row,p)
                    assert row['pre_last']==cov['pre_last'] and eq(row['reference'],b['reference']) and row['status']==status
                row.update(p);row.update(cov)
                row.update(day=ds,side=side,edition=edition,pre_high=pre['pre_high'],pre_low=pre['pre_low'],pre_vwap=pre['pre_vwap'],
                    reference=b['reference'],status=status,premarket_status=session.premarket_status,source='fixed_Nov17_build_reconstruction')
                out.append(row)
                if (ds,symbol) in actual:
                    ex,lb=actual[(ds,symbol)]
                    real=src.strat_levels.SessionLevels.from_basis(lb)
                    ob=src.projection(lb,direction,real.to_level_map().atr_levels or {})
                    if edition.startswith('late'):
                        check=dict(day=ds,symbol=symbol,side=side,edition=edition,actual_execution=ex)
                        for k in CHECK:
                            pub=ob[k] if k in COMPARE else lb['reference'] if k=='reference' else lb['premarket'][k]
                            check[f'actual_{k}']=pub;check[f'rebuilt_{k}']=row[k]
                            check[f'matches_{k}']=eq(pub,row[k]) if k in COMPARE else abs(pub-row[k])<.005
                        parity.append(check)
                if edition=='late_0920':
                    basis_rows.append(dict(day=ds,symbol=symbol,side=side,basis_side=b[direction],guides=guides.get('up' if side=='CALL' else 'down'),all_levels=b.get('levels')))
        # Additional forensic substitution only on the six genuine late ticker-days.
        if (ds,symbol) in actual:
            ex,lb=actual[(ds,symbol)]
            for mode in ['original_premarket','original_premarket_and_parameters','original_basis_roundtrip']:
                at=atr if mode=='original_premarket' else {k:lb[k] for k in ('atr_14','atr_5')}
                par=params if mode=='original_premarket' else src.strat_levels.LevelParams.from_basis(symbol,day.date(),lb)
                sess=(src.strat_levels.SessionLevels.from_basis(lb) if mode=='original_basis_roundtrip' else
                      src.strat_levels.build_session_levels(symbol,day.date(),hist,at,lb['premarket'],par))
                real=src.strat_levels.SessionLevels.from_basis(lb)
                for direction,side in [('long','CALL'),('short','PUT')]:
                    p=src.projection(sess.to_basis(),direction,sess.to_level_map().atr_levels or {})
                    ob=src.projection(lb,direction,real.to_level_map().atr_levels or {})
                    realtime.append(dict(day=ds,side=side,symbol=symbol,actual_execution=ex,mode=mode,**{f'matches_{k}':eq(p[k],ob[k]) for k in COMPARE}))
    pd.DataFrame(out).to_csv(HERE/f'{symbol}_ladders.csv',index=False)
    pd.DataFrame(parity).to_csv(HERE/f'{symbol}_parity.csv',index=False)
    pd.DataFrame(realtime).to_csv(HERE/f'{symbol}_attribution.csv',index=False)
    with gzip.open(HERE/f'{symbol}_side_basis.jsonl.gz','wt') as f:
        for x in basis_rows: f.write(json.dumps(x,default=str)+'\n')
    print(symbol,len(out),len(parity),len(realtime), flush=True)
if __name__=='__main__':
    for ticker in sys.argv[1:]:run(ticker)
