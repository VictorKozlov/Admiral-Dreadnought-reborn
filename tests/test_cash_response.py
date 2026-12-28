"""Clean May and June aggregates. Event 81, later months and pressure tests are synthetic."""
from copy import deepcopy
from pathlib import Path
import unittest

from campaign import army_timing, population_step
from campaign.cash_response import price, reconcile, warning
from campaign.config import read
from campaign.fleet import single


MAY = read(Path(__file__).resolve().parents[1] / "examples" / "italy-may.json")
OPEN = dict(cash=MAY["cash"], budget=None, budget_mod=2, prestige=7, wealth=MAY["wealth"],
            tech=.5, training=.25, transport=0)
JUNE = dict(OPEN, cash=147149072)
AFTER = dict(JUNE, cash=125611904, budget=84881760, prestige=8, budget_mod=.5)


def observed():
    return dict(build=20510515, nation="italy", year=1890, month=5, split="calibration",
                provenance="clean-confirmed", mode="Mixed", difficulty="normal",
                opening=dict(OPEN), click=dict(OPEN), warning=None, income=19319740,
                arrival=dict(JUNE, boundary="first-arrival-before-choice", month=6),
                responses=[dict(event="15", offered=["15_a", "15_b", "15_c"],
                                answer="15_b", isolated=True, after=dict(AFTER))])


def pressure():
    """Illustrative pressure case with synthetic quotes, event and balances."""
    record = observed()
    record["click"].update(tech=1, training=1, voluntary=["tech", "training"])
    record.update(income=-140000000, warning="continue")
    arrival = dict(OPEN, cash=-12000000, budget=80000000, tech=1, training=1)
    record["arrival"] = dict(arrival, boundary="first-arrival-before-choice", month=6)
    after = dict(arrival, budget=81000000, budget_mod=3.25, prestige=-43,
                 cash=148000000, wealth=single(arrival["wealth"] * single(.99)))
    record["responses"] = [dict(event="81", offered=["81_a"], answer="81_a",
                                  isolated=True, after=after)]
    return record


