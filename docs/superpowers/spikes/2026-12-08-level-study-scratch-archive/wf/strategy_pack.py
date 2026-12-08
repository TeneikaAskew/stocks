import numpy as np,pandas as pd,matplotlib
matplotlib.use('Agg'); import matplotlib.pyplot as plt
BLUE,ORANGE,TXT,TXT2,GRID='#257de0','#f47230','#191919','#666666','#e6e6e6'
H=pd.concat([pd.read_csv(f'hybrid-clean-min0.10-{t}.csv') for t in ['IWM','QQQ','SPY']]); T=pd.concat([pd.read_csv(f'trigdefs-clean-min0.10-{t}.csv') for t in ['IWM','QQQ','SPY']]); T=T[T.entry.notna()]
P0=H[H.ladder.str.startswith('spaced only')]; HY=H[H.ladder.str.startswith('hybrid')]
STRATS=[('1. Production as traded\nconfirmed 5m entry, exit at T1',P0[P0.entry=='C confirmed'],'exit_L1'),
 ('2. Production map, confirmed entry\nbreakeven stop at T1, then hold',P0[P0.entry=='C confirmed'],'be_L1_hold'),
 ('3. Production map, confirmed entry\nRATCHET (stop one rung behind)',P0[P0.entry=='C confirmed'],'ratchet'),
 ('4. Production map, confirmed entry\nscale out in thirds at T1/T2/T3',P0[P0.entry=='C confirmed'],'scale_thirds'),
 ('5. Production map, confirmed entry\nhold to close, original stop',P0[P0.entry=='C confirmed'],'hold'),
 ('6. Brief-literal WICK entry, structural stop\nratchet on the spaced ladder',P0[P0.entry=='A wick'],'ratchet'),
 ('7. Hybrid ladder (nearest level first, spaced after)\nconfirmed entry, ratchet',HY[HY.entry=='C confirmed'],'ratchet'),
 ('8. Full nearest-first ladder, confirmed entry\nbreakeven at first rung, then hold',T[(T.variant=='P1 prod trigger, full ladder')&(T.entry=='C confirmed')],'be_L1_hold'),
 ('9. Nearest-ANY trigger (levels inside premarket range)\nconfirmed entry, hold to close',T[(T.variant=='N1 nearest any')&(T.entry=='C confirmed')],'hold')]
for sym in ['SPY','QQQ','IWM']:
    fig,axes=plt.subplots(3,3,figsize=(18,12),dpi=130,sharex=True); fig.patch.set_facecolor('white')
    for ax,(name,df,col) in zip(axes.flat,STRATS):
        g=df[df.symbol==sym]; s=g.groupby('day')[col].sum().sort_index(); s.index=pd.to_datetime(s.index); cum=s.cumsum()
        ax.axvspan(pd.Timestamp('2023-01-01'),pd.Timestamp('2026-12-31'),color='#f1f1f1',zorder=0); ax.plot(cum.index,cum.values,color=BLUE,lw=1.8); ax.axhline(0,color=TXT2,lw=0.8)
        yrs=g.groupby('year')[col].mean(); isR=g[g.year<=2022][col].mean(); osR=g[g.year>=2023][col].mean(); osy=int((yrs[yrs.index>=2023]>0).sum())
        ax.set_title(name,fontsize=9.5,color=TXT,loc='left'); ax.text(0.02,0.95,f"all years {g[col].mean():+.3f} R/trade, {int((yrs>0).sum())}/10 yrs+, {len(g)/10:.0f} trades/yr\n2017-22 {isR:+.3f}   2023-26 {osR:+.3f} ({osy}/4 yrs+)   total {cum.values[-1]:+.0f} R",transform=ax.transAxes,fontsize=8.5,color=TXT,va='top',bbox=dict(boxstyle='round,pad=0.3',fc='white',ec='none',alpha=0.85))
        ax.grid(axis='y',color=GRID,lw=0.6); [ax.spines[k].set_visible(False) for k in ax.spines]; ax.tick_params(colors=TXT2,length=0,labelsize=8)
    fig.suptitle(f"{sym}: nine candidate strategies on the same ten years. Cumulative R, one unit of risk per trade, no costs. Gray band = 2023-2026 (out of sample for any rule chosen on 2017-2022). Bad-print wicks clipped, stop floor 0.10 ATR.",fontsize=11,color=TXT,x=0.01,ha='left')
    fig.tight_layout(rect=(0,0,1,0.97)); fig.savefig(f'charts/strategies-{sym}.png',facecolor='white'); plt.close(fig)
    # per-year bars
    fig,axes=plt.subplots(3,3,figsize=(18,11),dpi=130,sharex=True); fig.patch.set_facecolor('white')
    for ax,(name,df,col) in zip(axes.flat,STRATS):
        g=df[df.symbol==sym]; ys=g.groupby('year')[col].sum(); cols=[BLUE if v>=0 else ORANGE for v in ys.values]
        ax.bar(ys.index.astype(str),ys.values,color=cols,width=0.7); ax.axhline(0,color=TXT2,lw=0.8)
        for x_,v in zip(ys.index.astype(str),ys.values): ax.text(x_,v+(1 if v>=0 else -1),f"{v:+.0f}",ha='center',va='bottom' if v>=0 else 'top',fontsize=8,color=TXT)
        ax.set_title(name,fontsize=9.5,color=TXT,loc='left'); ax.grid(axis='y',color=GRID,lw=0.6); [ax.spines[k].set_visible(False) for k in ax.spines]; ax.tick_params(colors=TXT2,length=0,labelsize=8); ax.axvspan(5.5,9.5,color='#f1f1f1',zorder=0)
    fig.suptitle(f"{sym}: R earned per year by strategy (sum of R over the year's trades). Blue = positive year, orange = negative. Gray band = 2023-2026.",fontsize=11,color=TXT,x=0.01,ha='left')
    fig.tight_layout(rect=(0,0,1,0.97)); fig.savefig(f'charts/years-{sym}.png',facecolor='white'); plt.close(fig); print('wrote',sym)
