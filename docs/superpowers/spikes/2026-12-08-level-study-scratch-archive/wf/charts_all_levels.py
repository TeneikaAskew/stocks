import json,sys,numpy as np,pandas as pd,matplotlib
matplotlib.use('Agg'); import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
sys.path.insert(0,'.'); from cleanbars import clean
ET='America/New_York'
BLUE,ORANGE,AQUA,GREEN,RED,TXT,TXT2,GRID='#257de0','#f47230','#00b894','#008a17','#ec4647','#191919','#666666','#e6e6e6'
FAMCOL={'premarket':TXT,'prior_struct':BLUE,'prior_open':AQUA,'current_period':ORANGE,'gap':'#6a4ce2','atr_guide':TXT2}
FAMLS={'premarket':'-','prior_struct':'-','prior_open':'-','current_period':'-','gap':'-','atr_guide':'--'}
def tape(t):
    x=pd.concat([pd.read_parquet(f'private/{t}-2026-{m}.parquet') for m in ['10','11']]).set_index('ts').tz_convert(ET).sort_index().between_time('09:30','15:59')
    atr={json.loads(l)['day']:json.loads(l)['atr'] for l in open(f'census-{t}.jsonl')}; return clean(x,atr)
def census(t,day):
    for l in open(f'census-{t}.jsonl'):
        r=json.loads(l)
        if r['day']==day: return r
def fam(name):
    if name in ('PMK_H','PMK_L'): return 'premarket'
    if name.startswith('GAP_'): return 'gap'
    if name=='ATR guide' or 'ATR' in name: return 'atr_guide'
    if name[:1]=='P' and name[-1]=='O': return 'prior_open'
    if name[:1]=='P': return 'prior_struct'
    if name[:1]=='C': return 'current_period'
    return 'prior_struct'
