import pandas as pd, numpy as np, sys, glob
W='/tmp/claude-0/-home-user/674fad29-d811-528f-8976-b7d04f682c32/scratchpad/wf'
pd.set_option('display.width',250); pd.set_option('display.max_rows',200)
def load(tag):
    fs=sorted(glob.glob(f'{W}/exp3-{tag}-*.csv'))
    if len(fs)<3: return None
    return pd.concat([pd.read_csv(f) for f in fs])
def final_rule(D,ladder='spaced'):
    D=D[D.ladder==ladder].copy()
    keep=(~D.opp_printed_before)&(D.entry_min<=120)&~((D.entry_min>60)&(D.range_so_far_atr<0.5))
    return D[keep]
def summ(g):
    return pd.Series(dict(trades=len(g),win_rate_pct=round(100*(g.ratchet>0).mean(),1),t1_pct=round(100*(g.max_rung>=1).mean(),1),stopped_pct=round(100*(g.ratchet<=-0.999).mean(),1),mean_R=round(g.ratchet.mean(),3),sum_R=round(g.ratchet.sum(),1),median_risk_atr=round(g.risk_atr.median(),3),years_pos=int((g.groupby('year').ratchet.sum()>0).sum())))
tags=sys.argv[1:] or ['base','noclean','floor25','struct','wider','reentry']
out=[]
for tag in tags:
    D=load(tag)
    if D is None: print(tag,'not ready'); continue
    F=final_rule(D)
    for t,g in F.groupby('symbol'): out.append(dict(config=tag,symbol=t,**summ(g)))
    out.append(dict(config=tag,symbol='ALL',**summ(F)))
    oos=F[F.year>=2023]; out.append(dict(config=tag,symbol='ALL OOS 2023-26',**summ(oos)))
    oct_=F[(F.year==2026)&(F.day.str.startswith('2026-10'))]
    for t,g in oct_.groupby('symbol'): out.append(dict(config=tag,symbol=f'{t} Oct-2026',**summ(g)))
R=pd.DataFrame(out); print(R.to_string(index=False))
