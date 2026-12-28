"""Independent generated receipts and malformed continuity checks for RULE-12."""
from contextlib import redirect_stdout
from copy import deepcopy
from ctypes import c_float
from io import StringIO
import json
from math import fsum, sqrt
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch

from campaign import yard_continuity as y, yard_receipts as old


def single(x):
    return c_float(x).value


def roundtrip(data):
    return json.loads(json.dumps(data,sort_keys=True,allow_nan=False))


def by_id(row,key):
    return next(j for j in row["jobs"] if j["id"]==key)


def witness(result,i):
    return dict(month=i,anchor=y.anchor(result,i),invoice=deepcopy(result["rows"][i-1]["simulated"]))


def independent_total(groups):
    total = 0.
    for value in (0.,20836200.,190475.,0.,groups["upkeep"],groups["construction"],groups["repairs"],
                  groups["commissioning"],groups["refit"],8447519.,1200.,65000.):
        total = single(total+value)
    return total


def zero_repair(receipt):
    doc = receipt["invoice"]
    doc["returns"]["repairs"][0]["amount"] = 0.
    obs = doc["observed"]
    obs["groups"]["repairs"] = 0.
    obs["expenses"] = independent_total(obs["groups"])
    obs["income"] = single(obs["allocation"]-obs["expenses"])
    obs["after"] = obs["closing"] = single(obs["before"]+obs["income"])
    return receipt


