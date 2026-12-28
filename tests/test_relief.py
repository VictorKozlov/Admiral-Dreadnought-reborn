"""ECO-11. Public figures and generated records only. No operating game or profile."""
from copy import deepcopy
from itertools import combinations
import json
import os
from pathlib import Path
import unittest

from campaign import cash_response, relief, relief_evidence as source


def pairs():
    doc = relief.verified(relief.read(relief.REFERENCE))
    old = [None] * 35
    old[1], old[3], old[5], old[6], old[18] = 53, 1890, [5], [], []
    for pending, name in source.PAIRS:
        row = [None] * 60
        row[1:6] = [name.encode(), name == "italy", name != "italy", True, False]
        row[27:30], row[50], row[53:55] = [0, 0, 0], False, [-1, -1]
        old[6].append(row)
        old[18].append([None, pending.encode(), row[1], True, [5], 0, 0, 0])
    old[15] = [[None, a[1], b[1], 0., False, None, None, None, None, None, None, False]
               for a, b in combinations(old[6], 2)]
    new = deepcopy(old)
    new[18] = []
    for table, field in ((old, "before"), (new, "after")):
        for row, record in zip(table[6], doc["records"]):
            for key, pos in source.EXPOSE.items():
                row[pos] = record[field][key]
    return old, new


class PairedTests(unittest.TestCase):
    def test_four_answers_and_their_roles(self):
        old, new = pairs()
        previous = deepcopy((old, new))
        got = source.paired(old, new)
        self.assertEqual(previous, (old, new))
        expected = relief.read(relief.REFERENCE)["records"]
        self.assertEqual(got, [{k:v for k,v in r.items() if k != "inputs"} for r in expected])
        # Matching uses the player identifier even if row order changes.
        new[6].reverse()
        self.assertEqual(got, source.paired(old, new))

    def test_different_world_stale_date_or_unrelated_changes_rejected(self):
        for side, path, value in (
            (0, (1,), 54), (1, (3,), 1940), (1, (5,), [6]), (1, (9,), [123]),
            (0, (18, 0, 1), b"81"), (0, (18, 1, 2), b"spain"), (0, (18, 0, 3), False),
            (0, (18, 2, 4), [4]), (1, (18,), [1]), (1, (6, 0, 24), 40.),
            (1, (6, 0, 8), 7.), (1, (6, 0, 9), 20.), (1, (6, 2, 30), 0.),
            (0, (6, 2, 3), False), (1, (6, 1, 50), True), (1, (6, 3, 1), b"russia"),
        ):
            with self.subTest(side=side, path=path):
                pair = pairs()
                target = pair[side]
                for key in path[:-1]:
                    target = target[key]
                target[path[-1]] = value
                with self.assertRaises(ValueError):
                    source.paired(*pair)
        old, new = pairs()
        with self.assertRaisesRegex(ValueError, "preceding May"):
            source.extract(old, old, new, None, None, None)

    def test_actual_war_is_not_a_calm_relation_even_with_zero_loss(self):
        prior, current = pairs()
        prior[5] = [4]
        self.assertEqual(source._peace(prior, current, "italy"), .015)
        for state in (prior, current):
            state[15][0][3] = -100.
            with self.assertRaisesRegex(ValueError, "Unexpected war"):
                source._peace(prior, current, "italy")
            state[15][0][3] = 0.
        prior[15][0][3] = -60.
        with self.assertRaisesRegex(ValueError, "Tension changed"):
            source._peace(prior, current, "italy")
        current[15][0][3] = -72.
        self.assertEqual(source._peace(prior, current, "italy"), .03)

    @unittest.skipUnless(os.getenv("ADMIRAL_GAME"), "Optional verified installation")
    def test_pinned_event_table(self):
        self.assertEqual(source.terms(Path(os.environ["ADMIRAL_GAME"])), relief.TERMS)


