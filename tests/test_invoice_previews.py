"""ECO-03. Offline quote, arithmetic, coverage and non-identification tests."""
from copy import deepcopy
import json
from pathlib import Path
from struct import pack, unpack
import unittest
from unittest.mock import patch

from tools import invoice_previews as ip


def single(x):
    return unpack("<f", pack("<f", x))[0]


def shift(x, steps):
    i = unpack("<I", pack("<f", x))[0]
    return unpack("<f", pack("<I", i + steps))[0]


class Arithmetic(unittest.TestCase):
    def test_all_neighbors_and_halfway_ties(self):
        # Construct the forward image independently. Try adjacent even and odd
        # totals, zero renewal, and renewal near the upper bound of this scope.
        for total in (2. ** 30, 1_987_108_992., 2_088_589_696.):
            for target in (total, shift(total, 1)):
                for fee in (0., 405_915_744., single(target * .89)):
                    center = single(target - fee)
                    expected = {v for i in range(-40, 41) if single((v := shift(center, i)) + fee) == target}
                    self.assertEqual(ip.preimages(target, fee), expected)

    def test_reject_outside_scale_or_non_single(self):
        for total, fee in ((10., 0.), (2. ** 30, 2. ** 30), (2. ** 30 + 1, 0.),
                           (2. ** 30, -1.), (float("inf"), 3.), (2. ** 30, False)):
            with self.subTest(pair=(total, fee)), self.assertRaises(ValueError):
                ip.preimages(total, fee)

    def test_shared_and_perturbed_basis(self):
        s = 2. ** 30
        low, high = shift(s, -1), shift(s, 1)
        self.assertEqual(ip.match(s, [{s}, {s}]), (True, True, False))
        self.assertEqual(ip.match(s, [{low}, {high}]), (False, True, True))
        self.assertEqual(ip.match(s, [{low, s}, {s}]), (True, True, True))
        self.assertEqual(ip.match(s, [{s}, {shift(s, 2)}]), (False, False, False))
        self.assertEqual(ip.match(s, [set()]), (False, False, False))
        self.assertEqual(ip.minimum_steps(s, [{low, high}, {shift(s, 4), shift(s, -2)}]), 2)
        self.assertEqual(ip.minimum_steps(s, []), 0)
        self.assertIsNone(ip.minimum_steps(s, [{s}, set()]))

    def test_group_change_can_vanish_at_addition(self):
        lines = dict.fromkeys(ip.inv.ORDER, 0.)
        lines.update(upkeep=2. ** 26, research=2. ** 30, fee=2. ** 25)
        amounts = {k: [v] for k, v in lines.items()}
        self.assertFalse(ip.neighboring_groups(lines, amounts))
        amounts["upkeep"].append(shift(lines["upkeep"], 1))
        self.assertEqual(ip.neighboring_groups(lines, amounts), {2. ** 30 + 2. ** 26})
        amounts["upkeep"] = [shift(lines["upkeep"], 2)]
        self.assertFalse(ip.neighboring_groups(lines, amounts))

    def test_inherited_price_is_bound_but_preview_order_is_free(self):
        control = (405915700, 1987109000, 1407386000, 168484800)
        args = (3394495488., 168484800., 0., False)
        self.assertFalse(ip._allowed(ip.View(*control, True), *args))
        self.assertTrue(ip._allowed(ip.View(*control, False), *args))
        self.assertFalse(ip._allowed(ip.View(*control, False), args[0], 0., 0., False))
        self.assertFalse(ip._allowed(ip.View(*control, False), 0., args[1], 0., False))


