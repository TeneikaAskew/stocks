"""Offline v5 current-rule reconstruction. No network, DB, provider or job invocation."""
import argparse
import hashlib
import json
import re
import sys
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent
ARCHIVE = ROOT.parent / 'archive'
PREVIOUS = Path('/workspace/scratch/brief_evaluation/private')
DEPLOYED = ARCHIVE / 'nov17-source'
sys.path.insert(0, str(DEPLOYED))
from lib import indicators, level_calibration, strat_levels
from lib.eastern_time import ET_NAME, session_schedule

FIRST = pd.Timestamp('2026-05-19')
LAST = pd.Timestamp('2026-11-18')
END = LAST + pd.Timedelta(days=1)
SCHEDULE = session_schedule('2023-02-01', END.date())
WIDE = ['exit_legs', 'entry_cutoff_et', 'atr_rung_anchors', 'plan_target_level_types']
SEED = ['target_min_spacing_atr','atr_rung_step_atr','atr_rung_stretch_atr','atr_rung_max_atr','gap_fill_flag_atr']


def read_policy():
    sql = (DEPLOYED / 'gcp/schema.sql').read_text()
    rule = re.compile(r"\('([a-z0-9_]+)',\s*'([a-z0-9_]+)',\s*(NULL|[0-9.]+),\s*(NULL|\d+),\s*(NULL|\d+),\s*'(\{[^']*\})',\s*'(\d{4}-\d{2}-\d{2})'")
    pol = {}
    for key, method, quantile, lookback, minimum, extra, begin in rule.findall(sql):
        if begin != '2015-01-02':
            continue
        if key in pol:
            raise AssertionError(f'Conflicting source policy {key}')
        pol[key] = dict(param_key=key, method_id=method, statistic_q=None if quantile=='NULL' else float(quantile),
                        lookback_sessions=None if lookback=='NULL' else int(lookback), min_sample=None if minimum=='NULL' else int(minimum),
                        extra=json.loads(extra), effective_from=begin)
    for key in WIDE + SEED + ['pm_spike_atr','pm_stale_print_atr','level_cluster_atr','trigger_window_long_atr','trigger_window_short_atr']:
        assert key in pol, key
    return pol


