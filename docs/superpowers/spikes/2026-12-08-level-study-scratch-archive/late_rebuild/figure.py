"""Saved comparison chart. Every displayed statistic comes from the paired edition replay."""
from pathlib import Path
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.ticker import MaxNLocator
HERE=Path(__file__).resolve().parent
def main():
    d=pd.read_csv(HERE/'paired_horizons.csv')
    sub=d[d['first'].eq('early_0821')&d.second.eq('late_0920')&d.policy.eq('spaced')]
    e=sub[sub.section.eq('ALL')].set_index('horizon')
    sides=sub[sub.horizon.eq('60m')&sub.section.isin(['CALL','PUT'])].set_index('section').reindex(['CALL','PUT'])
    pal=['#265d85','#bc511d']
    fig=plt.figure(figsize=(12,7.4),facecolor='white',layout='constrained')
    grid=fig.add_gridspec(3,2,width_ratios=[1,1.45],height_ratios=[.24,1,.27])
    heading=fig.add_subplot(grid[0,:]);heading.axis('off')
    heading.text(0,.85,'Does the later brief improve the structural ladder?',fontweight='bold',fontsize=22,va='top')
    heading.text(0,.21,'IWM, SPY, QQQ   •   May 19–Nov 18, 2026   •   382 qualified ticker-days across 128 sessions',fontsize=11,va='top',color='#3c4850')
    a=fig.add_subplot(grid[1,0]);b=fig.add_subplot(grid[1,1])
    pos=np.arange(2)
    for offset,col,label,f in [(-.17,pal[0],'08:30 edition','a_active'),(.17,pal[1],'09:20 proxy','b_active')]:
        bars=a.bar(pos+offset,sides[f],.30,color=col,label=label)
        a.bar_label(bars,fontsize=12,padding=4)
    a.set_xticks(pos,labels=['CALL','PUT']);a.set_ylim(0,246)
    a.set_title('Confirmed setups',loc='left',weight='bold',fontsize=16,pad=17)
    a.set_ylabel('Sides with a completed break and next open')
    a.legend(frameon=False,loc='upper left',ncol=2,fontsize=9,handlelength=1.3,columnspacing=.7)
    hh=['5m','10m','15m','30m','60m','eod'];h=e.loc[hh]
    xs=np.arange(len(hh))
    for offset,col,lab,f in [(-.11,pal[0],'08:30','a_paired_hits'),(.11,pal[1],'09:20','b_paired_hits')]:
        b.plot(xs+offset,h[f],marker='o' if offset<0 else 's',lw=2,color=col,label=lab)
        for x,v in zip(xs+offset,h[f]):
            b.annotate(str(int(v)),(x,v),xytext=(0,8 if offset<0 else -15),textcoords='offset points',fontsize=10,color=col,ha='center',weight='bold')
    b.set_xticks(xs,labels=['5 min','10 min','15 min','30 min','60 min','Close']);b.set_ylim(-6,106)
    b.set_title('Spaced first target reached before stop',loc='left',weight='bold',fontsize=16,pad=17)
    b.set_ylabel('Hits on sides eligible under both editions')
    b.legend(frameon=False,loc='upper left')
    for ax in [a,b]:
        ax.grid(axis='y',lw=.65,alpha=.27);ax.set_axisbelow(True);ax.spines[['top','right']].set_visible(False)
    footer=fig.add_subplot(grid[2,:]);footer.axis('off')
    footer.text(0,.93,'At 60 minutes: 52/310 early vs 49/310 late. Mean net result: −0.011R early vs −0.039R late.',fontsize=13,weight='bold',va='top')
    footer.text(0,.55,'Level rules fixed at the November version. Early uses bars through 08:20 ET, late through 09:19 ET. Outcomes use the same underlying minute tape.\nMatched counts are 311 at each shown horizon except 310 at 60 minutes. Each edition uses its own entry and initial stop. Friction is 2 bp.',fontsize=10,linespacing=1.45,va='top',color='#35444e')
    for ext in ['png','pdf']:fig.savefig(HERE/('early-vs-late.'+ext),dpi=170,facecolor='white')
if __name__=='__main__':main()