class ReliefTests(unittest.TestCase):
    def setUp(self):
        self.doc = relief.verified(relief.read(relief.REFERENCE))
        self.report = relief.analyze(self.doc)

    def test_amounts_and_unobserved_fields(self):
        rows = self.report["observed"]
        self.assertIsNone(self.report["observed_player_emergency"])
        self.assertEqual(self.report["ai_total"], dict(posted=-40_674_592, after=2_146_859_584, change=2_187_534_176))
        self.assertEqual([r["delta"] for r in rows], [-21_537_168, 857_242_544, 559_941_116, 770_350_516])
        self.assertEqual([r["answer"] for r in rows], ["15_b", "83_a", "83_a", "83_a"])
        for r in rows:
            self.assertIsNone(r["observed_allocation"])
            self.assertIsNone(r["independent_transfer_log"])
            self.assertIsNone(r["unrest_attribution"])
            self.assertFalse(r["controls_changed"])
        for r in rows[1:]:
            self.assertEqual(r["changes"]["modifier"], 1.25)
            self.assertEqual(r["changes"]["prestige"], -25)
            self.assertLess(r["changes"]["wealth"], 0)
        self.assertNotIn("83_a", cash_response.TERMS)
        self.assertEqual(relief.TERMS["81_a"]["money"], 200)
        self.assertEqual(relief.TERMS["83_a"]["money"], 1000)

    def test_repricing_uses_no_saved_balance_or_later_funding_by_default(self):
        rows = self.report["observed"]
        self.assertEqual([r["branch"] for r in rows], ["quiet", "tense", "quiet", "tense"])
        self.assertEqual([r["estimate_minus_implied"] for r in rows], [41.67, 30.10, -24.45, -28347.85])
        self.assertEqual([r["model_close_minus_saved"] for r in rows], [-8, 320, -256, -283520])
        for doc, result in zip(self.doc["records"], rows):
            x = doc["inputs"]
            self.assertTrue({"cash", "answer", "pending", "before", "after"}.isdisjoint(x))
            estimate = relief.reconstruct(dict(x, fraction_after=.4), x["rate"])
            self.assertEqual(estimate, result["estimates"][result["branch"]])
            self.assertGreater(result["estimates"]["quiet"]["allocation"], result["estimates"]["tense"]["allocation"])
        china = rows[-1]
        self.assertEqual(china["allied_range"], [76_766_964.31, 77_246_443.19])
        self.assertEqual(china["using_arrival_fraction"], 72_861_490.53)
        self.assertLess(china["allied_range"][0], china["implied_allocation"])
        self.assertGreater(china["allied_range"][1], china["implied_allocation"])

    def test_range_is_exact_including_a_negative_transfer(self):
        rows = self.report["observed"]
        self.assertEqual([r["compatible"]["count"] for r in rows], [5, 1, 3, 1])
        for r in rows:
            fields = r["compatible"]
            first = relief.UINT.unpack(relief.FLOAT.pack(fields["low"]))[0]
            last = relief.UINT.unpack(relief.FLOAT.pack(fields["high"]))[0]
            for i in range(first-1, last+2):
                price = relief.pay(r["posted"], relief._float(i), relief.TERMS[r["answer"]]["money"])
                self.assertEqual(price == r["after"], first <= i <= last)
        for arguments in [(0, 0, 100), (0, 1, -25), (-1, 0, 0), (.1, 1, 200), (2, -2, True)]:
            with self.assertRaises(ValueError):
                relief.compatible(*arguments)

    def test_validation_and_reference_integrity(self):
        self.assertEqual(relief.verified(json.loads(json.dumps(self.doc, sort_keys=True))), self.doc)
        for path, value in (
            (("build",), 1), (("split",), "holdout"), (("month",), 7),
            (("records", 2, "nation"), "russia"), (("records", 1, "answer"), "81_a"),
            (("records", 1, "pending"), "81"), (("terms", "81_a", "money"), 1000),
            (("records", 2, "after", "cash"), 2.25), (("records", 0, "inputs", "opening_growth"), 0),
            (("records", 0, "after", "wealth"), 1), (("records", 3, "after", "prestige"), 0),
            (("records", 3, "after", "modifier"), 0), (("records", 3, "inputs", "rate"), .04),
            (("records", 1, "inputs", "home"), 1e9), (("records", 3, "before", "cash"), True),
            (("records", 0, "after", "training"), 1), (("records", 3, "inputs", "fraction_before"), .2),
        ):
            with self.subTest(path=path):
                changed = deepcopy(self.doc)
                target = changed
                for key in path[:-1]:
                    target = target[key]
                target[path[-1]] = value
                with self.assertRaises(ValueError):
                    relief.analyze(changed)
                with self.assertRaises(ValueError):
                    relief.verified(changed)
        changed = deepcopy(self.doc)
        changed["records"][0]["inputs"]["national_base"] += 1
        with self.assertRaisesRegex(ValueError, "Different June"):
            relief.verified(changed)

    def test_exact_zeros_deficits_and_censoring(self):
        q = relief.trial(-100, 100, 100, 0)
        self.assertEqual((q["after"],q["final"],q["first_negative"]), (0., 0., None))
        self.assertTrue(q["shortfall_censored"])
        self.assertEqual(relief.trial(-100, 100, 100, 10)["first_negative"], 1)
        q = relief.trial(-1, 100, 0, -25)
        self.assertEqual((q["first_negative"], q["final"], q["shortfall_censored"]), (0, 299., False))
        self.assertEqual(relief.trial(0, 100, 100, 25, 4)["first_negative"], None)
        self.assertEqual(relief.trial(0, 100, 100, 25, 5)["first_negative"], 5)
        for value in (dict(months=0), dict(months=True), dict(percent=1100),
                      dict(allocation=-1), dict(drain=101), dict(opening=1)):
            with self.assertRaises(ValueError):
                relief.trial(**(dict(opening=-5,allocation=100,percent=200,drain=25) | value))

    def test_grid_covers_all_levels_and_counts_recipients_once(self):
        s = self.report["sensitivity"]
        self.assertEqual(s["calculations"], 3*9*6)
        self.assertEqual(len({(r["nation"],r["percent"],r["drain"]) for r in s["study"]}), 162)
        totals = {t["percent"]:t for t in s["totals"]}
        self.assertEqual([t["negative_after"] for t in s["totals"]], [3, 1]+[0]*7)
        self.assertEqual(totals[200]["transfer"], [437_506_848,437_506_864])
        self.assertEqual(totals[1000]["after"], [2_146_859_584]*2)
        self.assertEqual(totals[0]["transfer"], [0.,0.])
        for r in s["study"]:
            self.assertEqual(r["first_negative"][0], r["first_negative"][1])
            self.assertEqual(r["no_deficit_through_12"], (r["first_negative"][0] is None)*r["allocations"])
            if r["drain"] == 0:
                self.assertEqual(r["after"], r["final"])
            if r["drain"] < 0:
                self.assertGreater(r["final"][0], r["after"][1])
            if r["percent"] == 1000:
                expected = next(g for g in self.report["observed"] if g["nation"] == r["nation"])
                self.assertEqual(r["after"], [expected["after"]]*2)
        for pct, drain, expected in ((200,25,[8,8,7]), (200,50,[4]*3), (400,25,[None]*3),
                                     (400,50,[8]*3), (1000,50,[None]*3), (1000,100,[10]*3)):
            observed = [r["first_negative"][0] for r in s["study"] if (r["percent"],r["drain"])==(pct,drain)]
            self.assertEqual(observed, expected)

    def test_invalid_intervals_and_duplicate_recipients_fail_closed(self):
        for change in ("count", "high", "nation"):
            rows = deepcopy(self.report["observed"])
            if change == "nation":
                rows[1]["nation"] = rows[2]["nation"]
            else:
                rows[2]["compatible"][change] += 100
            with self.assertRaises(ValueError):
                relief.compare(rows)


if __name__ == "__main__":
    unittest.main()
