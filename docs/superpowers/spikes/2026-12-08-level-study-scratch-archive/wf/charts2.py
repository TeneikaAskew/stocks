import json,sys,numpy as np,pandas as pd,matplotlib
matplotlib.use('Agg'); import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
sys.path.insert(0,'.'); from cleanbars import clean
ET='America/New_York'; OUT='charts'
BLUE,ORANGE,AQUA,GREEN,RED,TXT,TXT2,GRID='#257de0','#f47230','#00b894','#008a17','#ec4647','#191919','#666666','#e6e6e6'
SIDECOL={'CALL':BLUE,'PUT':ORANGE}
def tape(t):
    x=pd.concat([pd.read_parquet(f'private/{t}-2026-{m}.parquet') for m in ['10','11']]).set_index('ts').tz_convert(ET).sort_index().between_time('09:30','15:59')
    atr={json.loads(l)['day']:json.loads(l)['atr'] for l in open(f'census-{t}.jsonl')}; return clean(x,atr)
def census(t,day):
    for l in open(f'census-{t}.jsonl'):
        r=json.loads(l)
        if r['day']==day: return r
def play(o,h,l,c,sg,trig,stop,lad,ATR_=None):
    """signal side: confirmed 5m close through trigger, 5m stop, ratchet on lad. returns dict or None"""
    n=len(c); c5=[e for e in range(5,n+1,5) if sg*(c[e-1]-trig)>0]
    if not c5 or c5[0]>=n: return None
    e=c5[0]; en=o[e]; w=slice(e-5,e); s5=l[w].min() if sg==1 else h[w].max(); s5=(min(s5,en-0.10*ATR_) if sg==1 else max(s5,en+0.10*ATR_)); risk=sg*(en-s5)
    if risk<=0: return None
    stp=s5; reached=0; path=[(e,s5)]; touches=[]; ex=None
    for i in range(e,n):
        if (l[i]<=stp) if sg==1 else (h[i]>=stp):
            fill=stp if i==e else (min(stp,o[i]) if sg==1 else max(stp,o[i])); ex=(i,fill,sg*(fill-en)/risk,'stop'); break
        while reached<len(lad) and ((h[i]>=lad[reached]) if sg==1 else (l[i]<=lad[reached])):
            reached+=1; touches.append((i,lad[reached-1],sg*(lad[reached-1]-en)/risk)); new=en if reached==1 else lad[reached-2]; stp=max(stp,new) if sg==1 else min(stp,new); path.append((i+1,stp))
    if ex is None: ex=(n-1,c[-1],sg*(c[-1]-en)/risk,'close')
    best=(h[e:].max() if sg==1 else l[e:].min())
    return dict(e=e,en=en,s5=s5,risk=risk,path=path,touches=touches,exit=ex,best=best,bestR=sg*(best-en)/risk)
