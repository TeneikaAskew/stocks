"""Final-rule day charts: full 09:25 map both sides; confirmed 5m entry; stop floored at 0.10 ATR; day-type filter (skip if other side printed first, no entries after 11:30, no entry after 10:30 if range so far < 0.5 ATR); ratchet on the brief's ladder (nearest level when T1 blank). Clipped bars."""
import json,sys,numpy as np,pandas as pd,matplotlib
matplotlib.use('Agg'); import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
sys.path.insert(0,'.'); from cleanbars import clean
import os
ET='America/New_York'; MINRISK=0.10; STOPRULE=os.environ.get('STOP','5m')
BLUE,ORANGE,AQUA,GREEN,RED,TXT,TXT2,GRID='#257de0','#f47230','#00b894','#008a17','#ec4647','#191919','#666666','#e6e6e6'; SIDECOL={'CALL':BLUE,'PUT':ORANGE}
_t={}
def tape(t):
    if t not in _t:
        m=json.load(open(f'private/{t}-manifest.json'))['months']; x=pd.concat([pd.read_parquet(f'private/{t}-{mo}.parquet') for mo in sorted(m) if mo>='2026-08']).set_index('ts').tz_convert(ET).sort_index()
        atr={json.loads(l)['day']:json.loads(l)['atr'] for l in open(f'census-{t}.jsonl')}; _t[t]=(clean(x.between_time('09:30','15:59'),atr),x)
    return _t[t]
def census(t,day):
    for l in open(f'census-{t}.jsonl'):
        r=json.loads(l)
        if r['day']==day: return r
