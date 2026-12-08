"""Hit rates, visually: one day, two ladders (brief targets; brief targets with ATR guides as rungs). Structural stop, confirmed entry, ratchet. Each rung drawn with the ten-year hit rate for that rung and whether this day hit it."""
import json,sys,numpy as np,pandas as pd,matplotlib
matplotlib.use('Agg'); import matplotlib.pyplot as plt
sys.path.insert(0,'.'); from cleanbars import clean
ET='America/New_York'; MINRISK=0.10
BLUE,ORANGE,GREEN,RED,TXT,TXT2,GRID='#257de0','#f47230','#008a17','#ec4647','#191919','#666666','#e6e6e6'; SIDECOL={'CALL':BLUE,'PUT':ORANGE}
RATES={'brief':[36.1,7.2,1.2,0,0,0],'guides':[47.7,19.5,7.3,2.3,0.6,0.2],'mid':[73.9,36.1,14.6,7.2,2.3,1.2],'sess50':[76.7,51.9,26.8,9.8,3.0,1.0]}
def load(t,day):
    mo=day[:7]; x=pd.read_parquet(f'private/{t}-{mo}.parquet').set_index('ts').tz_convert(ET).sort_index().between_time('09:30','15:59')
    atr={json.loads(l)['day']:json.loads(l)['atr'] for l in open(f'census-{t}.jsonl')}; x=clean(x,atr); z=x[x.index.normalize()==pd.Timestamp(day,tz=ET)]
    r=[json.loads(l) for l in open(f'census-{t}.jsonl') if json.loads(l)['day']==day][0]; return z,r
def entry(o,h,l,c,r,side):
    sd=r['sides'][side]; sg=1 if side=='CALL' else -1; n=len(c); atr=r['atr']; tg,stop=sd['trigger'],sd['stop']
    if tg is None or stop is None: return None
    c5=[e for e in range(5,n+1,5) if sg*(c[e-1]-tg)>0]
    if not c5 or c5[0]>=n: return None
    e=c5[0]; en=o[e]; s5=stop; s5=(min(s5,en-MINRISK*atr) if sg==1 else max(s5,en+MINRISK*atr)); return dict(e=e,en=en,s5=s5,sg=sg,tg=tg,risk=sg*(en-s5))
def walk(o,h,l,c,E,lad):
    e,en,s5,sg=E['e'],E['en'],E['s5'],E['sg']; n=len(c); stp=s5; reached=0; touches=[]; ex=None; path=[(e,s5)]
    for i in range(e,n):
        if (l[i]<=stp) if sg==1 else (h[i]>=stp):
            fill=stp if i==e else (min(stp,o[i]) if sg==1 else max(stp,o[i])); ex=(i,fill,'stop'); break
        while reached<len(lad) and ((h[i]>=lad[reached]) if sg==1 else (l[i]<=lad[reached])):
            reached+=1; touches.append((i,lad[reached-1])); new=en if reached==1 else lad[reached-2]; stp=max(stp,new) if sg==1 else min(stp,new); path.append((i+1,stp))
    if ex is None: ex=(n-1,c[-1],'close')
    return touches,ex,path
MAG='#c2185b'
def fifty(r):
    lv={v['name']:v['price'] for v in r['levels']}; out=[]
    for hi,lo,lab in [('PDH','PDL','prior day'),('PWH','PWL','prior week'),('PMH','PML','prior month')]:
        if hi in lv and lo in lv: out.append((round((lv[hi]+lv[lo])/2,2),f"{lab} 50% = ({hi} {lv[hi]:.2f} + {lo} {lv[lo]:.2f}) / 2"))
    if r.get('pre_high') is not None and r.get('pre_low') is not None: out.append((round((r['pre_high']+r['pre_low'])/2,2),f"premarket 50% = (pre high {r['pre_high']:.2f} + pre low {r['pre_low']:.2f}) / 2"))
    return out
