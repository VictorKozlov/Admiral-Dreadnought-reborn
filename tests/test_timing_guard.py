from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch
from tools import timing_guard as guard


class TimingGuardTests(TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        self.game, self.profile, self.original, self.base = (root/n for n in ("game","profile","orig","base"))
        self.game.mkdir()
        self.profile.mkdir()
        for leaf in guard.SLOTS.values():
            (self.profile/leaf).write_bytes(leaf.encode())
        (self.profile/"mission_data.bin").write_bytes(b"constant")
        (self.profile/"settings.bin").write_bytes(b"1")
        for mock in [patch.object(guard.pt,"preflight"),
                     patch.object(guard,"unpack",side_effect=lambda data: [None]*14+[float(data[:1])]+[data[1:]]*28)]:
            mock.start()
            self.addCleanup(mock.stop)
        guard.pt.record(self.game,self.profile,self.original)
        self.slot(1).write_bytes(b"calibration")
        (self.profile/"settings.bin").write_bytes(b"2")
        guard.pt.record(self.game,self.profile,self.base)

    def slot(self, index):
        return self.profile/guard.SLOTS[index]

    def check(self, changed=()):
        return guard.verify(self.game,self.profile,self.original,self.base,changed)

    def test_exact_stage_and_unexpected_slot(self):
        self.assertEqual(self.check()["timing_slots"], [])
        self.slot(2).write_bytes(b"ordinary")
        self.assertEqual(self.check([2])["protected_slots"], [1,3,4,5])
        for slots in ([],[3],[2,3],[1],[2,2],[True],[2.0]):
            with self.subTest(slots=slots), self.assertRaises(ValueError):
                self.check(slots)
        self.slot(3).write_bytes(b"heavy")
        self.assertEqual(self.check([3,2])["protected_slots"], [1,4,5])
        for p in [self.slot(1),self.slot(4),self.slot(5),self.profile/"mission_data.bin"]:
            old = p.read_bytes()
            p.write_bytes(b"other")
            with self.assertRaisesRegex(ValueError,"Protected"):
                self.check([2,3])
            p.write_bytes(old)

    def test_reuse_or_corrupt_archive(self):
        self.slot(2).write_bytes(self.slot(1).read_bytes())
        with self.assertRaisesRegex(ValueError,"Reused"):
            self.check([2])
        self.slot(2).write_bytes(b"ordinary")
        self.slot(3).write_bytes(b"ordinary")
        with self.assertRaisesRegex(ValueError,"duplicate"):
            self.check([2,3])
        for folder in (self.base,self.original):
            p = folder/"save_4.bin"
            old = p.read_bytes()
            p.write_bytes(b"damaged")
            with self.assertRaisesRegex(ValueError, "Damaged"):
                self.check([2,3])
            p.write_bytes(old)

    def test_only_time_may_increase(self):
        p = self.profile/"settings.bin"
        p.write_bytes(b"3")
        self.assertTrue(self.check()["elapsed_field_changed"])
        for invalid in (b"1",b"3option",b""):
            p.write_bytes(invalid)
            with self.assertRaises(ValueError):
                self.check()

    def test_ext16_header_is_widened_in_memory_only(self):
        p = self.profile/"settings.bin"
        raw = b"\xc8\x01\x20\x63" + bytes(288)
        p.write_bytes(raw)
        with patch.object(guard, "unpack", return_value=[None]*14+[3.]+[None]*28) as read:
            self.assertEqual(guard.settings(p)[14], 3.)
            read.assert_called_once_with(b"\xc9\0\0"+raw[1:])
        self.assertEqual(p.read_bytes(), raw)
