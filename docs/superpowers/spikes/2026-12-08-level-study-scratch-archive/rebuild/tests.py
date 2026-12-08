"""Fail closed on session, causal calibration, at-open gaps or missing guide/reference identity."""
import unittest
import pandas as pd
from reconstruct import ROOT, SCHEDULE, FIRST, LAST, strat_levels, original_records, projection, read_policy

class HistoricalIntegration(unittest.TestCase):
    def setUp(self):
        self.frames=pd.read_csv(ROOT/'ladders.csv')
    def test_calendar_and_keys(self):
        grid={(str(d.date()),s,side) for d in SCHEDULE.loc[FIRST:LAST].index for s in ['IWM','QQQ','SPY'] for side in ['CALL','PUT']}
        got=set(self.frames[['day','symbol','side']].itertuples(index=False,name=None))
        self.assertEqual(got,grid)
        self.assertEqual(len(got),len(self.frames))
    def test_calibration_input_clock(self):
        a=pd.read_csv(ROOT/'parameter_receipts.csv')
        learned=a[a.input_to.notna()]
        self.assertTrue((learned.input_to < learned.calibration).all())
        windows=learned[learned.key.str.startswith('trigger_window')]
        self.assertTrue((windows.sample_n<=750).all())
        self.assertTrue((windows.sample_n>=windows.min_sample).all())
    def test_forecast_snapshot_is_preopen(self):
        df=self.frames[self.frames.status=='ok']
        last=pd.to_datetime(df.pre_last)
        self.assertTrue((last.dt.hour*60+last.dt.minute<=500).all())
        self.assertTrue((last.dt.date.astype(str)==df.day).all())
    def test_target_order_mirrored(self):
        for r in self.frames.itertuples():
            sign=1 if r.side=='CALL' else -1
            if pd.notna(r.trigger) and pd.notna(r.stop):
                self.assertGreater(sign*(r.trigger-r.stop),0)
            if pd.notna(r.guide):
                self.assertGreater(sign*(r.guide-r.trigger),0)
            if pd.notna(r.spaced) and pd.notna(r.nearest):
                self.assertGreaterEqual(sign*(r.spaced-r.nearest),-1e-8)
    def test_rule_seed_and_window_params(self):
        pol=read_policy()
        self.assertEqual(pol['target_min_spacing_atr']['extra']['seed'],0.25)
        self.assertEqual(pol['trigger_window_long_atr']['lookback_sessions'],750)
        self.assertEqual(pol['trigger_window_short_atr']['statistic_q'],.99)
    def test_incomplete_rth_does_not_disappear(self):
        q=self.frames[(self.frames.day=='2026-07-16') & (self.frames.symbol=='QQQ')]
        self.assertFalse(q.full_day_realized.any())
        q=self.frames[(self.frames.day=='2026-07-17') & (self.frames.symbol=='QQQ')]
        self.assertTrue((q.status=='prior_RTH_incomplete').all())
    def test_real_basis_rebuild_all_numeric_and_null_fields(self):
        p=pd.read_csv(ROOT/'attribution.csv').query("stage=='replay_saved_level_basis'")
        self.assertEqual(len(p),18)
        for k in ['trigger','stop','nearest','spaced','guide']:
            pd.testing.assert_series_equal(p['rebuilt_'+k],p['published_'+k],check_names=False)
    def test_actual_guide_selected_from_rendered_text(self):
        pub=pd.read_csv(ROOT.parent.parent/'brief_evaluation/results/display_ladder.csv').query("edition=='original' and slot=='ATR guide'")
        rows=pd.read_csv(ROOT/'parity.csv')
        for r in rows.itertuples():
            g=pub[(pub.day==r.day)&(pub.symbol==r.symbol)&(pub.side==r.side)]
            sign=1 if r.side=='CALL' else -1
            options=sorted((v for v in g.price if sign*(v-r.published_trigger)>0),reverse=sign<0)
            if options: self.assertEqual(options[0],r.published_guide)
            else: self.assertTrue(pd.isna(r.published_guide))
    def test_snapshot_not_run_with_unfiltered_inputs(self):
        p,_=strat_levels._accept_premarket(dict(date='2026-11-18',pre_high=100,pre_low=99,pre_filter_status='input_unavailable'),pd.Timestamp('2026-11-18').date())
        self.assertIsNone(p)
    def test_prior_and_future_injection_is_not_inferred(self):
        for key,v in original_records().items():
            actual=strat_levels.SessionLevels.from_basis(v)
            self.assertIsNotNone(actual)
            falsed=dict(v['premarket'],date='2099-01-01')
            s=actual.with_premarket(falsed)
            self.assertEqual(s.to_basis()['premarket'],actual.to_basis()['premarket'])

if __name__=='__main__':unittest.main()
