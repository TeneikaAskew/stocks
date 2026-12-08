from pathlib import Path
p=Path('reconstruct.py');s=p.read_text()
s=s.replace("and not basis['odd'] and not basis['inferred']", "and not basis['inferred']")
s=s.replace("""    d=bank._cut(bank.daily_frame('atr_14'),effective)""","""    d=bank._cut(bank.daily_frame('atr_14'),effective).copy()
    # Bound to the actual NYSE sessions first. An unmeasured day in the prior 750 cannot
    # silently become an older replacement day or a multi-session excursion.
    cal=SCHEDULE.loc[d.index.min():effective].index
    cal=cal[cal<effective]
    d=d.reindex(cal)
    d['prior_close']=d['close'].shift(1)
    d['prior_atr']=d['atr'].shift(1)""")
s=s.replace("        imp=set(last750)-set(daily.index[daily.full])","""        imp=set(last750)-set(daily.index[daily.full])
        prior_px=[p for p in ('day','week','month','quarter','year')]
        source_cats=('D','W','M','Q','Y')
        incomplete_periods=[]
        for category,freq in zip(prior_px,source_cats):
            if freq=='D': periods=[pred]
            else:
                period=day.to_period(freq)-1
                periods=SCHEDULE.loc[period.start_time:period.end_time].index
            if not set(periods).issubset(daily.index[daily.full]):
                incomplete_periods.append(category)""")
s=s.replace("noncomplete_in_750=len(imp),", "noncomplete_in_750=len(imp),incomplete_prior_periods=','.join(incomplete_periods),")
s=s.replace("    rows=[]; comparisons=[];sources=[]","    rows=[]; comparisons=[];sources=[];attributions=[]")
s=s.replace("""                comparisons.append(dict(day=str(day.date())""","""                # Controlled input replacement on the same version and daily price frame.
                # Use each original's genuine frozen inputs; this substitutes evidence only on its own day.
                realparams=strat_levels.LevelParams.from_basis(symbol,day.date(),live)
                swaps=[('reconstructed', session),
                    ('observed_premarket',strat_levels.build_session_levels(symbol, day.date(), hist,atrs,live['premarket'],params)),
                    ('observed_thresholds_atr_premarket',strat_levels.build_session_levels(symbol, day.date(), hist,{k:live[k] for k in ('atr_14','atr_5')},live['premarket'],realparams)),
                    ('replay_saved_level_basis',real)]
                for mode, alt in swaps:
                    pp_alt=projection(alt.to_basis(),direction,alt.to_level_map().atr_levels or {})
                    attributions.append(dict(day=str(day.date()),symbol=symbol,side=label,stage=mode,natural_rule=live['rule_version'],**{
                            kind+k:val for k in ('trigger','stop','nearest','spaced','guide')
                            for kind,val in [('rebuilt_',pp_alt[k]),('published_',published[k])]}))
                comparisons.append(dict(day=str(day.date())""")
s=s.replace("    pd.DataFrame(sources).to_csv", "    pd.DataFrame(attributions).to_csv(ROOT/f'{symbol}_attribution.csv',index=False)\n    pd.DataFrame(sources).to_csv")
p.write_text(s)
