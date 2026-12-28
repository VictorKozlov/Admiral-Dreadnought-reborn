"""PERF-04. Test the public structural comparison and negative controls offline."""
from contextlib import redirect_stderr, redirect_stdout
from copy import deepcopy
import io
import json
from pathlib import Path
from unittest import TestCase, main
from unittest.mock import patch

from tools import trace_equivalence as t


def fixture():
    def row(slot,key):
        return [None,key]+[0]*(t.WIDTHS[slot]-2)
    first = [None]*35
    first[1],first[5],first[29] = 53,[0],1
    first[6] = []
    for i in range(10):
        x = row(6,b"germany" if not i else ("anonymous"+str(i)).encode())
        x[2:5] = [i==0,i!=0,True]
        first[6].append(x)
    for slot in (9,12,13,14):
        first[slot] = [row(slot,b"private-a"),row(slot,b"private-b")]
    first[18] = [[None,b"anonymous-event",b"private-a",True,[0],73,[],None]]
    a = deepcopy(first)
    a[5],a[29] = [1],2
    b = deepcopy(a)
    b[29] = 3
    return first,a,b


def compare(trio):
    # repr keeps type and ordering for these generated values. Real exits use
    # the timing reader's exact MessagePack encoding and require a round trip.
    return t.compare(*trio,repr)


class QuietTrace(TestCase):
    def test_same_outcome_never_creates_an_off_on_pair(self):
        same = compare(fixture())
        self.assertTrue(same["equivalent_except_timestamp"])
        self.assertEqual((same["compared_fields"],same["changed_count"]),(33,0))
        result = t.assemble(same,{})
        self.assertEqual(result["matched_pairs"],0)
        self.assertFalse(result["eligible_for_timing"])
        self.assertIsNone(result["trace_overhead_ms"])
        self.assertIsNone(result["stock_speedup"])

    def test_typed_fields_and_order_retained_even_when_keyed_records_match(self):
        trio = fixture()
        b = trio[2]
        b[6].reverse()
        b[9][0][9] = False
        b[34] = []
        result = compare(trio)
        self.assertEqual(result["changed_fields"],["Players","Provinces","CampaignDesignsUsage"])
        self.assertEqual(result["players"]["major_powers"]["changed_rows"],0)
        self.assertEqual(result["provinces"]["changed"]["oil"],1)
        self.assertFalse(result["equivalent_except_timestamp"])

    def test_event_seeds_cannot_be_dropped_or_imputed(self):
        trio = fixture()
        event = trio[1][18][0]
        event[5] = 72
        result = compare(trio)
        self.assertEqual(result["changed_fields"],["Events"])
        self.assertEqual(result["events"],dict(counts=[1,1],ordered_equal=False,
                         ordered_equal_excluding_seeds=True,different_seed_positions=1))
        event[3] = False
        self.assertFalse(compare(trio)["events"]["ordered_equal_excluding_seeds"])
        event[5] = True
        with self.assertRaises(ValueError):
            compare(trio)

    def test_new_membership_and_shared_changes_do_not_count_as_each_other(self):
        trio = fixture()
        trio[1][13][0][1] = b"fresh-left"
        trio[2][13][0][1] = b"fresh-right"
        trio[2][13][1][66] = 4
        result = compare(trio)
        self.assertEqual(result["surface"]["opening_keys_missing_at_exit"],[1,1])
        self.assertEqual(result["surface"]["new_keys"],[1,1])
        self.assertEqual(result["surface"]["shared_new_keys"],0)
        self.assertEqual(result["surface"]["common"]["rows"],1)
        self.assertEqual(result["surface"]["common"]["changed"]["status"],1)
        text = json.dumps(result)
        for forbidden in ("anonymous","private-","fresh-","germany"):
            self.assertNotIn(forbidden,text)

    def test_malformed_identity_controls_and_boundary(self):
        for slot,n,value in ((6,2,1),(6,4,False),(9,1,b"other"),(12,1,None),
                             (13,1,b"private-b"),(14,1,b"")):
            with self.subTest(slot=slot,n=n),self.assertRaises(ValueError):
                trio = fixture()
                trio[2][slot][0][n] = value
                compare(trio)
        for slot,value in ((0,0),(1,53.),(5,[True]),(5,[2])):
            with self.subTest(slot=slot),self.assertRaises(ValueError):
                trio = fixture()
                trio[1][slot] = value
                compare(trio)

    def test_bad_archive_seal_precedes_private_reduction(self):
        with patch.dict("sys.modules",msgpack=object()), \
                patch.object(t.verify,"folder",side_effect=lambda x:x), \
                patch.object(t.verify,"checked_file",side_effect=lambda x:x), \
                patch.object(t.verify,"_opening",return_value=("opening",[],None)), \
                patch.object(t.verify,"fingerprint",return_value="other"), \
                patch.object(t.audit,"detached") as detached:
            with self.assertRaisesRegex(ValueError,"Different archive"):
                t.detached(Path("private-fixture"))
            detached.assert_not_called()

    def test_pinned_public_counts_and_limits(self):
        report = t.report()
        self.assertEqual([r["refit_generator_starts"] for r in report["studies"]],[0,0])
        self.assertEqual([r["mode"] for r in report["studies"]],["trace","notice"])
        self.assertIsNone(report["static_sites"]["observed_draws"])
        self.assertFalse(report["clean_calibration"])
        result = report["outcome"]
        self.assertEqual((result["changed_count"],result["compared_fields"]),(18,33))
        self.assertEqual(result["players"]["major_powers"]["changed"]["cash"],10)
        self.assertEqual(result["provinces"]["changed"]["population_growth"],332)
        self.assertEqual(result["ports"]["changed"]["capacity_growth"],365)
        self.assertEqual(result["surface"]["new_keys"],[30,46])
        self.assertEqual(result["surface"]["shared_new_keys"],0)
        self.assertEqual(result["events"]["different_seed_positions"],2)

    def test_cannot_overwrite_report_or_mix_a_different_input(self):
        changed = t.report()
        changed["matched_pairs"] = 1
        with patch.object(t,"read",return_value=changed),self.assertRaises(ValueError):
            t.report()
        with patch.object(t,"detached",return_value={}),self.assertRaises(ValueError):
            t.report(archive_root=Path("fixture"))
        with patch.object(t,"verify_game",return_value={}),self.assertRaises(ValueError):
            t.report(game=Path("fixture"))

    def test_no_private_path_or_fallback_on_cli_failure(self):
        out,err = io.StringIO(),io.StringIO()
        with patch("sys.argv",["trace_equivalence","--archive-root","private-fixture"]), \
                patch.object(t,"detached",side_effect=OSError("private-fixture")), \
                redirect_stdout(out),redirect_stderr(err),self.assertRaises(SystemExit) as stopped:
            t.main()
        self.assertEqual(stopped.exception.code,2)
        self.assertEqual(out.getvalue(),"")
        self.assertNotIn("private-fixture",err.getvalue())


if __name__=="__main__":
    main()
