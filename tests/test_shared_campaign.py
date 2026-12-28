from copy import deepcopy
from io import StringIO
import json
from math import fsum
from pathlib import Path
import unittest
from unittest.mock import patch

from campaign import invoice_rollup as inv, province_events as pe, shared_campaign as s
from campaign.fleet import single as f


def wire(x):
    return json.loads(json.dumps(x,sort_keys=True,allow_nan=False))


def vessel(row,key):
    return next(j for j in row["yard"]["jobs"] if j["id"]==key)


def new_order(**kwargs):
    doc = s.proposal(**kwargs)
    doc["yard"]["actions"][0]["month"] = 1
    return doc


class SharedTests(unittest.TestCase):
    def test_neutral_control_matches_both_legacy_calculators(self):
        result = s.parity()
        self.assertEqual((result["province_postings"],result["yard_selections_and_jobs"],
                          result["yard_full_invoices"]),(7,7,1))
        self.assertEqual(result["neutral_closing"],222577568.)

    def test_only_one_balance_and_pool_are_persisted(self):
        cfg = s.example()
        prior = deepcopy(cfg)
        data = s.report(cfg)
        self.assertEqual(cfg,prior)
        self.assertEqual(s.audit(cfg,wire(data))["simulated_payments"],7)
        state = data["checkpoint"]["state"]
        self.assertNotIn("cash",state["work"])
        self.assertNotIn("crew",state["work"]["navy"])
        self.assertNotIn("upkeep",state["economy"])
        self.assertEqual(data["totals"]["cash"],state["economy"]["cash"])
        self.assertEqual(data["live_payments"],0)
        self.assertFalse(data["verified_game_replay"] or data["clean_acceptance_eligible"] or data["holdout_eligible"])

    def test_posting_independent_sequential_sum_and_quote_separation(self):
        data = s.report()
        cash = 56_529_352.
        for r in data["rows"]:
            payment = r["payment"]
            self.assertEqual(r["opening"]["cash"],cash)
            self.assertNotEqual(r["quote"]["credit"],r["posting"]["credit"])
            amount = r["posting"]["lines"]
            self.assertEqual((amount["ammunition"],amount["fuel"],amount["yard"]),(1200.,65000.,0.))
            self.assertEqual(r["crew"]["assigned_at_charge"],660)
            self.assertEqual(r["payment"]["inputs"]["training_max"],f(f(661+f(7250*f(1+f(.05-1))))*5500))
            for name in inv.GROUPS:
                total = sum(item["amount"] for item in payment["returns"][name])
                self.assertEqual(amount[name],f(total))
            expense = 0.
            for name in ("direct","research","training","yard","upkeep","construction","repairs",
                         "commissioning","refit","fee","ammunition","fuel"):
                expense = f(expense+amount[name])
            cash = f(cash+f(r["posting"]["budget"]-expense))
            self.assertEqual((expense,cash),(r["posting"]["expenses"],r["closing"]["cash"]))
        self.assertEqual(cash,168188416.)
        self.assertEqual(data["totals"]["spending"]["fuel"],7*65000)

    def test_shock_then_fee_and_overload(self):
        out = s.report()
        rows = out["rows"]
        self.assertEqual([r["month"] for r in rows if r["posting"]["loss_bill"]],[2,3])
        self.assertEqual([r["yard"]["load"]["side"] for r in rows],
                         ["under","under","at","over","under","over","over"])
        self.assertEqual((out["exposure"]["first_shortfall"]["month"],
                          out["exposure"]["first_restoration"]["month"]),(1,3))
        self.assertLess(rows[2]["opening"]["capacity"],1.)
        self.assertGreater(rows[2]["closing"]["capacity"],1.)
        self.assertEqual(vessel(rows[2],"oak")["charges"],{"construction":8e6})
        self.assertEqual(vessel(rows[3],"oak")["charges"],{"construction":16080000.})

    def test_interruption_freezes_progress_but_payment_survives(self):
        pair = s.compare(s.example("continuous"),s.example())
        middle = pair["changed"]["rows"]
        ash = [vessel(x,"ash") for x in middle]
        self.assertTrue(ash[4]["at_charge"]["paused"])
        self.assertEqual(ash[4]["opening"]["progress"],ash[4]["closing"]["progress"])
        self.assertGreater(ash[4]["charges"]["repairs"],0)
        self.assertEqual(ash[4]["active_tons"],0.)
        self.assertEqual(ash[5]["job"],ash[4]["job"])
        self.assertGreater(ash[5]["closing"]["progress"],ash[4]["closing"]["progress"])
        diff = pair["differences"]
        self.assertEqual(diff["first"]["work_tons"]["month"],5)
        self.assertEqual(diff["first"]["cash"]["month"],5)
        self.assertEqual(diff["cash_difference"],10_438_688.)
        self.assertEqual(fsum(diff["cash_terms"].values()),diff["cash_difference"])
        self.assertIsNone(diff["first"]["service"])

    def test_sign_and_damage_are_separate_from_charge(self):
        doc = s.example(year=1920,difficulty="hard")
        doc["province"]["campaign"]["orders"] = [-.1,.2,0,0,0,0,0]
        doc["province"]["events"] = [pe.hit("now",1,"before_post",1000)]
        result = s.report(doc)
        a = result["rows"][0]
        self.assertLess(a["order"],0)
        self.assertGreater(a["posting"]["shipping"],0)
        self.assertEqual(a["opening"]["capacity"],result["audit"][0]["billed"]["capacity"])
        self.assertLess(a["opening"]["capacity"],1.)
        self.assertEqual(s.audit(doc,result)["simulated_payments"],7)

    def test_blockade_and_local_damage_preserve_position_and_service(self):
        doc = s.example(year=1920)
        doc["province"]["events"] = pe.load_example()["events"]
        cfg = doc["province"]["campaign"]
        cfg["reloads"] = [pe.base.reset(cfg,3,.95)]
        r = s.report(doc)
        self.assertTrue(r["audit"][1]["blocked"])
        self.assertEqual(r["audit"][2]["after"]["fronts"]["r14"]["cached"],0.)
        self.assertGreater(r["rows"][2]["reload"]["prior_quote"]["lines"]["construction"],0)
        self.assertEqual(r["checkpoint"]["state"]["position"]["next_event"],5)
        self.assertEqual(s.report(doc,checkpoint=wire(s.report(doc,until=2)["checkpoint"])),r)


