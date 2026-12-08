import pandas as pd,numpy as np,matplotlib
matplotlib.use('Agg'); import matplotlib.pyplot as plt
BLUE,ORANGE,AQUA,TXT,TXT2,GRID='#257de0','#f47230','#00b894','#191919','#666666','#e6e6e6'; COL={'SPY':BLUE,'QQQ':ORANGE,'IWM':AQUA}
D=pd.concat([pd.read_csv(f'diag-clean-{t}.csv') for t in ['IWM','QQQ','SPY']]); A=D[(D.ladder.str.startswith('spaced'))&(D.entry=='A brief')].copy(); A['year']=A.year.astype(int)
H=pd.concat([pd.read_csv(f'hybrid-clean-min0.10-{t}.csv') for t in ['IWM','QQQ','SPY']]); P=H[H.ladder.str.startswith('spaced only')&(H.entry=='C confirmed')].copy(); P['year']=P.year.astype(int)
P=P.merge(A.drop_duplicates(['symbol','day'])[['symbol','day','day_range_atr','both_sides_printed']],on=['symbol','day'],how='left'); P['rb']=pd.cut(P.day_range_atr,[0,0.7,1.0,1.4,9],labels=['<0.7','0.7-1.0','1.0-1.4','>1.4'])
fig,axes=plt.subplots(2,2,figsize=(17,11),dpi=130); fig.patch.set_facecolor('white')
def style(ax,title):
    ax.set_title(title,fontsize=10,color=TXT,loc='left'); ax.grid(axis='y',color=GRID,lw=0.6); [ax.spines[k].set_visible(False) for k in ax.spines]; ax.tick_params(colors=TXT2,length=0,labelsize=8.5)
# A: payoff anatomy
ax=axes[0,0]; x=np.arange(3); w=0.25
for j,s in enumerate(['SPY','QQQ','IWM']):
    g=P[P.symbol==s]; win=(g.ratchet>0).mean(); mw=g[g.ratchet>0].ratchet.mean(); ml=g[g.ratchet<0].ratchet.mean(); need=-(ml*(g.ratchet<0).mean())/win
    ax.bar(x+j*w-w,[win*10,mw,need],width=w,color=COL[s],label=s)
    for xi,v,lab in zip(x+j*w-w,[win*10,mw,need],[f"{win:.0%}",f"{mw:+.2f}",f"{need:.2f}"]): ax.text(xi,v+0.05,lab,ha='center',fontsize=8,color=TXT)
ax.set_xticks(x); ax.set_xticklabels(['win rate (x10 for scale)','average winner, R','winner size needed\nto break even, R']); ax.legend(frameon=False,fontsize=9); style(ax,'A. Payoff anatomy (production map, ratchet, confirmed entry).\nSame win rate, same loss (about -0.97 R). Only the average winner differs.')
# B: R by day range bucket
ax=axes[0,1]; piv=P.pivot_table(index='rb',columns='symbol',values='ratchet',aggfunc='mean'); x=np.arange(len(piv))
for j,s in enumerate(['SPY','QQQ','IWM']): ax.bar(x+j*w-w,piv[s].values,width=w,color=COL[s],label=s)
ax.axhline(0,color=TXT2,lw=0.8); ax.set_xticks(x); ax.set_xticklabels([f"day range {b} ATR" for b in piv.index]); ax.legend(frameon=False,fontsize=9); style(ax,'B. R per trade by how big the day turned out to be.\nSame shape on all three: chop days lose, trend days pay. Not known at entry.')
# C: whipsaw vs one-sided
ax=axes[1,0]; piv=P.pivot_table(index='both_sides_printed',columns='symbol',values='ratchet',aggfunc='mean'); x=np.arange(2)
for j,s in enumerate(['SPY','QQQ','IWM']): ax.bar(x+j*w-w,piv[s].values,width=w,color=COL[s],label=s)
sh={s:A[A.symbol==s].both_sides_printed.mean() for s in ['SPY','QQQ','IWM']}
ax.axhline(0,color=TXT2,lw=0.8); ax.set_xticks(x); ax.set_xticklabels(['one side printed','both sides printed (whipsaw)']); ax.legend(frameon=False,fontsize=9); style(ax,f"C. R per trade on one-sided vs whipsaw days.\nWhipsaw share of trades: SPY {sh['SPY']:.0%}, QQQ {sh['QQQ']:.0%}, IWM {sh['IWM']:.0%}.")
# D: R by year
ax=axes[1,1]; yr=P.groupby(['year','symbol']).ratchet.mean().unstack()
for s in ['SPY','QQQ','IWM']: ax.plot(yr.index,yr[s].values,color=COL[s],lw=2,marker='o',ms=5,label=s); ax.text(yr.index[-1]+0.1,yr[s].values[-1],s,color=TXT,fontsize=9,va='center')
ax.axhline(0,color=TXT2,lw=0.8); ax.axvspan(2022.5,2026.5,color='#f1f1f1',zorder=0); ax.set_xticks(yr.index); ax.legend(frameon=False,fontsize=9); style(ax,'D. Mean R per trade by year.\nThe three move together; the whole system sits on a knife edge around zero.')
fig.suptitle('Why SPY works and QQQ and IWM do not: the tickers are the same trade with slightly different odds. Bad prints clipped, stop floor 0.10 ATR, no costs.',fontsize=11.5,color=TXT,x=0.01,ha='left')
fig.tight_layout(rect=(0,0,1,0.96)); fig.savefig('charts/why-nothing-works.png',facecolor='white'); print('wrote why')
