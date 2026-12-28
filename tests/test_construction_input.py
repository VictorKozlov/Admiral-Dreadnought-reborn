"""PERF-13. No real profiles or campaigns."""
from hashlib import sha256
import importlib.util
from pathlib import Path
import tempfile
from unittest import TestCase, skipUnless
from unittest.mock import patch

from campaign import snapshot
from tools import construction_input as ci, probe_recovery as rc


def encode(turn, extra=None):
    import lz4.block
    import msgpack
    p = [None] * 60
    p[1:3] = [b"italy", True]
    p[7] = 7787338240.
    p[27] = .10000000149011612
    p[30] = ci.INHERITED if turn == 3 else ci.RECOVERY
    p[31] = .9959357380867004
    a = [None] * 35
    a[1], a[3], a[5], a[6] = 53, 1920, [turn], [p]
    a[18], a[24], a[27], a[34] = [], [], 1, 1
    if extra:
        extra(a, p)
    raw = msgpack.packb(a, use_single_float=True)
    packed = lz4.block.compress(raw, store_size=False)
    return (bytes([201]) + (len(packed)+5).to_bytes(4, "big") + bytes([99, 210])
            + len(raw).to_bytes(4, "big") + packed)


@skipUnless(importlib.util.find_spec("lz4") and importlib.util.find_spec("msgpack"),
            "Optional campaign readers")
class InputTests(TestCase):
    def test_changes_one_scalar_only(self):
        before, after = encode(3), encode(4)
        data = ci._derive(before, after)
        original = snapshot.unpack(before)
        self.assertEqual(original[6][0][30], ci.INHERITED)
        original[6][0][30] = ci.RECOVERY
        self.assertEqual(snapshot.unpack(data), original)
        self.assertNotEqual(data, after)

    def test_reject_changed_order_duplicate_marker_dates_prompts_and_cash(self):
        for k, value in ((18, [1]), (27, 0), (24, [2]), (34, 0), (3, 1910), (9, ci.INHERITED)):
            with self.subTest(key=k), self.assertRaises(ValueError):
                ci._derive(encode(3, lambda a, p: a.__setitem__(k, value)), encode(4))
        for k, value in ((1, b"france"), (2, False), (30, 0), (31, 1), (7, 1), (27, 0)):
            with self.subTest(key=k), self.assertRaises(ValueError):
                ci._derive(encode(3, lambda a, p: p.__setitem__(k, value)), encode(4))
        for after in (encode(3), encode(4, lambda a, p: p.__setitem__(30, 1)), b"bad"):
            with self.assertRaises(ValueError):
                ci._derive(encode(3), after)

    def test_recheck_before_deriving(self):
        reduced = ci.settlement1920.evidence()
        with patch.object(ci.italy_accounts, "Record") as read, patch.object(
                ci.italy_accounts, "aggregate", return_value=reduced):
            read.return_value.binary.side_effect = lambda family, i: encode(i)
            with self.assertRaisesRegex(ValueError, "Unapproved"):
                ci.prepare("detached", "seal", "install", "a"*64)
            reduced["arms"]["hard"][3]["pages"][-1]["orders"] = []
            with self.assertRaisesRegex(ValueError, "Changed April"):
                ci.prepare("detached", "seal", "install", "a"*64)


class GuardTests(TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = Path(temp.name)
        self.guard = root/"guard-C001"
        self.guard.mkdir()
        self.profile = root/"Game Labs"/rc.PRODUCT
        (self.profile/"Designs").mkdir(parents=True)
        self.logs = root/"Logs"
        self.logs.mkdir()
        for k in rc.FILES:
            (self.profile/k).write_bytes(("initial " + k).encode("ascii"))
        self.saved = rc.state(self.profile)
        self.prior = self.saved["save_2.bin"]
        self.before = rc.snapshot(self.profile, self.guard, "before", self.prior)
        self.data = b"a" * ci.SIZE
        self.pin = sha256(self.data).hexdigest()
        record = dict(split=ci.SPLIT, digest=self.pin, field="italy.transport",
                      before=ci.INHERITED, after=ci.RECOVERY, bytes=ci.SIZE)
        with patch.object(ci, "prepare", return_value=(self.data, record)):
            self.origin = ci.register(self.logs, None, None, None, self.pin)
            with self.assertRaises(FileExistsError):
                ci.register(self.logs, None, None, None, self.pin)

    def stage(self):
        return ci.install_private_input(self.profile, self.guard, self.before,
                                        self.prior, self.logs, self.pin, self.origin)

    def test_single_request_binding(self):
        self.assertEqual(ci.command("C001", self.pin),
                         ("C001|notice|manual|1920|3|1|" + self.pin.upper() + "|construction").encode("ascii"))
        for key in ("P001", "C000", "C100", "C002\n", "Q001", "../C001"):
            with self.assertRaises(ValueError):
                ci.command(key, self.pin)
        with self.assertRaises(ValueError):
            ci.command("C002", self.pin[:-1])

    def test_preserve_outside_profile_and_guard(self):
        self.assertEqual(self.stage(), self.pin)
        self.assertEqual(rc.state(self.profile), {**self.saved, "save_2.bin": self.pin})
        self.assertEqual(rc._pinned(self.guard/"before", self.before), self.saved)
        with self.assertRaises(ValueError):
            self.stage()
        (self.profile/"Player.log").write_bytes(b"test run")
        (self.profile/"save_2.bin").write_bytes(b"arrival")
        after = rc.snapshot(self.profile, self.guard, "after", self.prior)
        final = rc.state(self.profile)
        link = dict(key="C001", files={"closed.bin":final["save_2.bin"], "Player.log":final["Player.log"]})
        for expected in (["save_2.bin", "Player.log"], []):
            self.assertEqual(rc.restore(self.profile, self.guard, self.prior, self.before, after, link), expected)
            self.assertEqual(rc.state(self.profile), self.saved)

    def test_interruption_between_staging_and_launch(self):
        self.stage()
        after = rc.snapshot(self.profile, self.guard, "after", self.prior)
        failure = rc.seal_failure(self.profile, self.guard, self.prior, self.before, after)
        for expected in (["save_2.bin"], []):
            self.assertEqual(rc.recover_failure(self.profile, self.guard, self.prior,
                                                self.before, after, failure), expected)
            self.assertEqual(rc.state(self.profile), self.saved)

    def test_guard_and_closed_source_must_match(self):
        self.prior = "0"*64
        with self.assertRaises(ValueError):
            self.stage()
        self.prior = self.saved["save_2.bin"]
        (self.profile/"Player.log").write_bytes(b"another launch")
        with self.assertRaises(ValueError):
            self.stage()
        self.assertEqual(rc.state(self.profile)["save_2.bin"], self.prior)

    def test_reject_replaced_private_registration(self):
        file = ci.approved(self.logs, self.pin, self.origin)
        file.write_bytes(self.data[:-1] + b"x")
        with self.assertRaises(ValueError):
            self.stage()
        self.assertEqual(rc.state(self.profile), self.saved)

    def test_product_and_guard_scope(self):
        for name in ("guard-C000", "guard-C100", "guard-X001", "guard-C01", "guard-Q001"):
            self.guard = self.guard.with_name(name)
            self.guard.mkdir()
            with self.assertRaises(ValueError):
                self.stage()
        self.guard = self.guard.with_name("guard-C001")
        other = self.profile.with_name("Ultimate Admiral Dreadnoughts")
        other.mkdir()
        self.profile = other
        with self.assertRaisesRegex(ValueError, "Test product only"):
            self.stage()
        self.assertEqual(list(other.iterdir()), [])
