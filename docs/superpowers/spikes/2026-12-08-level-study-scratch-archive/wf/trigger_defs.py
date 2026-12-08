"""Trigger and T1 definition experiment on the 09:25 census. All variants use only 09:25 information. No costs.
P0 production trigger (premarket extreme), production stop, spaced ladder.
P1 production trigger and stop, full nearest-first ladder (structure + opens + current period + guides), no spacing.
N1 nearest level beyond the 09:25 reference from the full set (broken levels included); stop = nearest level on the other side; full ladder.
N2 as N1 with a 0.10 ATR minimum distance for trigger and stop.
N3 as N1 restricted to prior structure (H/L/C) for trigger and stop; full ladder."""
import json,sys,numpy as np,pandas as pd
WF='/tmp/claude-0/-home-user/674fad29-d811-528f-8976-b7d04f682c32/scratchpad/wf'; ET='America/New_York'; TOL=0.03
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
STRUCT=lambda nm: nm[:1]=='P' and nm[-1] in 'HLC' and not nm.startswith('PMK')
rows=[]; TICKS=sys.argv[1:] or ['IWM','QQQ','SPY']
for t in TICKS:
    x=tape(t); days={d:(g.open.values,g.high.values,g.low.values,g.close.values) for d,g in x.groupby(x.index.normalize())}
    for line in open(f'{WF}/census-{t}.jsonl'):
        r=json.loads(line); d=pd.Timestamp(r['day'],tz=ET)
        if d not in days or r['reference'] is None: continue
        o,h,l,c=days[d]; atr=r['atr']; ref=r['reference']
        # full level set, deduped by cent, with a family and a structural flag
        full={}
        def add(p,name,fam):
            k=round(p,2); e=full.setdefault(k,dict(price=k,names=set(),fams=set())); e['names'].add(name); e['fams'].add(fam)
        for v in r['levels']: add(v['price'],v['name'],v['family'])
        for v in r['extra']: add(v['price'],v['name'],v['family'])
        for k_,g in r['guides'].items():
            for p in g: add(p,'guide','atr_guide')
        allv=sorted(full.values(),key=lambda e:e['price'])
        for side in ['CALL','PUT']:
            sg=1 if side=='CALL' else -1; sd=r['sides'][side]
            beyond=lambda p0,pred=lambda e:True,mind=0.0: sorted([e for e in allv if sg*(e['price']-p0)>mind*atr+1e-9 and pred(e)],key=lambda e: sg*(e['price']-p0))
            behind=lambda p0,pred=lambda e:True,mind=0.0: sorted([e for e in allv if sg*(p0-e['price'])>mind*atr+1e-9 and pred(e)],key=lambda e: sg*(p0-e['price']))
            isstruct=lambda e: any(STRUCT(nm) for nm in e['names'])
            variants={}
            if sd['trigger'] is not None and sd['stop'] is not None:
                ptrig,pstop=sd['trigger'],sd['stop']
                variants['P0 production']=(ptrig,pstop,[v['price'] for v in sd['targets'] if sg*(v['price']-ptrig)>0],'production')
                variants['P1 prod trigger, full ladder']=(ptrig,pstop,[e['price'] for e in beyond(ptrig)],'production')
            for name,pred,mind in [('N1 nearest any',lambda e:True,0.0),('N2 nearest any >=0.10 ATR',lambda e:True,0.10),('N3 nearest structural',isstruct,0.0)]:
                tb=beyond(ref,pred,mind); sb=behind(ref,pred,mind)
                if tb and sb:
                    trig=tb[0]['price']; stop=sb[0]['price']; variants[name]=(trig,stop,[e['price'] for e in beyond(trig)],'|'.join(sorted(tb[0]['names'])))
            for vname,(trig,stop,ladder,tname) in variants.items():
                base=dict(symbol=t,day=r['day'],year=r['day'][:4],side=side,variant=vname,trigger=trig,stop=stop,trig_name=tname,trig_dist_ref_atr=sg*(trig-ref)/atr,stop_dist_atr=sg*(trig-stop)/atr,n_rungs=len(ladder),t1_dist_atr=(sg*(ladder[0]-trig)/atr if ladder else np.nan),has_trigger=True)
                open_through=sg*(o[0]-trig)>=0; tt=np.where((h>=trig) if sg==1 else (l<=trig))[0]
                base['printed']=bool(len(tt)); base['open_through']=bool(open_through); base['print_min']=(int(tt[0]) if len(tt) else None)
                if not len(tt) or not ladder: rows.append(base); continue
                ents=[]
                if not open_through and sg*(trig-stop)>0: ents.append(('A wick',tt[0],trig,(min(stop,trig-MINRISK*atr) if sg==1 else max(stop,trig+MINRISK*atr))))
                c5=[e for e in range(5,len(c)+1,5) if sg*(c[e-1]-trig)>0]
                if c5 and c5[0]<len(c):
                    e=c5[0]; w=slice(e-5,e); s5=l[w].min() if sg==1 else h[w].max()
                    s5=(min(s5,o[e]-MINRISK*atr) if sg==1 else max(s5,o[e]+MINRISK*atr))
                    if sg*(o[e]-s5)>0: ents.append(('C confirmed',e,o[e],s5))
                any_entry=False
                for ename,k,entry,st0 in ents:
                    res=run(o,h,l,c,k,entry,st0,ladder,sg)
                    if res is None: continue
                    any_entry=True
                    # touch-tolerance sensitivity on the first rung only
                    t1=ladder[0]; tol=t1-sg*TOL*atr; th=np.where((h[k:]>=tol) if sg==1 else (l[k:]<=tol))[0]; ts_=np.where((l[k:]<=st0) if sg==1 else (h[k:]>=st0))[0]; thx=np.where((h[k:]>=t1) if sg==1 else (l[k:]<=t1))[0]
                    rows.append({**base,'entry':ename,'entry_min':int(k),'risk_atr':sg*(entry-st0)/atr,**{m:res[m] for m in ['exit_L1','be_L1_hold','ratchet','scale_thirds','hold','top_rung','mfe_R','max_rung']},'t1_reach_tol':bool(len(th) and (not len(ts_) or th[0]<ts_[0])),'t1_reach':bool(len(thx) and (not len(ts_) or thx[0]<ts_[0])),'t1_stop_first':bool(len(ts_) and (not len(thx) or ts_[0]<=thx[0]))})
                if not any_entry: rows.append(base)
D=pd.DataFrame(rows); D.to_csv(f'{WF}/trigdefs{os.environ.get("CLEAN","") and "-clean"}{os.environ.get("MINRISK","") and "-min"+os.environ["MINRISK"]}-{"-".join(TICKS)}.csv',index=False); print(TICKS,'rows',len(D))
