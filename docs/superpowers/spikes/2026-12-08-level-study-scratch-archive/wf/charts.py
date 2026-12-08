import json,numpy as np,pandas as pd,matplotlib
matplotlib.use('Agg'); import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
ET='America/New_York'; OUT='charts'
BLUE,ORANGE,AQUA,GREEN,RED,TXT,TXT2,GRID='#257de0','#f47230','#00b894','#008a17','#ec4647','#191919','#666666','#e6e6e6'
import sys; sys.path.insert(0,'.'); from cleanbars import clean
def tape(t):
    x=pd.concat([pd.read_parquet(f'private/{t}-2026-{m}.parquet') for m in ['10','11']]).set_index('ts').tz_convert(ET).sort_index().between_time('09:30','15:59')
    atr={json.loads(l)['day']:json.loads(l)['atr'] for l in open(f'census-{t}.jsonl')}; return clean(x,atr)
def census(t,day):
    for l in open(f'census-{t}.jsonl'):
        r=json.loads(l)
        if r['day']==day: return r
def daychart(t,day,side):
    r=census(t,day); z=tape(t); z=z[z.index.normalize()==pd.Timestamp(day,tz=ET)]; o,h,l,c=z.open.values,z.high.values,z.low.values,z.close.values; n=len(c); idx=np.arange(n)
    sg=1 if side=='CALL' else -1; sd=r['sides'][side]; atr=r['atr']; trig,stop=sd['trigger'],sd['stop']
    names={}
    for v in r['levels']+r['extra']: names.setdefault(round(v['price'],2),set()).add(v['name'])
    for g in r['guides'].values():
        for p in g: names.setdefault(round(p,2),set()).add('ATR guide')
    spaced=[v['price'] for v in sd['targets'] if sg*(v['price']-trig)>0]
    full=sorted([p for p in names if sg*(p-trig)>1e-9],key=lambda p: sg*(p-trig))
    # entry and play-out, confirmed 5m entry, ratchet on the spaced ladder (hybrid when the spaced ladder is blank)
    c5=[e for e in range(5,n+1,5) if sg*(c[e-1]-trig)>0]; e=c5[0]; en=o[e]; w=slice(e-5,e); s5=l[w].min() if sg==1 else h[w].max(); risk=sg*(en-s5)
    lad=spaced if spaced else ([full[0]]+[p for p in spaced if sg*(p-full[0])>0] if full else []); ladname='spaced ladder' if spaced else 'hybrid ladder (spaced blank)'
    stp=s5; reached=0; stop_path=[(e,s5)]; touches=[]; exit_=None
    for i in range(e,n):
        if (l[i]<=stp) if sg==1 else (h[i]>=stp):
            fill=stp if i==e else (min(stp,o[i]) if sg==1 else max(stp,o[i])); exit_=(i,fill,sg*(fill-en)/risk,'stop'); break
        while reached<len(lad) and ((h[i]>=lad[reached]) if sg==1 else (l[i]<=lad[reached])):
            reached+=1; touches.append((i,lad[reached-1],sg*(lad[reached-1]-en)/risk)); new=en if reached==1 else lad[reached-2]; stp=max(stp,new) if sg==1 else min(stp,new); stop_path.append((i+1,stp))
    if exit_ is None: exit_=(n-1,c[-1],sg*(c[-1]-en)/risk,'close')
    best=(h[e:].max() if sg==1 else l[e:].min()); bestR=sg*(best-en)/risk
    fig,ax=plt.subplots(figsize=(15,8.5),dpi=150); fig.patch.set_facecolor('white')
    lo_y=min(l.min(),stop,*(full[:4] or [l.min()]))-0.08*atr; hi_y=max(h.max(),stop,*(full[:4] or [h.max()]))+0.08*atr
    lo_y=min(lo_y,min(lad) if lad else lo_y); hi_y=max(hi_y,max(lad) if lad else hi_y)
    # candles
    for i in range(n):
        col=GREEN if c[i]>=o[i] else RED; ax.plot([i,i],[l[i],h[i]],color=col,lw=0.7,zorder=2); ax.add_patch(plt.Rectangle((i-0.35,min(o[i],c[i])),0.7,max(abs(c[i]-o[i]),0.004),color=col,lw=0,zorder=3))
    placed=[]
    def hline(y,col,ls,label,lw=1.2,side_='right',alpha=1.0):
        if y<lo_y or y>hi_y: return
        ax.axhline(y,color=col,ls=ls,lw=lw,zorder=1,alpha=alpha)
        ty=y; step=0.028*(hi_y-lo_y)
        while any(abs(ty-p)<step for p in placed): ty+=step
        placed.append(ty); ax.text(n+2,ty,label,color=TXT,fontsize=8.5,va='center',ha='left',zorder=6)
        if abs(ty-y)>1e-9: ax.plot([n,n+2],[y,ty],color=col,lw=0.6,zorder=1)
    hline(r['reference'],TXT2,':',f"09:25 price {r['reference']:.2f}")
    hline(r['pre_high'],TXT2,'-' if side=='PUT' else '-',f"premarket high {r['pre_high']:.2f}" + ('  = TRIGGER' if side=='CALL' else ''),lw=1.8 if side=='CALL' else 1.0)
    hline(r['pre_low'],TXT2,'-',f"premarket low {r['pre_low']:.2f}" + ('  = TRIGGER' if side=='PUT' else ''),lw=1.8 if side=='PUT' else 1.0)
    hline(stop,RED,'-',f"brief stop {stop:.2f} ({'/'.join(sorted(names.get(round(stop,2),{'?'})))})",lw=1.4)
    for k_,p in enumerate(spaced): hline(p,ORANGE,'-',f"spaced T{k_+1} {p:.2f} {'/'.join(sorted(names.get(round(p,2),{'?'})))}  ({sg*(p-trig)/atr:.2f} ATR past trigger)",lw=1.4)
    for p in full[:6]:
        if p in spaced: continue
        nm='/'.join(sorted(names[p])); hline(p,TXT2,'--' if 'ATR guide' in nm else '-',f"{p:.2f} {nm}  (not T1: {'skipped/omitted' if 'ATR guide' not in nm else 'guide'})",lw=0.8,alpha=0.8)
    # stop path (signal side)
    xs=[];ys=[]
    for j,(i0,s) in enumerate(stop_path):
        i1=stop_path[j+1][0] if j+1<len(stop_path) else exit_[0]+1; xs+= [i0,i1]; ys+=[s,s]
    ax.plot(xs,ys,color=RED,ls='--',lw=1.6,zorder=5,drawstyle='steps-post'); ax.text(xs[0]+1,ys[0],f"5m stop {ys[0]:.2f} (signal side), then ratchet",color=RED,fontsize=8.5,va='bottom' if sg==1 else 'top',zorder=6)
    ax.plot([e],[en],marker='^' if sg==1 else 'v',color=BLUE,ms=11,zorder=7,mec='white'); ax.annotate(f"ENTRY {z.index[e].strftime('%H:%M')} @ {en:.2f}\nconfirmed 5m close through trigger\nrisk {risk:.2f} = 1 R",(e,en),xytext=(e+12,en-sg*0.32*atr),fontsize=8.5,color=TXT,arrowprops=dict(arrowstyle='-',color=BLUE,lw=0.8),zorder=8)
    for i,p,R in touches: ax.plot([i],[p],marker='o',color=ORANGE,ms=9,zorder=7,mec='white'); ax.annotate(f"rung touched {z.index[i].strftime('%H:%M')} ({R:+.2f} R)\nstop moves",(i,p),xytext=(i+12,p+sg*0.10*atr),fontsize=8.5,color=TXT,arrowprops=dict(arrowstyle='-',color=ORANGE,lw=0.8),zorder=8)
    i,fill,R,kind=exit_; ax.plot([i],[fill],marker='X',color=TXT,ms=11,zorder=7,mec='white'); ax.annotate(f"EXIT {z.index[i].strftime('%H:%M')} @ {fill:.2f} ({kind})\nR = {R:+.2f}",(i,fill),xytext=(i+12,fill-sg*0.22*atr),fontsize=9,color=TXT,fontweight='bold',arrowprops=dict(arrowstyle='-',color=TXT,lw=0.8),zorder=8)
    bi=int(np.argmax(h[e:]) if sg==1 else np.argmin(l[e:]))+e; ax.annotate(f"best price {best:.2f} = {bestR:+.2f} R (not captured)",(bi,best),xytext=(bi+12,best-sg*0.05*atr),fontsize=8.5,color=TXT2,arrowprops=dict(arrowstyle='-',color=TXT2,lw=0.6),zorder=8)
    ticks=list(range(0,n,30)); ax.set_xticks(ticks); ax.set_xticklabels([z.index[i].strftime('%H:%M') for i in ticks],color=TXT2,fontsize=8.5); ax.set_xlim(-3,n+95); ax.set_ylim(lo_y,hi_y)
    ax.tick_params(colors=TXT2,length=0); ax.grid(axis='y',color=GRID,lw=0.6,zorder=0); [ax.spines[s].set_visible(False) for s in ax.spines]
    ax.set_title(f"{t} {day} {side}   signal-side rule: confirmed 5m entry, 5m stop, your ratchet on the {ladname}   ->  R {R:+.2f}  (best available {bestR:+.2f})\nATR {atr:.2f}. Horizontal lines are the 09:25 map. Orange = the levels the brief labels T1/T2. Gray = nearer levels the map knew but did not label.",fontsize=10.5,color=TXT,loc='left')
    ax.legend(handles=[Line2D([],[],color=GREEN,lw=6,label='up 1-min bar'),Line2D([],[],color=RED,lw=6,label='down 1-min bar'),Line2D([],[],color=ORANGE,lw=2,label='brief T1/T2 (spaced)'),Line2D([],[],color=RED,lw=1.6,ls='--',label='stop path (signal side)'),Line2D([],[],color=TXT2,lw=1,label='other mapped levels'),Line2D([],[],color=TXT2,lw=1,ls='--',label='ATR guides')],loc='lower left',fontsize=8.5,frameon=False)
    fn=f"{OUT}/day-{t}-{day}-{side}.png"; fig.tight_layout(); fig.savefig(fn,facecolor='white'); plt.close(fig); print('wrote',fn,'R',round(R,2),'touches',len(touches))
