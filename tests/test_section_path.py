"""PERF-17. Synthetic checks of the decoration window partition and conditional bounds."""
from copy import deepcopy
import math
from pathlib import Path
from shutil import rmtree
from tempfile import gettempdir
from unittest import TestCase
from unittest.mock import patch
from uuid import uuid4

from tools import section_path as p, section_measure as s, verify_study as v
if __package__:
    from . import test_section_measure as fixture
else:
    import test_section_measure as fixture


class BudgetTests(TestCase):
    def test_binary32_exponent_and_double_doubling(self):
        self.assertEqual(p.budget(0),37000)
        self.assertEqual(p.budget(1),4*math.ceil(9250*2**.4))
        self.assertEqual(p.budget(31),148000)
        self.assertGreater(p.budget(0,8),p.budget(0))
        self.assertEqual(p.budget(0,-8),p.budget(0))
        for x in (0,.1,.5,.9,1.,4.,5.,31.):
            self.assertLessEqual(p.budget(x,-8),p.budget(x))
            self.assertLessEqual(p.budget(x),p.budget(x,8))

    def test_early_exit_and_infeasible_counts(self):
        n = p.pressure(0,9250)
        self.assertEqual((n["minimum"],n["cap"]),(9250,37000))
        self.assertEqual(n["minimum_tests"],9250*9249)
        later = p.pressure(0,9249)
        self.assertEqual(later["minimum"],later["cap"])
        for count in (0,-1,True,1.,9251):
            with self.assertRaises(ValueError):
                p.pressure(0,count)
        for val in (True,math.nan,math.inf,-.1):
            with self.assertRaises(ValueError):
                p.budget(val)
        for shift in (9,-9,False):
            with self.assertRaises(ValueError):
                p.budget(1.,shift)

    def test_predicate_count_bounds(self):
        # One accepted pair sees zero prior entries, the next sees two.
        # Each rejected attempt examines at least one and at most all four.
        values = p.pressure(0,2)
        self.assertEqual(values["successful_tests"],2)
        self.assertEqual(values["minimum_tests"],2+36998)
        self.assertEqual(values["maximum_tests"],2+36998*4)
        self.assertEqual([p._category(j,2) for j in range(5)],
                         ["first","within_pair","between_pairs","within_pair","final"])
        self.assertEqual(p._category(0,0),"no_pair")


class PathTests(TestCase):
    def test_partition_no_overlap(self):
        args = fixture.sample(pairs=3,extra=True)
        original = deepcopy(args)
        expected = s.reduce(*args)
        out = p.split(*args,expected)
        self.assertEqual(args,original)
        n = expected["refreshes"]
        split = out["intervals"]
        self.assertEqual([split[x]["n"] for x in p.RANGES],[n,n*3,n*2,n,0])
        combined = expected["all_refreshes"]["by_scope"]["after_ratio_before_stats"]
        for k,x in (("wall_ms","exclusive_ms"),("cpu_ms","exclusive_thread_cpu_ms"),
                    ("dotnet_bytes","exclusive_dotnet_bytes"),("n","segments")):
            self.assertAlmostEqual(sum(a[k] for a in split.values()),combined[x])
            self.assertEqual(out["all_intervals"][k],combined[x])
        model = out["conditional_model"]
        self.assertEqual(model["expected_prop_inits"],6*n)
        self.assertEqual(model["successful_distance_tests"],6*n)
        self.assertEqual(model["proposal_bounds"],[n*p.budget(1.)]*2)
        self.assertEqual(model["rejection_bounds"],[n*(p.budget(1.)-3)]*2)
        self.assertIsNone(out["observed"]["attempts"])
        self.assertFalse(out["eligible_for_timing"])

    def test_no_success_does_not_imply_exhaustion(self):
        for args in (fixture.sample(quiet=True),fixture.sample(pairs=0)):
            with self.assertRaises(ValueError):
                p.split(*args,s.reduce(*args))

    def test_invalid_first_state_or_model(self):
        for state in (fixture.state(mode=2),fixture.state(weight=1000)):
            args = fixture.sample()
            args[-1]["states"][0]=state
            with self.assertRaisesRegex(ValueError,"Unverified first ratio"):
                p.split(*args,s.reduce(*args))

    def test_only_opening_ratio_defines_budget(self):
        args = fixture.sample()
        records = args[-1]["records"]
        args[-1]["states"].extend([fixture.state(value=2,weight=45000),fixture.state()])
        records[2][2:] = [2,s._bits(2.)]
        records[3][1] = 2
        records[3][2] = records[0][2] = 3
        for row in records[4:]:
            row[1:3]=[3,3]
        result = p.split(*args,s.reduce(*args))
        self.assertEqual(result["conditional_model"]["proposal_bounds"],[result["refreshes"]*p.budget(1.)]*2)

    def test_wrong_reduction_or_broken_clocks(self):
        args = fixture.sample()
        expected = s.reduce(*args)
        changed = dict(expected,refreshes=0)
        with self.assertRaisesRegex(ValueError,"Different section clocks"):
            p.split(*args,changed)
        fixture.find(args[1],"SizeRatio")["bytes1"]=-1
        with self.assertRaises(ValueError):
            p.split(*args,expected)

    def test_intervening_legacy_scope_is_outside_this_partition(self):
        args = fixture.sample()
        meta,rows,_,_,proof = args
        marker = fixture.find(rows,"SizeRatio")
        k = marker["id"]
        intervening = dict(marker,kind="Clone",start=marker["stop"],cpu0=marker["cpu1"],bytes0=marker["bytes1"],id=k+1)
        for r in rows[k:]:
            if r["parent"]>k:
                r["parent"]+=1
            r["id"]+=1
        rows.insert(k,intervening)
        for r in proof["records"]:
            if r[0]>k:
                r[0]+=1
        meta["count"]+=1
        with self.assertRaisesRegex(ValueError,"Unexpected intervening"):
            p.split(*args,s.reduce(*args))

    def test_synthetic_cannot_qualify_as_the_release(self):
        folder = Path(gettempdir())/("decorations-"+uuid4().hex)
        folder.mkdir()
        self.addCleanup(rmtree,folder)
        run,pin = fixture.archive(folder)
        args = Path("unused"),run.root,run.opening,run.probe,run.loader
        with patch.object(p,"verify_sites",return_value={}),patch.object(
                v.snapshot,"unpack",side_effect=lambda b:deepcopy(run.states[b])):
            with self.assertRaisesRegex(ValueError,"Unverified closure"):
                p.verify(*args,"0"*64)
            with self.assertRaisesRegex(ValueError,"released section diagnostic"):
                p.verify(*args,pin)

    def test_command_is_explicit(self):
        for args in ([],["--study","fixture"],["--game","fixture","--probe","only"]):
            with patch("sys.argv",["section_path",*args]),patch("sys.stderr"),self.assertRaises(SystemExit):
                p.main()
