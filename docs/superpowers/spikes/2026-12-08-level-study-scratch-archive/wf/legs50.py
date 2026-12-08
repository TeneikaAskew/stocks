"""Trader's accounting: level-to-level legs. Every level on the 09:25 map (prior structure, opens, current period, premarket, gap, in-window ATR guides) plus ORB15 and ORB30 highs/lows from the minute they form. A leg runs from one distinct level touch to the next distinct level touch. Continuation (next level in the same direction) = win for a trader positioned at the first level; reversal (back to a level behind) = loss. R = distance covered / distance back to the previous level (stop one level back). Clipped bars."""
import json,sys,numpy as np,pandas as pd
WF='/tmp/claude-0/-home-user/674fad29-d811-528f-8976-b7d04f682c32/scratchpad/wf'; ET='America/New_York'
sys.path.insert(0,WF); from cleanbars import clean
import os
MINSEP=float(os.environ.get('MINSEP','0.02'))  # merge levels closer than this many ATR into one cluster
TAG=os.environ.get('TAG','')
TICKS=sys.argv[1:2] or ['IWM']; DAYS=sys.argv[2:]  # optional explicit days
t=TICKS[0]
m=json.load(open(f'{WF}/private/{t}-manifest.json'))['months']
x=pd.concat([pd.read_parquet(f'{WF}/private/{t}-{mo}.parquet',columns=['ts','open','high','low','close']) for mo in sorted(m) if mo>='2016-12']).set_index('ts').tz_convert(ET).sort_index().between_time('09:30','15:59')
atrmap={json.loads(l)['day']:json.loads(l)['atr'] for l in open(f'{WF}/census-{t}.jsonl')}; x=clean(x,atrmap)
days={d:(g.open.values,g.high.values,g.low.values,g.close.values,g.index) for d,g in x.groupby(x.index.normalize())}
rows=[]; legs_out=[]
for line in open(f'{WF}/census-{t}.jsonl'):
    r=json.loads(line); d=pd.Timestamp(r['day'],tz=ET)
    if d not in days or (DAYS and r['day'] not in DAYS): continue
    o,h,l,c,idx=days[d]; n=len(c); atr=r['atr']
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
    # dedupe within 0.02 ATR
    prices=sorted(lv); merged=[]
    for p in prices:
        if merged and p-merged[-1][0]<MINSEP*atr: merged[-1][1]|=lv[p]
        else: merged.append([p,set(lv[p])])
    levels=[(p,'/'.join(sorted(nm)),0) for p,nm in merged]   # (price,name,available_from_bar)
    for mins,lab in [(15,'ORB15'),(30,'ORB30')]:
        if n>mins:
            for p,nm_ in [(h[:mins].max(),'high'),(l[:mins].min(),'low')]:
                if not any(abs(p-q)<MINSEP*atr for q,_,_ in levels): levels.append((round(p,2),f'{lab} {nm_}',mins))
    P=np.array([p for p,_,_ in levels]); NM=[nm for _,nm,_ in levels]; AV=np.array([a for _,_,a in levels])
    seq=[]  # (bar, level index)
    last=None
    for i in range(n):
        hit=np.where((h[i]>=P)&(l[i]<=P)&(AV<=i))[0]
        if not len(hit): continue
        # order touches within the bar by proximity to the previous level (approximate path)
        if os.environ.get('ORDER')=='open': order=sorted(hit,key=lambda k: abs(P[k]-o[i]))   # sensitivity: order touches within a bar by distance from the bar's open
        elif last is None: order=sorted(hit,key=lambda k: abs(P[k]-o[i]))
        else: order=sorted(hit,key=lambda k: abs(P[k]-P[last]))
        for k in order:
            if k!=last: seq.append((i,k)); last=k
    # legs between consecutive distinct levels
    nlegs=0; wins=0; losses=0; Rs=[]
    for j in range(1,len(seq)):
        i0,k0=seq[j-1]; i1,k1=seq[j]; direction=np.sign(P[k1]-P[k0])
        if j>=2:
            ip,kp=seq[j-2]; prev_dir=np.sign(P[k0]-P[kp])
            if prev_dir!=0:
                win=(direction==prev_dir); dist=abs(P[k1]-P[k0]); back=abs(P[k0]-P[kp])
                R=(dist/back) if win else -1.0
                # target known at leg start: nearest available level ahead of P[k0] in the continuation direction
                ahead_c=np.where((AV<=i0)&(np.sign(P-P[k0])==prev_dir))[0]
                ahead=float(np.min(np.abs(P[ahead_c]-P[k0]))) if len(ahead_c) else np.nan
                nlegs+=1; wins+=win; losses+=(not win); Rs.append(R)
                legs_out.append(dict(symbol=t,day=r['day'],frm=f"{idx[i0].strftime('%H:%M')} {P[k0]:.2f} {NM[k0]}",to=f"{idx[i1].strftime('%H:%M')} {P[k1]:.2f} {NM[k1]}",outcome='continuation (win)' if win else 'reversal (loss)',R=round(R,2),dist_atr=round(dist/atr,2),ahead_atr=round(ahead/atr,3) if ahead==ahead else np.nan,back_atr=round(back/atr,3),null_win=round(back/(ahead+back),3) if ahead==ahead else np.nan))
    rows.append(dict(symbol=t,day=r['day'],year=r['day'][:4],levels=len(levels),touches=len(seq),legs=nlegs,wins=int(wins),losses=int(losses),sum_R=float(np.sum(Rs)) if Rs else 0.0,mean_R=float(np.mean(Rs)) if Rs else np.nan))
pd.DataFrame(rows).to_csv(f'{WF}/legs50-{t}{TAG}{"-sel" if DAYS else ""}.csv',index=False); pd.DataFrame(legs_out).to_csv(f'{WF}/legs50-detail-{t}{TAG}{"-sel" if DAYS else ""}.csv',index=False); print(t,'days',len(rows),'legs',len(legs_out))
