"""Independent scalar, identification and ordering checks for ECO-07."""
from copy import deepcopy
from math import inf, nan
import os
from pathlib import Path
from types import SimpleNamespace
from unittest import TestCase, skipUnless
from unittest.mock import Mock, patch

from campaign import fleet
from tools import yard_sites as y


def job(progress=0.,paused=False):
    row = [None]*92
    row[1:4] = [b"one",b"design",b"cl"]
    row[62],row[66],row[67],row[68] = b"britain",2,progress,paused
    return row


class YardSites(TestCase):
    def test_adjacent_floats_cap_and_repeat_reads(self):
        raw = y.controls()
        self.assertIsNone(raw["static"])
        self.assertIsNone(raw["posted_invoice"])
        cases = raw["synthetic"]
        self.assertEqual(cases["one_float_above"]["work"],19000+1/512)
        self.assertEqual(cases["one_float_below"]["work"],19000-1/512)
        for key,cost,months in (("99pct",8e6,15),("one_float_below",8e6,15),("equal",8e6,15),
                                ("one_float_above",16e6,29),("101pct",16.08e6,30),
                                ("double",24e6,44),("triple",24e6,44),("changed_between_reads",14e6,26)):
            row = cases[key]
            self.assertEqual((row["construction"],row["months"]),(cost,months))
            self.assertEqual(row["progress_points"],fleet.single(100/months))
        self.assertEqual(y.factor((19000+1/2048,19000)),1)
        self.assertEqual(y.factor((1,1),(4,1)),1)
        self.assertEqual(y.factor((2,1),(1,1)),2)

    def test_simulator_matches_on_the_control_grid_to_single_precision(self):
        ship = dict(price=120e6,kind="ship",weight=12800,build_tech=1,base_months=15,
                    delayed_for_battle=False)
        for row in y.controls()["synthetic"].values():
            if row["second"] is not None:
                continue
            k = fleet.reference(row["work"],19000)
            self.assertEqual(fleet.single(k),row["factor"])
            self.assertEqual(fleet.months(ship,"Building",k),row["months"])
            bill = fleet.bill(ship,dict(status="Building",paused=False),k,0)
            self.assertAlmostEqual(bill["construction"],row["construction"],delta=1.)

    def test_impossible_inputs_fail(self):
        for pair in ((1,0),(True,1),(inf,1),(-.01,1),(0,nan),(1,1e-30)):
            with self.assertRaises(ValueError):
                y.factor(pair)
        for durations in ((True,), (1,), (120,), (13.5,), (None,)):
            with self.assertRaises(ValueError):
                y.bases(durations,(1,))
        with self.assertRaises(ValueError):
            y.bases((15,),(True,))
        with self.assertRaises(ValueError):
            y.forecast((),1)

    def test_capacity_growth_truncation_damage_and_adjustment(self):
        # 7,000 * (1 + 13 * 30 / 70) = 46,000 before local growth.
        home = [[(7000,11.9,11)]]
        self.assertEqual(y.capacity(13500.5,.5,home),16030.)
        self.assertEqual(y.capacity(13501.5,1,home),18562.)
        self.assertEqual(y.capacity(13500,0,home),18560.)
        damaged = [[(0,0.,99),(7000,0.,0)]]
        self.assertEqual(y.capacity(13500,1,damaged),18560.)
        for port in ((-1,0,0),(1,nan,0),(1,0,-1),(1,0,0.5)):
            with self.assertRaises(ValueError):
                y.capacity(13500,1,[[port]])

    def test_even_ties_exact_single_intersection(self):
        lo,hi = y.bases((15,29),(1,2))
        self.assertEqual((lo,hi),(14.5+2**-20,14.75-2**-20))
        self.assertEqual(y.bases((29,31),(2,2)),())
        self.assertEqual(y.bases((14,30),(1,2.01)),())
        self.assertEqual(y.forecast((lo,hi),1),(15,15))
        self.assertEqual(y.forecast((lo,hi),2.01),(29,30))
        self.assertEqual(y.bases((15,None,29),(1,3,2)),(lo,hi))

    def test_report_example_using_public_rounded_loads(self):
        cases = y._hypotheses([(330709,306940),(234025,307363),(407781,307997),(213713,308682)])
        for name,ks in cases.items():
            supported = bool(y.bases((28,14,32),ks))
            self.assertEqual(supported,name in ("opening","uncapped","opening_work_next_limit"))
        base = y.bases((14,),(1,))
        self.assertEqual(base,(13.5,14.5))
        self.assertEqual(y.forecast(base,cases["gradual"][0]),(16,17))
        self.assertEqual(y.forecast(base,cases["opening"][0]),(28,30))

    def test_only_opening_pause_controls_progress(self):
        value = fleet.single(100/19)
        self.assertEqual(y._transition(job(),job(value,True)),19)
        self.assertIsNone(y._transition(job(value,True),job(value)))
        for a,b in ((job(),job(0,True)),(job(0,True),job(value)),(job(),job(100.)),
                    (job(),job(value+.0001)),(job(),job(value,1))):
            with self.assertRaises(ValueError):
                y._transition(a,b)
        for k in (2,4,5,10,16,23,34,62,64):
            changed = job(value)
            changed[k] = b"other"
            with self.assertRaises(ValueError):
                y._transition(job(),changed)

    def test_retained_all_crossings_negative_controls_and_new_arrival(self):
        day = [(18810,19000),(19190,19000),(18810,19000),(38000,19000),(18810,19000)]
        jobs = [{"a":job(),"b":job(paused=True)} for _ in day]
        clock = [{"a":m,"b":None} for m in (15,30,15,44)]
        result = y._score(day,jobs,clock,"britain")
        self.assertEqual((result["january"],result["crossing"],result["eligible"]),(2,1,1))
        self.assertEqual(result["exclusions"],{"under_two_gains":1})
        self.assertEqual(result["crossing_gradual_one_percent"],0)
        self.assertEqual(result["crossing_compatible"]["opening"],1)
        for key in ("arrival","flat","gradual"):
            self.assertEqual(result["crossing_compatible"][key],0)
        self.assertEqual(result["april_to_may"],{"range_match":1})
        changed = deepcopy(clock)
        changed[3]["a"] = 20
        bad = y._score(day,jobs,changed,"britain")
        self.assertEqual(result["compatible"],bad["compatible"])
        self.assertEqual(bad["april_to_may"],{"miss":1})

    def test_switches_limit_and_main_exclusion(self):
        jobs = [{i:job(paused=(t==1 and i<20)) for i in range(25)} for t in range(3)]
        loads = [(110,100),(50,100),(110,100)]
        self.assertIsNone(y._switches("italy",jobs,loads))
        self.assertEqual(y._switches("britain",jobs,loads),
                         dict(mismatch=0,over=1,under_or_equal=1,suspended=20,released=20))
        jobs[1][20][68] = True
        self.assertEqual(y._switches("britain",jobs,loads)["mismatch"],1)

    def test_illegal_entry_ambiguous_exit_and_changed_parameter_table(self):
        empty = SimpleNamespace(ships={})
        wrong = SimpleNamespace(ships={"a":job(3.)})
        with self.assertRaises(ValueError):
            y._transitions([empty,wrong])
        other = job()
        other[66] = 1
        with self.assertRaises(ValueError):
            y._transitions([wrong,SimpleNamespace(ships={"a":other})])
        with patch.object(y.inspect_build,"text_assets",return_value=[]):
            with self.assertRaises(ValueError):
                y._table(Path("unused"),"params")

    def test_scalar_rejects_unresolved_data_load(self):
        site = Mock(mem=3,rip=1)
        site.at.return_value = SimpleNamespace(reg_name=lambda _: "xmm0",operands=[
            SimpleNamespace(reg=7),SimpleNamespace(type=3,mem=SimpleNamespace(base=2))])
        with self.assertRaises(ValueError):
            y._scalar(site,"price",(0,))

    @skipUnless(os.environ.get("ADMIRAL_GAME"),"Optional read-only pinned image")
    def test_installed_scalar_operators_and_named_sites(self):
        result = y.controls(Path(os.environ["ADMIRAL_GAME"]))
        self.assertEqual(result["synthetic"],y.controls()["synthetic"])
        self.assertEqual(result["static"],dict(calls=60,branches=19,player_callbacks=8,params=y.PARAMS))