class WorkTests(TestCase):
    def test_independent_seven_postings(self):
        # No fleet or rollup helper generates expected prices, durations or cash.
        rows = y.report(y.example())["rows"]
        money = 100000104.
        oak = 0.
        ash = 20.
        unloaded = single(single(single(single(single(sqrt(12800))*single(.6))/single(.7))*single(.1))+5)
        limits = [19000,19000/.99,19000,19000/1.01,19000/1.01,19000/1.01,18999]
        for m,(row,limit,work) in enumerate(zip(rows,limits,[13000,19000,19000,19000,13000,19000,19000],strict=True),1):
            active = m>1 and m!=5
            scale = single(1+single(work/single(limit))) if work>limit else 1.
            expected = dict(construction=single(8000000*scale),commissioning=0.,refit=0.,
                            repairs=single(single(50000000/12)*.5*scale) if m>1 else 0.,
                            upkeep=single(single(252000*scale)+60000+(195000 if m==1 else 0)))
            self.assertEqual((row["load"]["limit"],row["load"]["tons"]),(limit,work))
            self.assertEqual(row["load"]["multiplier"],scale)
            self.assertEqual(sum(r["active_tons"] for r in row["jobs"]),work)
            watched,repair = by_id(row,"oak"),by_id(row,"ash")
            duration = round(single(unloaded*scale))
            oak = single(oak+single(100/duration))
            if active:
                ash = single(ash+single(100/round(single(single(12*single(.45))*scale))))
            self.assertEqual((watched["duration"],watched["closing_remaining_pp"]),(duration,100.-oak))
            self.assertEqual(repair["closing_remaining_pp"],100.-ash if m>1 else 0.)
            self.assertEqual(repair["at_charge"]["paused"],m==5)
            payment = row["simulated"]["observed"]
            self.assertEqual(payment["groups"],expected)
            expenses = independent_total(expected)
            credit = single(42000000-expenses)
            end = single(money+credit)
            self.assertEqual(payment["expenses"],expenses)
            self.assertEqual(payment["income"],credit)
            self.assertEqual((payment["before"],payment["after"]),(money,end))
            self.assertEqual(row["cash_change"],end-money)
            self.assertEqual(row["posting_rounding"],(end-money)-credit)
            self.assertIsNone(row["live_payment"])
            money = end
        self.assertEqual(money,85125080.)
        self.assertEqual(rows[-1]["quote"]["items"]["oak"]["construction"],8000000*(1+19000/18999))
        self.assertEqual(rows[-1]["expense_lines"]["construction"],16000422.)
        self.assertEqual(rows[0]["posting_rounding"],-4.)
        self.assertEqual(rows[-1]["rounding"]["groups"]["upkeep"],-.03125)
        self.assertEqual(rows[-1]["rounding"]["expenses"],2.25)
        self.assertEqual(rows[-1]["rounding"]["income"],0.)

    def test_fixed_limit_independent_from_posting_functions(self):
        for case in ("work99","100","work101"):
            for plan in ("control","continuous","interrupt"):
                ledger = y.report(y.example(case,plan))
                cash,total = 100000104.,0.
                for row in ledger["rows"]:
                    month = row["month"]
                    above = case=="work101"
                    end = 7 if above else 5+int(plan=="interrupt")
                    repairing = plan!="control" and 2<=month<=end
                    stalled = plan=="interrupt" and month==5
                    overloaded = above and repairing and not stalled
                    costs = dict(construction=16080000 if overloaded else 8000000,
                                 repairs=(4187500 if overloaded else 2083333.375) if repairing else 0.,
                                 upkeep=(566520 if overloaded else 312000) if repairing else 507000,
                                 commissioning=0.,refit=0.)
                    actual = row["simulated"]["observed"]
                    self.assertEqual(actual["groups"],costs)
                    expense = independent_total(costs)
                    self.assertEqual(actual["expenses"],expense)
                    total+=expense
                    cash = single(cash+single(42000000-expense))
                    self.assertEqual(cash,actual["closing"])
                self.assertEqual(total,ledger["totals"]["summed_expenses"])
                self.assertEqual(cash-100000104.,ledger["totals"]["cash_change"])

    def test_preserves_original_fleet_quotes_and_progress(self):
        for case in old.LIMITS:
            for plan in old.PLANS:
                new = y.report(y.example(case,plan))["rows"]
                for row,base in zip(new,old.simulate(case,plan),strict=True):
                    self.assertEqual(row["load"]["tons"],base["active_tons"])
                    self.assertEqual(row["load"]["limit"],base["limit"])
                    self.assertEqual(row["before_orders"]["items"]["oak"]["construction"],base["pre_quote"])
                    self.assertEqual(row["quote"]["items"]["oak"]["construction"],base["quote"])
                    self.assertAlmostEqual(row["quote"]["total"],base["charged"],places=5)
                    for key in ("oak","ash"):
                        job = by_id(row,key)
                        self.assertEqual(job["closing"]["status"],base[key]["next_status"])
                        self.assertEqual(job["closing"]["progress"],base[key]["next_progress"])

    def test_one_single_on_either_side(self):
        for delta,cost,duration in ((-.001953125,8e6,15),(0,8e6,15),(.001953125,16e6,29)):
            cfg = y.example("100")
            cfg["roster"][1]["design"]["tons"]+=delta
            row = y.report(cfg,until=2)["rows"][1]
            self.assertEqual(row["load"]["read_tons"],19000+delta)
            self.assertEqual(row["expense_lines"]["construction"],cost)
            self.assertEqual(by_id(row,"oak")["duration"],duration)
        cfg = y.example("100")
        cfg["roster"][1]["design"]["tons"]+=.0002
        with self.assertRaisesRegex(ValueError,"threshold side"):
            y.report(cfg)

    def test_the_first_affected_month_is_specific_to_the_mechanism(self):
        cases = y.study()["cases"]
        for lower in ("99","100","work99"):
            self.assertIsNone(cases[lower]["active_minus_control"]["installment"])
            self.assertEqual(cases[lower]["pause_minus_active"]["cash"]["month"],6)
            self.assertEqual(cases[lower]["pause_minus_active"]["repair_remaining"]["month"],5)
        for higher in ("101","work101"):
            self.assertEqual(cases[higher]["active_minus_control"]["installment"]["month"],2)
            self.assertEqual(cases[higher]["pause_minus_active"]["cash"]["month"],5)
        delta = cases["changing"]["active_minus_control"]
        self.assertEqual((delta["work"]["month"],delta["cash"]["month"]),(2,2))
        self.assertEqual((delta["remaining"]["month"],delta["installment"]["month"]),(4,4))
        self.assertEqual(cases["101"]["closing_cash"],cases["work101"]["closing_cash"])

    def test_paired_timing_treatments_are_local_only(self):
        result = y.report(y.example())
        self.assertEqual(result["totals"]["first_alternative_charge"],
                         dict(before_orders=5,prior_load=5,prior_port=4,prior_both=4,
                              after_progress=None,zero_paused_repair=5))
        fourth,paused,restarted = result["rows"][3:6]
        self.assertIsNone(result["rows"][0]["alternatives"]["prior_port"])
        self.assertEqual(fourth["alternatives"]["prior_port"]["groups"]["construction"],8000000.)
        self.assertEqual(fourth["alternatives"]["prior_port"]["closing_difference"],10438688.)
        self.assertEqual(paused["alternatives"]["prior_load"]["load"]["tons"],19000)
        self.assertEqual(paused["alternatives"]["zero_paused_repair"]["returns"]["repairs"],
                         [dict(id="ash",amount=0.)])
        self.assertEqual(paused["simulated"]["observed"]["closing"],restarted["simulated"]["observed"]["opening"])
        self.assertEqual(restarted["alternatives"]["prior_load"]["load"]["tons"],13000)
        self.assertEqual(restarted["expense_lines"]["repairs"],4187500.)

    def test_pause_and_unpause_are_one_job(self):
        result = y.report(y.example())
        history = [by_id(row,"ash") for row in result["rows"]]
        self.assertIsNone(history[0]["job"])
        self.assertTrue(all(j["job"]==dict(kind="Repairing",vessel="ash",since=2) for j in history[1:]))
        paid = history[4]
        self.assertIsNone(paid["duration"])
        self.assertEqual(paid["charges"],{"repairs":2083333.375})
        self.assertEqual(paid["active_tons"],0.)
        self.assertEqual(history[3]["closing"]["progress"],paid["closing"]["progress"])
        self.assertEqual(history[5]["opening"],paid["closing"])
        self.assertGreater(history[5]["closing"]["progress"],paid["closing"]["progress"])
        self.assertEqual(sum(j["charges"].get("repairs",0) for j in history),
                         result["checkpoint"]["state"]["billed"]["ash"]["repairs"])

    def test_admission_still_blocks_overload(self):
        for case,did_start in (("work99",True),("100",True),("work101",False)):
            cfg = y.example(case,"control")
            cfg["roster"][1]["design"]["status"]="Planned"
            cfg["actions"]=[dict(month=1,vessel="ash",kind="build")]
            result = y.report(cfg,until=1)["rows"][0]
            self.assertEqual(result["rejected"],int(not did_start))
            self.assertEqual(by_id(result,"ash")["at_charge"]["status"],"Building" if did_start else "Planned")
            self.assertEqual("construction" in by_id(result,"ash")["charges"],did_start)
            if not did_start:
                self.assertEqual(result["orders"],["rejected ash capacity"])
                self.assertEqual(result["load"]["tons"],13000)

    def test_two_same_design_hulls_with_shifted_selector_positions(self):
        cfg = y.example()
        twin = deepcopy(cfg["roster"][1])
        twin["id"]="wood"
        cfg["roster"].append(twin)
        rows = y.report(cfg)["rows"]
        first,second = [r["simulated"]["returns"] for r in rows[:2]]
        self.assertEqual([v["id"] for v in first["upkeep"]],["ash","pine","reef","wood"])
        self.assertEqual([v["id"] for v in second["upkeep"]],["pine","reef","wood"])
        self.assertEqual([v["id"] for v in second["repairs"]],["ash"])
        self.assertEqual(by_id(rows[1],"wood")["charges"],{"upkeep":195000.})
        self.assertEqual(by_id(rows[1],"ash")["charges"],{"repairs":2083333.375})

    def test_build_pause_completion_crew_and_retirement(self):
        cfg = y.example("100","control")
        cfg["roster"][0]["design"]["progress"]=99.
        cfg["actions"]=[dict(month=i,vessel="oak",kind=k) for i,k in ((1,"pause"),(2,"resume"),(6,"scrap"))]
        result = y.report(cfg)
        jobs = [by_id(r,"oak") for r in result["rows"]]
        self.assertEqual(jobs[0]["charges"],{"upkeep":108000.})
        self.assertEqual(jobs[0]["job_remaining_pp"],1.)
        self.assertEqual(jobs[1]["charges"],{"construction":8e6})
        self.assertEqual(jobs[1]["job_remaining_pp"],0.)
        self.assertEqual(jobs[1]["closing_remaining_pp"],100.)
        self.assertEqual(jobs[2]["job"],dict(kind="Commissioning",since=3,vessel="oak"))
        self.assertEqual(jobs[3]["charges"],{"commissioning":5600000.})
        self.assertEqual(jobs[4]["charges"],{"upkeep":720000.})
        self.assertEqual(jobs[5]["charges"],{})
        self.assertEqual(jobs[6]["closing"]["status"],"Scrapped")
        self.assertEqual(result["checkpoint"]["state"]["navy"]["crew"],700)
        self.assertEqual(result["checkpoint"]["state"]["navy"]["commissioned"],1)

    def test_refit_has_two_groups_and_a_pause_disables_one(self):
        cfg = y.example("100","control")
        cfg["actions"]=[dict(month=1,vessel="ash",kind="refit",months=4,simple=True),
                        dict(month=2,vessel="ash",kind="pause"),
                        dict(month=3,vessel="ash",kind="resume")]
        jobs = [by_id(r,"ash") for r in y.report(cfg)["rows"]]
        self.assertEqual(set(jobs[0]["charges"]),{"refit","upkeep"})
        self.assertEqual(set(jobs[1]["charges"]),{"upkeep"})
        self.assertEqual(jobs[1]["job"],jobs[2]["job"])
        self.assertEqual(jobs[2]["charges"]["refit"],single(single(50e6/12)*single(.05)))
        self.assertEqual(jobs[4]["closing"]["status"],"Normal")

    def test_same_hull_new_repair_has_new_start(self):
        cfg = y.example("100","continuous")
        cfg["actions"].append(dict(month=6,vessel="ash",kind="repair"))
        rows = y.report(cfg)["rows"]
        self.assertEqual(by_id(rows[4],"ash")["closing"]["status"],"Normal")
        self.assertEqual(by_id(rows[5],"ash")["job"]["since"],6)
        self.assertEqual(rows[4]["alternatives"]["after_progress"]["returns"]["repairs"],[])


