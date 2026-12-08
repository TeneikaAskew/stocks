"""Two tests of the prior-month 50% cluster. Test 1: inside the final rule (structural stop, confirmed entry, day-type filter, ratchet): trades with a PM 50% cluster between the trigger and T1, known at entry, vs trades without; and whether reaching it leads on to T1. Test 2: the cluster as a standalone entry: touch in the direction of arrival, stop at the level price came from, target the next level ahead, else mark at the close; same mechanics on every other 2+ level cluster as the control. Clipped bars, no costs."""
import json,sys,os,numpy as np,pandas as pd
WF='/tmp/claude-0/-home-user/674fad29-d811-528f-8976-b7d04f682c32/scratchpad/wf'; ET='America/New_York'
sys.path.insert(0,WF); from cleanbars import clean
SEP=0.10; t=sys.argv[1]; FILL=os.environ.get('FILL','touch')
m=json.load(open(f'{WF}/private/{t}-manifest.json'))['months']
x=pd.concat([pd.read_parquet(f'{WF}/private/{t}-{mo}.parquet',columns=['ts','open','high','low','close']) for mo in sorted(m) if mo>='2016-12']).set_index('ts').tz_convert(ET).sort_index().between_time('09:30','15:59')
atrmap={json.loads(l)['day']:json.loads(l)['atr'] for l in open(f'{WF}/census-{t}.jsonl')}; x=clean(x,atrmap)
days={d:(g.open.values,g.high.values,g.low.values,g.close.values,g.index) for d,g in x.groupby(x.index.normalize())}
# final-rule trades (test 1 base)
E=pd.read_csv(f'{WF}/exp3-struct2-{t}.csv'); E=E[E.ladder=='spaced']; E=E[(~E.opp_printed_before)&(E.entry_min<=120)&~((E.entry_min>60)&(E.range_so_far_atr<0.5))]
trades={(r.day,r.side):r for r in E.itertuples()}
def levelset(r):
    lv={}
    for v in r['levels']+r['extra']:
        if v['name'] in ('parent_bar_high','parent_bar_low'): continue
        lv.setdefault(round(v['price'],2),set()).add(v['name'])
    for g in r['guides'].values():
        for p in g: lv.setdefault(round(p,2),set()).add('ATR guide')
    _lv={v['name']:v['price'] for v in r['levels']}
    for hi,lo,lab in [('PDH','PDL','PD 50%'),('PWH','PWL','PW 50%'),('PMH','PML','PM 50%')]:
        if hi in _lv and lo in _lv: lv.setdefault(round((_lv[hi]+_lv[lo])/2,2),set()).add(lab)
    if r.get('pre_high') is not None and r.get('pre_low') is not None: lv.setdefault(round((r['pre_high']+r['pre_low'])/2,2),set()).add('premarket 50%')
    atr=r['atr']; merged=[]
    for p in sorted(lv):
        if merged and p-merged[-1][0]<SEP*atr: merged[-1][1]|=lv[p]
        else: merged.append([p,set(lv[p])])
    return merged
t1rows=[]; t2rows=[]
for line in open(f'{WF}/census-{t}.jsonl'):
    r=json.loads(line); d=pd.Timestamp(r['day'],tz=ET)
    if d not in days: continue
    o,h,l,c,idx=days[d]; n=len(c); atr=r['atr']; clusters=levelset(r)
    P=np.array([p for p,_ in clusters]); NM=[nm for _,nm in clusters]
    isPM=np.array([('PM 50%' in nm and len(nm)>=2) for nm in NM]); isMulti=np.array([len(nm)>=2 for nm in NM])
    # ---- test 1: final-rule trades
    for side,sg in [('CALL',1),('PUT',-1)]:
        tr=trades.get((r['day'],side))
        if tr is None: continue
        sd=r['sides'][side]; tg=sd['trigger']; spaced=[v['price'] for v in sd['targets'] if sg*(v['price']-tg)>0]
        if not spaced: continue
        T1=spaced[0]; e=int(tr.entry_min); en=o[e]
        between=[(p,nm) for p,nm,pm in zip(P,NM,isPM) if pm and sg*(p-tg)>1e-9 and sg*(T1-p)>1e-9]
        anyc=[(p,nm) for p,nm,mu in zip(P,NM,isMulti) if mu and sg*(p-tg)>1e-9 and sg*(T1-p)>1e-9 and 'PM 50%' not in nm]
        def reached(p):
            k=np.where((h[e:]>=p) if sg==1 else (l[e:]<=p))[0]; return (int(k[0])+e) if len(k) else None
        t1rows.append(dict(symbol=t,day=r['day'],year=int(r['day'][:4]),side=side,T1_reached=tr.max_rung>=1,ratchet=tr.ratchet,has_pm50_between=bool(between),pm50_reached=(reached(between[0][0]) is not None) if between else None,pm50_beyond_entry=(sg*(between[0][0]-en)>0) if between else None,has_other_cluster_between=bool(anyc),other_reached=(reached(anyc[0][0]) is not None) if anyc else None))
    # ---- test 2: standalone entries at cluster touches, in the direction of arrival
    seq=[]; last=None
    for i in range(n):
        hit=np.where((h[i]>=P)&(l[i]<=P))[0]
        if not len(hit): continue
        order=sorted(hit,key=lambda k: abs(P[k]-o[i])) if last is None else sorted(hit,key=lambda k: abs(P[k]-P[last]))
        for k in order:
            if k!=last: seq.append((i,k)); last=k
    busy_until=-1
    for j in range(1,len(seq)):
        i0,k0=seq[j-1]; i1,k1=seq[j]
        if i1<=busy_until: continue
        kind='PM50 cluster' if isPM[k1] else ('other cluster' if isMulti[k1] else None)
        if kind is None: continue
        sg=int(np.sign(P[k1]-P[k0]))
        if sg==0: continue
        entry=P[k1]; stop=P[k0]; ahead=[q for q in P if sg*(q-entry)>1e-9]
        if not ahead: continue
        target=min(ahead,key=lambda q: sg*(q-entry)); R=None; ex=None
        if FILL=='nextopen':
            if i1+1>=n: continue
            entry=o[i1+1]
            if sg*(entry-stop)<=0 or sg*(target-entry)<=0: continue
        back=abs(entry-stop)
        for i in range(i1+1,n):
            if (l[i]<=stop) if sg==1 else (h[i]>=stop): R=-1.0; ex=(i,'stop'); break
            if (h[i]>=target) if sg==1 else (l[i]<=target): R=sg*(target-entry)/back; ex=(i,'target'); break
        if R is None: R=sg*(c[-1]-entry)/back; ex=(n-1,'close')
        busy_until=ex[0]
        t2rows.append(dict(symbol=t,day=r['day'],year=int(r['day'][:4]),kind=kind,level='/'.join(sorted(NM[k1])),time=idx[i1].strftime('%H:%M'),dir='up' if sg==1 else 'down',back_atr=back/atr,ahead_atr=abs(target-entry)/atr,outcome=ex[1],R=R,null_win=back/(back+abs(target-entry))))
pd.DataFrame(t1rows).to_csv(f'{WF}/pm50-t1-{t}.csv',index=False); pd.DataFrame(t2rows).to_csv(f'{WF}/pm50-t2{"-nextopen" if FILL=="nextopen" else ""}-{t}.csv',index=False); print(t,'test1',len(t1rows),'test2',len(t2rows))