def chart(t,day):
    r=census(t,day); z=tape(t); z=z[z.index.normalize()==pd.Timestamp(day,tz=ET)]; o,h,l,c=z.open.values,z.high.values,z.low.values,z.close.values; n=len(c); atr=r['atr']; op=o[0]
    lv={}
    for v in r['levels']+r['extra']:
        if v['name'] in ('parent_bar_high','parent_bar_low'): continue
        k=round(v['price'],2); e=lv.setdefault(k,dict(price=k,names=set(),fam=fam(v['name']))); e['names'].add(v['name'])
    for g in r['guides'].values():
        for p in g: k=round(p,2); e=lv.setdefault(k,dict(price=k,names=set(),fam='atr_guide')); e['names'].add('ATR guide')
    for e in lv.values():
        p=e['price']; hit=np.where((h>=p)&(l<=p))[0]; e['first']=int(hit[0]) if len(hit) else None; e['dist']=(p-op)/atr
    allv=sorted(lv.values(),key=lambda e:e['price'])
    lo_v=min(l.min(),op-1.3*atr); hi_v=max(h.max(),op+1.3*atr)
    inview=[e for e in allv if lo_v<=e['price']<=hi_v]; above=[e for e in allv if e['price']>hi_v]; below=[e for e in allv if e['price']<lo_v]
    fig=plt.figure(figsize=(19,11),dpi=130); fig.patch.set_facecolor('white'); gs=fig.add_gridspec(1,2,width_ratios=[3.2,1.25]); ax=fig.add_subplot(gs[0]); tx=fig.add_subplot(gs[1]); tx.axis('off')
    for i in range(n):
        col=GREEN if c[i]>=o[i] else RED; ax.plot([i,i],[l[i],h[i]],color=col,lw=0.7,zorder=2); ax.add_patch(plt.Rectangle((i-0.35,min(o[i],c[i])),0.7,max(abs(c[i]-o[i]),0.004),color=col,lw=0,zorder=3))
    placed=[]; step=0.021*(hi_v-lo_v)
    for e in inview:
        col=FAMCOL[e['fam']]; ax.axhline(e['price'],color=col,ls=FAMLS[e['fam']],lw=1.6 if e['fam']=='premarket' else 1.0,alpha=0.9,zorder=1)
        ty=e['price']
        while any(abs(ty-p)<step for p in placed): ty+=step
        placed.append(ty); lab=f"{e['price']:.2f} {'/'.join(sorted(e['names']))}  {e['dist']:+.2f} ATR" + (f"  touched {z.index[e['first']].strftime('%H:%M')}" if e['first'] is not None else "  not touched")
        ax.text(n+2,ty,lab,color=TXT,fontsize=7.6,va='center',ha='left',zorder=6)
        if abs(ty-e['price'])>1e-9: ax.plot([n,n+2],[e['price'],ty],color=col,lw=0.5)
        if e['first'] is not None: ax.plot([e['first']],[e['price']],marker='o',color=col,ms=6,mec='white',zorder=7)
    ax.axhline(r['reference'],color=TXT2,ls=':',lw=1.0); ax.text(2,r['reference'],f"09:25 price {r['reference']:.2f}",color=TXT2,fontsize=8,va='bottom')
    ticks=list(range(0,n,30)); ax.set_xticks(ticks); ax.set_xticklabels([z.index[i].strftime('%H:%M') for i in ticks],color=TXT2,fontsize=8); ax.set_xlim(-3,n+150); ax.set_ylim(lo_v,hi_v)
    ax.tick_params(colors=TXT2,length=0); ax.grid(axis='y',color=GRID,lw=0.5,zorder=0); [ax.spines[s].set_visible(False) for s in ax.spines]
    touched=sum(1 for e in allv if e['first'] is not None); near=[e for e in allv if abs(e['dist'])<=0.5]; neart=sum(1 for e in near if e['first'] is not None)
    ax.set_title(f"{t} {day}: EVERY level on the 09:25 map ({len(allv)} levels; {len(inview)} inside the view, {len(above)} above, {len(below)} below). Dot = first touch. ATR {atr:.2f}.\n{touched} of {len(allv)} levels touched during the session; of the {len(near)} levels within 0.5 ATR of the open, {neart} were touched. Day range {(h.max()-l.min())/atr:.2f} ATR.",fontsize=10,color=TXT,loc='left')
    ax.legend(handles=[Line2D([],[],color=FAMCOL[k],ls=FAMLS[k],lw=1.6,label=lab) for k,lab in [('premarket','premarket high/low (triggers)'),('prior_struct','prior D/W/M/Q/Y high/low/close'),('prior_open','prior-period opens'),('current_period','current W/M/Q/Y high/low/open'),('gap','gap levels'),('atr_guide','ATR guides')]],loc='lower left',fontsize=8,frameon=False,ncol=2)
    lines=[f"LEVELS OUTSIDE THE VIEW (distance from open in ATR)",""]
    lines+=["ABOVE:"]+[f"  {e['price']:.2f} {'/'.join(sorted(e['names']))}  {e['dist']:+.2f}" for e in sorted(above,key=lambda e:e['price'])] or ["  none"]
    lines+=["","BELOW:"]+[f"  {e['price']:.2f} {'/'.join(sorted(e['names']))}  {e['dist']:+.2f}" for e in sorted(below,key=lambda e:-e['price'])] or ["  none"]
    sd=r['sides']; lines+=["","BRIEF PLAN:"]
    for side in ['CALL','PUT']:
        s=sd[side]; lines.append(f"  {side}: trigger {s['trigger']}  stop {s['stop']}  T: {[x['price'] for x in s['targets']] or 'blank'}  reason: {s['reason'] or 'ok'}")
    tx.text(0,1,"\n".join(lines[:70]),fontsize=7.6,color=TXT,va='top',family='monospace')
    fn=f"charts/alllevels-{t}-{day}.png"; fig.tight_layout(); fig.savefig(fn,facecolor='white'); plt.close(fig); print('wrote',fn,'levels',len(allv),'touched',touched)
for t in ['QQQ','IWM']:
    for d in sorted(json.loads(l)['day'] for l in open(f'census-{t}.jsonl'))[-3:]: chart(t,d)