class EvidenceTests(TestCase):
    def test_all_restarts_survive_sorted_json(self):
        count = 0
        for case in y.CASES:
            for plan in y.PLANS:
                config = y.example(case,plan)
                expected = y.report(config)
                for month in range(config["months"]+1):
                    mark = y.report(config,until=month)["checkpoint"]
                    resumed = y.report(roundtrip(config),checkpoint=roundtrip(mark))
                    self.assertEqual(y.digest(resumed),y.digest(expected))
                    count += 1
        self.assertEqual(count,144)

    def test_changed_checkpoint_or_frozen_inputs(self):
        config = y.example()
        checkpoint = y.report(config,until=5)["checkpoint"]
        for mutate in (
            lambda r:r.update(month=4),lambda r:r.update(month=True),lambda r:r.update(extra=True),
            lambda r:r["state"].update(cash=100.),
            lambda r:r["state"]["jobs"]["ash"].update(since=5),
            lambda r:r["state"]["navy"]["hulls"]["ash"].update(paused=False),
            lambda r:r["state"]["order"].reverse(),
            lambda r:r["state"]["billed"]["oak"].update(construction=0.),
            lambda r:r["state"]["previous"].update(tons=19000)):
            mark = deepcopy(checkpoint)
            mutate(mark)
            with self.assertRaises(ValueError):
                y.report(config,checkpoint=mark)
        with self.assertRaises(ValueError):
            y.report(config,checkpoint=checkpoint,until=4)
        for change in (lambda c:c["ports"][-1].update(factor=1.),
                       lambda c:c["roster"].reverse(),lambda c:c.update(owner="south"),
                       lambda c:c["roster"][0]["design"].update(price=121e6),
                       lambda c:c["actions"].pop()):
            updated = deepcopy(config)
            change(updated)
            with self.assertRaisesRegex(ValueError,"Changed opening"):
                y.report(updated,checkpoint=checkpoint)

    def test_whole_ledger_including_supplied_zero_must_replay(self):
        config = y.example()
        result = y.report(config)
        self.assertEqual(y.audit(config,roundtrip(result))["months"],7)
        for change in (lambda r:r["rows"].pop(4),lambda r:r["rows"].reverse(),
                       lambda r:r["rows"][0]["jobs"][0].update(active_tons=0),
                       lambda r:r["rows"][1]["jobs"][0].update(id="ash"),
                       lambda r:r["rows"][1]["simulated"]["returns"]["upkeep"].reverse(),
                       lambda r:r["rows"][1]["simulated"]["returns"]["repairs"].pop(),
                       lambda r:r["rows"][2]["simulated"]["returns"]["construction"][0].update(id="ash"),
                       lambda r:r["rows"][4]["simulated"]["observed"].update(income=0),
                       lambda r:r["rows"][4].update(live_payment=0),
                       lambda r:r.update(holdout_eligible=True)):
            changed = deepcopy(result)
            change(changed)
            with self.assertRaises(ValueError):
                y.audit(config,changed)
        partial = y.report(config,until=5)
        self.assertFalse(partial["complete"])
        with self.assertRaisesRegex(ValueError,"Wrong stop"):
            y.audit(config,partial)
        self.assertEqual(y.audit(config,partial,until=5)["months"],5)

    def test_supplied_zero_and_missing_stay_distinct(self):
        config = y.example()
        result = y.report(config)
        supplied = [witness(result,2),zero_repair(witness(result,5))]
        copy = deepcopy(supplied)
        review = y.compare_payments(config,supplied)
        self.assertEqual(copy,supplied)
        self.assertEqual((review["supplied"],review["missing"],review["first_difference"]),(2,5,5))
        self.assertIsNone(review["rows"][0]["comparison"])
        self.assertEqual(review["rows"][1]["comparison"]["different_items"],[])
        discrepancy = review["rows"][4]["comparison"]
        self.assertEqual(discrepancy["different_items"],[dict(group="repairs",id="ash",difference=-2083333.375)])
        self.assertEqual(discrepancy["cash_difference"],
                         result["rows"][4]["alternatives"]["zero_paused_repair"]["closing_difference"])
        self.assertTrue(all(r["live_payment"] is None for r in review["rows"]))
        self.assertEqual(y.report(config),result)
        self.assertEqual(y.compare_payments(config,[])["missing"],7)
        for obj in (result,review):
            self.assertEqual(obj["live_payments"],0)
            self.assertFalse(obj["clean_acceptance_eligible"] or obj["holdout_eligible"])

    def test_balanced_group_cannot_hide_swapped_hull_payments(self):
        config = y.example()
        receipt = witness(y.report(config),2)
        items = receipt["invoice"]["returns"]["upkeep"]
        items[0]["amount"],items[1]["amount"] = items[1]["amount"],items[0]["amount"]
        found = y.compare_payments(config,[receipt])
        self.assertEqual(found["first_difference"],2)
        correction = found["rows"][1]["comparison"]
        self.assertEqual(correction["cash_difference"],0)
        self.assertEqual([m["id"] for m in correction["different_items"]],["pine","reef"])
        self.assertEqual(fsum(m["difference"] for m in correction["different_items"]),0.)

    def test_unbound_witnesses(self):
        config = y.example()
        result = y.report(config)
        a,b = witness(result,2),witness(result,3)
        for items in ([a,a],[b,a],[dict(a,month=3)],[dict(a,anchor="x")],None):
            with self.assertRaises(ValueError):
                y.compare_payments(config,items)
        for change in (lambda x:x.update(phase="quote"),lambda x:x.update(scope="diagnostic"),
                       lambda x:x["roster"][0].update(id=1),lambda x:x["roster"][0].update(slot=1),
                       lambda x:x["returns"]["repairs"].clear(),lambda x:x["returns"]["upkeep"].reverse(),
                       lambda x:x["observed"].update(closing=0),lambda x:x.update(transfers=None)):
            trial = deepcopy(a)
            change(trial["invoice"])
            with self.assertRaises(ValueError):
                y.compare_payments(config,[trial])

    def test_future_orders_cannot_overwrite_the_prefix(self):
        config = y.example()
        updated = deepcopy(config)
        updated["ports"][6]["factor"]=2.
        self.assertEqual(y.report(config,until=6)["rows"],y.report(updated,until=6)["rows"])
        self.assertNotEqual(y.report(config)["totals"],y.report(updated)["totals"])

    def test_input_and_command_guards(self):
        for change in (lambda x:x.update(scope="clean"),lambda x:x.update(build=1),lambda x:x.update(months=True),
                       lambda x:x.update(unknown=[]),lambda x:x.update(opening_cash=.1),
                       lambda x:x["roster"].append(x["roster"][0]),
                       lambda x:x["roster"][0].update(id=1),lambda x:x["roster"][0].update(item=1),
                       lambda x:x["roster"][0]["design"].update(source="slot_1"),
                       lambda x:x["roster"][1]["design"].update(price=float("nan")),
                       lambda x:x["inputs"].update(yard_months=1),
                       lambda x:x["ports"].pop(),lambda x:x["ports"][3].update(month=2),
                       lambda x:x["ports"][4].update(factor=float("inf")),
                       lambda x:x["actions"].reverse(),lambda x:x["actions"].append(x["actions"][-1]),
                       lambda x:x["actions"][1].update(kind="resume"),
                       lambda x:x["actions"][2].update(kind="pause"),
                       lambda x:x["actions"][2].update(vessel="unknown")):
            config = y.example()
            change(config)
            with self.assertRaises(ValueError):
                y.report(config)

    def test_aggregate_and_cli(self):
        expected = y.study()
        self.assertEqual(expected["simulated_postings"],126)
        self.assertEqual(expected["stock_gate"],"inconclusive")
        self.assertEqual(expected,y.read(Path(__file__).resolve().parents[1]/"research"/"yard-continuity.json"))
        for args,key in ((["--until","0"],"cash_change"),(["--checkpoint-only"],"state"),
                         (["--details"],"rows"),(["--opening-only"],"inputs")):
            stream = StringIO()
            with redirect_stdout(stream),patch("sys.argv",["yard_continuity",*args]):
                y.main()
            self.assertIn(key,json.loads(stream.getvalue()))
        with patch("sys.argv",["yard_continuity","--config","unused","--case","99"]),patch("sys.stderr"),self.assertRaises(SystemExit):
            y.main()