def chart(t,day,tag):
    r=census(t,day); rth,allx=tape(t); z=rth[rth.index.normalize()==pd.Timestamp(day,tz=ET)]; o,h,l,c=z.open.values,z.high.values,z.low.values,z.close.values; n=len(c); atr=r['atr']
    prev=allx[allx.index.normalize()<pd.Timestamp(day,tz=ET)].between_time('09:30','15:59'); prior_close=prev.close.iloc[-1] if len(prev) else None
    names={}
    for v in r['levels']+r['extra']: names.setdefault(round(v['price'],2),set()).add(v['name'])
    for g in r['guides'].values():
        for p in g: names.setdefault(round(p,2),set()).add('ATR guide')
    nm=lambda p: '/'.join(sorted(names.get(round(p,2),{'?'})))
    trig={s:r['sides'][s]['trigger'] for s in ['CALL','PUT']}
    first={}
    for s,sg in [('CALL',1),('PUT',-1)]:
        if trig[s] is None: first[s]=None; continue
        tt=np.where((h>=trig[s]) if sg==1 else (l<=trig[s]))[0]; first[s]=int(tt[0]) if len(tt) else None
    fig,ax=plt.subplots(figsize=(17,10.5),dpi=130); fig.patch.set_facecolor('white')
    for i in range(n):
        col=GREEN if c[i]>=o[i] else RED; ax.plot([i,i],[l[i],h[i]],color=col,lw=0.7,zorder=2); ax.add_patch(plt.Rectangle((i-0.35,min(o[i],c[i])),0.7,max(abs(c[i]-o[i]),0.004),color=col,lw=0,zorder=3))
    ys=[l.min(),h.max()]; summ=[]; placed=[]; counts=[]
    for side in ['CALL','PUT']:
        sd=r['sides'][side]; sg=1 if side=='CALL' else -1; col=SIDECOL[side]
        if sd['trigger'] is None or sd['stop'] is None: summ.append(f'{side}: no trigger ({sd["reason"]})'); counts.append((f'{side}: NOT COUNTED  (no trigger on the map)',TXT2)); continue
        tg,stop=sd['trigger'],sd['stop']; spaced=[v['price'] for v in sd['targets'] if sg*(v['price']-tg)>0]
        full=sorted([p for p in names if sg*(p-tg)>1e-9],key=lambda p: sg*(p-tg)); lad=spaced if spaced else ([full[0]] if full else [])
        ys+=[stop]+spaced[:2]+full[:1]
        ax.axhline(tg,color=col,lw=2.0,zorder=1); ax.axhline(stop,color=col,ls='-.',lw=1.1,zorder=1)
        for p in spaced[:3]: ax.axhline(p,color=col,lw=1.2,zorder=1)
        if not spaced and full: ax.axhline(full[0],color=col,ls='--',lw=1.0,zorder=1)
        labs=[(tg,f"{side} TRIGGER {tg:.2f}"),(stop,f"{side} brief stop {stop:.2f} ({nm(stop)})")]+[(p,f"{side} T{k+1} {p:.2f} {nm(p)}") for k,p in enumerate(spaced[:3])]+([(full[0],f"{side} T1 blank; nearest level {full[0]:.2f} {nm(full[0])}")] if not spaced and full else [])
        for y,lab in labs:
            ty=y; step=0.024*(max(ys)-min(ys)+0.3*atr)
            while any(abs(ty-p)<step for p in placed): ty+=step
            placed.append(ty); ax.text(n+2,ty,lab,color=TXT,fontsize=8,va='center',zorder=6)
        if first[side] is None: summ.append(f"{side}: trigger {tg:.2f} never touched"); counts.append((f'{side}: NOT COUNTED  (trigger {tg:.2f} never touched: no trade)',TXT2)); continue
        c5=[e for e in range(5,n+1,5) if sg*(c[e-1]-tg)>0]
        if not c5 or c5[0]>=n: summ.append(f"{side}: trigger touched {z.index[first[side]].strftime('%H:%M')}, no confirmed 5m close"); counts.append((f'{side}: NOT COUNTED  (trigger touched {z.index[first[side]].strftime("%H:%M")} but no 5m close beyond it: no trade)',TXT2)); continue
        if not spaced:
            e=c5[0]; ax.plot([e],[o[e]],marker='^' if sg==1 else 'v',color=col,ms=12,zorder=7,mec='white',mfc='white')
            ax.annotate(f"{side} signal {z.index[e].strftime('%H:%M')} @ {o[e]:.2f}\nNOT A TRADE: the brief published no T1 for this side (dashed line = nearest level, for reference only)",(e,o[e]),xytext=(e+10,o[e]-sg*0.35*atr),fontsize=8.5,color=TXT,arrowprops=dict(arrowstyle='-',color=col,lw=0.8),zorder=8,bbox=dict(boxstyle='round,pad=0.25',fc='#f4f4f4',ec=col,lw=0.6))
            summ.append(f"{side}: signal {z.index[e].strftime('%H:%M')}, T1 blank, not a trade"); counts.append((f"{side}: NOT COUNTED  (trigger confirmed {z.index[e].strftime('%H:%M')} but the brief published no T1 for this side: no target, no trade)",TXT2)); continue
        e=c5[0]; en=o[e]; w=slice(e-5,e); s5=l[w].min() if sg==1 else h[w].max()
        if STOPRULE=='structural': s5=stop
        s5=(min(s5,en-MINRISK*atr) if sg==1 else max(s5,en+MINRISK*atr)); risk=sg*(en-s5)
        opp='PUT' if side=='CALL' else 'CALL'; opp_before=first[opp] is not None and first[opp]<e; rng=(h[:e].max()-l[:e].min())/atr
        reasons=[]
        if opp_before: reasons.append(f"other side printed first ({z.index[first[opp]].strftime('%H:%M')})")
        if e>120: reasons.append('after 11:30')
        if e>60 and rng<0.5: reasons.append(f'after 10:30 on a quiet day (range {rng:.2f} ATR)')
        ax.plot([e],[en],marker='^' if sg==1 else 'v',color=col,ms=12,zorder=7,mec='white')
        if reasons:
            ax.annotate(f"{side} entry signal {z.index[e].strftime('%H:%M')} @ {en:.2f}\nSKIPPED by filter: {'; '.join(reasons)}",(e,en),xytext=(e+10,en-sg*0.35*atr),fontsize=8.5,color=TXT,arrowprops=dict(arrowstyle='-',color=col,lw=0.8),zorder=8,bbox=dict(boxstyle='round,pad=0.25',fc='#fff6f0',ec=col,lw=0.6))
            summ.append(f"{side}: signal {z.index[e].strftime('%H:%M')} SKIPPED ({'; '.join(reasons)})"); counts.append((f"{side}: NOT COUNTED  (signal {z.index[e].strftime('%H:%M')} skipped by the day-type filter: {'; '.join(reasons)})",TXT2)); continue
        stp=s5; reached=0; path=[(e,s5)]; touches=[]; ex=None
        for i in range(e,n):
            if (l[i]<=stp) if sg==1 else (h[i]>=stp):
                fill=stp if i==e else (min(stp,o[i]) if sg==1 else max(stp,o[i])); ex=(i,fill,sg*(fill-en)/risk,'stop'); break
            while reached<len(lad) and ((h[i]>=lad[reached]) if sg==1 else (l[i]<=lad[reached])):
                reached+=1; touches.append((i,lad[reached-1],sg*(lad[reached-1]-en)/risk)); new=en if reached==1 else lad[reached-2]; stp=max(stp,new) if sg==1 else min(stp,new); path.append((i+1,stp))
        if ex is None: ex=(n-1,c[-1],sg*(c[-1]-en)/risk,'close')
        xs=[];yy=[]
        for j,(i0,s) in enumerate(path):
            i1=path[j+1][0] if j+1<len(path) else ex[0]+1; xs+=[i0,i1]; yy+=[s,s]
        ax.plot(xs,yy,color=col,ls='--',lw=1.6,zorder=5,drawstyle='steps-post')
        ax.annotate(f"{side} ENTRY {z.index[e].strftime('%H:%M')} @ {en:.2f}\nstop {s5:.2f} ({'brief structural stop' if STOPRULE=='structural' else '5m low/high'}, floored 0.10 ATR), risk {risk:.2f} = {risk/atr:.2f} ATR = 1 R\nfilter: taken (first side, {z.index[e].strftime('%H:%M')}, range so far {rng:.2f} ATR)",(e,en),xytext=(e+10,en-sg*0.38*atr),fontsize=8.5,color=TXT,arrowprops=dict(arrowstyle='-',color=col,lw=0.8),zorder=8,bbox=dict(boxstyle='round,pad=0.25',fc='white',ec=col,lw=0.6))
        for i,p,R in touches: ax.plot([i],[p],marker='o',color=col,ms=9,zorder=7,mec='white'); ax.annotate(f"{side} rung {z.index[i].strftime('%H:%M')} ({R:+.2f} R) -> stop to {path[[k for k,(ii,_) in enumerate(path) if ii==i+1][0]][1]:.2f}",(i,p),xytext=(i+10,p+sg*0.14*atr),fontsize=8.2,color=TXT,arrowprops=dict(arrowstyle='-',color=col,lw=0.8),zorder=8)
        i,fill,R,kind=ex; best=(h[e:].max() if sg==1 else l[e:].min()); bestR=sg*(best-en)/risk
        top_rung_R=(touches[-1][2] if touches else None); locked_R=(0.0 if len(touches)==1 else (touches[-2][2] if len(touches)>=2 else None))
        lock_txt=('no rung reached: stop never moved' if locked_R is None else f"locked by ratchet: {locked_R:+.2f} R (stop at {'entry' if len(touches)==1 else 'rung '+str(len(touches)-1)})")
        ax.plot([i],[fill],marker='X',color=col,ms=12,zorder=7,mec='white'); ax.annotate(f"{side} EXIT {z.index[i].strftime('%H:%M')} @ {fill:.2f} ({kind})  R = {R:+.2f}\nhighest rung reached: {('none' if top_rung_R is None else f'{top_rung_R:+.2f} R')}  |  {lock_txt}  |  best price {bestR:+.2f} R",(i,fill),xytext=(i+10,fill-sg*0.22*atr),fontsize=9.5,color=TXT,fontweight='bold',arrowprops=dict(arrowstyle='-',color=col,lw=0.8),zorder=8)
        summ.append(f"{side}: entry {z.index[e].strftime('%H:%M')} @ {en:.2f}, {len(touches)} rung(s), exit {z.index[i].strftime('%H:%M')} {kind}, R {R:+.2f} (best {sg*(best-en)/risk:+.2f})")
        strictR=touches[0][2] if touches else -1.0
        counts.append(((f"{side}: WIN   entered {z.index[e].strftime('%H:%M')} @ {en:.2f}, reached T1 {lad[0]:.2f} at {z.index[touches[0][0]].strftime('%H:%M')}  |  strict rule books {strictR:+.2f} R at T1  |  ratchet exit booked {R:+.2f} R" if touches else f"{side}: LOSS  entered {z.index[e].strftime('%H:%M')} @ {en:.2f}, never reached T1 {lad[0]:.2f}; {('stopped at '+z.index[i].strftime('%H:%M')) if kind=='stop' else 'still open at the close'}  |  strict rule books -1.00 R  |  ratchet exit booked {R:+.2f} R"),GREEN if touches else RED))
    # ATR guides: the nearest guide on each side is always in view; every guide inside the view is drawn
    for key,sg in [('up',1),('down',-1)]:
        gl=sorted(r['guides'].get(key,[]),reverse=(sg<0))
        if gl: ys.append(gl[0])
    lo_y=min(ys)-0.08*atr; hi_y=max(ys)+0.08*atr
    for key in ['up','down']:
        for p in r['guides'].get(key,[]):
            if lo_y<=p<=hi_y:
                ax.axhline(p,color=TXT2,ls='--',lw=0.9,zorder=1); ty=p; step=0.024*(hi_y-lo_y)
                while any(abs(ty-q)<step for q in placed): ty+=step
                placed.append(ty); ax.text(n+2,ty,f"ATR guide {p:.2f} ({(p-r['reference'])/atr:+.2f} ATR)",color=TXT2,fontsize=8,va='center',zorder=6)
    # ORB levels: high/low of the first 15 and 30 minutes, drawn from the minute they are known
    PURPLE='#6a4ce2'
    for mins,ls,lab in [(15,':','ORB15'),(30,'-','ORB30')]:
        if n>mins:
            oh,ol=h[:mins].max(),l[:mins].min()
            for p,nm_ in [(oh,'high'),(ol,'low')]:
                if lo_y<=p<=hi_y:
                    ax.plot([mins,n],[p,p],color=PURPLE,ls=ls,lw=1.0,zorder=1); ty=p; step=0.024*(hi_y-lo_y)
                    while any(abs(ty-q)<step for q in placed): ty+=step
                    placed.append(ty); ax.text(n+2,ty,f"{lab} {nm_} {p:.2f} (set {z.index[mins-1].strftime('%H:%M')})",color=PURPLE,fontsize=8,va='center',zorder=6)
    ax.axhline(r['reference'],color=TXT2,ls=':',lw=1.0); ax.text(1,r['reference'],f"09:25 price {r['reference']:.2f}",color=TXT2,fontsize=8,va='bottom')
    if prior_close is not None and lo_y<=prior_close<=hi_y: ax.axhline(prior_close,color=TXT2,ls=(0,(1,3)),lw=1.0); ax.text(1,prior_close,f"prior close {prior_close:.2f}  (gap {(o[0]-prior_close)/atr:+.2f} ATR)",color=TXT2,fontsize=8,va='top')
    ticks=list(range(0,n,30)); ax.set_xticks(ticks); ax.set_xticklabels([z.index[i].strftime('%H:%M') for i in ticks],color=TXT2,fontsize=8.5); ax.set_xlim(-3,n+110); ax.set_ylim(lo_y,hi_y)
    ax.tick_params(colors=TXT2,length=0); ax.grid(axis='y',color=GRID,lw=0.6,zorder=0); [ax.spines[s].set_visible(False) for s in ax.spines]
    ax.set_title(f"{t} {day}  [{tag}]   FINAL RULE: production 09:25 map, confirmed 5m entry, {'BRIEF STRUCTURAL STOP' if STOPRULE=='structural' else 'stop = 5m low/high floored 0.10 ATR'}, day-type filter, ratchet\n"+"   |   ".join(summ)+f"\nATR {atr:.2f}. Blue = CALL map, orange = PUT map. Bad-print wicks clipped. Not in production code: filter, floor, ratchet.",fontsize=9.8,color=TXT,loc='left')
    ax.legend(loc='lower right',handles=[Line2D([],[],color=GREEN,lw=6,label='up bar'),Line2D([],[],color=RED,lw=6,label='down bar'),Line2D([],[],color=BLUE,lw=2,label='CALL trigger/targets'),Line2D([],[],color=ORANGE,lw=2,label='PUT trigger/targets'),Line2D([],[],color=TXT2,lw=1.2,ls='-.',label='brief stop'),Line2D([],[],color=TXT2,lw=1.6,ls='--',label='stop path (side color)'),Line2D([],[],color=TXT2,lw=0.9,ls='--',label='ATR guide'),Line2D([],[],color='#6a4ce2',lw=1.0,ls=':',label='ORB15 high/low'),Line2D([],[],color='#6a4ce2',lw=1.0,label='ORB30 high/low')],fontsize=8,frameon=False,ncol=3)
    ax.text(0.01,0.985,'HOW THIS DAY COUNTS (win = reached T1; loss = entered and never reached T1; a day with no entry is not a trade)',transform=ax.transAxes,fontsize=10,fontweight='bold',color=TXT,va='top',zorder=20)
    for k_,(txt,colr) in enumerate(counts): ax.text(0.01,0.955-0.03*k_,txt,transform=ax.transAxes,fontsize=9.5,color=colr,va='top',zorder=20,bbox=dict(boxstyle='round,pad=0.25',fc='white',ec=colr,lw=0.8))
    fn=f"charts/count{'-struct' if STOPRULE=='structural' else ''}-{t}-{day}.png"; fig.tight_layout(); fig.savefig(fn,facecolor='white'); plt.close(fig); print('wrote',fn); [print('   ',s_) for s_ in summ]
import sys as _s
args=_s.argv[1:]
if args:
    for a in args:
        t,d=a.split(':'); chart(t,d,'October')
else:
    pick=json.load(open('pick15.json'))
    for t in ['SPY','QQQ','IWM']:
        for d in pick[t]['CALL']: chart(t,d,'CALL ran')
        for d in pick[t]['PUT']: chart(t,d,'PUT ran')
        for d in pick[t]['GAP']: chart(t,d,'gap day')