pass

# ---- equity charts: cumulative R per ticker, three rules, with the out-of-sample boundary
H=pd.concat([pd.read_csv(f'hybrid-clean-min0.10-{t}.csv') for t in ['IWM','QQQ','SPY']]); T=pd.concat([pd.read_csv(f'trigdefs-clean-min0.10-{t}.csv') for t in ['IWM','QQQ','SPY']])
P0=H[H.ladder.str.startswith('spaced only')&(H.entry=='C confirmed')]
chosen={'SPY':('production map, confirmed entry, BREAKEVEN at T1 then hold (runner-up on 2017-22)',P0[P0.symbol=='SPY'],'be_L1_hold'),
        'QQQ':('premarket trigger, nearest-first ladder, confirmed entry, HOLD (chosen on 2017-22)',T[(T.variant=='P1 prod trigger, full ladder')&(T.entry=='C confirmed')&(T.symbol=='QQQ')],'hold'),
        'IWM':('nearest-any trigger, full ladder, confirmed entry, HOLD (chosen on 2017-22)',T[(T.variant=='N1 nearest any')&(T.entry=='C confirmed')&(T.symbol=='IWM')],'hold')}
for sym in ['SPY','QQQ','IWM']:
    fig,ax=plt.subplots(figsize=(14,6.5),dpi=150); fig.patch.set_facecolor('white')
    series=[('production as traded: exit at T1',P0[P0.symbol==sym],'exit_L1',BLUE),('production map, confirmed entry, ratchet',P0[P0.symbol==sym],'ratchet',ORANGE),(chosen[sym][0],chosen[sym][1],chosen[sym][2],AQUA)]
    ymax=0
    for label,df,col,color in series:
        s=df.groupby('day')[col].sum().sort_index(); s.index=pd.to_datetime(s.index); cum=s.cumsum(); ax.plot(cum.index,cum.values,color=color,lw=2,label=label); ax.text(cum.index[-1],cum.values[-1],f"  {label.split(',')[0]} {cum.values[-1]:+.0f} R",color=TXT,fontsize=8.5,va='center'); ymax=max(ymax,cum.abs().max())
    ax.axvspan(pd.Timestamp('2023-01-01'),pd.Timestamp('2026-12-31'),color='#f3f3f3',zorder=0); ax.text(pd.Timestamp('2023-02-01'),ax.get_ylim()[1]*0.95 if ax.get_ylim()[1]>0 else 0,'OUT OF SAMPLE 2023-2026\n(rule chosen on 2017-2022 only)',color=TXT2,fontsize=9,va='top')
    ax.axhline(0,color=TXT2,lw=0.8); ax.grid(axis='y',color=GRID,lw=0.6); [ax.spines[s].set_visible(False) for s in ax.spines]; ax.tick_params(colors=TXT2,length=0)
    ax.set_title(f"{sym}: cumulative R, one unit of risk per trade, no costs. Bad-print wicks clipped, stop floor 0.10 ATR. Each trade = one printed side, confirmed 5-minute entry.",fontsize=10.5,color=TXT,loc='left'); ax.set_ylabel('cumulative R',color=TXT2); ax.legend(loc='upper left',fontsize=8.5,frameon=False)
    fig.tight_layout(); fn=f"{OUT}/equity-{sym}.png"; fig.savefig(fn,facecolor='white'); plt.close(fig); print('wrote',fn)
