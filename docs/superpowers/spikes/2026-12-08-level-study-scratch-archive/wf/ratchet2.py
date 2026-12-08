"""Ladder exits scored on the ten-year walk-forward maps. No costs anywhere.
Exits: exit_L1 (current), be_L1_hold, ratchet (reach Lk -> stop to L(k-1), L0 = entry), hold,
scale_equal (book 1/n of the position at each of the n rungs as price passes it, remainder runs the ratchet),
scale_thirds (1/3 at L1, 1/3 at L2, 1/3 at L3, remainder runs the ratchet),
top_rung (book the highest rung reached: the upper bound of any stop rule, not executable in real time).
Every trade also logs mfe_R (best R reached) and max_rung (highest rung touched)."""
import json,sys,numpy as np,pandas as pd
WF='/tmp/claude-0/-home-user/674fad29-d811-528f-8976-b7d04f682c32/scratchpad/wf'; ET='America/New_York'
def tape(t):
    m=json.load(open(f'{WF}/private/{t}-manifest.json'))['months']
    x=pd.concat([pd.read_parquet(f'{WF}/private/{t}-{mo}.parquet',columns=['ts','open','high','low','close']) for mo in sorted(m) if mo>='2016-12'])
    x=x.set_index('ts').tz_convert(ET).sort_index(); return x.between_time('09:30','15:59')
MODES=['exit_L1','be_L1_hold','ratchet','hold','scale_equal','scale_thirds','top_rung']
def run(o,h,l,c,k,entry,stop0,rungs,sg):
    n=len(c); risk=sg*(entry-stop0)
    if risk<=0 or k>=n: return None
    up=(lambda a,b: max(a,b)) if sg==1 else (lambda a,b: min(a,b)); Rof=lambda p: sg*(p-entry)/risk
    L=len(rungs); fr_eq=[1.0/L]*L; fr_th=[1/3]*min(L,3)+[0.0]*max(0,L-3)
    st={m:dict(stop=stop0,alive=True,R=None,reached=0,booked=0.0,rem=1.0) for m in MODES}
    mfe=entry; maxr=0
    for i in range(k,n):
        fav=h[i] if sg==1 else l[i]; mfe=up(mfe,fav)
        hit_stop=lambda s: (l[i]<=s) if sg==1 else (h[i]>=s)
        for m,s in st.items():
            if not s['alive']: continue
            if hit_stop(s['stop']):
                fill=s['stop'] if i==k else (min(s['stop'],o[i]) if sg==1 else max(s['stop'],o[i]))
                s['R']=s['booked']+s['rem']*Rof(fill); s['alive']=False
        # rungs passed this bar
        r0=maxr
        while maxr<L and ((h[i]>=rungs[maxr]) if sg==1 else (l[i]<=rungs[maxr])): maxr+=1
        for m,s in st.items():
            if not s['alive']: continue
            for j in range(s['reached'],maxr):   # rung j (0-based) reached this bar
                if m=='exit_L1' and j==0: s['R']=Rof(rungs[0]); s['alive']=False; break
                if m=='scale_equal': s['booked']+=fr_eq[j]*Rof(rungs[j]); s['rem']-=fr_eq[j]
                if m=='scale_thirds': s['booked']+=fr_th[j]*Rof(rungs[j]); s['rem']-=fr_th[j]
            if not s['alive']: continue
            s['reached']=maxr
            if m in ('scale_equal','scale_thirds') and s['rem']<=1e-9: s['R']=s['booked']; s['alive']=False; continue
            if maxr>0:
                new = entry if maxr==1 else rungs[maxr-2]
                if m in ('ratchet','scale_equal','scale_thirds','top_rung'): s['stop']=up(s['stop'],new)
                elif m=='be_L1_hold': s['stop']=up(s['stop'],entry)
        if not any(s['alive'] for s in st.values()): break
    out={}
    for m,s in st.items():
        if s['alive']: s['R']=s['booked']+s['rem']*Rof(c[-1]); s['exit']='close'
        else: s['exit']='stop_or_booked'
        out[m]=s['R']
    # top_rung: the highest rung reached is booked for the whole position; if none reached, use the ratchet outcome
    out['top_rung']=Rof(rungs[maxr-1]) if maxr>0 else out['ratchet']
    out['mfe_R']=Rof(mfe); out['max_rung']=maxr; out['n_rungs']=L; out['closed_open']=st['ratchet']['exit']=='close'
    return out
rows=[]; TICKS=sys.argv[1:] or ['IWM','QQQ','SPY']
for t in TICKS:
    x=tape(t); days={d:(g.open.values,g.high.values,g.low.values,g.close.values) for d,g in x.groupby(x.index.normalize())}
    for line in open(f'{WF}/ladder-{t}.jsonl'):
        r=json.loads(line)
        if r['trigger'] is None or r['stop'] is None: continue
        d=pd.Timestamp(r['day'],tz=ET)
        if d not in days: continue
        o,h,l,c=days[d]; sg=1 if r['side']=='CALL' else -1; trig,stop=r['trigger'],r['stop']
        beyond=lambda ps: sorted([p for p in ps if sg*(p-trig)>0], reverse=(sg<0))
        ladders={'spaced targets (brief)':beyond([x['price'] for x in r['targets']]),
                 'gate_targets (signal side)':beyond([x['price'] for x in r['gate_targets']]),
                 'spaced targets + ATR guides':beyond(sorted(set([x['price'] for x in r['targets']]+r['guides'])))}
        entries=[]; open_through=sg*(o[0]-trig)>=0; tt=np.where((h>=trig) if sg==1 else (l<=trig))[0]
        if len(tt) and not open_through: entries.append(('A wick entry, structural stop',tt[0],trig,stop))
        c5=[e for e in range(5,len(c)+1,5) if sg*(c[e-1]-trig)>0]
        if c5 and c5[0]<len(c):
            e=c5[0]; w=slice(e-5,e); entries.append(('C confirmed 5m entry, 5m stop',e,o[e],l[w].min() if sg==1 else h[w].max()))
        for ename,k,entry,st0 in entries:
            for lname,rungs in ladders.items():
                if not rungs: continue
                res=run(o,h,l,c,k,entry,st0,rungs,sg)
                if res is None: continue
                rows.append(dict(symbol=t,day=r['day'],year=r['day'][:4],side=r['side'],entry=ename,ladder=lname,atr=r['atr'],**res))
pd.DataFrame(rows).to_csv(f'{WF}/ratchet2-{"-".join(TICKS)}.csv',index=False); print('rows',len(rows))
