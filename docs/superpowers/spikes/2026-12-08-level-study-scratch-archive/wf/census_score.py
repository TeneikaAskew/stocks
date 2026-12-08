"""Score every level in the census against RTH bars: touched, when, in what order; and per side after the trigger prints, which level beyond the trigger was touched first and what label the system gave it."""
import json,sys,numpy as np,pandas as pd
WF='/tmp/claude-0/-home-user/674fad29-d811-528f-8976-b7d04f682c32/scratchpad/wf'; ET='America/New_York'
TICKS=sys.argv[1:] or ['IWM','QQQ','SPY']
import os; sys.path.insert(0,WF); from cleanbars import clean
def tape(t):
    m=json.load(open(f'{WF}/private/{t}-manifest.json'))['months']
    x=pd.concat([pd.read_parquet(f'{WF}/private/{t}-{mo}.parquet',columns=['ts','open','high','low','close']) for mo in sorted(m) if mo>='2016-12'])
    x=x.set_index('ts').tz_convert(ET).sort_index().between_time('09:30','15:59')
    if os.environ.get('CLEAN'):
        atr={json.loads(l)['day']:json.loads(l)['atr'] for l in open(f'{WF}/census-{t}.jsonl')}; x=clean(x,atr)
    return x
lvl_rows=[]; side_rows=[]; day_rows=[]
for t in TICKS:
    x=tape(t); days={d:(g.open.values,g.high.values,g.low.values,g.close.values) for d,g in x.groupby(x.index.normalize())}
    for line in open(f'{WF}/census-{t}.jsonl'):
        r=json.loads(line); d=pd.Timestamp(r['day'],tz=ET)
        if d not in days: continue
        o,h,l,c=days[d]; n=len(c); atr=r['atr']; ref=r['reference']; op=o[0]
        # one unified level table for the day, deduped by cent, keeping every label that applies
        lv={}
        def add(price,name,family,label=None):
            k=round(price,2); e=lv.setdefault(k,dict(price=k,names=set(),families=set(),labels=set())); e['names'].add(name); e['families'].add(family)
            if label: e['labels'].add(label)
        for x_ in r['levels']: add(x_['price'],x_['name'],x_['family'])
        for x_ in r['extra']: add(x_['price'],x_['name'],x_['family'])
        for x_ in r['atr_rungs']: add(x_['price'],x_['name'],'atr_rung')
        for k_,g in r['guides'].items():
            for p in g: add(p,f'guide_{k_}','atr_guide','guide_in_window')
        for side,sd in r['sides'].items():
            for x_ in sd['targets']: add(x_['price'],x_['name'],'prior_struct' if not x_['name'].startswith('GAP') else 'gap',f'{side}_spaced_target')
            if sd['targets']: add(sd['targets'][0]['price'],sd['targets'][0]['name'],'prior_struct',f'{side}_T1')
            for x_ in sd['gate_targets']: add(x_['price'],x_['name'],'prior_struct',f'{side}_unspaced_rung')
            for x_ in sd['skipped']: add(x_['price'],x_['name'],'prior_struct',f'{side}_skipped_spacing')
            for x_ in sd['candidates']:
                if x_['broken']: add(x_['price'],x_['name'],'prior_struct',f'{side}_broken_premarket')
                elif not x_['in_window']: add(x_['price'],x_['name'],'prior_struct',f'{side}_outside_window')
            if sd['trigger'] is not None: add(sd['trigger'],'TRIGGER_'+side,'premarket',f'{side}_trigger')
            if sd['stop'] is not None: add(sd['stop'],'STOP_'+side,'stop',f'{side}_stop')
        # touches
        touched=[]
        for k,e in lv.items():
            p=e['price']; hit=np.where((h>=p)&(l<=p))[0]
            first=int(hit[0]) if len(hit) else None
            e['first_touch']=first; e['dist_open_atr']=(p-op)/atr; e['dist_ref_atr']=(p-ref)/atr
            lvl_rows.append(dict(symbol=t,day=r['day'],year=r['day'][:4],price=p,names='|'.join(sorted(e['names'])),family='|'.join(sorted(e['families'])),labels='|'.join(sorted(e['labels'])),touched=first is not None,first_touch_min=first,touched_by_1030=(first is not None and first<=60),touched_by_1200=(first is not None and first<=150),dist_open_atr=e['dist_open_atr'],abs_dist_open_atr=abs(e['dist_open_atr']),above_open=p>op))
            if first is not None: touched.append((first,p,e))
        touched.sort(key=lambda z:z[0])
        # exclude levels the open is sitting on (within 0.02 ATR) from "first level touched after the open"
        seq=[z for z in touched if abs(z[2]['dist_open_atr'])>0.02]
        fam_of=lambda e: ('premarket' if 'premarket' in e['families'] else 'current_period' if 'current_period' in e['families'] else 'prior_open' if 'prior_open' in e['families'] else 'gap' if 'gap' in e['families'] else 'prior_struct' if 'prior_struct' in e['families'] else 'atr_guide' if 'atr_guide' in e['families'] else 'atr_rung' if 'atr_rung' in e['families'] else 'other')
        day_rows.append(dict(symbol=t,day=r['day'],year=r['day'][:4],n_levels=len(lv),n_touched=len(touched),first_family=(fam_of(seq[0][2]) if seq else None),first_names=('|'.join(sorted(seq[0][2]['names'])) if seq else None),first_min=(seq[0][0] if seq else None),first_dist_atr=(abs(seq[0][2]['dist_open_atr']) if seq else None),
            seq5='>'.join(fam_of(z[2]) for z in seq[:5]),day_range_atr=(h.max()-l.min())/atr))
        # per side after the trigger prints: levels beyond the trigger, in price order, which touched first
        for side,sd in r['sides'].items():
            trig=sd['trigger']
            if trig is None: continue
            sg=1 if side=='CALL' else -1
            tt=np.where((h>=trig) if sg==1 else (l<=trig))[0]
            if not len(tt): side_rows.append(dict(symbol=t,day=r['day'],year=r['day'][:4],side=side,printed=False)); continue
            k=tt[0]; beyond=sorted([e for e in lv.values() if sg*(e['price']-trig)>0.0001 and 'stop' not in e['families']],key=lambda e: sg*(e['price']-trig))
            # first level beyond trigger touched after the print (before close), any family
            hits=[]
            for e in beyond:
                p=e['price']; hh=np.where((h[k:]>=p) if sg==1 else (l[k:]<=p))[0]
                if len(hh): hits.append((int(hh[0])+k,e))
            hits.sort(key=lambda z:(z[0],sg*(z[1]['price']-trig)))
            nearest=beyond[0] if beyond else None
            t1=sd['targets'][0]['price'] if sd['targets'] else None
            def lab(e):
                L=e['labels']; F=e['families']
                if f'{side}_T1' in L: return 'spaced T1'
                if f'{side}_spaced_target' in L: return 'spaced T2+'
                if f'{side}_skipped_spacing' in L: return 'structural, skipped for spacing'
                if f'{side}_outside_window' in L: return 'structural, outside window'
                if f'{side}_unspaced_rung' in L: return 'structural, unspaced rung'
                if 'guide_in_window' in L: return 'ATR guide (in window)'
                if 'atr_rung' in F: return 'ATR rung (outside window)'
                if 'current_period' in F: return 'current-period level (not emitted)'
                if 'prior_open' in F: return 'prior open (not a candidate)'
                if 'gap' in F: return 'gap level'
                if 'prior_struct' in F: return 'structural, other'
                return 'other'
            maxtrav=((h[k:].max()-trig) if sg==1 else (trig-l[k:].min()))/atr
            side_rows.append(dict(symbol=t,day=r['day'],year=r['day'][:4],side=side,printed=True,print_min=int(k),trigger=trig,t1=t1,t1_dist_atr=(sg*(t1-trig)/atr if t1 else np.nan),
                nearest_beyond_label=(lab(nearest) if nearest else 'nothing beyond'),nearest_beyond_dist_atr=(sg*(nearest['price']-trig)/atr if nearest else np.nan),nearest_beyond_names=('|'.join(sorted(nearest['names'])) if nearest else None),
                any_level_beyond_touched=bool(hits),first_touched_label=(lab(hits[0][1]) if hits else 'none'),first_touched_dist_atr=(sg*(hits[0][1]['price']-trig)/atr if hits else np.nan),first_touched_names=('|'.join(sorted(hits[0][1]['names'])) if hits else None),first_touched_min=(hits[0][0] if hits else None),
                n_levels_beyond_touched=len(hits),t1_touched=(t1 is not None and any(abs(e['price']-round(t1,2))<0.005 for _,e in hits)),travel_atr=maxtrav,
                touched_structural_not_t1=any(('prior_struct' in e['families'] or 'current_period' in e['families']) and not (t1 is not None and abs(e['price']-round(t1,2))<0.005) for _,e in hits),
                touched_guide=any('atr_guide' in e['families'] for _,e in hits),touched_current=any('current_period' in e['families'] for _,e in hits)))
pd.DataFrame(lvl_rows).to_csv(f'{WF}/census_levels-clean-{"-".join(TICKS)}.csv',index=False); pd.DataFrame(side_rows).to_csv(f'{WF}/census_sides-clean-{"-".join(TICKS)}.csv',index=False); pd.DataFrame(day_rows).to_csv(f'{WF}/census_days-clean-{"-".join(TICKS)}.csv',index=False)
print(TICKS,'levels',len(lvl_rows),'sides',len(side_rows),'days',len(day_rows))
