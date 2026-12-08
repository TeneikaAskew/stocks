from unittest import TestCase
from dataclasses import replace
from types import SimpleNamespace
import pandas as pd
import numpy as np
from candidates import levels, get_params, LAST, HERE
from score import entry_for_clock, evaluate, parity, KEY

def tape(closes, opens=None, highs=None,lows=None):
    idx=pd.date_range('2026-06-01 09:30',periods=len(closes),freq='min',tz='America/New_York')
    oo=opens or [99]+closes[:-1]
    return pd.DataFrame({'open':oo,'close':closes,'high':highs or np.maximum(oo,closes)+.01,'low':lows or np.minimum(oo,closes)-.01},index=idx)

def case():
    return dict(day='2026-06-01',symbol='IWM',side='CALL',status='ok',trigger=100,stop=98,atr=4,prev_close=99,t0=101,t10=101.5,t15=102,t25=103)

class TimeAndCoverage(TestCase):
    def test_confirmation_needs_actual_fifth_close(self):
        b=tape([101,99,99,99,99,99,99,99,99,101,102])
        self.assertEqual(entry_for_clock(b,case(),1)[1]['entry_at'],'09:31')
        self.assertEqual(entry_for_clock(b,case(),5)[1]['entry_at'],'09:40')

    def test_no_entry_in_partial_5m_candle(self):
        b=tape([99,99,99,99,99,100.2,100.1,101])
        self.assertEqual(entry_for_clock(b,case(),5)[0],'untriggered')

    def test_5m_setup_keeps_same_minute_stop_tie(self):
        b=tape([99,99,99,99,100.1,100.1],highs=[99.1,99.1,99.1,99.1,100.15,104],lows=[98.9,98.9,98.9,98.9,98.9,97])
        r=next(r for r in evaluate(case(),(b,'ok'),5) if r['spacing']==25 and r['horizon']=='1')
        self.assertEqual(r['outcome'],'ambiguous');self.assertLess(r['net_r'],r['net_r_hi'])

    def test_5m_conf_consumed_before_entry(self):
        b=tape([99,99,99,99,100.1,100.1],highs=[99.1,99.1,103,99.1,100.15,100.2])
        self.assertTrue(all(r['state']=='target_previously_passed' for r in evaluate(case(),(b,'ok'),5)))

    def test_short_sessions_distinguish_requested_horizon(self):
        b=tape([100.1,100.2,100.3]);rs={r['horizon']:r for r in evaluate(case(),(b,'ok'),1) if r['spacing']==25}
        self.assertTrue(rs['1']['full_window'] and rs['EOD']['full_window'])
        self.assertFalse(rs['5']['full_window']);self.assertEqual(rs['5']['n_bars'],2)

    def test_target_absence_not_backfilled(self):
        c=case();c['t25']=np.nan;b=tape([100.1,100.2,100.3])
        self.assertTrue(all(r['state']=='no_target' for r in evaluate(c,(b,'ok'),1) if r['spacing']==25))

class ActualSource(TestCase):
    def test_half_up_comparison_includes_boundary_and_gap_edges(self):
        records=pd.read_csv(LAST/'rebuild'/'parameter_receipts.csv')
        base=get_params('IWM',pd.Timestamp('2026-05-18'),records)
        adjusted=dict(base.params);adjusted[levels.TARGET_SPACING_KEY]=replace(base.param(levels.TARGET_SPACING_KEY),value=.10)
        params=replace(base,params=adjusted)
        def rung(n,v):
            return dict(name=n,price=v,cents=levels.price_cents(v),level_type='high',timeframe='day',period='2026-04-01',aliases=[])
        o=levels.SideLevels('long'); rows=[rung('open',100),rung('far',101.5)]
        levels._plan_targets(o,rows,99.,10.05,params,98.,extra=[rung('near',101),rung('gap edge',101.01)])
        self.assertEqual(o.plan['spacing_price'],1.01);self.assertEqual(o.targets[0]['name'],'gap edge')

    def test_existing_baselines(self):
        df=pd.read_csv(HERE/'scored_paths.csv.gz',low_memory=False)
        self.assertEqual(parity(df)['baseline_60min_paired'],272)
        sixty=df.query("confirmation==1 and horizon=='60' and state=='eligible' and full_window==True")
        self.assertEqual(sixty.groupby(KEY).size().eq(4).sum(),271)