class AdmissionTests(unittest.TestCase):
    def test_real_prior_cash_changes_new_work(self):
        pair = s.compare(s.proposal(),s.proposal(order=.2))
        left,right = (pair[k]["rows"] for k in ("control","changed"))
        a,b = (x[1]["admission"]["proposals"][0] for x in (left,right))
        self.assertEqual((left[0]["closing"]["cash"],right[0]["closing"]["cash"]),(28809492.,26980692.))
        self.assertEqual(a["available"],left[0]["closing"]["cash"])
        self.assertEqual((a["prior_quotes"],a["installment_quote"]),(8507000.,20e6))
        self.assertTrue(a["accepted"])
        self.assertEqual(b["reason"],"cash")
        self.assertEqual(vessel(left[1],"elm")["charges"]["construction"],20e6)
        self.assertEqual(vessel(right[1],"elm")["charges"],{})
        self.assertEqual(vessel(left[-1],"oak")["closing"],vessel(right[-1],"oak")["closing"])
        diff = pair["differences"]
        self.assertEqual(diff["first"]["admission"]["month"],2)
        self.assertEqual(diff["first"]["service"]["month"],1)
        self.assertEqual(diff["cash_terms"]["construction"],120e6)
        self.assertEqual(diff["residual"],0.)

    def test_exact_funding_threshold_and_negative_cash(self):
        for cash,ok in ((28_507_000.,True),(28_506_998.,False),(0.,False),(-100e6,False)):
            with self.subTest(cash=cash):
                r = s.report(new_order(cash=cash),until=1)["rows"][0]
                a = r["admission"]
                self.assertEqual(a["available"],max(0,cash))
                self.assertEqual(a["proposals"][0]["accepted"],ok)
                self.assertGreater(vessel(r,"oak")["closing"]["progress"],0)
                self.assertEqual(vessel(r,"oak")["charges"],{"construction":8e6})

    def test_structural_rejections_are_not_cash_rejections(self):
        for reason in ("slots","size","capacity","crew"):
            doc = new_order(cash=0.)
            yard = doc["yard"]
            if reason=="slots":
                yard["slots"] = 1
            elif reason=="size":
                yard["roster"][-1]["design"]["tons"] = 14_000
            elif reason=="capacity":
                yard["roster"][-1]["design"]["tons"] = 6_001
            else:
                doc["province"]["campaign"]["opening"]["crew_pool"] = 879
            r = s.report(doc,until=1)
            self.assertEqual(r["rows"][0]["admission"]["proposals"][0]["reason"],reason)
            self.assertIsNone(r["totals"]["first_unfunded"])

    def test_simultaneous_builds_reserve_earlier_quote_in_supplied_order(self):
        doc = new_order(cash=30e6)
        port = doc["yard"]
        port["roster"].append(dict(deepcopy(port["roster"][-1]),id="bay"))
        port["actions"].append(dict(port["actions"][0],vessel="bay"))
        for order in (["elm","bay"],["bay","elm"]):
            row = s.report(doc,until=1)["rows"][0]
            a,b = row["admission"]["proposals"]
            self.assertEqual([a["id"],b["id"]],order)
            self.assertTrue(a["accepted"])
            self.assertEqual((b["reason"],b["prior_quotes"],b["reserved"]),("cash",28507000.,880))
            port["actions"].reverse()

    def test_failed_proposal_can_retry_once_new_funds_arrive(self):
        doc = s.proposal(cash=5e6)
        doc["yard"]["actions"].append(dict(month=3,vessel="elm",kind="build"))
        r = s.report(doc)
        self.assertEqual(r["totals"]["first_unfunded"],2)
        self.assertTrue(r["rows"][2]["admission"]["proposals"][0]["accepted"])
        self.assertEqual(vessel(r["rows"][2],"elm")["job"]["since"],3)
        self.assertEqual(vessel(r["rows"][1],"elm")["charges"],{})