def panel(ax,z,r,side,lad,names,key,title):
    o,h,l,c=z.open.values,z.high.values,z.low.values,z.close.values; n=len(c); atr=r['atr']; col=SIDECOL[side]; E=entry(o,h,l,c,r,side)
    for i in range(n):
        bc=GREEN if c[i]>=o[i] else RED; ax.plot([i,i],[l[i],h[i]],color=bc,lw=0.7,zorder=2); ax.add_patch(plt.Rectangle((i-0.35,min(o[i],c[i])),0.7,max(abs(c[i]-o[i]),0.004),color=bc,lw=0,zorder=3))
    sg=E['sg']; Rof=lambda p: sg*(p-E['en'])/E['risk']
    touches,ex,path=walk(o,h,l,c,E,lad); hit={p for _,p in touches}
    ax.axhline(E['tg'],color=col,lw=2.0); ax.text(n+1,E['tg'],f"trigger {E['tg']:.2f}",color=col,fontsize=8.5,va='center')
    ax.axhline(E['s5'],color=col,ls='-.',lw=1.0); ax.text(n+1,E['s5'],f"structural stop {E['s5']:.2f} = 1 R",color=col,fontsize=8.5,va='center')
    ys=[l.min(),h.max(),E['s5']]
    for k,p in enumerate(lad[:6]):
        ys.append(p); isg='guide' in names.get(round(p,2),''); ism='50%' in names.get(round(p,2),''); ax.axhline(p,color=(TXT2 if (isg or ism) else col),ls=('--' if isg else (':' if ism else '-')),lw=1.3)
        tag=('HIT' if p in hit else 'not hit'); when=next((z.index[i].strftime('%H:%M') for i,q in touches if q==p),'')
        ax.text(n+1,p,f"rung {k+1}: {p:.2f} {names.get(round(p,2),'50% mark')}  |  {tag} {when}  ({Rof(p):+.2f} R)  |  10-year hit rate {RATES[key][k]:.0f}%",color=(GREEN if p in hit else RED),fontsize=9,va='center',fontweight='bold')
    ax.plot([E['e']],[E['en']],marker='^' if sg==1 else 'v',color=col,ms=11,zorder=7,mec='white')
    xs=[];yy=[]
    for j,(i0,s) in enumerate(path):
        i1=path[j+1][0] if j+1<len(path) else ex[0]+1; xs+=[i0,i1]; yy+=[s,s]
    ax.plot(xs,yy,color=col,ls='--',lw=1.5,zorder=5)
    for i,p in touches: ax.plot([i],[p],marker='o',color=GREEN,ms=10,zorder=7,mec='white')
    i,fill,kind=ex; ax.plot([i],[fill],marker='X',color=col,ms=11,zorder=7,mec='white')
    nh=len(touches); ax.set_title(f"{title}   |   {side} entry {z.index[E['e']].strftime('%H:%M')} @ {E['en']:.2f}, stop {E['s5']:.2f}   |   this day: {nh} of {min(len(lad),6)} rungs hit, exit {z.index[i].strftime('%H:%M')} ({kind}) R = {Rof(fill):+.2f}",fontsize=10,loc='left',color=TXT)
    F=fifty(r); ys+= [q for q,_ in F if abs(q-E['en'])<=1.2*atr]
    lo,hi=min(ys)-0.1*atr,max(ys)+0.1*atr; ax.set_ylim(lo,hi); ax.set_xlim(-3,n+150)
    box=['SESSION 50% LEVELS on this map (Pine definition):']
    for q,lab in F:
        beyond=sg*(q-E['tg'])>1e-9; where='' if lo<=q<=hi else ('  (off chart, above)' if q>hi else '  (off chart, below)')
        box.append(f"{lab} = {q:.2f}{where}   {'beyond the trigger: eligible as a rung' if beyond else 'behind the trigger: not a rung for this side'}")
        if lo<=q<=hi:
            ax.axhline(q,color=MAG,ls=(0,(2,2)),lw=1.8,zorder=4); ax.text(2,q,f"{lab} = {q:.2f}",color=MAG,fontsize=9,fontweight='bold',va='bottom',zorder=9,bbox=dict(boxstyle='round,pad=0.15',fc='white',ec='none',alpha=0.85))
    ax.text(0.995,0.03,'\n'.join(box),transform=ax.transAxes,fontsize=8.2,color=MAG,va='bottom',ha='right',zorder=9,bbox=dict(boxstyle='round,pad=0.3',fc='white',ec=MAG,lw=0.8))
    ticks=list(range(0,n,30)); ax.set_xticks(ticks); ax.set_xticklabels([z.index[k].strftime('%H:%M') for k in ticks],color=TXT2,fontsize=8); ax.tick_params(colors=TXT2,length=0); ax.grid(axis='y',color=GRID,lw=0.6,zorder=0); [ax.spines[s].set_visible(False) for s in ax.spines]
for a in sys.argv[1:]:
    t,day,side=a.split(':'); z,r=load(t,day); sd=r['sides'][side]; sg=1 if side=='CALL' else -1; tg=sd['trigger']
    names={}
    for v in r['levels']+r['extra']: names[round(v['price'],2)]=(names.get(round(v['price'],2),'')+'/'+v['name']).strip('/')
    for g in r['guides'].values():
        for p in g: names[round(p,2)]='ATR guide'
    spaced=[v['price'] for v in sd['targets'] if sg*(v['price']-tg)>0]
    guides=[p for g in r['guides'].values() for p in g if sg*(p-tg)>1e-9]; both=sorted(set(spaced+guides),key=lambda p: sg*(p-tg))
    lv={v['name']:v['price'] for v in r['levels']}; s50=[]
    for hi,lo in [('PDH','PDL'),('PWH','PWL'),('PMH','PML')]:
        if hi in lv and lo in lv: q=round((lv[hi]+lv[lo])/2,2); s50.append(q); names[q]=f'{hi[:2]} 50%'
    if r.get('pre_high') is not None and r.get('pre_low') is not None: q=round((r['pre_high']+r['pre_low'])/2,2); s50.append(q); names[q]='premarket 50%'
    mids=sorted(set(spaced+[q for q in s50 if sg*(q-tg)>1e-9]),key=lambda p: sg*(p-tg))
    fig,(a1,a2,a3)=plt.subplots(3,1,figsize=(18,17),dpi=120); fig.patch.set_facecolor('white')
    panel(a1,z,r,side,spaced,names,'brief',f"{t} {day}  LADDER A: brief targets only")
    panel(a2,z,r,side,both,names,'guides',f"{t} {day}  LADDER B: brief targets with ATR guides as rungs")
    panel(a3,z,r,side,mids,names,'sess50',f"{t} {day}  LADDER C: brief targets with the session 50% levels (Pine definition: midpoint of prior day, week, month and premarket ranges)")
    fig.suptitle(f"{t} {day} {side}: HIT RATE = share of trades in which price reached that rung. Green dot = hit. Same entry, same stop, same price; only the rungs differ. Structural stop, ratchet. No costs.",fontsize=11,color=TXT,x=0.01,ha='left')
    fn=f'charts/hitrate-{t}-{day}-{side}.png'; fig.tight_layout(); fig.savefig(fn,facecolor='white'); plt.close(fig); print('wrote',fn)