def market(symbol):
    """Build daily OHLC from observed regular-session bars and audit every expected minute."""
    manifest = json.loads((PREVIOUS / f'{symbol}-manifest.json').read_text())['months']
    files = {p.name:p for folder in [PREVIOUS, ARCHIVE] for p in folder.glob(f'{symbol}-????-??.parquet')}
    daily = []
    minute_parts = []
    for name, p in sorted(files.items()):
        month = p.stem[-7:]
        meta = manifest[month]
        assert hashlib.sha256(p.read_bytes()).hexdigest() == meta['sha256'], name
        basis=meta['basis']
        frame=pd.read_parquet(p).set_index('ts').sort_index()
        frame.index=frame.index.tz_convert(ET_NAME)
        if frame.index.has_duplicates: raise ValueError(f'Duplicate prices: {name}')
        day_keys=frame.index.tz_localize(None).normalize()
        month_cal=SCHEDULE.loc[month]
        for di,q in frame.groupby(day_keys, sort=False):
            if di not in month_cal.index or di>=END:continue
            sc=month_cal.loc[di]
            b=q[(q.index>=sc.market_open) & (q.index<sc.market_close)]
            required=int((sc.market_close-sc.market_open).total_seconds()//60)
            if b.empty:continue
            vals=b[['open','high','low','close']].to_numpy()
            sane = bool(np.isfinite(vals).all() and (b.low>0).all() and (b.low<=b[['open','high','close']].min(axis=1)).all() and (b.high>=b[['open','low','close']].max(axis=1)).all())
            regular_grid=(b.index.second==0).all() and (b.index.microsecond==0).all()
            measured=(basis['state'] in ('partial','as_traded') and not basis['adjusted'] and not basis['inferred'] and di.date().isoformat() not in basis['not_measured'])
            full=bool(sane and regular_grid and measured and len(b)==required)
            if not sane or not measured or not regular_grid:continue
            daily.append(dict(day=di,Open=b.open.iloc[0],High=b.high.max(),Low=b.low.min(),Close=b.close.iloc[-1],Volume=b.volume.sum(),
                              rth_n=len(b),rth_expected=required,full=full,open_present=b.index[0]==sc.market_open,close_present=b.index[-1]==sc.market_close-pd.Timedelta(minutes=1)))
            if di>=pd.Timestamp('2026-02-01'):
                minute_parts.append(q.reset_index().rename(columns={'ts':'timestamp'}))
    d=pd.DataFrame(daily).set_index('day').sort_index()
    for period in [5,14]:
        d[f'atr_{period}']=indicators.calculate_atr(d.High,d.Low,d.Close,period)
    m=pd.concat(minute_parts, ignore_index=True)
    return d,m


def calibrated(ticker, bank, effective, pol):
    """Actual weekly first-session fit; inputs exclude effective date and all later observations."""
    d=bank._cut(bank.daily_frame('atr_14'),effective).copy()
    # Bound to the actual NYSE sessions first. An unmeasured day in the prior 750 cannot
    # silently become an older replacement day or a multi-session excursion.
    cal=SCHEDULE.loc[d.index.min():effective].index
    cal=cal[cal<effective]
    d=d.reindex(cal)
    d['prior_close']=d['close'].shift(1)
    d['prior_atr']=d['atr'].shift(1)
    fits=[level_calibration.trigger_window(d,pol,s) for s in ('long','short')]
    spike=bank._pm_spike(d,pol)
    fits.extend([spike,bank._pm_stale_print(d,pol,spike),bank._level_cluster(d,pol)])
    date=effective.date().isoformat()
    vals={k:strat_levels.policy_wide_param(k,pol[k],ticker,'atr_14') for k in WIDE}
    seeds=level_calibration.policy_seeds(pol)
    for f in fits+[seeds[k] for k in SEED]:
        row=pol[f.key]
        assert f.input_to is None or f.input_to<date
        vals[f.key]=strat_levels.LevelParam(key=f.key,ticker=ticker,status=f.status,value=f.value,
                effective_from=date,method_id=f.method_id,sample_n=f.sample_n,min_sample=row['min_sample'],
                statistic_q=row['statistic_q'],lookback_sessions=row['lookback_sessions'],input_from=f.input_from,input_to=f.input_to,
                atr_basis='atr_14',policy_effective_from=row['effective_from'],source='offline_recalibration')
    return strat_levels.LevelParams(ticker,effective.date(),'atr_14','2015-01-02',vals)


def premarket(day, pm, prior, params):
    # Natural original fetches at ~08:21 ET. The 08:20-start minute becomes observable at 08:21.
    cap=day.tz_localize(ET_NAME)+pd.Timedelta(hours=8,minutes=21)
    if pm is None: return None,None
    b=pm[pm.timestamp < cap.tz_localize(None)].reset_index(drop=True)
    if b.empty:return None,None
    atrs={k:float(prior[k]) for k in ('atr_14','atr_5')}
    conf=strat_levels.premarket_filter_inputs(params,atrs)
    v=indicators.calculate_premarket_context(times=b.timestamp,open_=b.open,high=b.high,low=b.low,close=b.close,volume=b['volume'],
         prev_close=prior.Close,prev_open=prior.Open,atr=conf['atr'],stale_print_atr=conf['stale_print_atr'],spike_atr=conf['spike_atr'])
    if not v['bar_count']:return None,None
    snap=dict(date=day.date(),pre_high=v['pre_high'],pre_low=v['pre_low'],pre_vwap=v['pre_vwap'],gap_pct=v['gap_pct'],
              excluded_stale_prints=v.get('excluded_prior_close_prints'),excluded_spikes=v.get('excluded_spike_prints'),
              pre_filter_status='ok' if v.get('filtered') else conf['status'] if conf['status']!='ok' else 'atr_unavailable')
    return snap,dict(pre_n=int(v['bar_count']),pre_last=b.timestamp.iloc[-1].isoformat(),cutoff_et=cap.isoformat())


def projection(basis, side, guides):
    """Cents as actually displayed. Project unspaced ladder and ordered exit targets from the same frozen candidate set."""
    sign=1 if side=='long' else -1
    s=basis[side]
    def shown(p): return float(f'{p:.2f}')
    trigger=shown(s['trigger']['price']) if s['trigger'] else None
    stop=shown(s['stop']['price']) if s['stop'] else None
    # Production's full plan walk is intentionally truncated after its third accepted target.
    # The nearest is still provable from those actually walked, including its skipped rows.
    possible=sorted({shown(r['price']) for r in s['skipped']+s['targets']},reverse=sign<0)
    targets=[shown(r['price']) for r in s['targets']]
    guide_rows=guides.get('up' if sign>0 else 'down') or []
    g=[r for r in guide_rows if trigger is not None and sign*(r['price']-trigger)>0]
    return dict(trigger=trigger,trigger_name=(s['trigger'] or {}).get('name'),stop=stop,stop_name=(s['stop'] or {}).get('name'),
                nearest=possible[0] if possible else None,spaced=targets[0] if targets else None,guide=g[0]['price'] if g else None,
                guide_name=g[0]['name'] if g else None,structural_ladder=json.dumps(possible),spaced_ladder=json.dumps(targets),
                guide_ladder=json.dumps([r['price'] for r in g]),reason=s['reason'],target_status=s['target_status'],guide_status=guides.get('status'),
                window=s['window']['value'] if s.get('window') else None)


def original_records():
    records={}
    for ex in ('fsvfb','c4vcp','8jdfl'):
        z=json.loads((PREVIOUS/f'premarket-brief-{ex}-structured.json').read_text())
        for ticker,item in z.items():
            v=item['level_basis']
            records[(ticker,v['session_date'])]=v
    return records


def run(symbol):
    pol=read_policy()
    daily,minute=market(symbol)
    bank=level_calibration.HistoryCalibrator(symbol,daily,minute,before=END)
    pm_minutes=minute.copy()
    pm_minutes['timestamp']=pm_minutes.timestamp.dt.tz_convert(ET_NAME).dt.tz_localize(None)
    minute_of_day=pm_minutes.timestamp.dt.hour*60+pm_minutes.timestamp.dt.minute
    pm_minutes=pm_minutes[(minute_of_day>=240)&(minute_of_day<501)]
    pm_sessions=dict(tuple(pm_minutes.groupby(pm_minutes.timestamp.dt.normalize())))
    og=original_records()
    rows=[]; comparisons=[];sources=[];attributions=[]
    days=SCHEDULE.loc[FIRST:LAST].index
    calibrated_weeks={}
    for day in days:
        # Weekly first regular session (holidays accounted for).
        wr=day.to_period('W-SUN')
        effective=SCHEDULE.loc[wr.start_time:wr.end_time].index[0]
        if effective not in calibrated_weeks:
            calibrated_weeks[effective]=calibrated(symbol,bank,effective,pol)
            sources.extend(dict(symbol=symbol,calibration=effective.date().isoformat(),key=k,**v.to_basis()) for k,v in calibrated_weeks[effective].params.items())
        params=calibrated_weeks[effective]
        pred=SCHEDULE.index[SCHEDULE.index.get_loc(day)-1]
        base=dict(day=day.date().isoformat(),symbol=symbol,calibration=effective.date().isoformat(),rule='feat-strat-001.v5',source='fixed_Nov17_build_reconstruction')
        if pred not in daily.index:
            rows.extend(dict(**base,side=sd,status='prior_session_missing') for sd in ['CALL','PUT'])
            continue
        prior=daily.loc[pred]
        pp,cov=premarket(day,pm_sessions.get(day),prior,params)
        atrs={k:float(prior[k]) for k in ('atr_14','atr_5')}
        hist=daily[daily.index<day]
        session=strat_levels.build_session_levels(symbol,day.date(),hist,atrs,pp,params)
        b=session.to_basis()
        assert b['rule_version']=='feat-strat-001.v5'
        if b['last_bar_date'] and b['last_bar_date']!=str(pred.date()):raise ValueError(b['last_bar_date'])
        guides=session.to_level_map().atr_levels or {}
        bad_daily=daily.index[~daily.full]
        # Coverage accounting only. The point-in-time level functions never see the realized tape.
        prev_year=day.to_period('Y')-1
        year_ix=SCHEDULE.loc[prev_year.start_time:prev_year.end_time].index
        last750=SCHEDULE[SCHEDULE.index<effective].index[-750:]
        imp=set(last750)-set(daily.index[daily.full])
        prior_px=[p for p in ('day','week','month','quarter','year')]
        source_cats=('D','W','M','Q','Y')
        incomplete_periods=[]
        for category,freq in zip(prior_px,source_cats):
            if freq=='D': periods=[pred]
            else:
                period=day.to_period(freq)-1
                periods=SCHEDULE.loc[period.start_time:period.end_time].index
            if not set(periods).issubset(daily.index[daily.full]):
                incomplete_periods.append(category)
        base.update(atr=atrs['atr_14'],prev_close=prior.Close,prev_high=prior.High,prev_low=prior.Low,prev_open=prior.Open,
                    premarket_status=session.premarket_status,reference=b['reference'],prior_day_full=bool(prior.full),
                    full_history_year_days=len(set(year_ix)&set(daily.index[daily.full])),expected_history_year_days=len(year_ix),
                    noncomplete_in_750=len(imp),incomplete_prior_periods=','.join(incomplete_periods),full_day_realized=bool(day in daily.index and daily.at[day,'full']),**(cov or {}))
        basis_status=session.status if session.status!='ok' else session.premarket_status if session.premarket_status!='ok' else 'ok' if prior.full else 'prior_RTH_incomplete'
        for direction, label in [('long','CALL'),('short','PUT')]:
            result=projection(b,direction,guides)
            rows.append(dict(**base,side=label,status=basis_status,**result))
            if (symbol,str(day.date())) in og:
                live=og[(symbol,str(day.date()))]
                real=strat_levels.SessionLevels.from_basis(live)
                published=projection(live,direction,real.to_level_map().atr_levels or {})
                # Controlled input replacement on the same version and daily price frame.
                # Use each original's genuine frozen inputs; this substitutes evidence only on its own day.
                realparams=strat_levels.LevelParams.from_basis(symbol,day.date(),live)
                swaps=[('reconstructed', session),
                    ('observed_premarket',strat_levels.build_session_levels(symbol, day.date(), hist,atrs,live['premarket'],params)),
                    ('observed_thresholds_atr_premarket',strat_levels.build_session_levels(symbol, day.date(), hist,{k:live[k] for k in ('atr_14','atr_5')},live['premarket'],realparams)),
                    ('replay_saved_level_basis',real)]
                for mode, alt in swaps:
                    pp_alt=projection(alt.to_basis(),direction,alt.to_level_map().atr_levels or {})
                    attributions.append(dict(day=str(day.date()),symbol=symbol,side=label,stage=mode,natural_rule=live['rule_version'],**{
                            kind+k:val for k in ('trigger','stop','nearest','spaced','guide')
                            for kind,val in [('rebuilt_',pp_alt[k]),('published_',published[k])]}))
                comparisons.append(dict(day=str(day.date()),symbol=symbol,side=label,natural_rule=live['rule_version'],**{
                    kind+name:x for name,xx in [('trigger',(result['trigger'],published['trigger'])),('stop',(result['stop'],published['stop'])),
                    ('nearest',(result['nearest'],published['nearest'])),('spaced',(result['spaced'],published['spaced'])),('guide',(result['guide'],published['guide'])),
                    ('atr',(b['atr'],live['atr'])),('pre_high',((pp or {}).get('pre_high'),live['premarket']['pre_high'])),('pre_low',((pp or {}).get('pre_low'),live['premarket']['pre_low']))]
                  for kind,x in zip(['rebuilt_','published_'],xx)}))
    pd.DataFrame(rows).to_csv(ROOT/f'{symbol}_ladders.csv',index=False)
    pd.DataFrame(comparisons).to_csv(ROOT/f'{symbol}_parity.csv',index=False)
    pd.DataFrame(attributions).to_csv(ROOT/f'{symbol}_attribution.csv',index=False)
    pd.DataFrame(sources).to_csv(ROOT/f'{symbol}_parameter_receipts.csv',index=False)
    daily[['rth_n','rth_expected','full','open_present','close_present']].to_csv(ROOT/f'{symbol}_daily_coverage.csv')
    print(symbol,len(rows),len(comparisons),flush=True)


if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('symbols',nargs='*',default=['IWM','SPY','QQQ'])
    for sym in p.parse_args().symbols: run(sym)
