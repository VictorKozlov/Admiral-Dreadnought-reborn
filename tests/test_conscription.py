"""Generated schema-53 rows only. No private files, installed tables or game."""
from copy import deepcopy
from itertools import combinations
import json
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from campaign import conscription as c, national


def fixture():
    people = []
    for name in (b"alpha", b"bravo", b"charlie"):
        row = [None] * 60
        row[1:6] = [name, not people, bool(people), True, False]
        row[50], row[55], row[59] = False, 0., 100.
        people.append(row)
    pairs = [[None, a[1], b[1], 0., False, [-1], 0., 0., -1., [0], 0, False]
             for a, b in combinations(people, 2)]
    save = [None] * 35
    save[1], save[5], save[6], save[15] = 53, [0], people, pairs
    return save


PARAMS = dict(state=10_000_000_000., home_population=20_000_000, population=30_000_000,
              military_gov=1.2, war_turns=0)


def bill(save, **changes):
    return c.price(save, "alpha", **(PARAMS | changes))


class ConscriptionTests(unittest.TestCase):
    def test_threshold_war_and_order(self):
        doc = fixture()
        for attitude, rate in ((-100., .015), (-99.99999, .03), (-60.0001, .03),
                               (-60., .03), (-59.99999, .015), (60., .015), (100., .015)):
            with self.subTest(attitude=attitude):
                doc[15][0][3] = attitude
                self.assertEqual(c.peace_rate(doc, "alpha"), rate)
                self.assertEqual(c.peace_rate(doc, "bravo"), rate)
                self.assertEqual(c.peace_rate(doc, "charlie"), .015)
        doc[15][0][3] = -73.
        before = deepcopy(doc)
        summary = bill(doc)
        self.assertEqual(doc, before)
        for table in (6, 15):
            doc[table].reverse()
        for row in doc[15]:
            row[1], row[2] = row[2], row[1]
        self.assertEqual(bill(doc), summary)
        encoded = json.dumps(summary, allow_nan=False)
        for player in ("alpha", "bravo", "charlie"):
            self.assertNotIn(player, encoded)

    def test_disabled_and_other_flags(self):
        doc = fixture()
        doc[15][0][3:5] = [-61., True]
        doc[15][0][11] = True
        doc[6][1][4:6] = [False, True]
        self.assertEqual(c.peace_rate(doc, "alpha"), .03)
        doc[6][1][50] = True
        self.assertEqual(c.peace_rate(doc, "alpha"), .015)
        with self.assertRaises(ValueError):
            c.peace_rate(doc, "bravo")
        doc[15][0][3] = -100
        self.assertFalse(bill(doc)["at_war"])

    def test_one_tense_relation_is_enough_and_two_do_not_stack(self):
        doc = fixture()
        doc[15][0][3] = -60
        first = bill(doc)
        doc[15][1][3] = -75
        second = bill(doc)
        self.assertEqual((first["high_tension_relations"], second["high_tension_relations"]), (1, 2))
        self.assertEqual(first["selected_annual"], second["selected_annual"])
        doc[15][1][3] = -100
        self.assertEqual(c.diplomacy(doc, "alpha"),
                         dict(active_relations=2, high_tension_relations=1, war_relations=1, peace_rate=.03))
        mixed = bill(doc, war_turns=8)
        self.assertEqual((mixed["war_relations"], mixed["peace_rate"]), (1, .03))

    def test_corrupt_and_ambiguous_rows_even_after_a_match(self):
        for path, replacement in (
            ((1,), 53.), ((0,), 0), ((6, 2, 1), b"alpha"), ((6, 1, 50), 0),
            ((6, 1, 4), 1), ((15, 2, 4), 0), ((15, 1, 11), None),
            ((15, 1, 2), b"alpha"), ((15, 2, 2), b"absent"), ((15, 1, 1), "bravo"),
            ((15, 2, 3), True), ((15, 2, 3), float("nan")), ((15, 2, 3), float("-inf")),
            ((15, 2, 3), 101), ((15, 2, 3), -101), ((15, 2), []), ((6, 2), []),
        ):
            with self.subTest(path=path, replacement=replacement):
                doc = fixture()
                doc[15][0][3] = -61
                dest = doc
                for part in path[:-1]:
                    dest = dest[part]
                dest[path[-1]] = replacement
                with self.assertRaises(ValueError):
                    c.peace_rate(doc, "alpha")

    def test_missing_pair_and_duplicate_inverse(self):
        doc = fixture()
        row = doc[15].pop()
        with self.assertRaises(ValueError):
            c.peace_rate(doc, "alpha")
        doc[15].append(row)
        inverse = list(row)
        inverse[1], inverse[2] = inverse[2], inverse[1]
        doc[15].append(inverse)
        with self.assertRaises(ValueError):
            c.peace_rate(doc, "alpha")
        for name in ("unknown", b"alpha", None, ""):
            with self.assertRaises(ValueError):
                c.peace_rate(fixture(), name)

    def test_peace_annual_bill_and_cap(self):
        doc = fixture()
        value = bill(doc)
        expected = (20_000_000 + .05 * 10_000_000) * .35 * (.35 + .65 * 10_000_000_000 /
                   (20_000_001 * 1000)) * .015 * 10_000 * (.75 + .6 * 30_000_000 / 750_000_000)
        self.assertAlmostEqual(value["selected_annual"], expected, places=5)
        self.assertEqual(value["selected_annual"], value["normal"]["annual"])
        self.assertEqual(value["tense"]["annual"], value["selected_annual"] * 2)
        doc[15][0][3] = -60
        small = bill(doc, state=10_000_000)
        self.assertGreater(small["tense"]["uncapped_annual"], small["selected_annual"])
        self.assertEqual(small["selected_annual"], 5_500_000)
        self.assertEqual(small["annual_difference"], 0)

    def test_funding_is_separate_from_mobilization(self):
        doc = fixture()
        full = bill(doc)
        doc[6][0][59] = 0
        self.assertEqual(bill(doc), full)
        doc[6][0][55], doc[6][0][59] = 40, 80
        scaled = bill(doc)
        self.assertAlmostEqual(scaled["selected_annual"], full["selected_annual"] * .8)
        self.assertEqual(scaled["saved_army_fraction"], .8)
        adjusted = bill(doc, army_fraction=.9)
        self.assertEqual((adjusted["used_army_fraction"], adjusted["saved_army_fraction"]), (.9, .8))
        self.assertEqual(doc[6][0][59], 80)
        self.assertEqual(c._army_step(330., 1000., 80.), 90.)
        self.assertEqual(c._army_step(330.01, 1000., 80.), 70.)
        self.assertEqual(c._army_step(340., 1000., 25.), 25.)
        self.assertEqual(c._army_step(290., 1000., 95.), 100.)

    def test_war_duration_and_population_scaling_are_independent(self):
        doc = fixture()
        large = dict(home_population=300_000_000, population=300_000_000, state=2e12, military_gov=1)
        quiet = bill(doc, **large)
        doc[15][0][3] = -100
        entry = bill(doc, **large)
        self.assertTrue(entry["at_war"])
        self.assertEqual(entry["peace_rate"], .015)
        self.assertAlmostEqual(quiet["selected_annual"] / entry["selected_annual"], .52)
        war = bill(doc, **large, war_turns=60)
        self.assertEqual(war["annual_difference"], 0)
        self.assertAlmostEqual(war["selected_annual"] / entry["selected_annual"], .115 / .015)
        doc[15][0][3] = 0
        postwar = bill(doc, **large, war_turns=30)
        self.assertFalse(postwar["at_war"])
        self.assertEqual(postwar["war_turns"], 30)
        self.assertAlmostEqual(postwar["selected_annual"] / quiet["selected_annual"], .065 / .015)

    def test_calibration_guards_and_anonymous_output(self):
        doc = fixture()
        doc[15][0][3] = -60.
        doc[16] = []
        powers = ("alpha", "bravo", "charlie")
        for p in doc[6]:
            p[53:55] = [-1, -1]
        receipt = dict(campaign="it1890a", build=20510515, schema=53, human="italy",
                       difficulty="normal", mode="Mixed", year=1890, provenance="clean-confirmed",
                       split="holdout", opening_hash="synthetic")
        tables = SimpleNamespace(players=set(powers), captured=dict(receipt=receipt, owners={}))
        with self.assertRaisesRegex(ValueError, "calibration"):
            c.calibration(doc, tables, 1)
        receipt["split"] = "calibration"
        with self.assertRaises(ValueError):
            c.calibration(doc, tables, 7)
        regions = {n: dict(home_population=4_000_000, population=5_000_000,
                           regions=2e9, oil=0.) for n in powers}
        basis = {n: dict(base=1e9, income_mod=[1.], year_scale=1., difficulty_scale=1.) for n in powers}
        navy = dict(initial_accumulated=0, recorded=dict(capacity=1, wealth=0, loss_income=0,
                                                       penalty=0, revolution=False))
        with (patch("campaign.income_trace.frame"),
              patch("campaign.installed.prepare", return_value=(basis, {})),
              patch("campaign.snapshot.politics", return_value=dict(military_gov=1)),
              patch("campaign.snapshot.areas", return_value=(regions, {}, {})),
              patch("campaign.snapshot.navy", return_value=navy)):
            row = c.calibration(doc, tables, 1)
            self.assertEqual((row["major_count"], row["tense_major_count"]), (3, 2))
            self.assertEqual(row["tension_attitudes"], [-60.])
            self.assertTrue(all(q["state"] == 3e9 for q in row["quotes"]))
            encoded = json.dumps(row, allow_nan=False)
            self.assertFalse(any(k in encoded for k in (*powers, "synthetic", "it1890a")))
            doc[15][0][3] = -100.
            with self.assertRaisesRegex(ValueError, "war"):
                c.calibration(doc, tables, 1)

    def test_validation_and_no_reference_mutation(self):
        baseline = deepcopy(national.EXPECTED)
        for updates in (dict(home_population=0), dict(population=1), dict(state=float("nan")),
                        dict(war_turns=-1), dict(war_turns=True), dict(military_gov=-1),
                        dict(army_fraction=0), dict(army_fraction=101)):
            with self.assertRaises(ValueError):
                bill(fixture(), **updates)
        for invalid in (None, False, -1, 20, 101):
            doc = fixture()
            doc[6][0][59] = invalid
            with self.assertRaises(ValueError):
                bill(doc, army_fraction=.8)
        self.assertEqual(national.EXPECTED, baseline)
