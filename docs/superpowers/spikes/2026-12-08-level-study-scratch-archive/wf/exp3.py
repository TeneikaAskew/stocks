"""Day-type filters and let-winners-run exits. Production map (premarket trigger, production stop), confirmed 5m entry, 5m stop floored at 0.10 ATR, clipped bars. Ladders: spaced (brief) and hybrid (nearest first, spaced after). Features known at entry only."""
import json,sys,os,numpy as np,pandas as pd
WF='/tmp/claude-0/-home-user/674fad29-d811-528f-8976-b7d04f682c32/scratchpad/wf'; ET='America/New_York'; MINRISK=float(os.environ.get('MINRISK','0.10')); STOP=os.environ.get('STOP','5m'); MAXATT=int(os.environ.get('MAXATT','1')); CONFIRM=os.environ.get('CONFIRM','trigger'); TAG=os.environ.get('TAG','')
sys.path.insert(0,WF); from cleanbars import clean
def tape(t):
    m=json.load(open(f'{WF}/private/{t}-manifest.json'))['months']
    x=pd.concat([pd.read_parquet(f'{WF}/private/{t}-{mo}.parquet',columns=['ts','open','high','low','close']) for mo in sorted(m) if mo>='2016-12'])
    x=x.set_index('ts').tz_convert(ET).sort_index().between_time('09:30','15:59'); atr={json.loads(l)['day']:json.loads(l)['atr'] for l in open(f'{WF}/census-{t}.jsonl')}; return x if os.environ.get('NOCLEAN') else clean(x,atr)
MODES=['exit_L1','be_L1_hold','ratchet','hold','be_L1_trail100','be_L1_trail050','trail100_from_entry','be_L2_hold','ratchet_lag2','be_L1_exit_1530','ratchet_recross','ratchet_noon','ratchet_recross_noon']
def sim(o,h,l,c,k,entry,stop0,rungs,sg,atr,trig=None):
    n=len(c); risk=sg*(entry-stop0); up=(lambda a,b: max(a,b)) if sg==1 else (lambda a,b: min(a,b)); Rof=lambda p: sg*(p-entry)/risk
    st={m:dict(stop=stop0,alive=True,R=None) for m in MODES}; reached=0; ext=entry; L=len(rungs); E1530=360
    for i in range(k,n):
        for m,s in st.items():
            if not s['alive']: continue
            if m=='be_L1_exit_1530' and i>=E1530: s['R']=Rof(o[i]); s['alive']=False; continue
            # failed-setup exits, only while no rung has been reached
            if m in ('ratchet_noon','ratchet_recross_noon') and reached==0 and i>=150: s['R']=Rof(o[i]); s['alive']=False; s['bar']=i; continue
            if m in ('ratchet_recross','ratchet_recross_noon') and reached==0 and trig is not None and i>k and (i%5==0) and sg*(c[i-1]-trig)<0: s['R']=Rof(o[i]); s['alive']=False; s['bar']=i; continue
            if (l[i]<=s['stop']) if sg==1 else (h[i]>=s['stop']):
                fill=s['stop'] if i==k else (min(s['stop'],o[i]) if sg==1 else max(s['stop'],o[i])); s['R']=Rof(fill); s['alive']=False; s['bar']=i
        r0=reached
        while reached<L and ((h[i]>=rungs[reached]) if sg==1 else (l[i]<=rungs[reached])): reached+=1
        if st['exit_L1']['alive'] and reached>=1: st['exit_L1']['R']=Rof(rungs[0]); st['exit_L1']['alive']=False
        ext=up(ext,h[i] if sg==1 else l[i])
        for m,s in st.items():
            if not s['alive']: continue
            if m in ('be_L1_hold','be_L1_exit_1530') and reached>=1: s['stop']=up(s['stop'],entry)
            elif m in ('ratchet','ratchet_recross','ratchet_noon','ratchet_recross_noon') and reached>=1: s['stop']=up(s['stop'],entry if reached==1 else rungs[reached-2])
            elif m=='ratchet_lag2' and reached>=2: s['stop']=up(s['stop'],entry if reached==2 else rungs[reached-3])
            elif m=='be_L2_hold' and reached>=2: s['stop']=up(s['stop'],entry)
            elif m=='be_L1_trail100' and reached>=1: s['stop']=up(s['stop'],up(entry,ext-sg*1.0*atr))
            elif m=='be_L1_trail050' and reached>=1: s['stop']=up(s['stop'],up(entry,ext-sg*0.5*atr))
            elif m=='trail100_from_entry': s['stop']=up(s['stop'],ext-sg*1.0*atr)
        if not any(s['alive'] for s in st.values()): break
    out={m:(s['R'] if s['R'] is not None else Rof(c[-1])) for m,s in st.items()}; out['max_rung']=reached; out['mfe_R']=Rof(ext); out['exit_bar']=st['ratchet'].get('bar',n-1); out['top_rung_R']=(Rof(rungs[reached-1]) if reached>0 else -1.0); out['exit_T1_or_loss']=(Rof(rungs[0]) if reached>0 else -1.0); return out