class CrewTests(unittest.TestCase):
    def test_assignment_and_recruitment_have_distinct_boundaries(self):
        doc = s.example("control",year=1920)
        doc["yard"]["roster"][0]["design"]["progress"] = 96.
        for opening,expected in ((799,"Mothballed"),(800,"Commissioning")):
            doc["province"]["campaign"]["opening"]["crew_pool"] = opening
            rows = s.report(doc)["rows"]
            r = rows[0]
            draw = 800 if opening==800 else 0
            self.assertEqual(vessel(r,"oak")["closing"]["status"],expected)
            self.assertEqual(r["crew"]["assigned_at_charge"],660)
            self.assertEqual(r["crew"]["drawn"],draw)
            self.assertEqual(rows[1]["opening"]["crew_pool"],opening-draw+47)
            self.assertEqual(rows[1]["crew"]["assigned_at_charge"],660+draw)
            self.assertEqual(vessel(r,"oak")["charges"],{"construction":8e6})
            self.assertEqual(rows[1]["posting"]["lines"]["commissioning"],5600000. if draw else 0.)
            for row in rows:
                crew = row["crew"]
                self.assertEqual(crew["assigned_at_close"]+crew["closing_reserve"],
                                 crew["opening_reserve"]+crew["assigned_at_charge"]+47)

    def test_repaired_refitted_and_removed_statuses(self):
        doc = s.example("control")
        doc["yard"]["actions"] = [dict(month=1,vessel="ash",kind="refit",months=5,simple=True),
                                  dict(month=2,vessel="ash",kind="pause"),
                                  dict(month=3,vessel="ash",kind="scrap")]
        a,b,c = s.report(doc,until=3)["rows"]
        self.assertEqual(set(vessel(a,"ash")["charges"]),{"upkeep","refit"})
        self.assertEqual(set(vessel(b,"ash")["charges"]),{"upkeep"})
        self.assertEqual(vessel(c,"ash")["charges"],{})
        self.assertEqual(c["crew"]["removed_without_return"],350)
        self.assertEqual(c["crew"]["assigned_at_charge"],310)
        self.assertEqual(c["crew"]["closing_reserve"],b["crew"]["opening_reserve"])
        self.assertGreater(b["posting"]["training"],c["posting"]["training"])


