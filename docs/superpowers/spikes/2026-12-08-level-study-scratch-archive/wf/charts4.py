"""Raw vs clipped: for each entry whose final-rule outcome changes when bad-print wicks are clipped, two panels on the same day: vendor bars as stored (top) and clipped bars (bottom), the final-rule trade drawn on each. Bars whose high or low the clip changed are marked."""
import json,sys,numpy as np,pandas as pd,matplotlib
matplotlib.use('Agg'); import matplotlib.pyplot as plt
sys.path.insert(0,'.'); from cleanbars import clean
ET='America/New_York'; MINRISK=0.10
BLUE,ORANGE,GREEN,RED,TXT,TXT2,GRID,MAG='#257de0','#f47230','#008a17','#ec4647','#191919','#666666','#e6e6e6','#c2185b'; SIDECOL={'CALL':BLUE,'PUT':ORANGE}
def load(t,day):
    mo=day[:7]; x=pd.read_parquet(f'private/{t}-{mo}.parquet').set_index('ts').tz_convert(ET).sort_index().between_time('09:30','15:59')
    atr={json.loads(l)['day']:json.loads(l)['atr'] for l in open(f'census-{t}.jsonl')}
    raw=x[x.index.normalize()==pd.Timestamp(day,tz=ET)]; cl=clean(x,atr); cl=cl[cl.index.normalize()==pd.Timestamp(day,tz=ET)]
    r=[json.loads(l) for l in open(f'census-{t}.jsonl') if json.loads(l)['day']==day][0]
    return raw,cl,r
def trade(o,h,l,c,r,side):
    sd=r['sides'][side]; sg=1 if side=='CALL' else -1; n=len(c); atr=r['atr']
    tg,stop=sd['trigger'],sd['stop']
    if tg is None or stop is None: return None
    spaced=[v['price'] for v in sd['targets'] if sg*(v['price']-tg)>0]
    full=set([round(v['price'],2) for v in r['levels']+r['extra']]+[round(p,2) for g in r['guides'].values() for p in g]); beyond=sorted([p for p in full if sg*(p-tg)>1e-9],key=lambda p: sg*(p-tg))
    lad=spaced if spaced else beyond[:1]
    c5=[e for e in range(5,n+1,5) if sg*(c[e-1]-tg)>0]
    if not c5 or c5[0]>=n: return dict(status='no confirmed close',tg=tg,stop=stop,lad=lad)
    e=c5[0]; en=o[e]; w=slice(e-5,e); s5=l[w].min() if sg==1 else h[w].max(); s5=(min(s5,en-MINRISK*atr) if sg==1 else max(s5,en+MINRISK*atr)); risk=sg*(en-s5)
    stp=s5; reached=0; path=[(e,s5)]; touches=[]; ex=None
    for i in range(e,n):
        if (l[i]<=stp) if sg==1 else (h[i]>=stp):
            fill=stp if i==e else (min(stp,o[i]) if sg==1 else max(stp,o[i])); ex=(i,fill,sg*(fill-en)/risk,'stop'); break
        while reached<len(lad) and ((h[i]>=lad[reached]) if sg==1 else (l[i]<=lad[reached])):
            reached+=1; touches.append((i,lad[reached-1],sg*(lad[reached-1]-en)/risk)); new=en if reached==1 else lad[reached-2]; stp=max(stp,new) if sg==1 else min(stp,new); path.append((i+1,stp))
    if ex is None: ex=(n-1,c[-1],sg*(c[-1]-en)/risk,'close')
    return dict(status='entered',tg=tg,stop=stop,lad=lad,e=e,en=en,s5=s5,risk=risk,path=path,touches=touches,ex=ex,sg=sg)
