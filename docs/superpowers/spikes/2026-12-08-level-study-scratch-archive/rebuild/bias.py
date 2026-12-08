"""08:30 ET before-open weighted directional vote using the same version as the replayed level engine."""
import json
import tarfile
import pandas as pd
from reconstruct import FIRST, LAST, SCHEDULE, ROOT, ARCHIVE, ET_NAME, market, original_records
from lib.config import StratConfig
from lib.strat import compute_strat_status


def settings():
    with tarfile.open(ARCHIVE/'build-source.tgz', 'r:gz') as bundle:
        member=next(m for m in bundle if m.name.lstrip('./')=='alert_config.json')
        projected=json.load(bundle.extractfile(member)).get('strat',{})
    cfg=StratConfig()
    for name in ('ftfc_weights','ftfc_direction_threshold','continuity_timeframes_premarket'):
        if name in projected:
            setattr(cfg,name,projected[name])
    return cfg


def run(symbol):
    daily,_=market(symbol)
    cfg=settings()
    rows=[]
    for day in SCHEDULE.loc[FIRST:LAST].index:
        prev=SCHEDULE.index[SCHEDULE.index.get_loc(day)-1]
        if prev not in daily.index or not daily.at[prev,'full']:
            rows.append(dict(day=str(day.date()),symbol=symbol,bias=None,reason='missing_previous_session'))
            continue
        hist=daily.loc[:prev,['Open','High','Low','Close','Volume']].copy()
        hist.attrs.update(source_resolution='1d', session_policy='NYSE_regular',timestamp_semantics='session_label',price_adjustment='as_traded')
        # A year is more than all timeframes' required history; provide full input so production decides each period itself.
        clock=day.tz_localize(ET_NAME)+pd.Timedelta(hours=8, minutes=30)
        v=compute_strat_status(symbol,df=hist,timeframes=['1d','1w','1mo'],strat_config=cfg,as_of=clock,inclusive_today=False,
                               observed_price=float(hist.Close.iloc[-1]),observed_price_session=prev.date(),price_provenance='latest_completed_close',
                               continuity_timeframes=cfg.continuity_timeframes_premarket)
        rows.append(dict(day=str(day.date()),symbol=symbol,bias=v.get('ftfc_direction') if v['available'] else None,
                         score=v.get('ftfc_score'),reason=v.get('reason'),daily_class=v.get('last_candle'),
                         source='Nov17 image 5f076c0; archived RTH daily prices',as_of=clock.isoformat()))
    pd.DataFrame(rows).to_csv(ROOT/f'{symbol}_bias.csv',index=False)
    print(symbol,len(rows))


if __name__=='__main__':
    import sys
    for sym in sys.argv[1:]:
        run(sym)
