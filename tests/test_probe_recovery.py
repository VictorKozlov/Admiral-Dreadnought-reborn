from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from tools import probe_recovery as recovery


class RecoveryTests(TestCase):
    def setUp(self):
        self.temp = TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        base = Path(self.temp.name)
        self.source = base/"Game Labs"/recovery.PRODUCT
        (self.source/"Designs").mkdir(parents=True)
        self.guard = base/"guard-P003"
        self.guard.mkdir()
        self.populate(b"example")
        self.start = recovery.state(self.source)
        self.allowed = self.start["save_2.bin"]

    def populate(self,label):
        for name in recovery.FILES:
            (self.source/name).write_bytes(label+name.encode())

    def record(self):
        self.before = recovery.snapshot(self.source,self.guard,"before",self.allowed)
        self.populate(b"closed")
        self.exit = recovery.state(self.source)
        self.after = recovery.snapshot(self.source,self.guard,"after",self.allowed)
        self.closure = dict(key="P003",files={"closed.bin":self.exit["save_2.bin"],
                                             "Player.log":self.exit["Player.log"]})

    def restore(self):
        return recovery.restore(self.source,self.guard,self.allowed,self.before,self.after,self.closure)

    def test_observer_cost_has_separate_four_file_closure(self):
        src=self.source
        for key in ("H000","H005","P003","K011","V002"):
            guard=self.guard.with_name("guard-"+key)
            guard.mkdir(exist_ok=True)
            with self.assertRaises(ValueError):
                recovery.snapshot(src,guard,"before",self.allowed,cost=True)
        for key in ("H001","H002","H003","H004"):
            guard=self.guard.with_name("guard-"+key)
            guard.mkdir()
            for opts in ({},{"mode":True},{"cost":True,"mode":True},{"cost":1}):
                with self.assertRaises(ValueError):
                    recovery.snapshot(src,guard,"before",self.allowed,**opts)
            before=recovery.snapshot(src,guard,"before",self.allowed,cost=True)
            self.populate(b"closed")
            after=recovery.snapshot(src,guard,"after",self.allowed,cost=True)
            end=recovery.state(src)
            receipt=dict(key=key,files={**end,"closed.bin":end["save_2.bin"]},
                         purpose="cost-recovery-only",before=before,after=after)
            def apply(obj):
                return recovery.restore(src,guard,self.allowed,before,after,obj,cost=True)
            for bad in (dict(receipt,key="H005"),dict(receipt,purpose="score"),
                        dict(receipt,files={**receipt["files"],"settings.bin":"foreign"})):
                with self.assertRaises(ValueError):
                    apply(bad)
                self.assertEqual(end,recovery.state(src))
            self.assertEqual(set(recovery.FILES),set(apply(receipt)))
            self.assertEqual([],apply(receipt))
            self.assertEqual(self.start,recovery.state(src))

    def test_refuse_foreign_or_ambiguous_files(self):
        self.record()
        for p in (self.source/"Designs"/"anything", self.source/"save_0.bin",
                  self.source/"restore-test.tmp",self.guard/"after"/"extra.bin"):
            with self.subTest(target=p.name):
                p.write_bytes(b"extra")
                with self.assertRaises(ValueError):
                    self.restore()
                self.assertEqual((self.source/"save_2.bin").read_bytes(), b"closedsave_2.bin")
                p.unlink()
        (self.source/"Player-prev.log").write_bytes(b"newer")
        with self.assertRaises(ValueError):
            self.restore()
        self.assertEqual((self.source/"save_2.bin").read_bytes(),b"closedsave_2.bin")

    def test_recovery_after_each_interrupted_file(self):
        self.record()
        for position in range(1,5):
            with self.subTest(position=position):
                self.populate(b"closed")
                count = 0
                original = Path.replace

                def interrupt(source,target):
                    nonlocal count
                    result = original(source,target)
                    count += 1
                    if count==position:
                        raise InterruptedError()
                    return result

                with patch.object(Path,"replace",interrupt):
                    with self.assertRaises(InterruptedError):
                        self.restore()
                self.assertEqual(self.restore(),list(recovery.FILES[position:]))
                self.assertEqual(recovery.state(self.source),self.start)
                self.assertEqual(self.restore(),[])
                self.assertEqual(recovery._pinned(self.guard/"after",self.after),self.exit)

    def test_closed_observation_must_match_both_files_and_key(self):
        self.record()
        for field in ("key","closed.bin","Player.log"):
            subject = self.closure if field=="key" else self.closure["files"]
            with self.subTest(field=field),patch.dict(subject,{field:"other"}):
                with self.assertRaisesRegex(ValueError,"Unmatched"):
                    self.restore()
                self.assertEqual(recovery.state(self.source),self.exit)

    def test_interrupt_before_replace_stops_for_review(self):
        self.record()
        with patch.object(Path,"replace",side_effect=InterruptedError):
            with self.assertRaises(InterruptedError):
                self.restore()
        pending = list(self.source.glob("restore-*.tmp"))
        self.assertEqual(len(pending),1)
        with self.assertRaisesRegex(ValueError,"Unexpected profile entry"):
            self.restore()
        self.assertTrue(pending[0].is_file())
        self.assertEqual((self.source/"save_2.bin").read_bytes(),b"closedsave_2.bin")

    def test_staging_preserves_multi_megabyte_bin_and_log_limits(self):
        (self.source/"save_2.bin").write_bytes(b"s"*2410666)
        (self.source/"Player.log").write_bytes(b"p"*1048577)
        self.start = recovery.state(self.source)
        self.allowed = self.start["save_2.bin"]
        self.record()
        self.assertEqual(self.restore(),list(recovery.FILES))
        self.assertEqual(recovery.state(self.source),self.start)
        self.assertEqual(self.restore(),[])
        with self.assertRaisesRegex(ValueError,"Write size"):
            recovery._written(self.source/"save_2.bin",2410665)

    def test_no_overwrite_or_other_product(self):
        with self.assertRaises(ValueError):
            recovery.snapshot(self.source,self.guard,"before","f"*64)
        self.record()
        with self.assertRaises(FileExistsError):
            recovery.snapshot(self.source,self.guard,"after",self.allowed)
        self.source = self.source.rename(self.source.with_name("Other product"))
        with self.assertRaises(ValueError):
            self.restore()

    def test_independent_seal_and_backup(self):
        self.record()
        for slot in ("before","after"):
            old = getattr(self,slot)
            setattr(self,slot,"0"*64)
            with self.assertRaises(ValueError):
                self.restore()
            setattr(self,slot,old)
            p = self.guard/slot/"Player.log"
            content = p.read_bytes()
            p.write_bytes(b"archived and altered")
            with self.assertRaises(ValueError):
                self.restore()
            p.write_bytes(content)
        self.assertEqual(recovery.state(self.source),self.exit)

    def test_shared_file_refused(self):
        new_file = self.guard/"other"
        try:
            new_file.hardlink_to(self.source/"settings.bin")
        except (NotImplementedError,OSError):
            self.skipTest("Hard links unavailable")
        with self.assertRaises(ValueError):
            recovery.snapshot(self.source,self.guard,"before",self.allowed)

    def test_failed_capture_requires_two_snapshots_and_separate_seal(self):
        self.record()
        args = self.source,self.guard,self.allowed,self.before,self.after
        seal = recovery.seal_failure(*args)
        self.assertFalse((self.guard/"close.json").exists())
        with self.assertRaises(FileExistsError):
            recovery.seal_failure(*args)
        with self.assertRaisesRegex(ValueError,"Unverified failed exit"):
            recovery.recover_failure(*args,self.after)
        self.assertEqual(recovery.state(self.source),self.exit)
        self.assertEqual(recovery.recover_failure(*args,seal),list(recovery.FILES))
        self.assertEqual(recovery.recover_failure(*args,seal),[])
        self.assertEqual(recovery.state(self.source),self.start)
        self.assertEqual(recovery._pinned(self.guard/"after",self.after),self.exit)
        self.assertFalse((self.guard/"close.json").exists())

    def test_recovery_only_never_replaces_a_later_edit_or_accepts_a_relabel(self):
        self.record()
        args = self.source,self.guard,self.allowed,self.before,self.after
        save = self.source/"save_2.bin"
        original = save.read_bytes()
        save.write_bytes(b"unexpected")
        with self.assertRaisesRegex(ValueError,"Exit changed"):
            recovery.seal_failure(*args)
        save.write_bytes(original)
        seal = recovery.seal_failure(*args)
        save.write_bytes(b"new")
        with self.assertRaisesRegex(ValueError,"Unarchived"):
            recovery.recover_failure(*args,seal)
        self.assertEqual(save.read_bytes(),b"new")
        save.write_bytes(original)
        marker = self.guard/"failed-recovery.json"
        marker.write_bytes(marker.read_bytes().replace(b"false",b"true"))
        with self.assertRaisesRegex(ValueError,"Unverified failed exit"):
            recovery.recover_failure(*args,recovery.fingerprint(marker))
        self.assertEqual(recovery.state(self.source),self.exit)
