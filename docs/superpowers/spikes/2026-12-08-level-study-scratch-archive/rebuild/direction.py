"""Intraday directional outcomes of the causal pre-open weighted candle vote, plus comparator."""
from pathlib import Path
import pandas as pd
from reconstruct import ROOT, ARCHIVE, PREVIOUS, ET_NAME, SCHEDULE

def main():
    votes=pd.concat([pd.read_csv(ROOT/f'{s}_bias.csv') for s in ('IWM','QQQ','SPY')],ignore_index=True)
    votes.to_csv(ROOT/'bias.csv',index=False)
    coverage=pd.read_csv(ROOT/'ladders.csv').drop_duplicates(['day','symbol']).set_index(['day','symbol'])
    last_early=sorted(votes.day.unique())[84]
    rows=[]
    for (sym,month),group in votes.groupby([votes.symbol,votes.day.str[:7]]):
        filename=f'{sym}-{month}.parquet'
        source=next(p/filename for p in (ARCHIVE,PREVIOUS) if (p/filename).exists())
        bars=pd.read_parquet(source).set_index('ts')
        for v in group.itertuples():
            baseline=dict(day=v.day,symbol=sym,bias=v.bias,score=v.score)
            if not coverage.loc[(v.day,sym),'full_day_realized'] or v.bias not in ('bullish','bearish','mixed'):
                rows.append(dict(**baseline,state='missing_inputs_or_tape'))
                continue
            op=SCHEDULE.loc[v.day,'market_open']
            for n in [5,15,30,60,120]:
                end=op+pd.Timedelta(minutes=n-1)
                pct=100*(bars.at[end,'close']/bars.at[op,'open']-1)
                directional=1 if v.bias=='bullish' else -1 if v.bias=='bearish' else 0
                rows.append(dict(**baseline,horizon_min=n,block='early' if v.day<=last_early else 'late',
                                 state='ok' if directional else 'mixed',price_return_pct=pct,always_up_wins=pct>0,always_down_wins=pct<0,
                                 signed_pct=directional*pct if directional else None,aligned=directional*pct>0 if directional else None))
    df=pd.DataFrame(rows)
    df.to_csv(ROOT/'bias_intraday_path.csv',index=False)
    out=df[df.state=='ok'].copy()
    for flag in ('aligned','always_up_wins','always_down_wins'):
        out[flag]=out[flag].astype('int64')
    def summary(frame):
        return frame.groupby('horizon_min').agg(n=('day','size'),correct=('aligned','sum'),correct_rate=('aligned','mean'),mean_signed_pct=('signed_pct','mean'),always_up_rate=('always_up_wins','mean'),always_down_rate=('always_down_wins','mean'))
    result=pd.concat([summary(g).assign(scope=key) for key,g in [('all',out), *list(out.groupby('block')), *list(out.groupby('bias'))]])
    result.to_csv(ROOT/'bias_intraday_summary.csv')
    print(result.round(4).to_string())
    published=pd.read_csv(ROOT.parent.parent/'brief_evaluation/results/sessions.csv').query("edition=='original'")[['day','symbol','bias']]
    matched=published.merge(votes[['day','symbol','bias']],on=['day','symbol'],suffixes=('_stored','_counterfactual'))
    matched.to_csv(ROOT/'bias_archived_parity.csv',index=False)
    print('votes',votes.bias.value_counts(dropna=False).to_dict(),'parity',matched.eval('bias_stored==bias_counterfactual').sum(),len(matched))
    print(matched.query('day>="2026-11-16"').to_string(index=False))


if __name__=='__main__':main()