class CashResponseTests(unittest.TestCase):
    def test_june_observed_debit_does_not_enter_the_monthly_posting(self):
        record = observed()
        original = deepcopy(record)
        report = reconcile(record)
        self.assertEqual(record, original)
        self.assertEqual(report["posting"]["cash_change"], 19542960)
        self.assertEqual(report["posting"]["change_minus_quote"], 223220)
        self.assertIsNone(report["posting"]["settlement_excluding_transfer"])
        self.assertEqual(report["attributed_response_total"], -21537168)
        self.assertEqual(report["opening_to_last_observation"], -1994208)
        answer = report["responses"][0]
        self.assertEqual(answer["agency"], "choice")
        self.assertEqual(answer["modifier_change"], -1.5)
        self.assertEqual(answer["witnessed_required_cuts"], [])
        self.assertIsNone(answer["quote"]["quoted_transfer"])
        # Retrospective modifier-ratio estimate, never a measured pre-choice quote.
        before = dict(JUNE, budget=84881760 * 1.02 / 1.005)
        self.assertEqual(price("15_b", before)["quoted_after_cash"] - AFTER["cash"], 8)
        for key in ("15_a", "15_c"):
            self.assertEqual(price(key, JUNE)["quoted_transfer"], 0)

    def test_warning_is_a_quote_and_cancel_is_terminal(self):
        self.assertFalse(warning(100, -100, "none")["quoted_shortfall"])
        self.assertTrue(warning(100, -101, "continue")["quoted_shortfall"])
        self.assertIsNone(warning(None, -101, "cancel")["quoted_shortfall"])
        record = pressure()
        record["warning"] = "cancel"
        with self.assertRaises(ValueError):
            reconcile(record)
        record.update(arrival=None, responses=[])
        report = reconcile(record)
        self.assertIsNone(report["posting"])
        self.assertIsNone(report["opening_to_last_observation"])
        self.assertEqual(report["pre_click"]["controls"]["tech"]["cause"], "voluntary")

    def test_emergency_funding_depends_only_on_the_pre_answer_allocation(self):
        record = pressure()
        report = reconcile(record)
        self.assertTrue(report["posting"]["negative_cash"])
        self.assertEqual(report["pre_click"]["witnessed_required_cuts"], [])
        response = report["responses"][0]
        self.assertEqual(response["agency"], "sole-option")
        self.assertEqual(response["attributed_change"], 160000000)
        self.assertEqual(response["witnessed_required_cuts"], [])
        self.assertEqual(response["quoted_minus_saved_cash"], 0)
        self.assertEqual(response["quote"]["expected_fields"]["prestige"], -43)
        self.assertEqual(response["quote"]["expected_fields"]["budget_mod"], 3.25)
        self.assertEqual(response["quote"]["terms"]["respect"], 1)
        record["responses"][0]["after"].update(budget=70000000, cash=148000016)
        changed = reconcile(record)["responses"][0]
        self.assertEqual(changed["quote"], response["quote"])
        self.assertEqual(changed["quoted_minus_saved_cash"], -16)

    def test_unchosen_and_uncertain_events_cannot_manufacture_a_transfer(self):
        for update in (dict(answer=None), dict(isolated=None), dict(isolated=False),
                       dict(after=dict(AFTER, prestige=7)), dict(after=dict(AFTER, cash=None)),
                       dict(after=dict(AFTER, tech=.1)), dict(after=dict(AFTER, cash=160000000))):
            record = observed()
            record["responses"][0].update(update)
            result = reconcile(record)
            self.assertEqual(result["unattributed_responses"], 1)
            self.assertIsNone(result["attributed_response_total"])
        record = observed()
        record["responses"][0]["offered"] = None
        self.assertEqual(reconcile(record)["responses"][0]["agency"], "unknown")
        record["arrival"]["cash"] = None
        result = reconcile(record)
        self.assertIsNone(result["posting"]["cash_change"])
        self.assertIsNone(result["response_span"])
        self.assertEqual(result["opening_to_last_observation"], -1994208)

    def test_chained_responses_and_separately_known_transfer(self):
        record = pressure()
        record["posting_transfer"] = -100
        record["responses"].append(dict(event=None, offered=None, answer=None, isolated=None,
                                        after=dict(record["responses"][0]["after"], cash=147999984)))
        report = reconcile(record)
        self.assertEqual(report["posting"]["settlement_excluding_transfer"], -12000000 - OPEN["cash"] + 100)
        self.assertEqual(report["responses"][1]["cash_change"], -16)
        self.assertEqual(report["response_span"], 159999984)
        self.assertIsNone(report["attributed_response_total"])
        self.assertEqual(report["responses"][0]["attributed_change"], 160000000)

    def test_a_cut_requires_witnessed_control_reduction(self):
        record = pressure()
        record["arrival"].update(training=.5, transport=-.2, required=["training"])
        posted = reconcile(record)["posting"]
        self.assertEqual(posted["witnessed_required_cuts"], ["training"])
        self.assertEqual(posted["controls"]["transport"]["cause"], "unknown")
        for updates in (dict(voluntary=["training"]), dict(required=["tech"]),
                        dict(required=["transport", "transport"]), dict(required=["budget_mod"])):
            invalid = deepcopy(record)
            invalid["arrival"].update(updates)
            with self.assertRaises(ValueError):
                reconcile(invalid)

    def test_forecast_boundary_and_timing_are_distinct_for_each_input(self):
        record = dict(observed(), same_opening=True, grid_before_click=False)
        grid = army_timing.forecast(MAY)
        population = population_step.forecast(MAY)
        actual = reconcile(record, grid, population)["forecasts"]
        self.assertEqual(actual["grid"]["timing"], "retrospective")
        self.assertEqual(actual["population"]["timing"], "unknown")
        self.assertEqual(len(actual["grid"]["cases"]), 12)
        self.assertAlmostEqual(actual["grid"]["cases"]["provincial_first_0"]["prediction_minus_saved"],
                               27.02, places=2)
        self.assertAlmostEqual(actual["population"]["cases"]["midpoint"]["prediction_minus_saved"],
                               -25.79, places=2)
        record["responses"][0]["after"]["cash"] = 120000000
        self.assertEqual(reconcile(record, grid, population)["forecasts"], actual)
        record["arrival"]["cash"] = None
        self.assertIsNone(reconcile(record, grid)["forecasts"]["grid"]["cases"]["prior_0"]["prediction_minus_saved"])

    def test_synthetic_july_pre_click_guard_and_content_check(self):
        june = dict(MAY, month=6, cash=AFTER["cash"], budget_mod=.5, gdp=17189530000,
                    home=36299646, other=621041, commissioning=0, upkeep=862133, pool=7209)
        record = dict(observed(), month=6, opening=dict(AFTER), click=dict(AFTER), same_opening=True,
                      grid_before_click=True, population_before_click=True, responses=[],
                      arrival=dict(AFTER, month=7, boundary="first-arrival-before-choice", cash=145000000))
        grid, population = army_timing.forecast(june), population_step.forecast(june)
        result = reconcile(record, grid, population)
        self.assertEqual(result["forecasts"]["population"]["timing"], "attested-before-click")
        for update in (dict(same_opening=None), dict(same_opening=False), dict(click=dict(AFTER, tech=.7)),
                       dict(grid_before_click=1), dict(click=dict(AFTER, cash=None))):
            with self.assertRaises(ValueError):
                reconcile(dict(record, **update), grid)
        with self.assertRaises(ValueError):
            reconcile(record, None, population)
        population["scenarios"]["midpoint"]["cash"] += 1
        with self.assertRaises(ValueError):
            reconcile(record, grid, population)
        grid["grid"][0]["cash"] += 1
        with self.assertRaises(ValueError):
            reconcile(record, grid)

    def test_bad_inputs_fail_closed(self):
        record = observed()
        for update in (dict(build=1), dict(split="holdout"), dict(provenance="unconfirmed"),
                       dict(difficulty="hard"), dict(month=True), dict(warning="ok"),
                       dict(click=dict(OPEN, budget=float("nan"))), dict(income=True),
                       dict(arrival=dict(record["arrival"], boundary="after-response")),
                       dict(arrival=dict(record["arrival"], month=7)), dict(posting_transfer=float("inf")),
                       dict(opening=dict(OPEN, training=25)), dict(transfer=1)):
            with self.subTest(update=update), self.assertRaises(ValueError):
                reconcile(dict(record, **update))
        for update in (dict(event="83"), dict(offered=["15_a"]), dict(answer="81_a"),
                       dict(offered=["15_b", "15_b"]), dict(isolated=1)):
            with self.assertRaises(ValueError):
                reconcile(dict(record, responses=[dict(record["responses"][0], **update)]))
