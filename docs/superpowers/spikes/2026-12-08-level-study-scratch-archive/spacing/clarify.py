"""Comparable five-minute sensitivity, and a compact time-to-target / realized-R chart."""
from pathlib import Path
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from score import HERE, KEY, SPACING

def main():
    d=pd.read_csv(HERE/'scored_paths.csv.gz',low_memory=False)
    data=pd.read_csv(HERE/'horizon_policy.csv',dtype={'horizon':str})
    k=KEY+['horizon','spacing']
    o=d[d.confirmation==1].merge(d[d.confirmation==5],on=k,suffixes=('_1','_5'),validate='one_to_one')
    items=[]
    for (h,sp),x in o.groupby(['horizon','spacing']):
        for group,g in [('all',x),*x.groupby('block_1')]:
            for side,v in [('both',g),*g.groupby('side')]:
                for gap,z in [('all',v),('gap',v[v.large_gap_1.eq(True)]),('non_gap',v[v.large_gap_1.eq(False)])]:
                    a=z.state_1.eq('eligible')&z.full_window_1.eq(True);b=z.state_5.eq('eligible')&z.full_window_5.eq(True)
                    both=z[a & b]
                    same=both.entry_at_1.eq(both.entry_at_5)
                    items.append(dict(horizon=h,spacing=sp,block=group,side=side,gap_group=gap,n_1=int(a.sum()),n_5=int(b.sum()),paired=len(both),distinct_dates=both.day.nunique(),
                        identical_entries=int(same.sum()),later_entries_5=int((~same).sum()),mean_net_1=both.net_r_1.mean(),mean_net_5=both.net_r_5.mean(),
                        hits_1=int(both.outcome_1.eq('target').sum()),hits_5=int(both.outcome_5.eq('target').sum()),
                        later_than_1m_minutes=(pd.to_datetime(both.entry_at_5,format='%H:%M')-pd.to_datetime(both.entry_at_1,format='%H:%M')).dt.total_seconds().mean()/60 if len(both) else None))
    pd.DataFrame(items).to_csv(HERE/'confirmation_comparison.csv',index=False)
    x=data.query("side=='both' and block=='all' and gap_group=='all' and window=='full' and scope=='all_four' and confirmation==1 and horizon!='EOD'").copy()
    x['minutes']=x.horizon.astype(int);xx=range(6);ticks=[1,5,10,15,30,60];ink='#162f46'
    fig,axes=plt.subplots(1,2,figsize=(12,5.1))
    fig.subplots_adjust(left=.085,right=.97,bottom=.23,top=.75,wspace=.28)
    fig.text(.055,.96,'Closer targets hit sooner. Did they earn more risk units?',va='top',fontsize=18,color=ink,fontweight='bold')
    fig.text(.055,.88,'IWM, SPY, QQQ  ·  Six-month reconstructed morning levels  ·  First completed one-minute breakout, next minute open',fontsize=9.8,color=ink)
    for sp,color in zip(SPACING,('#005b7f','#b3652a','#689c35','#8e507f')):
        xs=x[x.spacing==sp].set_index('minutes').loc[ticks]
        axes[0].plot(xx,xs.target_hits/xs.n*100,'o-',color=color,label=f'{sp/100:.2f} ATR' if sp else 'Nearest')
        axes[1].plot(xx,xs.mean_net_r,'o-',color=color)
    for ax in axes:
        ax.set_xticks(list(xx),[str(t) for t in ticks])
        ax.set_xlabel('Minutes after entry');ax.grid(axis='y',alpha=.18);ax.spines[['top','right']].set_visible(False)
    axes[0].set_title('Target reached before stop (%)',loc='left',color=ink,fontsize=11)
    axes[1].set_title('Mean modeled net R',loc='left',color=ink,fontsize=11);axes[1].axhline(0,ls='--',lw=.7,color='#555')
    fig.legend(loc='lower center',bbox_to_anchor=(.5,.063),ncol=4,frameon=False)
    fig.text(.06,.02,'Each comparison uses the same entries across the four target policies. 272 completed windows through 30 minutes; 271 at 60 minutes. Net R assumes 2 bp total friction.',fontsize=8,color=ink)
    fig.savefig(HERE/'spacing-and-holding-time.png',dpi=160,bbox_inches='tight',pad_inches=.2)
    fig.savefig(HERE/'spacing-and-holding-time.pdf',bbox_inches='tight',pad_inches=.2)
    plt.close(fig)
if __name__=='__main__':main()
