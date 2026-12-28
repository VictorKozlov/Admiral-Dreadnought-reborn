import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from tools import mode_recovery as mr, probe_recovery as rc
from tools.verify_study import fingerprint


class ModeRestoreTests(TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = Path(temp.name).resolve()
        self.src = root/"Game Labs"/rc.PRODUCT
        self.guard, self.trial = root/"guard-K001",root/"K001"
        for path in (self.src/"Designs", self.guard, self.trial):
            path.mkdir(parents=True)
        for name in rc.FILES:
            (self.src/name).write_bytes(name.encode())
        self.opening = rc.state(self.src)
        self.pin = self.opening["save_2.bin"]
        self.before = rc.snapshot(self.src,self.guard,"before",self.pin,mode=True)
        self.args = (self.src,self.guard,self.pin,self.before)
        self.new = self.src/mr.FRESH
        self.new.write_bytes(b"new isolated slot")
        (self.src/"Player.log").write_bytes(b"completed or interrupted")
        (self.src/"settings.bin").write_bytes(b"other controls")
        req = self.trial/"request.txt"
        req.write_bytes(b"modes-v1|K001|1|mixed|1|h|h|h|h")
        self.request = fingerprint(req)
        self.log = self.trial/"events.jsonl"
        self.selection = dict(name="selection",data=dict(index=1,matches=1,window=2,saving=False,
                                                        allow=True,empty=True,display=True,vacant=True))
        self.dispatch = dict(name="dispatch",month=0)
        self.trace()

    def trace(self,*rows):
        rows = rows or (self.selection,self.dispatch)
        self.log.write_text("".join(json.dumps(q)+"\n" for q in rows),encoding="utf8")

    def preserve(self):
        self.seal = mr.preserve(*self.args,self.trial,self.request)

    def park(self):
        return mr.park_fresh(*self.args,self.seal,self.trial)

    def test_copied_verified_then_parked_twice(self):
        self.preserve()
        self.assertTrue(self.new.exists())
        self.assertTrue(self.park())
        self.assertFalse(self.park())
        self.assertEqual((self.guard/"exit"/mr.FRESH).read_bytes(),b"new isolated slot")
        after = mr.seal_four(*self.args,self.seal)
        self.assertEqual(mr.restore(*self.args,self.seal,after),["settings.bin","Player.log"])
        self.assertEqual(mr.restore(*self.args,self.seal,after),[])
        self.assertEqual(rc.state(self.src),self.opening)

    def test_no_new_slot_needed_for_early_failure(self):
        self.new.unlink()
        self.log.unlink()
        self.preserve()
        self.assertFalse(self.park())
        after = mr.seal_four(*self.args,self.seal)
        mr.restore(*self.args,self.seal,after)
        self.assertEqual(rc.state(self.src),self.opening)

    def test_wrong_key_denied_by_both_contracts(self):
        with self.assertRaises(ValueError):
            rc._vault(self.src,self.guard,"after")
        self.new.unlink()
        with self.assertRaises(ValueError):
            rc._vault(self.src,self.guard,"before")
        for key in ("R001","V000","V007","K100","K000","K0x2","K0010"):
            guard = self.guard.with_name("guard-"+key)
            guard.mkdir()
            with self.assertRaises(ValueError):
                rc.snapshot(self.src,guard,"before",self.pin,mode=True)
        for key in ("K001","K099","V001","V006"):
            guard = self.guard.with_name("guard-"+key)
            guard.mkdir(exist_ok=True)
            self.assertEqual(rc._vault(self.src,guard,"after",mode=True),(self.src,guard/"after"))

    def test_foreign_source_or_archive_cannot_displace_file(self):
        self.preserve()
        for path in (self.guard/"exit"/mr.FRESH, self.guard/"before"/"settings.bin",
                     self.new, self.src/"Player.log", self.src/"save_2.bin",self.trial/"request.txt",
                     self.log,self.guard/"exit.json"):
            with self.subTest(field=path.name):
                raw = path.read_bytes()
                path.write_bytes(raw+b" ")
                with self.assertRaises(ValueError):
                    self.park()
                self.assertTrue(self.new.exists())
                path.write_bytes(raw)
        old = self.seal
        self.seal = "0"*64
        with self.assertRaises(ValueError):
            self.park()
        self.assertTrue(self.new.exists())
        self.seal = old
        self.assertTrue(self.park())

    def test_ambiguous_or_missing_select_and_turn_order(self):
        rows = self.selection,self.dispatch
        for cases in (rows[::-1], rows+rows, (self.selection,), (self.dispatch,), (self.selection,{},self.dispatch)):
            self.trace(*cases)
            with self.assertRaises(ValueError):
                self.preserve()
        for k,v in self.selection["data"].items():
            with patch.dict(self.selection["data"],{k:not v if type(v) is bool else v+1}):
                self.trace()
                with self.assertRaises(ValueError):
                    self.preserve()
        self.assertTrue(self.new.exists())

    def test_other_profile_or_file_entry_aborts(self):
        for p in (self.src/"save_0.bin",self.src/"Designs"/"new",self.src/"save_1.old"):
            p.write_bytes(b"other")
            with self.assertRaises(ValueError):
                self.preserve()
            p.unlink()
        (self.src/"save_2.bin").write_bytes(b"changed")
        with self.assertRaises(ValueError):
            self.preserve()
        self.assertTrue(self.new.exists())

    def test_torn_trailing_log_does_not_invent_a_selection(self):
        full = self.log.read_bytes()
        self.log.write_bytes(full[:-2])
        with self.assertRaises(ValueError):
            self.preserve()
        self.log.write_bytes(full+b'{"other":')
        self.preserve()
        self.assertTrue(self.park())

    def test_shared_input_or_exit_stops(self):
        extra = self.guard.parent/"shared"
        try:
            extra.hardlink_to(self.new)
        except OSError:
            self.skipTest("No hardlink support")
        with self.assertRaises(ValueError):
            self.preserve()
        self.assertEqual(extra.read_bytes(),self.new.read_bytes())

    def test_interruption_before_removing_test_copy_is_recoverable(self):
        self.preserve()
        with patch.object(Path,"unlink",side_effect=InterruptedError):
            with self.assertRaises(InterruptedError):
                self.park()
        self.assertTrue(self.new.exists())
        self.assertTrue(self.park())

    def test_changed_restoration_and_protected_input(self):
        self.preserve()
        self.park()
        after = mr.seal_four(*self.args,self.seal)
        for item in (self.src/"settings.bin",self.guard/"exit"/mr.FRESH,self.guard/"after"/"Player.log"):
            orig = item.read_bytes()
            item.write_bytes(b"new")
            with self.assertRaises(ValueError):
                mr.restore(*self.args,self.seal,after)
            self.assertEqual(item.read_bytes(),b"new")
            item.write_bytes(orig)