def panel(ax,z,r,side,title,flag_idx):
    o,h,l,c=z.open.values,z.high.values,z.low.values,z.close.values; n=len(c); atr=r['atr']; col=SIDECOL[side]
    for i in range(n):
        bc=GREEN if c[i]>=o[i] else RED; ax.plot([i,i],[l[i],h[i]],color=bc,lw=0.7,zorder=2); ax.add_patch(plt.Rectangle((i-0.35,min(o[i],c[i])),0.7,max(abs(c[i]-o[i]),0.004),color=bc,lw=0,zorder=3))
    for i in flag_idx: ax.axvspan(i-0.6,i+0.6,color=MAG,alpha=0.18,zorder=1); ax.text(i,h[i],'bad print',color=MAG,fontsize=8,ha='center',va='bottom',zorder=9)
    T=trade(o,h,l,c,r,side); ys=[l.min(),h.max()]
    if T is None: ax.set_title(title+f'  {side}: no trigger',fontsize=9.5,loc='left',color=TXT); return
    ax.axhline(T['tg'],color=col,lw=2.0); ax.text(n+1,T['tg'],f"{side} trigger {T['tg']:.2f}",color=col,fontsize=8,va='center')
    for k,p in enumerate(T['lad'][:3]): ax.axhline(p,color=col,lw=1.1); ax.text(n+1,p,f"T{k+1} {p:.2f}",color=col,fontsize=8,va='center'); ys.append(p)
    ys.append(T['stop']); ax.axhline(T['stop'],color=col,ls='-.',lw=1.0); ax.text(n+1,T['stop'],f"brief stop {T['stop']:.2f}",color=col,fontsize=8,va='center')
    if T['status']!='entered': ax.set_title(title+f'  {side}: trigger never confirmed by a 5m close',fontsize=9.5,loc='left',color=TXT)
    else:
        e,en,s5,sg=T['e'],T['en'],T['s5'],T['sg']; ax.plot([e],[en],marker='^' if sg==1 else 'v',color=col,ms=11,zorder=7,mec='white'); ys.append(s5)
        xs=[];yy=[]
        for j,(i0,s) in enumerate(T['path']):
            i1=T['path'][j+1][0] if j+1<len(T['path']) else T['ex'][0]+1; xs+=[i0,i1]; yy+=[s,s]
        ax.plot(xs,yy,color=col,ls='--',lw=1.6,zorder=5)
        for i,p,R in T['touches']: ax.plot([i],[p],marker='o',color=col,ms=8,zorder=7,mec='white')
        i,fill,R,kind=T['ex']; ax.plot([i],[fill],marker='X',color=col,ms=11,zorder=7,mec='white')
        ax.set_title(title+f"  {side}: entry {z.index[e].strftime('%H:%M')} @ {en:.2f}, stop {s5:.2f}, rungs reached {len(T['touches'])}, exit {z.index[i].strftime('%H:%M')} ({kind}) R = {R:+.2f}",fontsize=9.5,loc='left',color=TXT)
    lo,hi=min(ys)-0.08*atr,max(ys)+0.08*atr; ax.set_ylim(lo,hi); ax.set_xlim(-3,n+60)
    ticks=list(range(0,n,30)); ax.set_xticks(ticks); ax.set_xticklabels([z.index[i].strftime('%H:%M') for i in ticks],color=TXT2,fontsize=8); ax.tick_params(colors=TXT2,length=0); ax.grid(axis='y',color=GRID,lw=0.6,zorder=0); [ax.spines[s].set_visible(False) for s in ax.spines]
    return T
for a in sys.argv[1:]:
    t,day,side=a.split(':'); raw,cl,r=load(t,day)
    flag=[i for i in range(len(raw)) if abs(raw.high.values[i]-cl.high.values[i])>1e-9 or abs(raw.low.values[i]-cl.low.values[i])>1e-9]
    fig,(a1,a2)=plt.subplots(2,1,figsize=(17,12),dpi=120,sharex=False); fig.patch.set_facecolor('white')
    T1=panel(a1,raw,r,side,f'{t} {day}  VENDOR BARS AS STORED (what production reads today)',flag); T2=panel(a2,cl,r,side,f'{t} {day}  CLIPPED BARS (bad-print wicks removed; what the spec approximates)',flag)
    fig.suptitle(f"{t} {day} {side}: {len(flag)} bar(s) changed by the clip at {', '.join(raw.index[i].strftime('%H:%M') for i in flag)}. Final rule on both. No costs.",fontsize=11,color=TXT,x=0.01,ha='left')
    fn=f'charts/badprint-{t}-{day}-{side}.png'; fig.tight_layout(); fig.savefig(fn,facecolor='white'); plt.close(fig); print('wrote',fn,'| raw',T1 and T1.get('ex',(None,None,None))[2],'| clipped',T2 and T2.get('ex',(None,None,None))[2])
