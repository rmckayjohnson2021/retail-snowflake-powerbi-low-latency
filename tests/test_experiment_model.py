import sys
from pathlib import Path
import unittest
from decimal import Decimal
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from experiment_model import ROOT,DEFAULT,baseline,project,load_rows,D,period_days

LOCAL_EXPORT=ROOT/'design/store-operations/data.json'
# Keep arithmetic coverage available in public checkouts without local designs.
FIXTURE=[
    dict(month='2026-10-01',storeKey=1,region='East',net=2000000,cost=1400000,units=1000,items=500),
    dict(month='2026-10-01',storeKey=2,region='West',net=2000000,cost=1400000,units=1000,items=500),
]

class ExperimentModelTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows=load_rows() if LOCAL_EXPORT.exists() else FIXTURE
        cls.b=baseline(cls.rows)
    def test_neutral_replay_reconciles(self):
        p=project(self.b,dict(DEFAULT,price=0,lift=0,cost=0,variable=0,fixed=0))
        self.assertEqual(p['revenue'],self.b['net']);self.assertEqual(p['delta'],0)
    def test_run_rate_uses_calendar_days(self):
        self.assertEqual(period_days(2026,4),92);self.assertEqual(period_days(2026),365)
        reference=sum(r['net'] for r in self.rows if r['month'].startswith('2026') and int(r['month'][5:7])>=10)
        self.assertAlmostEqual(self.b['net'],D(reference)/100*28/92,places=15)
    def test_bridge_reconciles(self):
        p=project(self.b,DEFAULT)
        self.assertAlmostEqual(p['delta'],sum(p[x] for x in ['volumeEffect','priceEffect','costEffect','variableEffect','fixedEffect']),places=15)
    def test_store_and_region_rollups(self):
        total=project(self.b,DEFAULT)
        for scope in ['region','store']:
            keys=sorted({r['region' if scope=='region' else 'storeKey'] for r in self.rows})
            subtotal=sum(project(baseline(self.rows,**{scope:k}),DEFAULT)['delta'] for k in keys)
            self.assertAlmostEqual(total['delta'],subtotal,places=15)
    def test_break_even_solves_piecewise_equation(self):
        for settings in [DEFAULT,dict(DEFAULT,price=5,cost=-3),dict(DEFAULT,price=-10,cannibal=60)]:
            p=project(self.b,settings);required=p['breakEvenLift']
            self.assertIsNotNone(required)
            at=project(self.b,dict(settings,lift=required*100))
            self.assertAlmostEqual(at['delta'],D(0),places=14)
    def test_full_substitution_blocks_positive_volume_gain(self):
        p=project(self.b,dict(DEFAULT,cannibal=100));self.assertEqual(p['multiplier'],1)
        self.assertIsNone(p['breakEvenLift'])
    def test_substitution_does_not_hide_negative_volume(self):
        p=project(self.b,dict(DEFAULT,lift=-10,cannibal=100));self.assertEqual(p['multiplier'],D('.9'))
    def test_fixed_cost_is_per_active_store_once(self):
        p=project(self.b,dict(DEFAULT,weeks=8));self.assertEqual(p['fixedCost'],D(self.b['stores'])*75)
        b2=baseline(self.rows,weeks=8);self.assertAlmostEqual(b2['net'],self.b['net']*2,places=15)
    def test_zero_exposure_still_charges_fixed_cost(self):
        p=project(self.b,dict(DEFAULT,exposure=0));self.assertEqual(p['revenue'],self.b['net']);self.assertEqual(p['delta'],-D(self.b['stores'])*75);self.assertIsNone(p['breakEvenLift'])
    def test_extreme_unit_economics_no_finite_break_even(self):
        self.assertIsNone(project(self.b,dict(DEFAULT,price=-15,cost=20,variable=5))['breakEvenLift'])
    def test_exposure_is_not_an_extra_discount_on_entire_business(self):
        p=project(self.b,dict(DEFAULT,exposure=25,price=-10,lift=0,cost=0,variable=0,fixed=0))
        self.assertAlmostEqual(p['revenueDelta'],-self.b['net']*D('.025'),places=15)
    @unittest.skipUnless(LOCAL_EXPORT.exists(),'Full reconciliation requires the local design export')
    def test_no_new_data_is_created(self):
        self.assertEqual(sum(r['items'] for r in self.rows),1000000)
        self.assertEqual(sum(r['net'] for r in self.rows),2652166174)

if __name__=='__main__':unittest.main()
