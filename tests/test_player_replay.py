"""PROOF-10. Synthetic families and already released January observations only."""
from copy import deepcopy
import json
from pathlib import Path
import shutil
import tempfile
import unittest
from unittest.mock import patch
from uuid import uuid4

from campaign import engine, player_replay as replay
from campaign.config import read


class PlayerReplay(unittest.TestCase):
    def setUp(self):
        self.root = Path(tempfile.gettempdir())/("player-replay-"+uuid4().hex)
        self.root.mkdir()
        self.addCleanup(shutil.rmtree, self.root)
        self.plan = read(replay.EXAMPLE)
        self.outcomes = read(replay.OBSERVED)
        self.name = self.plan["campaign"]

    def freeze(self):
        return replay.freeze(self.root, self.plan)

    def score(self, data=None):
        return replay.evaluate(self.root, self.name, self.outcomes if data is None else data)

    def test_signed_shift_and_missing_posting(self):
        original = deepcopy(self.plan)
        frozen = read(self.freeze())
        self.assertEqual(self.plan, original)
        self.assertEqual(frozen["commitments"]["terms"]["construction"], 400000000)
        self.assertEqual(frozen["scope"]["fields"], list(replay.FIELDS))
        self.assertNotIn("observations", frozen)
        result = self.score()
        self.assertEqual(result, self.score())
        json.dumps(result, allow_nan=False)
        self.assertEqual((result["expected_boundaries"], result["complete_boundaries"]), (4, 3))
        self.assertEqual((result["expected_fields"], result["measured_fields"]), (36, 35))
        self.assertEqual(result["missing"], [dict(turn=4, field="posting.loss_bill")])
        first = result["first_divergence"]
        self.assertEqual(first["field"], "posting.shipping")
        self.assertEqual((first["signed"], first["absolute"], first["turn"]), (12e6, 12e6, 2))
        self.assertAlmostEqual(first["relative"], 12e6/339082999.5418757)
        self.assertEqual(result["first_discrepancy"], first)
        self.assertEqual(result["rows"][2]["compared"][0]["signed"], -12e6)
        self.assertEqual([x["field"] for x in result["shift_candidates"]],
                         ["posting.shipping", "posting.expenses"])
        self.assertTrue(all(item["forecast_earlier"] for item in result["shift_candidates"]))
        self.assertEqual(result["given_fields_scored"], 0)
        self.assertEqual(result["given_counts"], dict(signed_orders=4, controlled_shocks=1,
                         context_responses=3, checked_policy_echoes=4))
        self.assertEqual(result["holdout_credit"], 0)
        self.assertFalse(result["verified_game_replay"] or result["clean_acceptance_eligible"])

    def test_calibration_is_one_neutral_opening_not_later_orders(self):
        with patch.object(replay.settlement1920, "evidence", side_effect=AssertionError):
            plan = replay.calibration_plan()
            frozen = read(replay.freeze(self.root, plan))
        self.assertEqual(len(frozen["predictions"]), 1)
        self.assertEqual(frozen["plan"]["timeline"][0]["records"][0]["source"], "unchanged_opening")
        obs = replay.calibration_observations()
        result = replay.evaluate(self.root, replay.NORMAL, obs)
        self.assertEqual(result["measured_fields"], 5)
        self.assertEqual(result["expected_fields"], 9)
        self.assertEqual(result["complete_boundaries"], 0)
        self.assertEqual(result["first_divergence"]["field"], "posting.shipping")
        self.assertEqual(result["first_numeric_divergence"]["signed"], 1024)
        self.assertEqual(result["first_numeric_divergence"]["field"], "closing.cash")
        self.assertEqual(result["coverage"]["closing.national_stock"]["failed"], 1)
        self.assertFalse(result["verified_game_replay"] or result["clean_acceptance_eligible"])
        self.assertEqual(result["holdout_credit"], 0)
        obs["observations"][0]["observed"]["posting.credit"] = 1565509888
        with self.assertRaisesRegex(ValueError, "Substituted calibration"):
            replay.evaluate(self.root, replay.NORMAL, obs)

    def test_no_action_or_arrival_can_turn_into_a_prediction(self):
        self.freeze()
        for key in ("policy_echo", "closing.transport", "transport", "orders", "commitments",
                    "external", "arrival", "quote.shipping", "opening.cash"):
            data = deepcopy(self.outcomes)
            data["observations"][0]["observed"][key] = 0
            with self.subTest(field=key), self.assertRaises(ValueError):
                self.score(data)
        for entry in self.outcomes["observations"]:
            entry["observed"] = {"closing.cash": None}
        self.assertRaisesRegex(ValueError, "No measured", self.score)

    def test_calibration_cannot_rewrite_opening_and_its_own_provenance(self):
        spec = replay.player_settlement.load_example()
        spec["opening"]["cash"] = 4143425536
        with patch.object(replay.player_settlement, "load_example", return_value=spec):
            plan = replay.calibration_plan()
            self.assertEqual(plan["origin"]["opening_hash"], engine.digest(plan["opening"]))
            with self.assertRaisesRegex(ValueError, "January"):
                replay.freeze(self.root, plan)
        self.assertFalse(any(self.root.iterdir()))

    def test_model_receives_no_outcomes_or_echoes(self):
        self.freeze()
        calls = []
        actual = replay.player_settlement.report

        def inspect(config):
            calls.append(config)
            self.assertEqual(set(config), set("schema build start months opening controls external orders".split()))
            self.assertEqual(config["orders"], [0, -.11, .004, .255])
            self.assertEqual(config["opening"], self.plan["opening"])
            return actual(config)

        with patch.object(replay.player_settlement, "report", side_effect=inspect):
            data = deepcopy(self.outcomes)
            data["observations"][1]["policy_echo"] = -.11
            self.assertRaisesRegex(ValueError, "echo", self.score, data)
            data = deepcopy(self.outcomes)
            for item in data["observations"]:
                del item["policy_echo"]
            result = self.score(data)
        self.assertEqual(calls[0], calls[1])
        self.assertEqual(result["measured_fields"], 35)
        self.assertNotIn("policy_echo", result["coverage"])

    def test_controlled_shock_is_applied_at_opening_only(self):
        frozen = read(self.freeze())
        changed = deepcopy(self.plan)
        changed["external"]["national_growth_factor"] = 1.0
        self.assertRaisesRegex(ValueError, "external control", replay.freeze, self.root/"other", changed)
        changed["timeline"][0]["records"][0]["value"] = 1.0
        second = read(replay.freeze(self.root/"other", changed))
        self.assertNotEqual(frozen["predictions"][0]["predicted"]["closing.national_stock"],
                            second["predictions"][0]["predicted"]["closing.national_stock"])
        self.assertNotEqual(frozen["fixed_hash"], second["fixed_hash"])
        self.assertRaises(ValueError, replay.evaluate, self.root/"other", self.name, self.outcomes)
        moved = changed["timeline"][0]["records"].pop(0)
        changed["timeline"][0]["records"][0]["sequence"] = 1
        changed["timeline"][1]["records"].insert(0, moved)
        self.assertRaisesRegex(ValueError, "late external", replay.freeze, self.root/"third", changed)

    def test_cancelled_and_reordered_response_or_policy(self):
        self.freeze()
        for swap in ("swap", "replace", "repeat", "drop", "move", "value", "echo"):
            data = deepcopy(self.outcomes)
            step = data["timeline"][2]
            records = step["records"]
            if swap == "swap":
                records[0], records[1] = records[1], records[0]
                for i, item in enumerate(records, 1):
                    item["sequence"] = i
            elif swap == "replace":
                records[0]["answer"] = "other"
            elif swap == "repeat":
                records.append(records[-1])
            elif swap == "drop":
                records.pop(0)
            elif swap == "move":
                step["date"] = "1920-04"
            elif swap == "value":
                records[-1]["value"] = -.004
            else:
                records[-1]["source"] = "arrival"
            with self.subTest(swap=swap), self.assertRaisesRegex(ValueError, "ordered ledger"):
                self.score(data)

    def test_invalid_precommitment_never_reserves_a_name(self):
        for mutation in (lambda d: d.update(months=3), lambda d: d.update(build=1),
                         lambda d: d.update(split="holdout"), lambda d: d.update(split="calibration"),
                         lambda d: d.update(observations=[]), lambda d: d["origin"].update(stage="arrival"),
                         lambda d: d["opening"].update(cash=3072482048),
                         lambda d: d["external"].update(closing_cash=3072482048),
                         lambda d: d["timeline"][2]["records"][0].update(source="outcome"),
                         lambda d: d["timeline"][2]["records"][1].update(id="news"),
                         lambda d: d["timeline"][2]["records"][1].update(event="dispatch"),
                         lambda d: d["timeline"][2]["records"][1].update(sequence=True),
                         lambda d: d["timeline"][2]["records"].reverse(),
                         lambda d: d["timeline"][2]["records"].pop(),
                         lambda d: d["timeline"][2]["records"][-1].update(source="arrival"),
                         lambda d: d["timeline"][2]["records"][-1].update(value=True)):
            trial = deepcopy(self.plan)
            mutation(trial)
            with self.subTest(mutation=mutation), self.assertRaises(ValueError):
                replay.freeze(self.root, trial)
        self.assertFalse(any(self.root.iterdir()))

    def test_reject_cross_family_build_horizon_and_duplicate_appointments(self):
        self.freeze()
        for key, value in dict(schema=True, campaign="other", build=1, split="withheld", mode="mixed",
                               start="1930-01", family="normal", months=3, opening_hash="0"*64,
                               fixed_hash="0"*64, observations=[]).items():
            with self.subTest(key=key), self.assertRaises(ValueError):
                self.score(dict(self.outcomes, **{key: value}))
        for order in ((1, 0), (0, 0)):
            self.assertRaises(ValueError, self.score,
                              dict(self.outcomes, observations=[self.outcomes["observations"][i] for i in order]))
        for changes in (dict(family="other"), dict(departure="1920-02"), dict(arrival="1920-01"),
                        dict(turn=True), dict(policy_echo=True)):
            data = deepcopy(self.outcomes)
            data["observations"][0].update(changes)
            self.assertRaises(ValueError, self.score, data)

    def test_same_family_opening_or_campaign_cannot_refreeze(self):
        self.freeze()
        for campaign, family, same_opening in (("different", "coast", False), ("coast_spring", "alt", False),
                                                ("another", "more", True)):
            changes = deepcopy(self.plan)
            changes.update(campaign=campaign, family=family)
            if not same_opening:
                changes["opening"]["cash"] += 1
            changes["origin"].update(family=family, opening_hash=engine.digest(changes["opening"]))
            with self.assertRaisesRegex(ValueError, "reserved"):
                replay.freeze(self.root, changes)

    def test_stale_receipt_changed_program_or_prediction(self):
        path = self.freeze()
        frozen = read(path)
        with patch.object(replay, "source_id", return_value={"modified": "implementation"}):
            self.assertRaisesRegex(ValueError, "Changed", self.score)
        for field in ("scope", "plan", "predictions"):
            data = deepcopy(frozen)
            if field == "scope":
                data["scope"]["fields"].pop()
            elif field == "plan":
                data["plan"]["controls"]["training"] = .5
            else:
                data["predictions"][0]["predicted"]["closing.cash"] += 1
            path.write_text(json.dumps(data), encoding="utf8")
            self.assertRaisesRegex(ValueError, "Changed", self.score)
        path.write_text(json.dumps(frozen), encoding="utf8")
        (path.parent/"replay-pins"/"name-coast.json").unlink()
        self.assertRaisesRegex(ValueError, "receipt missing", self.score)

    def test_incomplete_comparison_binds_family_and_preserves_denominator(self):
        self.freeze()
        data = deepcopy(self.outcomes)
        data["observations"].pop(1)
        del data["observations"][0]["observed"]["posting.credit"]
        result = self.score(data)
        self.assertEqual(result["measured_fields"], 25)
        self.assertEqual(result["observed_boundaries"], 3)
        self.assertEqual(result["complete_boundaries"], 1)
        self.assertEqual(len(result["missing"]), 11)
        self.assertEqual(result["first_divergence"]["field"], "posting.credit")
        self.assertEqual(result["first_numeric_divergence"]["turn"], 3)
        self.assertFalse(result["shift_candidates"])
        self.assertEqual(result, self.score(data))
        self.assertRaisesRegex(ValueError, "already compared", self.score)

    def test_zero_reference_and_nonfinite_observations(self):
        self.freeze()
        data = self.outcomes["observations"][0]["observed"]
        for invalid in (True, "0", float("nan"), float("inf"), 1e-320):
            data["posting.shipping"] = invalid
            self.assertRaises(ValueError, self.score)
        data["posting.shipping"] = 0
        result = self.score()
        first, second = result["rows"][0]["compared"][:2]
        self.assertEqual((first["zero_case"], second["zero_case"]), ("nonzero_forecast", "both_zero"))
        self.assertIsNone(first["relative"])
        self.assertIsNone(second["relative"])


if __name__ == "__main__":
    unittest.main()
