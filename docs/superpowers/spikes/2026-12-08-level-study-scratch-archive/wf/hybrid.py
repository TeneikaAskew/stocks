"""Hybrid ladder: first rung = nearest unbroken level beyond the production trigger from the full set; later rungs = the production spaced targets (those beyond the first rung). Production trigger and stop. Ratchet and the other exits. No costs."""
import json,sys,numpy as np,pandas as pd
WF='/tmp/claude-0/-home-user/674fad29-d811-528f-8976-b7d04f682c32/scratchpad/wf'; ET='America/New_York'
src=open(f'{WF}/ratchet2.py').read(); ns={}; exec(src.split('rows=[]; TICKS')[0],ns); run=ns['run']
import os; sys.path.insert(0,WF); from cleanbars import clean
MINRISK=float(os.environ.get('MINRISK','0'))
def tape(t):
    m=json.load(open(f'{WF}/private/{t}-manifest.json'))['months']
    x=pd.concat([pd.read_parquet(f'{WF}/private/{t}-{mo}.parquet',columns=['ts','open','high','low','close']) for mo in sorted(m) if mo>='2016-12'])
    x=x.set_index('ts').tz_convert(ET).sort_index().between_time('09:30','15:59')
    if os.environ.get('CLEAN'):
        atr={json.loads(l)['day']:json.loads(l)['atr'] for l in open(f'{WF}/census-{t}.jsonl')}; x=clean(x,atr); print(t,'clipped wicks',x.attrs['clipped'],flush=True)
    return x
rows=[]; TICKS=sys.argv[1:] or ['IWM','QQQ','SPY']
for t in TICKS:
    x=tape(t); days={d:(g.open.values,g.high.values,g.low.values,g.close.values) for d,g in x.groupby(x.index.normalize())}
    for line in open(f'{WF}/census-{t}.jsonl'):
        r=json.loads(line); d=pd.Timestamp(r['day'],tz=ET)
        if d not in days: continue
        o,h,l,c=days[d]; atr=r['atr']
        full=set()
        for v in r['levels']: full.add(round(v['price'],2))
        for v in r['extra']: full.add(round(v['price'],2))
        for g in r['guides'].values():
            for p in g: full.add(round(p,2))
        for side,sd in r['sides'].items():
            trig,stop=sd['trigger'],sd['stop']
            if trig is None or stop is None: continue
            sg=1 if side=='CALL' else -1
            beyond=sorted([p for p in full if sg*(p-trig)>1e-9],key=lambda p: sg*(p-trig))
            if not beyond: continue
            first=beyond[0]; spaced=[v['price'] for v in sd['targets'] if sg*(v['price']-first)>1e-9]
            ladders={'hybrid: nearest first, then spaced':[first]+spaced,'spaced only (P0)':[v['price'] for v in sd['targets'] if sg*(v['price']-trig)>0],'nearest + unspaced structural (gate)':[first]+[v['price'] for v in sd['gate_targets'] if sg*(v['price']-first)>1e-9]}
            open_through=sg*(o[0]-trig)>=0; tt=np.where((h>=trig) if sg==1 else (l<=trig))[0]
            if not len(tt): continue
            ents=[]
            if not open_through: ents.append(('A wick',tt[0],trig,(min(stop,trig-MINRISK*atr) if sg==1 else max(stop,trig+MINRISK*atr))))
            c5=[e for e in range(5,len(c)+1,5) if sg*(c[e-1]-trig)>0]
            if c5 and c5[0]<len(c):
                e=c5[0]; w=slice(e-5,e); s5=l[w].min() if sg==1 else h[w].max(); s5=(min(s5,o[e]-MINRISK*atr) if sg==1 else max(s5,o[e]+MINRISK*atr)); ents.append(('C confirmed',e,o[e],s5))
            for ename,k,entry,st0 in ents:
                for lname,lad in ladders.items():
                    if not lad: continue
                    res=run(o,h,l,c,k,entry,st0,lad,sg)
                    if res is None: continue
                    th=np.where((h[k:]>=lad[0]) if sg==1 else (l[k:]<=lad[0]))[0]; ts_=np.where((l[k:]<=st0) if sg==1 else (h[k:]>=st0))[0]
                    rows.append(dict(symbol=t,day=r['day'],year=r['day'][:4],side=side,entry=ename,ladder=lname,n_rungs=len(lad),risk_atr=sg*(entry-st0)/atr,t1_dist_atr=sg*(lad[0]-trig)/atr,t1_reach=bool(len(th) and (not len(ts_) or th[0]<ts_[0])),**{m:res[m] for m in ['exit_L1','be_L1_hold','ratchet','scale_thirds','hold','top_rung','max_rung']}))
pd.DataFrame(rows).to_csv(f'{WF}/hybrid{os.environ.get("CLEAN","") and "-clean"}{os.environ.get("MINRISK","") and "-min"+os.environ["MINRISK"]}-{"-".join(TICKS)}.csv',index=False); print(TICKS,'rows',len(rows))
