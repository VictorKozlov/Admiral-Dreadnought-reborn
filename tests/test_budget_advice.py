"""BAL-07. All inputs are public aggregate examples or synthetic probes."""
from itertools import product
import json
from pathlib import Path
import re
import shutil
import subprocess
import unittest
from unittest.mock import patch

from campaign import budget_advice as model, crisis_trials as prior
from campaign.fleet import single
from scripts import budget_advice as page


class BudgetAdviceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.report = model.run()

    def test_no_future_fields_or_invalid_known_values(self):
        opening = dict(cash=75382144, decision="15_a", current="none")
        quote = model.preview(opening)
        self.assertEqual(quote["cases"]["quote"]["cash"], 3615216)
        self.assertEqual(quote["cases"]["half"]["cash"], -1358536)
        self.assertEqual(quote["low"], -6329528)
        self.assertEqual(quote["alerts"], dict(quote=False, downside=True))
        for update in (dict(loss="full"), dict(next_cash=10), dict(month=2), dict(current="unknown"),
                       dict(decision="81_a"), dict(cash=True), dict(cash=float("inf"))):
            with self.subTest(update=update), self.assertRaises(ValueError):
                model.preview(dict(opening, **update))
        with self.assertRaises(ValueError):
            model.preview(opening, "auto_cut")
        quote["cases"]["quote"]["cash"] = 0
        self.assertEqual(model.preview(opening)["cases"]["quote"]["cash"], 3615216)

    def test_same_information_same_order_across_hidden_outcomes(self):
        paths = []
        for actual in ("none", "half", "full", "severe"):
            sequence = ["none", actual] + ["none"] * 10
            _, rows = model._path("15_a", 4, sequence, "downside", "keep_training")
            paths.append(rows)
        self.assertEqual(len({r[1]["posted"] for r in paths}), 4)
        for rows in paths:
            self.assertEqual(rows[0], paths[0][0])
            self.assertEqual(rows[1]["alerts"], paths[0][1]["alerts"])
            self.assertEqual(rows[1]["chosen"], "keep_training")

    def test_warning_denominators_and_no_post_response_misclassification(self):
        r = self.report
        self.assertEqual((r["scenarios"], r["opportunities"]), (18, 38))
        self.assertEqual(r["alerts"]["quote"], dict(hit=11, miss=6, unnecessary=0, clear=21))
        self.assertEqual(r["alerts"]["downside"], dict(hit=17, miss=0, unnecessary=3, clear=18))
        for pair in r["pairs"]:
            baseline = pair["paths"]["unchanged"]
            self.assertEqual(len(pair["warnings"]), baseline["first_deficit"] or pair["sprint"])
            for w in pair["warnings"]:
                if w["unchanged_post"] < 0:
                    self.assertEqual(w["downside"], "hit")
                    self.assertIsNone(pair["paths"]["downside_fixed"]["first_deficit"])
        self.assertEqual(sum(p["paths"]["unchanged"]["first_deficit"] is not None for p in r["pairs"]), 17)

    def test_all_original_no_aid_paths_match_sim10(self):
        plans = dict(unchanged="high", quote_fixed="stop", quote_keep_research="keep_research",
                     quote_keep_training="keep_training")
        for pair in self.report["pairs"]:
            for key, plan in plans.items():
                path = pair["paths"][key]
                control = prior.simulate(plan=plan, sprint=pair["sprint"], loss=pair["loss"],
                                         decision=pair["decision"], aid="off")
                self.assertEqual(path["changed"], control["times"]["voluntary_response"]["month"])
                self.assertEqual(path["first_deficit"], control["times"]["negative_posting"]["month"])
                for field in model.MONEY:
                    self.assertEqual(path[field], control[field])

    def test_repeated_months_do_not_count_as_unique_states(self):
        report = self.report
        self.assertEqual(report["coverage"], dict(states=5, states_and_outcomes=9, disagreements=1))
        alerts = [r for p in report["pairs"] for r in p["warnings"] if r["quote"] != r["downside"]]
        self.assertEqual(len(alerts), 9)
        for row in alerts:
            self.assertEqual(row["known"], dict(cash=75_382_144, decision="15_a", current="none"))

    def test_reactions_retain_funding_and_show_the_cost_of_false_alerts(self):
        policies = self.report["policies"]
        self.assertEqual([v["negative"] for v in policies.values()], [17, 13, 13, 6, 7, 8, 0])
        for priority in ("research", "training"):
            for alert in model.ALERTS:
                protected = policies[alert + "_keep_" + priority]
                self.assertEqual(protected["mean"][priority], policies["unchanged"]["mean"][priority])
        example = model._compare("15_a", 2, "none")
        self.assertEqual(example["warnings"][-1]["downside"], "unnecessary")
        delta = example["paths"]["downside_fixed"]["minus_unchanged"]
        self.assertEqual(delta["research"], -42599191.03)
        self.assertEqual(delta["training"], -39556536.83)
        self.assertEqual(delta["closing_cash"], 91712352)
        self.assertEqual(self.report, model.run())

    def test_adversarial_loss_relief_and_strict_zero(self):
        probes = {p["label"]: p for p in model.edge_cases()}
        self.assertEqual(probes["exact_zero"]["posted"], 0)
        self.assertEqual(probes["exact_zero"]["scores"]["quote"], "clear")
        self.assertEqual(probes["relief"]["scores"]["quote"], "unnecessary")
        for key in ("known", "quote", "low"):
            self.assertEqual(probes["calm"][key], probes["surprise"][key])
        severe = probes["beyond_preview"]
        self.assertEqual((severe["low"], severe["posted"]), (1397176, -3509720))
        self.assertEqual(severe["scores"], dict(downside="miss", quote="miss"))

    def test_standalone_package_and_protected_destination(self):
        html = page.render(self.report)
        self.assertNotIn(page.MARKER, html)
        self.assertNotRegex(html, r"(https?://|\bsrc=|fetch\(|localStorage|XMLHttpRequest)")
        self.assertIn("default-src 'none'", html)
        self.assertIn('id="confirm"', html)
        self.assertIn("Replay same conditions", html)
        embedded = json.loads(re.search(r"const data=(.*);", html)[1])
        self.assertNotIn("pairs", embedded["trial"])
        self.assertEqual(embedded["branches"], model.exercise()["branches"])
        with patch.object(Path, "mkdir", side_effect=FileExistsError()) as mkdir:
            with self.assertRaises(FileExistsError):
                page.export("already_used")
            mkdir.assert_called_once_with(parents=True, exist_ok=False)

    @unittest.skipUnless(shutil.which("node"), "Optional JS parity check needs Node")
    def test_every_playable_sequence_and_hindsight_score_match_python(self):
        # Pure arithmetic only. No browser or third-party JS libraries.
        source = page.render(self.report).split("<script>")[1].split("// Interface below")[0]
        runner = """
        const output=[];
        for(const branch of Object.keys(data.branches))for(const history of data.sequences){
          const results=[];
          for(const a of plans)for(const b of plans)for(const c of plans){
            const row=compare(branch,[a,b,c],history,0);
            results.push([row.cash,row.safe]);
          }
          output.push([results,hindsight(branch,history,0),hindsight(branch,history,1)]);
        }
        process.stdout.write(JSON.stringify(output));
        """
        js = subprocess.run([shutil.which("node"), "-"], input=source + runner, check=True, timeout=15,
                            encoding="utf-8", capture_output=True)
        expected = []
        exercise = model.exercise()
        for branch, levels in product(exercise["branches"].values(), exercise["sequences"]):
            results, best = [], [0, 0]
            for choices in product(model.CONTROLS, repeat=3):
                cash, safe = branch["cash"], True
                for plan, level in zip(choices, levels):
                    cash = single(single(cash) + single(branch["prices"][level][plan]["net"]))
                    safe = safe and cash >= 0
                results.append([cash, safe])
                if safe:
                    for i in (0, 1):
                        best[i] = max(best[i], sum(model.CONTROLS[k][i] == 1 for k in choices))
            self.assertGreaterEqual(min(best), 1)
            expected.append([results, *best])
        self.assertEqual(json.loads(js.stdout), expected)
