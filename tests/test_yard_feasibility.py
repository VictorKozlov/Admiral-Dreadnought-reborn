"""Prospective ECO-07 planning only. No campaign files or orders."""
from contextlib import redirect_stdout
from copy import deepcopy
from io import StringIO
from itertools import product
import json
from unittest import TestCase
from unittest.mock import patch

from campaign import yard_feasibility as yard


def one():
    d = yard.example()
    d["candidates"] = d["candidates"][-1:]
    return d, d["candidates"][0]


class YardFeasibility(TestCase):
    def test_exact_above_below_and_control(self):
        d = yard.example()
        before = deepcopy(d)
        result = yard.plan(d)
        self.assertEqual(d,before)
        self.assertEqual(result["port_addition_tons"],[5500,5500])
        self.assertEqual(result["implied_adjusted_home_tons"],[50000,50000])
        for key,expected in (("99",18810),("100",19000),("101",19190)):
            row = result["plans"][result["screened"][key]]
            self.assertEqual(row["work_tons"],[expected,expected])
            self.assertEqual(row["percent_now"],[int(key)]*2)
        self.assertEqual(result["geometry"]["equal"],"1*elm")
        self.assertEqual(result["choice"],"1*pine")
        self.assertEqual(result["plans"]["1*pine"]["post_sides"],["below","above"]*2)
        self.assertEqual(result["plans"]["control"]["post_sides"],["below"]*4)
        self.assertIsNone(result["orders_accepted"])
        self.assertFalse(result["invoice_verified"])

    def test_display_precision_forbids_equality_and_touching(self):
        d,row = one()
        d.update(work_error=.5,limit_error=.5)
        row.update(tons=6001)
        r = yard.plan(d)
        self.assertIsNone(r["geometry"]["equal"])
        self.assertIsNone(r["geometry"]["above"])
        self.assertEqual(r["geometry"]["ambiguous"],"1*pine")
        self.assertEqual(r["decision"],"no_crossing")
        row.update(tons=6001.1,tons_error=.1)
        self.assertEqual(yard.plan(d)["decision"],"no_crossing")
        row["tons_error"] = .09
        self.assertEqual(yard.plan(d)["choice"],"1*pine")

    def test_counts_and_uncertainties_scale_together(self):
        d,row = one()
        d["cash"]["funds"] = 2e8
        row.update(tons=2050, count=3, tons_error=50)
        r = yard.plan(d)
        self.assertEqual(r["all_listed_work_tons"],[19000,19300])
        self.assertEqual(r["geometry"]["ambiguous"],"3*pine")
        self.assertIsNone(r["choice"])
        row.update(tons_error=49)
        self.assertEqual(yard.plan(d)["choice"],"3*pine")
        row.update(count=2)
        self.assertIsNone(yard.plan(d)["geometry"]["above"])

    def test_existing_1890_geometry_cannot_support_the_proposed_control(self):
        # Published February nominal quantities, plus a hypothetical 9500 t job.
        d,row = one()
        d.update(active_tons=2196,limit_tons=77936,yard_tons=9500,drift_per_month=None)
        d["watch"].update(tons=2196,min_months=9,progress_max_pp=66.667,base_monthly=477912)
        row.update(tons=9500)
        r = yard.plan(d)
        self.assertEqual(r["port_addition_tons"],[68436,68436])
        self.assertEqual(r["all_listed_work_tons"],[11696,11696])
        self.assertFalse(r["timing"]["oak"])
        self.assertEqual(r["decision"],"no_crossing")

    def test_drift_invalidates_only_the_last_crossing(self):
        d,_ = one()
        d["drift_per_month"] = 64
        r = yard.plan(d)
        self.assertEqual(r["decision"],"blocked")
        self.assertEqual(r["screened"]["above"],"1*pine")
        self.assertIsNone(r["choice"])
        self.assertEqual(r["plans"]["1*pine"]["unsafe_phases"],["resumed"])
        self.assertEqual(r["limits_tons"]["resumed"],[18808,19192])
        d["drift_per_month"] = 63
        self.assertEqual(yard.plan(d)["choice"],"1*pine")

    def test_unknown_drift_and_commands_stay_unknown(self):
        d,row = one()
        d["cash"]["funds"] = 2e8
        d["drift_per_month"] = None
        row.update(start=None,pause=None,resume=None)
        r = yard.plan(d)
        self.assertEqual(r["decision"],"pending")
        self.assertIsNone(r["choice"])
        self.assertIsNone(r["limits_tons"]["active"])
        self.assertEqual(r["crossing"]["pending"],"1*pine")
        self.assertEqual(r["plans"]["1*pine"]["unknown"],
                         ["drift_bounded","pine.pause","pine.resume","pine.start"])
        self.assertEqual(r["plans"]["1*pine"]["post_sides"],["below",None,None,None])
        row["pause"] = False
        self.assertEqual(yard.plan(d)["decision"],"blocked")

    def test_usable_combination_outranks_exact_unavailable_batch(self):
        d = yard.example()
        ash,elm,pine = d["candidates"]
        pine["pause"] = False
        ash.update(tons=3060,active_monthly=1e6)
        elm.update(tons=3140,active_monthly=1e6)
        r = yard.plan(d)
        self.assertEqual(r["geometry"]["101"],"1*pine")
        self.assertEqual(r["choice"],"1*ash+1*elm")
        self.assertEqual(r["plans"][r["choice"]]["work_tons"],[19200,19200])
        d["candidates"].reverse()
        self.assertEqual(yard.plan(d),r)

    def test_mixed_pools_ties_and_noninteger_targets(self):
        d,row = one()
        row.update(tons=3100,count=2)
        d["candidates"].append(dict(row,name="ash",count=1,tons=6200,
                                    active_monthly=4000000,paused_monthly=200000))
        self.assertEqual(yard.plan(d)["choice"],"1*ash")
        d["candidates"][1]["upfront"] = 1
        self.assertEqual(yard.plan(d)["choice"],"2*pine")

    def test_nonfinishing_target_and_pressure_use_distinct_exposures(self):
        d,row = one()
        d["watch"].update(min_months=5,progress_max_pp=19.999)
        row.update(min_months=3,progress_max_pp=33)
        r = yard.plan(d)
        self.assertEqual(r["timing"],{"oak":False,"pine":True})
        self.assertEqual(r["decision"],"blocked")
        d["watch"]["progress_max_pp"] = 19.99
        self.assertEqual(yard.plan(d)["decision"],"screened")
        row["min_months"] = 2
        self.assertEqual(yard.plan(d)["decision"],"blocked")
        row["min_months"] = None
        self.assertEqual(yard.plan(d)["decision"],"pending")

    def test_cash_control_all_costs_and_persistent_paused_repair(self):
        d,row = one()
        row["upfront"] = 2000
        # 2,000,000 + 2,000 + 2.01*(36,000,000 + 4,000,000 + 100,000)
        d["cash"]["funds"] = 87603000
        r = yard.plan(d)
        self.assertEqual(r["plans"]["1*pine"]["spend_ceiling"],82603000)
        self.assertEqual(r["plans"]["1*pine"]["reserve_headroom"],0)
        self.assertEqual(r["decision"],"screened")
        d["cash"]["funds"] -= .01
        self.assertEqual(yard.plan(d)["decision"],"blocked")
        row.update(kind="repair",paused_monthly=0)
        self.assertEqual(yard.plan(d)["plans"]["1*pine"]["spend_ceiling"],86422000)
        row.update(paused_monthly=None)
        self.assertEqual(yard.plan(d)["decision"],"pending")
        d["cash"]["funds"] = -1
        r = yard.plan(d)
        self.assertEqual(r["decision"],"blocked")
        self.assertIn("pine.paused_monthly",r["plans"]["1*pine"]["unknown"])

    def test_missing_or_changing_controls(self):
        for group,key in (("watch","base_monthly"),("watch","min_months"),
                          ("cash","other_sensitive_monthly"),("cash","reserve")):
            d,_ = one()
            d[group][key] = None
            self.assertEqual(yard.plan(d)["decision"],"pending")
        d,_ = one()
        d["background_stable"] = False
        self.assertEqual(yard.plan(d)["decision"],"blocked")
        d.update(watch=None,background_stable=True)
        self.assertEqual(yard.plan(d)["decision"],"blocked")
        d.update(candidates=[])
        self.assertEqual(yard.plan(d)["decision"],"no_crossing")

    def test_control_itself_must_be_strictly_below(self):
        d,_ = one()
        d["active_tons"] = d["limit_tons"]
        self.assertEqual(yard.plan(d)["decision"],"no_crossing")
        d["active_tons"] -= .5
        d["limit_error"] = .5
        self.assertEqual(yard.plan(d)["decision"],"no_crossing")

    def test_invalid_input_and_unsupported_admission(self):
        for key,x in (("name","oak"),("kind","build"),("min_months",False),("pause",1),
                      ("active_monthly",0),("count",1.5),("tons_error",6190),("resume","yes"),
                      ("upfront",-1),("progress_max_pp",float("nan"))):
            d,row = one()
            row[key] = x
            with self.assertRaises(ValueError):
                yard.plan(d)
        for key,x in (("active_tons",12999),("source","clean"),("limit_error",-1),
                      ("yard_tons",20000),("build",1),("invoice_verified",True)):
            d,_ = one()
            d[key] = x
            with self.assertRaises(ValueError):
                yard.plan(d)
        d,row = one()
        d["candidates"].append(dict(row))
        with self.assertRaises(ValueError):
            yard.plan(d)

    def test_excessive_search_fails_without_a_partial_verdict(self):
        with patch.object(yard,"MAX_BATCHES",2):
            with self.assertRaisesRegex(ValueError,"Narrow"):
                yard.plan(yard.example())

    def test_bound_preserves_best_results_in_independent_complete_grid(self):
        d = yard.example()
        d["cash"]["funds"] = 4e8
        d.update(work_error=.5,drift_per_month=10)
        for row,tons in zip(d["candidates"],(1200,2001,3191)):
            row.update(tons=tons,count=4)
        r = yard.plan(d)
        grid = [dict(zip(("ash","elm","pine"),q)) for q in product(range(5),repeat=3)]
        def total(counts):
            return 13000+sum(counts[row["name"]]*row["tons"] for row in d["candidates"])
        self.assertLess(r["cases_evaluated"],len(grid))
        for key,threshold in (("below",19000),("above",19000),("99",18810),("101",19190)):
            under = key in ("below","99")
            expected = min(abs(total(c)-threshold) for c in grid
                           if (total(c)<19000 if under else total(c)>19000))
            selected = r["plans"][r["screened"][key]]
            self.assertEqual(abs(total({**dict.fromkeys(grid[0],0),**selected["batch"]})-threshold),
                             expected)

    def test_cli_demo_and_template_are_json(self):
        for arg,expected in (("--demo",yard.plan(yard.example())),("--template",yard.example())):
            out = StringIO()
            with redirect_stdout(out):
                yard.main([arg])
            self.assertEqual(json.loads(out.getvalue()),expected)
