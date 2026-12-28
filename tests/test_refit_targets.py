"""PERF-12. Exercise questionable target identity without game files."""
from copy import deepcopy
import json
from unittest import TestCase
from uuid import UUID

from tools import refit_targets as targets, refit_measure as rm
try:
    from tests.test_refit_measure import fixture, ship
except ModuleNotFoundError:
    from test_refit_measure import fixture, ship


def example(erased=True):
    f = fixture()
    for r in f[4] + f[5]:
        r[4:6] = [[[1, b"part", False]], [[b"component"]]]
        r[10] = b"shape"
        r[15:18] = [4800., 5., -.5]
        r[67:71] = [0., False, 100., False]
        r[71:75] = [None, None, b"", b""]
        r[87] = False
        if r[66] == 0:
            r[2] = targets.EMPTY
    if erased:
        f[5][1][66] = 7
    return f


def arrival_mutations():
    yield 0, 6, False
    yield 0, 6, .01
    yield 0, 7, True
    yield 0, 8, 1
    yield 0, 87, True
    yield 0, 2, targets.EMPTY
    yield 0, 10, b"other"
    yield 0, 15, 4500.
    yield 0, 16, True
    yield 0, 4, [[1, b"part", 0]]
    yield 0, 5, [[b"extra"]]
    for key, value in ((1, targets.EMPTY), (1, b"x"), (2, None), (2, b""), (2, b"0"*36),
                       (2, str(UUID(int=110)).encode()), (3, b"dd"), (4, []), (5, None),
                       (6, 1.), (7, True), (8, True), (10, b"other"), (15, 4799.),
                       (16, 0.), (17, -.51), (62, b"germany"), (62, b"china"),
                       (67, .1), (68, True), (69, None), (69, float("nan")), (69, 99.),
                       (70, True), (71, b"port"),
                       (74, b"port"), (87, True)):
        yield 1, key, value
    for status in [1, 2, 3, 4, 5, 6, 8, 9, 10, 11, 12, -1, None, True]:
        yield 1, 66, status


class Assignments(TestCase):
    def test_two_outcomes_stay_separate(self):
        f = example()
        with self.assertRaises(rm.NonstandardTarget):
            rm.reconcile(*f)
        result = rm.reconcile(*f, audit_targets=True)
        labels = result["target_audit"]
        self.assertEqual((labels["assignments"], labels["ordinary"], labels["erased"]), (2, 1, 1))
        self.assertEqual([r["status"] for r in labels["targets"]], ["Erased", "None"])
        for field in ("completion", "usability", "callback_failures"):
            self.assertIsNone(labels[field])
        self.assertEqual(result["totals"]["without_transition"], 1)
        self.assertEqual(result["visits"][1]["exhausted"], 0)
        self.assertEqual(result["visits"][1]["target_status"], "Erased")
        self.assertNotIn("00000000-", json.dumps(result))
        self.assertNotIn("part", json.dumps(result))
        with self.assertRaises(rm.NonstandardTarget):
            rm.reconcile(*f)

    def test_no_new_status_claim_on_the_strict_path(self):
        f = example(False)
        simple = rm.reconcile(*f)
        self.assertNotIn("target_audit", simple)
        actual = rm.reconcile(*f, audit_targets=True)
        self.assertEqual(simple["totals"], actual["totals"])
        self.assertEqual(actual["target_audit"]["erased"], 0)
        with self.assertRaises(ValueError):
            rm.reconcile(*f, audit_targets=1)

    def test_reject_unmarked_hull_and_non_template(self):
        for index, field, value in arrival_mutations():
            f = example()
            f[5][index][field] = value
            with self.subTest(index=index, field=field, value=value), self.assertRaises(ValueError):
                rm.reconcile(*f, audit_targets=True)

    def test_existing_identity_cannot_hide_as_a_special_target(self):
        for erased in (True, False):
            f = example(erased)
            template = deepcopy(f[5][1])
            template[66] = 0
            f[4].append(template)
            if erased:
                with self.assertRaisesRegex(ValueError, "already existed"):
                    rm.reconcile(*f, audit_targets=True)
            else:
                got = rm.reconcile(*f, audit_targets=True)
                self.assertFalse(got["target_audit"]["targets"][0]["fresh"])
                template[10] = b"unrelated"
                with self.assertRaises(ValueError):
                    rm.reconcile(*f, audit_targets=True)

    def test_extra_references_and_aliases(self):
        for where, code in ((4, 1), (5, 1), (5, 2), (5, 10)):
            f = example()
            extra = deepcopy(f[5][0])
            extra[1] = str(UUID(int=837)).encode()
            extra[66] = code
            f[where].append(extra)
            with self.subTest(where=where, status=code), self.assertRaises(ValueError):
                rm.reconcile(*f, audit_targets=True)
        f = example()
        f[5][1][1] = f[5][0][1]
        with self.assertRaises(ValueError):
            rm.reconcile(*f, audit_targets=True)

    def test_trace_must_still_match_every_hull(self):
        f = example()
        entry = f[0]["visits"][1]
        entry["target"] = "f"*64
        with self.assertRaises(ValueError):
            rm.reconcile(*f, audit_targets=True)
        f = example()
        f[0]["visits"][1]["links"].clear()
        with self.assertRaises(ValueError):
            rm.reconcile(*f, audit_targets=True)

    def test_retired_hulls_never_add_a_start(self):
        f = example()
        f[5][0][66] = 7
        self.assertEqual(targets.audit(*f[4:6])["erased"], 0)
        with self.assertRaises(ValueError):
            rm.reconcile(*f, audit_targets=True)

    def test_one_design_can_have_many_witnessed_assignments(self):
        f = example()
        for i in range(6):
            for where in (4, 5):
                extra = deepcopy(f[where][0])
                extra[1] = str(UUID(int=1000+i)).encode()
                f[where].append(extra)
        result = targets.audit(*f[4:6])
        self.assertEqual((result["ordinary"], result["erased"], len(result["targets"])), (1, 7, 2))
        with self.assertRaises(ValueError):
            rm.reconcile(*f, audit_targets=True)