class IntegrityTests(unittest.TestCase):
    def test_every_prefix_including_pause_and_terminal_roundtrips(self):
        doc = s.example()
        full = s.report(doc)
        for i in range(8):
            prefix = s.report(doc,until=i)
            self.assertEqual(s.audit(doc,prefix,until=i)["simulated_payments"],i)
            self.assertEqual(s.report(doc,checkpoint=wire(prefix["checkpoint"])),full)
            self.assertEqual(prefix["complete"],i==7)

    def test_no_alias_roster_inputs_or_annual_rollover(self):
        for update in (lambda d:d["yard"].update(opening_cash=1),
                       lambda d:d["yard"].update(crew_pool=1),
                       lambda d:d["yard"].update(budget=1),
                       lambda d:d["yard"].update(training_max=1),
                       lambda d:d["province"]["campaign"]["external"].update(upkeep=0),
                       lambda d:d["province"]["campaign"]["external"].update(crew_required=0),
                       lambda d:d["province"]["campaign"]["opening"].update(cash=1.001),
                       lambda d:d["province"]["campaign"].update(months=12,orders=[0]*12),
                       lambda d:d["yard"]["ports"].reverse(),
                       lambda d:d["yard"]["actions"].reverse(),
                       lambda d:d["yard"]["roster"][0].update(id="ash"),
                       lambda d:d["yard"]["roster"][2]["design"].update(status="LowCrew"),
                       lambda d:d["yard"]["actions"].append(dict(kind="build",vessel="ash",month=7)),
                       lambda d:d["yard"]["actions"][0].update(kind="resume"),
                       lambda d:d["yard"].update(fuel=float("nan")),
                       lambda d:d.update(build=True),lambda d:d.update(scope="stock")):
            doc = s.example()
            update(doc)
            with self.assertRaises(ValueError):
                s.report(doc)

    def test_stale_checkpoint_and_edited_future_refused(self):
        doc = s.example()
        cp = s.report(doc,until=5)["checkpoint"]
        for change in (lambda a:a.update(month=4),lambda a:a.update(schema=True),
                       lambda a:a["state"]["economy"].update(cash=0.),
                       lambda a:a["state"]["work"]["order"].reverse(),
                       lambda a:a["state"]["work"]["navy"]["hulls"]["ash"].update(paused=False),
                       lambda a:a["state"]["position"].update(next_event=0),
                       lambda a:a["state"]["work"]["billed"]["ash"].update(repairs=0.)):
            item = deepcopy(cp)
            change(item)
            with self.assertRaises(ValueError):
                s.report(doc,checkpoint=item)
        doc["province"]["campaign"]["orders"][-1]=.01
        with self.assertRaisesRegex(ValueError,"Changed controls"):
            s.report(doc,checkpoint=cp)

    def test_edited_rows_even_balanced_or_duplicate_receipts_refused(self):
        doc = s.example()
        result = s.report(doc,until=2)
        for change in (lambda row:row["payment"]["returns"]["upkeep"].reverse(),
                       lambda row:row["payment"]["returns"]["construction"].clear(),
                       lambda row:row["yard"]["jobs"].append(deepcopy(row["yard"]["jobs"][0])),
                       lambda row:row["yard"]["jobs"][1]["charges"].update(upkeep=0.),
                       lambda row:row["posting"].update(cash=1.),
                       lambda row:row["crew"].update(recruits=1),
                       lambda row:row["payment"].update(scope="diagnostic"),
                       lambda row:row["payment"].update(transfers=None),
                       lambda row:row.update(month=2),lambda row:row.pop("payment")):
            changed = deepcopy(result)
            change(changed["rows"][0])
            with self.assertRaises(ValueError):
                s.audit(doc,changed,until=2)
        balanced = deepcopy(result)
        bill = balanced["rows"][0]["payment"]
        bill["returns"]["upkeep"][0]["amount"]-=500
        bill["returns"]["upkeep"][1]["amount"]+=500
        inv.audit(bill)
        with self.assertRaisesRegex(ValueError,"vessel return"):
            s.audit(doc,balanced,until=2)
        with self.assertRaises(ValueError):
            s.audit(doc,result)

    def test_unmatched_controls_rejected(self):
        with self.assertRaisesRegex(ValueError,"Match"):
            s.compare(s.example(),s.example(case="99"))

    def test_serial_partition_and_frozen_study(self):
        actual = s.study(workers=2)
        self.assertEqual(actual,s.study())
        self.assertEqual(actual,s.read(Path(__file__).resolve().parents[1]/"research"/"shared-campaign.json"))
        self.assertEqual((actual["scenarios"],actual["simulated_months"],actual["replayed_after_month_five"]),(8,56,8))
        self.assertTrue(all(c["residual"]==0 for c in actual["contrasts"].values()))
        for wrong in (0,True,5,1.5):
            with self.assertRaises(ValueError):
                s.batch([s.example()],workers=wrong)
        for docs in ([],[None],[s.example()]*33):
            with self.assertRaises(ValueError):
                s.batch(docs)

    def test_cli_prefix_and_reject_ambiguous_options(self):
        with patch("sys.argv",["shared_campaign","--checkpoint-only","--until","5"]),\
                patch("sys.stdout",new_callable=StringIO) as buf:
            s.main()
        self.assertEqual(json.loads(buf.getvalue()),s.report(until=5)["checkpoint"])
        for args in (["--study","--until","1"],["--workers","4"],["--until","12"],
                     ["--inputs-only","--resume","example"]):
            with patch("sys.argv",["shared_campaign",*args]),patch("sys.stderr"),self.assertRaises(SystemExit):
                s.main()


if __name__=="__main__":
    unittest.main()