def daychart(t,day):
    r=census(t,day); z=tape(t); z=z[z.index.normalize()==pd.Timestamp(day,tz=ET)]; o,h,l,c=z.open.values,z.high.values,z.low.values,z.close.values; n=len(c); atr=r['atr']
    names={}
    for v in r['levels']+r['extra']: names.setdefault(round(v['price'],2),set()).add(v['name'])
    for g in r['guides'].values():
        for p in g: names.setdefault(round(p,2),set()).add('ATR guide')
    nm=lambda p: '/'.join(sorted(names.get(round(p,2),{'?'})))
    fig,ax=plt.subplots(figsize=(16,10),dpi=150); fig.patch.set_facecolor('white')
    ys=[l.min(),h.max(),r['pre_high'],r['pre_low']]
    sides={}
    for side in ['CALL','PUT']:
        sd=r['sides'][side]; sg=1 if side=='CALL' else -1
        if sd['trigger'] is None: continue
        spaced=[v['price'] for v in sd['targets'] if sg*(v['price']-sd['trigger'])>0]
        full=sorted([p for p in names if sg*(p-sd['trigger'])>1e-9],key=lambda p: sg*(p-sd['trigger']))
        lad=spaced if spaced else ([full[0]] if full else [])
        res=play(o,h,l,c,sg,sd['trigger'],sd['stop'],lad,atr)
        sides[side]=dict(sd=sd,sg=sg,spaced=spaced,full=full,lad=lad,res=res); ys+=[sd['stop']]+spaced[:2]+full[:2]
    lo_y=min(ys)-0.06*atr; hi_y=max(ys)+0.06*atr
    for i in range(n):
        col=GREEN if c[i]>=o[i] else RED; ax.plot([i,i],[l[i],h[i]],color=col,lw=0.7,zorder=2); ax.add_patch(plt.Rectangle((i-0.35,min(o[i],c[i])),0.7,max(abs(c[i]-o[i]),0.004),color=col,lw=0,zorder=3))
    placed=[]
    def hline(y,col,ls,label,lw=1.2,alpha=1.0):
        if y<lo_y or y>hi_y: return
        ax.axhline(y,color=col,ls=ls,lw=lw,zorder=1,alpha=alpha); ty=y; step=0.024*(hi_y-lo_y)
        while any(abs(ty-p)<step for p in placed): ty+=step
        placed.append(ty); ax.text(n+2,ty,label,color=TXT,fontsize=8.2,va='center',ha='left',zorder=6)
        if abs(ty-y)>1e-9: ax.plot([n,n+2],[y,ty],color=col,lw=0.6,zorder=1)
    hline(r['reference'],TXT2,':',f"09:25 price {r['reference']:.2f}")
    for side,S in sides.items():
        sd,sg,col=S['sd'],S['sg'],SIDECOL[side]
        hline(sd['trigger'],col,'-',f"{side} TRIGGER {sd['trigger']:.2f} ({'premarket high' if side=='CALL' else 'premarket low'})",lw=2.0)
        hline(sd['stop'],col,'-.',f"{side} brief stop {sd['stop']:.2f} ({nm(sd['stop'])})",lw=1.2)
        for k_,p in enumerate(S['spaced'][:3]): hline(p,col,'-',f"{side} T{k_+1} {p:.2f} {nm(p)}  ({sg*(p-sd['trigger'])/atr:.2f} ATR past trigger)",lw=1.3)
        if not S['spaced']: hline(S['full'][0],col,'--',f"{side} T1 BLANK in brief; nearest level {S['full'][0]:.2f} {nm(S['full'][0])}",lw=1.0) if S['full'] else None
        for p in S['full'][:3]:
            if p in S['spaced'] or (not S['spaced'] and p==S['full'][0]): continue
            hline(p,TXT2,'--' if 'ATR guide' in nm(p) else '-',f"{side} side, unlabeled {p:.2f} {nm(p)}",lw=0.7,alpha=0.8)
    summary=[]
    for side,S in sides.items():
        sd,sg,col,res=S['sd'],S['sg'],SIDECOL[side],S['res']
        tt=np.where((h>=sd['trigger']) if sg==1 else (l<=sd['trigger']))[0]
        if not len(tt): summary.append(f"{side}: trigger {sd['trigger']:.2f} never touched"); continue
        if res is None: summary.append(f"{side}: trigger touched {z.index[tt[0]].strftime('%H:%M')} but no confirmed 5m close through it"); continue
        e,en=res['e'],res['en']; xs=[];yy=[]
        for j,(i0,s) in enumerate(res['path']):
            i1=res['path'][j+1][0] if j+1<len(res['path']) else res['exit'][0]+1; xs+=[i0,i1]; yy+=[s,s]
        ax.plot(xs,yy,color=col,ls='--',lw=1.6,zorder=5,drawstyle='steps-post')
        ax.plot([e],[en],marker='^' if sg==1 else 'v',color=col,ms=12,zorder=7,mec='white'); ax.annotate(f"{side} ENTRY {z.index[e].strftime('%H:%M')} @ {en:.2f}, 5m stop {res['s5']:.2f}, risk {res['risk']:.2f} = 1 R",(e,en),xytext=(e+10,en-sg*0.30*atr),fontsize=8.5,color=TXT,arrowprops=dict(arrowstyle='-',color=col,lw=0.8),zorder=8)
        for i,p,R in res['touches']: ax.plot([i],[p],marker='o',color=col,ms=9,zorder=7,mec='white'); ax.annotate(f"{side} rung {z.index[i].strftime('%H:%M')} ({R:+.2f} R), stop moves",(i,p),xytext=(i+10,p+sg*0.12*atr),fontsize=8.2,color=TXT,arrowprops=dict(arrowstyle='-',color=col,lw=0.8),zorder=8)
        i,fill,R,kind=res['exit']; ax.plot([i],[fill],marker='X',color=col,ms=12,zorder=7,mec='white'); ax.annotate(f"{side} EXIT {z.index[i].strftime('%H:%M')} @ {fill:.2f} ({kind})  R = {R:+.2f}",(i,fill),xytext=(i+10,fill-sg*0.20*atr),fontsize=9,color=TXT,fontweight='bold',arrowprops=dict(arrowstyle='-',color=col,lw=0.8),zorder=8)
        summary.append(f"{side}: entry {z.index[e].strftime('%H:%M')} @ {en:.2f}, {len(res['touches'])} rung(s) touched, exit {z.index[i].strftime('%H:%M')} {kind}, R {R:+.2f} (best available {res['bestR']:+.2f})")
    ticks=list(range(0,n,30)); ax.set_xticks(ticks); ax.set_xticklabels([z.index[i].strftime('%H:%M') for i in ticks],color=TXT2,fontsize=8.5); ax.set_xlim(-3,n+120); ax.set_ylim(lo_y,hi_y)
    ax.tick_params(colors=TXT2,length=0); ax.grid(axis='y',color=GRID,lw=0.6,zorder=0); [ax.spines[s].set_visible(False) for s in ax.spines]
    ax.set_title(f"{t} {day}: the whole 09:25 brief, both sides, and how each side traded (confirmed 5m entry, 5m stop floored at 0.10 ATR, ratchet on the brief's ladder; T1 blank -> nearest level)\n"+"   |   ".join(summary)+f"\nATR {atr:.2f}. Blue = CALL side map, orange = PUT side map, gray = levels the map knew but did not label. Bad-print wicks clipped.",fontsize=9.8,color=TXT,loc='left')
    ax.legend(handles=[Line2D([],[],color=GREEN,lw=6,label='up 1-min bar'),Line2D([],[],color=RED,lw=6,label='down 1-min bar'),Line2D([],[],color=BLUE,lw=2,label='CALL trigger / targets'),Line2D([],[],color=BLUE,lw=1.2,ls='-.',label='CALL brief stop'),Line2D([],[],color=ORANGE,lw=2,label='PUT trigger / targets'),Line2D([],[],color=ORANGE,lw=1.2,ls='-.',label='PUT brief stop'),Line2D([],[],color=TXT2,lw=1.6,ls='--',label='signal-side stop path (side color)'),Line2D([],[],color=TXT2,lw=0.8,label='unlabeled mapped level')],loc='lower left',fontsize=8.2,frameon=False,ncol=2)
    fn=f"{OUT}/brief-{t}-{day}.png"; fig.tight_layout(); fig.savefig(fn,facecolor='white'); plt.close(fig); print('wrote',fn); [print('   ',s_) for s_ in summary]
import sys as _s
args=_s.argv[1:]
if args:
    for a in args:
        t,d=a.split(':'); daychart(t,d)
else:
    for t in ['IWM','QQQ','SPY']:
        days=sorted(json.loads(l)['day'] for l in open(f'census-{t}.jsonl'))[-3:]
        for d in days: daychart(t,d)
