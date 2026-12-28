from copy import deepcopy
import json
import math
import os
from pathlib import Path
import struct
import unittest
from unittest.mock import Mock,patch

from tools import deck_sites as d


class SelectorTests(unittest.TestCase):
    def test_box_rounds_each_multiply(self):
        self.assertEqual(d.deck_weight(16,64,.5,2.),1024.)
        self.assertEqual(d.deck_weight(.1,.1,.3,.1),.00030000004335306585)
        self.assertNotEqual(d.deck_weight(.1,.1,.3,.1),d.f(d.f(.1)**3*d.f(.3)))
        self.assertEqual(d.deck_weight(16,64,-.5,2.),-1024.)

    def test_subtraction_equality_stops_before_another_draw(self):
        def indices():
            yield 2
            raise AssertionError("Consumed after first match")
        self.assertEqual(d.select([4,2,2],2,indices()),
                         dict(total=8,visits=[2],selected=2,remaining=0,fallback=False))

    def test_zero_consumes_before_filter_and_swap_with_last(self):
        weights = [0,2,1,4]
        row = d.select(weights,5,[0,0,0])
        self.assertEqual(row["visits"],[0,3,2])
        self.assertEqual(row["selected"],2)
        self.assertEqual(weights,[0,2,1,4])
        self.assertEqual(d.select(weights,0,[0,0])["visits"],[0,3])

    def test_signed_inputs_count_in_total_but_skip_after_selection(self):
        row = d.select([-1,1,4],4,[0,0])
        self.assertEqual(row["total"],4)
        self.assertEqual(row["visits"],[0,2])
        self.assertEqual(row["selected"],2)

    def test_sum_is_double_with_one_final_cast(self):
        row = d.select([2**24,1,1],1,[0])
        self.assertEqual(row["total"],2**24+2)
        self.assertNotEqual(row["total"],d.f(d.f(2**24+1)+1.))

    def test_final_singleton_still_requests_an_index(self):
        self.assertEqual(d.select([1,1,1],3,[1,0,0])["visits"],[1,0,2])
        with self.assertRaises(ValueError):
            d.select([1,1,1],3,[1,0])

    def test_rounded_upper_endpoint_can_exhaust_positive_rows(self):
        # The exact total is between representable singles. Rounding upward
        # means two subtractions can leave +2^-24. Last() is a separate path.
        row = d.select([1,3*2**-24],1+2**-22,[0,0])
        self.assertTrue(row["fallback"])
        self.assertEqual(row["remaining"],2**-24)
        self.assertEqual(row["visits"],[0,1])
        self.assertIsNone(row["selected"])

    def test_unsupported_witnesses_refused(self):
        for weights,score,indices in (([],0,[]),([0],0,[0]),([1],2,[0]),([1],-1,[0]),
                                      ([math.inf],0,[]),([1],math.nan,[0]),([True],0,[0]),
                                      ([1],1,[False]),([1,1],2,[0,1]),([1],0,[-1]),
                                      ([3e38,3e38],1,[0]),([3.40299e38],1,[0])):
            with self.subTest(case=(weights,score,indices)),self.assertRaises(ValueError):
                d.select(weights,score,indices)

    def test_squared_cutoff_has_no_intervening_single(self):
        # Midpoint in sqrt space between 3.625 and its binary32 successor.
        threshold = 3.625
        q = threshold**2
        def successor(x):
            bits, = struct.unpack("<I",struct.pack("<f",x))
            return struct.unpack("<f",struct.pack("<I",bits+1))[0]
        midpoint = (threshold+successor(threshold))/2
        self.assertLess(q,midpoint**2)
        self.assertLess(midpoint**2,successor(q))
        for value in (0,q,successor(q),float("inf"),float("nan")):
            self.assertEqual(d.f(math.sqrt(value))<=threshold,value<=q)


class SiteTests(unittest.TestCase):
    def test_two_stream_counts_conditioned_on_success(self):
        for proposals,pairs in ((1,1),(3,2),(20,3)):
            r = d.calls(proposals,pairs)
            self.assertEqual(r["shared_range_float"],proposals)
            self.assertEqual(r["shared_range_int_minimum"],proposals)
            self.assertIsNone(r["shared_range_int_maximum"])
            self.assertEqual(r["local_next_double"],2*proposals+pairs)
            self.assertEqual(r["local_next_index"],pairs)
            self.assertEqual(r["local_samples"],2*(proposals+pairs))
            self.assertIsNone(r["shared_state_steps"])
        for args in ((0,0),(3,0),(2,3),(True,1),(2,.5)):
            with self.assertRaises(ValueError):
                d.calls(*args)

    def test_public_release_stays_conditional(self):
        report = d.report()
        json.dumps(report,allow_nan=False)
        self.assertIsNone(report["verified_sites"])
        self.assertEqual(report["released"],dict(refreshes=40,accepted_pairs=3396,bracket_ms=19061.0632,
                                                 observed_proposals=None,observed_distance_calls=None))
        m = report["conditional_regular_path"]
        self.assertEqual((m["proposals"],m["local_samples"]),(2011896,4030584))
        self.assertEqual(report["conditional_distance_tests"],[2342774,360576614])
        self.assertFalse(report["eligible_for_timing"])
        self.assertFalse(report["eligible_for_game_change"])
        self.assertIsNone(report["predicate_ms"])
        self.assertIsNone(report["unity_draws"])

    def test_reject_changed_release_and_changed_provenance(self):
        original = d.read(d.prior.prior.PUBLIC/"section-path.json")
        for change in ({"attempts":2011896},{"accepted_pairs":1},{"distance_calls":2342774}):
            row = deepcopy(original)
            row["observed"].update(change)
            with patch.object(d,"read",return_value=row),self.assertRaises(ValueError):
                d.report()

    def test_reject_changed_shared_body_evidence(self):
        for targets in ((100,101,200),(100,100,201)):
            s = Mock()
            s.destination.side_effect = targets
            with self.assertRaisesRegex(ValueError,"shared bodies"):
                d._aliases(s,Mock(),200)

    def test_cli_failure_never_echoes_input_path(self):
        with patch("sys.argv",["deck_sites","--game","private-root"]),patch("sys.stderr") as stderr,\
                patch.object(d,"verify_sites",side_effect=OSError("private-root")),self.assertRaises(SystemExit):
            d.main()
        self.assertNotIn("private-root",str(stderr.write.call_args_list))

    @unittest.skipUnless(os.getenv("ADMIRAL_GAME"),"Optional installed-site verification")
    def test_pinned_sites(self):
        sites = d.report(Path(os.environ["ADMIRAL_GAME"]))["verified_sites"]
        self.assertEqual((sites["build"],sites["prior_instructions"]),(20510515,131))
        self.assertEqual((sites["instructions"],sites["calls"],sites["branches"]),(289,40,22))
        self.assertEqual((sites["specializations"],sites["generic_contexts"]),(8,13))
        self.assertEqual(sites["shared_bodies_witnessed"],2)
        self.assertFalse(sites["transform_stability_proved"])
        self.assertIsNone(sites["engine_draw_counts_observed"])


if __name__=="__main__":
    unittest.main()