class Calibration(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.report = ip.report()
        cls.rows = ip.stock.evidence()["arms"]["hard"]
        cls.study = ip.stock.study(cls.rows)

    def test_reproducible_aggregate(self):
        public = Path(ip.__file__).resolve().parents[1] / "research" / "invoice-previews.json"
        expected = json.dumps(self.report, indent=2, sort_keys=True, allow_nan=False) + "\n"
        self.assertEqual(public.read_text(encoding="utf8"), expected)
        self.assertEqual(self.report["campaigns"], 2)
        self.assertFalse(self.report["holdout_eligible"])
        self.assertFalse(self.report["gross_payments_verified"])
        self.assertIsNone(self.report["identified_transfers"])

    def test_counts_agree_with_earlier_last_quote_study(self):
        for arm, narrow, wide in (("hard", [9, 45, 45, 36, 2], [66, 432, 288, 450, 108]),
                                  ("normal", [6, 18], [126, 600])):
            panels = self.report["arms"][arm]
            for width, target in (("half_step", narrow), ("envelope", wide)):
                self.assertEqual([x[width]["last_only"] for x in panels], target)
                self.assertIsNone(panels[-1][width]["settlement"])
                for x in panels[:-1]:
                    self.assertGreater(x[width]["settlement"]["credits_matching_balance"], 0)

    def test_fixed_tightening_and_sensitivity(self):
        for width, initial, stable, group_change, subtotal_change in (
                ("half_step", [45, 45, 36], [20, 45, 36], [40, 45, 36], [45, 45, 36]),
                ("envelope", [432, 288, 340], [432, 288, 340], [432, 288, 370], [432, 288, 405])):
            panels = [r[width] for r in self.report["arms"]["hard"][1:4]]
            for key, counts in (("plus_inherited", initial), ("all_fixed", stable),
                                ("one_group_step", group_change), ("one_step", subtotal_change),
                                ("fixed_also_allows_group_change", stable), ("fixed_also_allows_drift", stable)):
                self.assertEqual([p[key] for p in panels], counts)
        self.assertEqual(self.report["arms"]["hard"][3]["envelope"]["fixed_fleet_tuples"], 150)

    def test_only_one_candidate_credit_excluded_and_two_steps_can_restore_it(self):
        removed = []
        for arm, panels in self.report["arms"].items():
            for p in panels[:-1]:
                for band in ("half_step", "envelope"):
                    payment = p[band]["settlement"]
                    self.assertEqual(payment["last_only_credits"] - payment["credits"],
                                     len(payment["excluded_credits"]))
                    for record in payment["excluded_credits"]:
                        removed.append((arm, p["month"], band, record))
        self.assertEqual(removed, [("hard", 4, "envelope",
                                    dict(amount=1326242560., minimum_subtotal_steps=2))])
        april = self.report["arms"]["hard"][3]["envelope"]["settlement"]
        self.assertEqual((april["last_only_credits_matching_balance"], april["credits_matching_balance"]), (5, 4))
        self.assertEqual(single(self.rows[3]["funds"] + 1326242560.), self.rows[4]["funds"])
        # Independent known input for the excluded credit. Re-evaluate the
        # prior quote over both signs of the entire local two-step interval.
        page = self.rows[3]["pages"][0]
        possible = []
        for step in range(-2, 3):
            total = single(shift(1581193088., step) + 405915744.)
            if total in ip.base.candidates(page["total"], expanded=True) and (
                    single(3394495744. - total) in ip.base.candidates(page["monthly"], expanded=True)):
                possible.append(step)
        self.assertEqual(possible, [2])

    def test_insufficient_and_duplicate_views(self):
        feb, feb_counts = ip.views(self.rows[1])
        march, march_counts = ip.views(self.rows[2])
        april, april_counts = ip.views(self.rows[3])
        self.assertEqual((len(feb), len(march), len(april)), (3, 1, 2))
        self.assertEqual(feb_counts["missing_fee_and_total"], 2)
        self.assertEqual(march_counts["duplicate_full"] + april_counts["duplicate_full"], 2)
        self.assertEqual(sum(v.inherited for v in (*feb, *march, *april)), 3)
        self.assertTrue(any(v.fee == 0 for v in april))
        self.assertEqual(ip.views(self.rows[0])[0], ())
        self.assertIsNone(self.report["arms"]["hard"][0]["half_step"]["fixed_also_allows_drift"])

    def test_changed_duplicate_or_half_a_fee_pair(self):
        row = deepcopy(self.rows[3])
        row["previews"][1]["direct"] = 0
        with self.assertRaises(ValueError):
            ip.views(row)
        for key in ("fee", "total", "monthly"):
            row = deepcopy(self.rows[3])
            del row["previews"][0][key]
            with self.subTest(key=key), self.assertRaises(ValueError):
                ip.views(row)

    def test_nonzero_post_fee_item_rejected(self):
        row = deepcopy(self.rows[2])
        for key in ("fuel", "ammunition"):
            row["expenses"][key] = 1
            with self.assertRaises(ValueError):
                ip.fits(row, self.study["screens"][2], (), False)
            row["expenses"][key] = 0

    def test_closing_is_excluded_from_quote_and_credit_enumeration(self):
        row, screen, move = self.rows[1], self.study["screens"][1], self.study["moves"][1]
        extra, _ = ip.views(row)
        pool = ip.fits(row, screen, extra, False)
        self.assertEqual(ip.postings(row, screen, move, pool),
                         ip.postings(row, screen, dict(move, closing=-100.), pool))
        actual = ip._support(row, screen, move, pool, extra)
        changed = ip._support(row, screen, dict(move, closing=-100.), pool, extra)
        self.assertEqual(actual["settlement"]["credits"], 2)
        self.assertEqual(actual["settlement"]["balances"], 1)
        self.assertEqual(actual["settlement"]["credits_matching_balance"], 2)
        self.assertEqual(changed["settlement"]["credits_matching_balance"], 0)
        self.assertEqual(changed["all_fixed"], actual["all_fixed"])

    def test_incompatible_extra_quote_cannot_be_ignored(self):
        row = self.rows[1]
        extra = (ip.View(0, 1_000_000, 1_000_000, 0, False),)
        pool = ip.fits(row, self.study["screens"][1], extra, False)
        self.assertGreater(len(pool), 0)
        self.assertFalse(any(p.fixed or p.relaxed or p.changed_group for p in pool))

    def test_extra_fee_charge_has_an_independent_forward_solution(self):
        # Check every April observation by forward addition, independently
        # of the reducer's inverse-subtotal implementation.
        row, screen = self.rows[3], self.study["screens"][3]
        extra, _ = ip.views(row)
        for fit in ip.fits(row, screen, extra, False):
            allowed = []
            for v in extra:
                fees = [405915744.] if v.inherited else ip.base.candidates(v.fee, expanded=False)
                totals = ip.base.candidates(v.total, expanded=False)
                monthly = ip.base.candidates(v.monthly, expanded=False)
                allowed.append(any(single(fit.subtotal + fee) in totals and
                                   single(fit.allocation - single(fit.subtotal + fee)) in monthly
                                   for fee in fees))
            self.assertEqual(fit.fixed, all(allowed))

    def test_anonymous_witness_is_consistent_but_nonunique(self):
        w = self.report["witness"]
        self.assertEqual(w["matched_quote_months"], 5)
        self.assertEqual(w["settlement_months_compared"], 1)
        self.assertIsNone(w["actual_hull_prices"])
        self.assertIsNone(w["observed_other_writes"])
        a, b = w["variants"]
        self.assertEqual(shift(a["base_installment"], 1), b["base_installment"])
        self.assertEqual((a["commissioning"], b["commissioning"]), (42_596_200., 42_596_204.))
        self.assertEqual(a["quotes"], b["quotes"])
        for price in (a, b):
            self.assertEqual(single(single(.7) * price["base_installment"]), price["individual_commission"])
            self.assertEqual(single(sum(single(single(.7) * x) for x in
                                        [46_836_896., price["base_installment"], 8_224_277.])),
                             price["commissioning"])
            self.assertEqual(price["expenses"], 2_094_555_648.)
            self.assertEqual(single(price["allocation"] - price["expenses"]), 1_326_242_048.)
            self.assertEqual(single(self.rows[3]["funds"] + price["income"]), self.rows[4]["funds"])
        self.assertEqual([q["fee"] for q in a["quotes"]], [0., 405915744., 507396512.])
        self.assertEqual([q["monthly"] for q in a["quotes"]], [1813302272., 1407386496., 1305905792.])

    def test_both_hypothetical_cohorts_use_the_same_build_schedule(self):
        left = ip.cohort(5_790_545.5)
        right = ip.cohort(5_790_546.)
        self.assertEqual([r[0] for r in left], [21, 20, 20, 18, 17])
        self.assertEqual([r[1] for r in left], [0, 1, 1, 3, 2])
        self.assertEqual([a[2][1] for a in left], [b[2][1] for b in right])
        self.assertEqual([i for i, pair in enumerate(zip(left, right)) if pair[0] != pair[1]], [3])
        with self.assertRaises(ValueError):
            ip.cohort(5_790_546.5)

    def test_wrong_calibration_digest_rejected(self):
        with patch.object(ip.stock, "PUBLIC_DIGEST", "0" * 64), self.assertRaises(ValueError):
            ip.report()


if __name__ == "__main__":
    unittest.main()
