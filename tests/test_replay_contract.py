"""PROOF-09. Generated examples only. No profile, installation or clean observations."""
from copy import deepcopy
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from campaign import engine, fixtures, replay_contract as contract, score
from campaign.__main__ import write_json
from campaign.config import read
from economy.model import DEFAULTS


class ReplayContract(unittest.TestCase):
    def setUp(self):
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.scenario = self.root/"scenario.json"
        write_json(self.scenario, contract.example_scenario())
        self.frozen = score.freeze(self.root, "example", "demo", self.scenario, None,
                                   synthetic=True, family="demo")
        self.manifest = contract.example_observations()
        self.rows = self.manifest["captures"]
        self.month = self.rows[0]["observations"]["monthly"]

    def check(self):
        return score.evaluate(self.root, self.manifest, None, synthetic=True)

    def test_damage_requires_a_realized_input_before_forecast_or_freeze(self):
        raw = contract.example_scenario()
        damage = dict(month=2,nation="north",kind="damage",id="loss",
                      capacity_hit=0,income_hit=0,growth_hit=0,repairs=125)
        raw["events"].append(damage)
        for chance in (0, .5, .9999999, True, None, "1"):
            damage["chance"] = chance
            self.scenario.write_text(json.dumps(raw))
            with self.subTest(chance=chance), self.assertRaisesRegex(ValueError,"realized damage"):
                score.freeze(self.root/"second","example","demo",self.scenario,None,synthetic=True)
            with self.assertRaisesRegex(ValueError,"realized damage"):
                contract.inputs(raw)
            self.rows[1]["external_inputs"] = [damage]
            with self.assertRaisesRegex(ValueError,"realized damage"):
                fixtures.validate(self.manifest,synthetic=True)
        self.assertFalse((self.root/"second").exists())
        damage["chance"] = 0
        self.assertNotIn(2,engine.schedule(raw))  # Ordinary Monte Carlo runs retain the draw.

    def test_realized_damage_conditions_the_bill_and_gets_zero_event_credit(self):
        raw = contract.example_scenario()
        damage = dict(month=2,nation="north",kind="damage",id="loss",chance=1,
                      capacity_hit=0,income_hit=0,growth_hit=0,repairs=125)
        raw["events"].append(damage)
        self.scenario.write_text(json.dumps(raw))
        root = self.root/"realized"
        score.freeze(root,"example","demo",self.scenario,None,synthetic=True,family="demo")
        self.rows[1]["external_inputs"] = [damage]
        hit = self.rows[1]["observations"]["monthly"]
        hit["event_ids"] = ["loss"]
        hit["expenses"] += 125
        hit["closing_cash"] -= 125
        later = self.rows[2]["observations"]["monthly"]
        later["opening_cash"] -= 125
        later["closing_cash"] -= 125
        report = score.evaluate(root,self.manifest,None,synthetic=True)
        self.assertEqual(report["failed_nation_months"],0)
        self.assertEqual(report["coverage"]["event_ids"]["scored"],0)

    def test_active_external_order_follows_engine_and_checks_full_ledger(self):
        raw = contract.example_scenario()
        raw["events"].extend([
            dict(month=3,id="zulu",nation="north",kind="blockade",duration=1),
            dict(month=2,id="omega",nation="north",kind="war",duration=2),
            dict(month=3,id="alpha",nation="north",kind="blockade",duration=1)])
        table = contract.inputs(raw)
        known = [e["id"] for e in table[3,"north"]["external_inputs"]]
        self.assertEqual(known,["omega","aid","alpha","zulu"])
        self.assertEqual([e["id"] for e in table[3,"south"]["external_inputs"]],["aid"])
        run,signature = score.forecast(raw,DEFAULTS,None,synthetic=True)
        row = next(r for r in run["rows"] if r["month"]==3 and r["nation"]=="north")
        self.assertEqual(row["events"].split("|"),known)
        row["events"] = "|".join(reversed(known))
        with self.assertRaisesRegex(ValueError,"event order"):
            contract.plan("example","demo","a"*64,"demo",None,raw,signature,run,True)

    def test_external_schedule_and_synthetic_scope_cannot_earn_clean_credit(self):
        with self.assertRaises(ValueError):
            fixtures.validate(self.manifest)
        with self.assertRaises(ValueError):
            score.evaluate(self.root, self.manifest, None)
        report = self.check()
        self.assertFalse(report["clean_acceptance_eligible"] or report["verified_game_replay"])
        self.assertEqual((report["complete_boundaries"],report["scoreable_nation_months"]), (3,6))
        self.assertEqual(report["failed_nation_months"], 0)
        for key in ("event_ids","transfers","orders","technology","ships","readiness","army"):
            self.assertEqual(report["coverage"][key]["scored"], 0)
        self.assertEqual(report["coverage"]["order_actions"]["scored"], 1)
        self.rows.reverse()
        self.assertEqual(self.check(), report)

    def test_changed_fields_conditions_and_external_inputs(self):
        for bad in (dict(build=0),dict(build=20510515.),dict(mode="other"),dict(start=1891),
                    dict(family="other"),dict(seed=91),dict(opening_hash="a"*64),dict(split="holdout"),
                    dict(boundary="after"),dict(provenance="clean-confirmed"),dict(scope=[])):
            original = self.rows[0]
            self.rows[0] = dict(original, **bad)
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                self.check()
            self.rows[0] = original
        transfer = self.rows[2]["external_inputs"][0]
        transfer["amount"] += 1
        with self.assertRaisesRegex(ValueError, "external_inputs"):
            self.check()
        transfer["amount"] -= 1
        self.rows[2]["observations"]["monthly"]["transfers"] = 0
        with self.assertRaisesRegex(ValueError,"transfer"):
            self.check()

    def test_order_position_value_type_and_uniqueness(self):
        a, b = self.rows[0]["actions"]
        for bad in ([], [None], [a,a], [a,b,b], [b,a], [dict(a,cost=301),b],
                    [dict(a,cost=300.),b], [dict(a,month=2),b], [dict(a,kind="sale"),b]):
            self.rows[0]["actions"] = bad
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                self.check()
        raw = contract.example_scenario()
        raw["events"].reverse()
        with self.assertRaisesRegex(ValueError,"execution order"):
            contract.inputs(raw)

    def test_separate_receipts_prevent_forecast_or_scope_edits(self):
        original = read(self.frozen)
        for key in ("scenario","inputs","build","opening_hash","mode","protocol","game_seed","signature","scope"):
            changed = deepcopy(original)
            if key == "scenario":
                changed[key]["events"].reverse()
            elif key == "scope":
                changed[key]["fields"].remove("shipping")
            else:
                changed[key] = False
            self.frozen.write_text(json.dumps(changed))
            with self.subTest(key=key), self.assertRaisesRegex(ValueError,"changed"):
                self.check()

    def test_supplied_opening_and_interleaved_command_integrity(self):
        for key in ("opening_cash","growth","capacity","army","national_income"):
            self.month[key] += 500
            with self.subTest(key=key), self.assertRaisesRegex(ValueError, "supplied opening"):
                self.check()
            self.month[key] -= 500
        run, _ = score.forecast(contract.example_scenario(), DEFAULTS, None, synthetic=True)
        events = ["started cutter","pause tender","delivered cutter"]
        row = dict(run["rows"][0], actions="|".join(events))
        command = [dict(month=1,kind="pause",vessel="tender")]
        self.month["order_actions"] = events
        terms = score.terms(row,self.month,actions=command)
        trace = next(t for t in terms if t["field"]=="order_actions")
        self.assertEqual(trace["forecast"], ["started cutter","delivered cutter"])
        self.month["order_actions"] = [events[1],events[0],events[2]]
        with self.assertRaisesRegex(ValueError, "position"):
            score.terms(row,self.month,actions=command)
        self.month["order_actions"] = ["pause tender"]
        pure = score.terms(dict(row,actions="pause tender"),self.month,actions=command)
        self.assertFalse(next(t for t in pure if t["field"]=="order_actions")["scored"])

    def test_shift_missing_delivery_first_divergence_and_zero_denominators(self):
        self.month["order_payments"] = 0
        self.rows[1]["observations"]["monthly"]["order_payments"] = 1000
        self.month["order_actions"].remove("delivered skiff")
        report = self.check()
        first = report["first_discrepancy"]
        self.assertEqual((first["nation"],first["turn"],first["fields"]), ("north",1,["order_payments","order_actions"]))
        amount, trace = first["errors"]
        self.assertEqual((amount["signed"],amount["absolute"],amount["relative"]),(1000,1000,None))
        self.assertEqual(amount["zero_case"], "nonzero_forecast")
        self.assertEqual(trace["skipped"], ["delivered skiff"])
        self.assertEqual(report["shift_candidates"], [dict(campaign="example",nation="north",field="order_payments",
                                                           prior_turn=1,turn=2,forecast_earlier=True,amount=1000)])
        later = next(v for v in report["rows"][2]["comparison"] if v["field"]=="order_payments")
        self.assertEqual((later["signed"],later["absolute"],later["relative"]), (-1000,1000,1.))
        zero = next(v for v in report["rows"][1]["comparison"] if v["field"]=="order_payments")
        self.assertEqual((zero["relative"],zero["zero_case"]), (None,"both_zero"))
        self.assertEqual(self.check(), report)
        self.month["order_payments"] = 1000
        with self.assertRaisesRegex(ValueError, "Already compared"):
            self.check()

    def test_small_delayed_shipping_stays_visible_inside_general_tolerance(self):
        self.month["shipping"] -= 10
        self.rows[1]["observations"]["monthly"]["shipping"] += 10
        report = self.check()
        self.assertIsNone(report["first_discrepancy"])
        self.assertEqual(report["first_divergence"]["fields"], ["shipping"])
        self.assertEqual(report["shift_candidates"][0]["amount"], 10)
        self.assertTrue(report["shift_candidates"][0]["forecast_earlier"])

    def test_missing_fields_and_whole_turns_count_against_frozen_denominator(self):
        self.month["budget"] = None
        del self.month["shipping"]
        self.rows[:] = [r for r in self.rows if r["turn"]!=3]
        report = self.check()
        self.assertEqual((report["observed_boundaries"],report["complete_boundaries"]),(2,1))
        self.assertEqual((report["missing_nation_months"],report["failed_nation_months"]),(2,3))
        self.assertEqual(report["coverage"]["budget"]["missing"], 3)
        self.assertEqual(report["first_discrepancy"]["fields"], ["budget","shipping"])
        self.month["budget"] = 36000
        with self.assertRaisesRegex(ValueError,"Already compared"):
            self.check()

    def test_empty_duplicate_out_of_scope_or_invalid_measurements_fail_closed(self):
        original = self.rows[0]
        for bad in ({}, {"monthly":{}}, {"monthly":dict(order_actions=[],event_ids=[])},
                    {"monthly":dict(self.month,shipping=float("nan"))}, {"monthly":dict(self.month,other=1)}):
            self.rows[0] = dict(original,observations=bad)
            with self.assertRaises(ValueError):
                self.check()
        self.rows[0] = original
        for more in (original,dict(original,turn=4,actions=[]),dict(original,actions=[],nation="unknown")):
            self.rows.append(more)
            with self.assertRaises(ValueError):
                self.check()
            self.rows.pop()

    def test_family_and_opening_are_each_reserved(self):
        changed = contract.example_scenario()
        changed["nations"][0]["inputs"]["cash"] += 19
        other = self.root/"other.json"
        write_json(other,changed)
        for family, scenario in (("new",self.scenario),("demo",other),("example",other)):
            with self.assertRaisesRegex(ValueError,"reserved"):
                score.freeze(self.root,"alias","demo",scenario,None,family=family,synthetic=True)


if __name__ == "__main__":
    unittest.main()
