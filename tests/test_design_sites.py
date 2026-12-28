"""PERF-12. Test the offline review contract without game data or Capstone."""
from contextlib import redirect_stderr, redirect_stdout
import io
import json
from pathlib import Path
from types import SimpleNamespace
from unittest import TestCase, main
from unittest.mock import patch

from tools import design_sites as d


def layout():
    # Only the selected fields and the gap affect this synthetic switch.
    cases = [0]*91
    for k,(_,offset,*_) in d.FIELDS.items():
        cases[k-1] = offset
    cases[46:59] = [6314]*13
    return list(d.STATUS),list(range(12)),cases


def model(months,selected=True,deletable=True,buildable=True):
    return d.deletion_screen(months,selected=selected,deletable=deletable,buildable=buildable)


class DesignSites(TestCase):
    def test_status_and_identity_have_distinct_fields(self):
        names,values,table = layout()
        self.assertEqual((names[0],names[1],names[7],names[10]),("None","Normal","Erased","Refit"))
        self.assertEqual(d._layout(names,values,table),dict(
            id=1,designId=2,shipType=3,refitProgress=6,isRefitPaused=7,isRefitSimple=8,
            refitDesignName=9,isSharedDesign=44,refitDesignListID=45,isReparationDesign=46,
            playerName=62,dateCreated=64,status=66,dateCreatedRefit=91))

    def test_swapped_renumbered_or_missing_status(self):
        for i,j in ((7,0),(10,1),(1,7)):
            names,values,table = layout()
            names[i],names[j] = names[j],names[i]
            with self.assertRaises(ValueError):
                d._layout(names,values,table)
        for replacement in (0,6,8,True):
            names,values,table = layout()
            values[7] = replacement
            with self.assertRaises(ValueError):
                d._layout(names,values,table)
        names,values,table = layout()
        with self.assertRaises(ValueError):
            d._layout(names[:-1],values,table)

    def test_skip_gap_wrong_design_id_and_shifted_status_rejected(self):
        for slot in (1,2,3,6,7,8,9,44,45,46,47,53,59,62,64,66,91):
            names,values,table = layout()
            table[slot-1] += 1
            with self.subTest(slot=slot), self.assertRaises(ValueError):
                d._layout(names,values,table)
        names,values,table = layout()
        with self.assertRaises(ValueError):
            d._layout(names,values,table[:-1])

    def test_age_bounds_exhaustive_ten_years(self):
        counts = {k:0 for k in ("retain_on_age","draw_dependent","delete_on_age")}
        for months in range(121):
            expected = "retain_on_age" if months<63 else "draw_dependent" if months<72 else "delete_on_age"
            self.assertEqual(model(months),expected)
            counts[expected] += 1
        self.assertEqual(tuple(counts.values()),(63,9,49))

    def test_nonbuildable_bypasses_age_only_after_selection(self):
        for m in (0,1,49,62,63,71,72,125):
            for eligible in (True,False):
                for picked in (True,False):
                    result = model(m,picked,eligible,False)
                    self.assertEqual(result,"delete_without_age_test" if picked and eligible else "skipped")

    def test_missing_guard_is_never_a_negative_result(self):
        for value in (None,1,0,"true",[]):
            for field in ("selected","deletable","buildable"):
                with self.assertRaises(ValueError):
                    model(12,**{field:value})
        for m in (-1,True,2.5,float("nan"),2**31):
            with self.assertRaises(ValueError):
                model(m)

    def test_ambiguous_direct_target_and_misdirected_branch(self):
        # No code bytes needed to check the target and relative branch guards.
        site = object.__new__(d._Sites)
        site.targets,site.calls,site.branches = {12:{"one","two"}},0,0
        site.destination = lambda *_:12
        with self.assertRaises(ValueError):
            site.call(1,2,"one")
        site.targets[12] = {"one"}
        self.assertEqual(site.call(1,2,"one"),12)
        site.branch(7,4,"je",5)
        with self.assertRaises(ValueError):
            site.branch(7,4,"je",6)
        self.assertEqual((site.calls,site.branches),(1,1))

    def test_unsupported_build_stops_before_static_analysis(self):
        with patch.object(d,"_index",side_effect=ValueError("pin mismatch")), \
                patch.object(d,"_store") as check_store:
            with self.assertRaises(ValueError):
                d.verify_game(Path("synthetic"))
            check_store.assert_not_called()

    def test_cli_cannot_promote_a_trial_or_leak_path(self):
        data = SimpleNamespace(observed={1:None},calls=1,branches=1,callbacks=1)
        out = io.StringIO()
        with patch.object(d,"_Sites",return_value=data),patch.object(d,"_store",return_value=d._layout(*layout())), \
                patch.object(d,"_identity") as identity,patch.object(d,"_management") as manage, \
                patch("sys.argv",["tool","--game","private-input"]),redirect_stdout(out):
            d.main()
        identity.assert_called_once_with(data)
        manage.assert_called_once_with(data)
        result = json.loads(out.getvalue())
        self.assertNotIn("private-input",out.getvalue())
        self.assertTrue(result["schedule"]["refit_before_management_before_save"])
        self.assertEqual((result["schedule"]["refit_resume"],result["schedule"]["manage_resume"]),(18,21))
        self.assertEqual(result["admitted_trials"],0)
        self.assertFalse(result["eligible_for_timing"])
        for key in ("observed_deletions","observed_starts","reason","refit_validity","completion"):
            self.assertIsNone(result[key])

    def test_failure_has_no_partial_result(self):
        out,err = io.StringIO(),io.StringIO()
        with patch.object(d,"verify_game",side_effect=ValueError("private detail")), \
                patch("sys.argv",["tool","--game","private-input"]),redirect_stdout(out),redirect_stderr(err), \
                self.assertRaises(SystemExit) as failure:
            d.main()
        self.assertEqual(failure.exception.code,2)
        self.assertFalse(out.getvalue())
        self.assertNotIn("private",err.getvalue())


if __name__=="__main__":
    main()