rows=[]; TICKS=sys.argv[1:] or ['IWM','QQQ','SPY']
for t in TICKS:
    x=tape(t); days={d:(g.open.values,g.high.values,g.low.values,g.close.values) for d,g in x.groupby(x.index.normalize())}
    for line in open(f'{WF}/census-{t}.jsonl'):
        r=json.loads(line); d=pd.Timestamp(r['day'],tz=ET)
        if d not in days: continue
        o,h,l,c=days[d]; n=len(c); atr=r['atr']
        full=set()
        for v in r['levels']+r['extra']: full.add(round(v['price'],2))
        for g in r['guides'].values():
            for p in g: full.add(round(p,2))
        trig={s:r['sides'][s]['trigger'] for s in ['CALL','PUT']}
        if trig['CALL'] is None or trig['PUT'] is None: continue
        pm_range=(trig['CALL']-trig['PUT'])/atr
        # first print minute per side (open-through counts as minute 0)
        first={}
        for s,sg in [('CALL',1),('PUT',-1)]:
            tt=np.where((h>=trig[s]) if sg==1 else (l<=trig[s]))[0]; first[s]=int(tt[0]) if len(tt) else None
        entries=[]
        for side,sg in [('CALL',1),('PUT',-1)]:
            sd=r['sides'][side]; tg,stop=sd['trigger'],sd['stop']
            if stop is None: continue
            spaced=[v['price'] for v in sd['targets'] if sg*(v['price']-tg)>0]; beyond=sorted([p for p in full if sg*(p-tg)>1e-9],key=lambda p: sg*(p-tg))
            conf=tg
            if CONFIRM=='nearest' and beyond: conf=beyond[0]; spaced=[p for p in spaced if sg*(p-conf)>1e-9]
            c5=[e for e in range(5,n+1,5) if sg*(c[e-1]-conf)>0]
            hybrid=([beyond[0]]+[p for p in spaced if sg*(p-beyond[0])>1e-9]) if beyond else spaced
            opp='PUT' if side=='CALL' else 'CALL'
            after=-1; att=0
            while att<MAXATT:
                cand=[e for e in c5 if e>after and e<n]
                if not cand: break
                e=cand[0]; en=o[e]; w=slice(e-5,e); s5=l[w].min() if sg==1 else h[w].max()
                if STOP=='structural': s5=stop
                elif STOP=='wider': s5=(min(s5,stop) if sg==1 else max(s5,stop))   # the further of the 5m stop and the structural stop
                s5=(min(s5,en-MINRISK*atr) if sg==1 else max(s5,en+MINRISK*atr))
                if sg*(en-s5)<=0: break
                opp_before=first[opp] is not None and first[opp]<e
                rng=(h[:e].max()-l[:e].min())/atr if e>0 else 0.0
                att+=1; entries.append((side,sg,e,en,s5,spaced,hybrid,opp_before,rng,att))
                # re-entry only after a losing ratchet exit, from the next 5m close beyond the trigger after that exit
                res0=sim(o,h,l,c,e,en,s5,spaced or hybrid,sg,atr,tg)
                if res0['ratchet']>=0: break
                after=res0['exit_bar']
        entries.sort(key=lambda z:z[2])
        for j,(side,sg,e,en,s5,spaced,hybrid,opp_before,rng,att) in enumerate(entries):
            base=dict(symbol=t,day=r['day'],year=int(r['day'][:4]),side=side,entry_min=e,risk_atr=sg*(en-s5)/atr,opp_printed_before=opp_before,range_so_far_atr=rng,pm_range_atr=pm_range,first_entry_of_day=(j==0),n_spaced=len(spaced),attempt=att,stop_rule=STOP,confirm=CONFIRM)
            guides_beyond=sorted([p for g_ in r['guides'].values() for p in g_ if sg*(p-tg)>1e-9],key=lambda p: sg*(p-tg))
            sp_guides=sorted(set(spaced+guides_beyond),key=lambda p: sg*(p-tg))
            mids=[]; prev=tg
            for p in spaced: mids+=[round((prev+p)/2,2),p]; prev=p
            guides_only=guides_beyond
            # session 50% levels as in the Pine script: midpoint of each session's high/low (prior day, week, month, premarket)
            lv={v['name']:v['price'] for v in r['levels']}
            sess50=[]
            for hi,lo in [('PDH','PDL'),('PWH','PWL'),('PMH','PML')]:
                if hi in lv and lo in lv: sess50.append(round((lv[hi]+lv[lo])/2,2))
            if r.get('pre_high') is not None and r.get('pre_low') is not None: sess50.append(round((r['pre_high']+r['pre_low'])/2,2))
            sess50=[p for p in sess50 if sg*(p-tg)>1e-9]; sp_sess50=sorted(set(spaced+sess50),key=lambda p: sg*(p-tg))
            for lname,lad in [('spaced',spaced),('hybrid',hybrid),('spaced+guides',sp_guides),('spaced+mid',mids),('guides_only',guides_only),('spaced+sess50',sp_sess50),('spaced+guides+sess50',sorted(set(sp_guides+sess50),key=lambda p: sg*(p-tg)))]:
                if not lad: continue
                res=sim(o,h,l,c,e,en,s5,lad,sg,atr,tg); rows.append({**base,'ladder':lname,**res})
pd.DataFrame(rows).to_csv(f'{WF}/exp3{TAG}-{"-".join(TICKS)}.csv',index=False); print(TICKS,'rows',len(rows))
