"""Evaluate four retained structural targets on identical post-confirmation one-minute paths."""
import json
from pathlib import Path
import sys

import numpy as np
import pandas as pd

HERE=Path(__file__).resolve().parent
LAST=HERE.parents[1]/'intraday_study'
sys.path.insert(0,str(LAST/'paths'))
from study import read_tapes, evaluate_entry, barrier_exit, signed_bars, KEY, EPS, SPLIT

HORIZONS=(1,5,10,15,30,60,0)
SPACING=(0,10,15,25)


def entry_for_clock(frame,row,tf):
    if tf==1:
        return evaluate_entry(frame,row)
    if tf!=5:raise ValueError(tf)
    sign=1 if row['side']=='CALL' else -1
    signed=signed_bars(frame,sign)
    trigger=sign*row['trigger'];stop=sign*row['stop']
    if not np.isfinite(trigger):return 'no_structural_trigger',None,signed
    if not np.isfinite(stop):return 'missing_stop',None,signed
    if trigger-stop<=EPS:return 'invalid_trigger_stop',None,signed
    if signed.open.iloc[0]>=trigger-EPS:return 'past_trigger_at_open',None,signed
    # Calendar main tape passed full minute-grid qualification. The minute
    # labeled 09:34 is the last minute of the completed 09:30–09:35 candle.
    ends=np.arange(4,len(signed),5)
    qualified=ends[signed.close.to_numpy()[ends]>trigger+EPS]
    if len(qualified)==0:return 'untriggered',None,signed
    i=int(qualified[0]+1)
    if i>=len(signed):return 'no_next_open',None,signed
    px=signed.open.iloc[i];risk=px-stop
    if risk<=EPS:return 'stop_passed_at_entry',None,signed
    return 'ok',dict(index=i,entry_price=sign*px,entry_risk=risk,entry_at=frame.index[i].strftime('%H:%M'),
        confirm_at=frame.index[i-1].strftime('%H:%M'),entry_back_inside=px<=trigger+EPS),signed


def evaluate(row,tape,tf):
    info={k:row[k] for k in KEY}
    day=row['day'];side=row['side'];sign=1 if side=='CALL' else -1
    info.update(confirmation=tf,block='later' if day>=SPLIT else 'early',trigger=row['trigger'],stop=row['stop'],atr=row['atr'])
    b,rawstatus=tape
    if row['status']!='ok': availability='missing_ladder_inputs'
    elif rawstatus!='ok': availability=rawstatus
    elif not np.isfinite([row['prev_close'],row['atr']]).all() or row['atr']<=0:availability='unqualified_gap_or_atr'
    else:availability='ok'
    if availability=='ok':
        gap=(b.open.iloc[0]-row['prev_close'])/row['atr']
        info.update(large_gap=abs(gap)>=.50,gap_atr=gap)
        availability,entry,signed=entry_for_clock(b,row,tf)
    if availability=='ok':
        i=entry.pop('index');info.update(entry)
        pre=signed.iloc[:i];price=signed.open.iloc[i];risk=entry['entry_risk']
        possible=len(signed)-i;info['session_minutes_left']=possible
    for label in SPACING:
        target=row['t'+str(label)]
        state=availability
        if availability=='ok':
            if not np.isfinite(target):state='no_target'
            elif sign*(target-row['trigger'])<=EPS:state='target_geometry_invalid'
            elif pre.favorable.max()>=sign*target-EPS:state='target_previously_passed'
            elif sign*target<=price+EPS:state='past_target_at_entry_open'
            else:state='eligible'
        base=dict(**info,spacing=label,target=target,state=state)
        for horizon in HORIZONS:
            out=dict(**base,horizon='EOD' if horizon==0 else str(horizon))
            if availability=='ok':
                out['full_window']=horizon==0 or possible>=horizon
            if state=='eligible':
                n=min(horizon,possible) if horizon else possible
                slice_=signed.iloc[i:i+n]
                e=barrier_exit(slice_,sign*target,sign*row['stop'],risk)
                cost=.0002*abs(price)/risk
                out.update(exit_time=e['exit_at'],outcome=e['result'],n_bars=n,r_lo=e['r_lo'],r_hi=e['r_hi'],
                    net_r=e['r_lo']-cost,net_r_hi=e['r_hi']-cost,target_R=e['target_r'],mfe_R=e['potential_mfe_r'],
                    mae_R=e['potential_mae_r'],entry_to_window_close_R=(slice_.close.iloc[-1]-price)/risk,friction_R=cost)
            yield out


def parity(data):
    previous=pd.read_csv(LAST/'paths'/'leg_paths.csv').query("policy in ['nearest','spaced'] and horizon in ['30m','60m','eod']").copy()
    previous['spacing']=previous.policy.map({'nearest':0,'spaced':25})
    previous['horizon']=previous.horizon.map({'30m':'30','60m':'60','eod':'EOD'})
    current=data[(data.confirmation==1)&(data.spacing.isin([0,25]))&data.horizon.isin(['30','60','EOD'])]
    m=previous.merge(current,on=KEY+['horizon','spacing'],suffixes=('_old','_new'),validate='one_to_one',how='outer',indicator=True)
    assert m._merge.eq('both').all() and m.state_old.eq(m.state_new).all()
    assert m.result.fillna('-').eq(m.outcome.fillna('-')).all()
    for col_old,col_new in [('target_old','target_new'),('r_lo_old','r_lo_new'),('r_hi_old','r_hi_new'),('net_2bp_lo','net_r')]:
        # The older row format recorded the target only after a valid conditional entry.
        # Pre-open plan value identity across *all* legs is separately checked in candidates.py.
        compare=m if col_old!='target_old' else m[m.entry_price_old.notna()]
        if not np.allclose(compare[col_old],compare[col_new],rtol=1e-10,atol=1e-10,equal_nan=True):
            mask=~np.isclose(compare[col_old],compare[col_new],rtol=1e-10,atol=1e-10,equal_nan=True)
            raise AssertionError(compare.loc[mask, KEY+['horizon','spacing',col_old,col_new]].head().to_string(index=False))
    return dict(all_side_horizon_rows=len(m),eligible=int(m.state_new.eq('eligible').sum()),
                baseline_60min_paired=int(current.query("horizon=='60' and state=='eligible'").groupby(KEY).size().eq(2).sum()))


def main():
    source=pd.read_csv(LAST/'rebuild'/'ladders.csv',float_precision='round_trip')
    targets=pd.concat([pd.read_csv(HERE/(s+'_targets.csv'),float_precision='round_trip') for s in ('IWM','SPY','QQQ')])
    assert len(targets)==len(source)==768
    src=source.merge(targets,on=KEY,validate='one_to_one')
    assert len(src)==768
    paths=read_tapes([Path('/workspace/scratch/brief_evaluation/private'),LAST/'archive'])
    rows=[x for row in src.to_dict('records') for tf in (1,5) for x in evaluate(row,paths[(row['day'],row['symbol'])],tf)]
    data=pd.DataFrame.from_records(rows)
    audit=parity(data)
    print(json.dumps(audit),flush=True)
    data.to_csv(HERE/'scored_paths.csv.gz',index=False)
    (HERE/'scoring-checks.json').write_text(json.dumps(dict(rows=len(data),source_sides=len(src),**audit),indent=2))

if __name__=='__main__': main()
