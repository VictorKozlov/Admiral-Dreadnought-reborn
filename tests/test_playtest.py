"""Generated stand-ins only. No installed game or real account files are opened."""
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from tools import playtest


def content(folder):
    return {p.name: p.read_bytes() for p in folder.iterdir() if p.is_file()}


class PlaytestTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.game = self.root / "steamapps" / "common" / "fixture"
        self.profile = self.root / "account"
        self.private = self.root / "private"
        self.game.mkdir(parents=True)
        self.profile.mkdir()
        self.manifest = self.game.parent.parent / "appmanifest_1069660.acf"
        self.manifest.write_text(f'"buildid" "{playtest.evidence.BUILD}"', encoding="utf8")
        self.slot = self.profile / "save_0.bin"
        self.other = self.profile / "save_1.bin"
        self.settings = self.profile / "settings.bin"
        self.receipt = self.private / "receipt.json"
        self.slot.write_bytes(b"previous")
        self.other.write_bytes(b"retained")
        self.settings.write_bytes(b"settings")
        self.args = self.game, self.profile, self.private
        self.cli = ["--game", str(self.game), "--profile", str(self.profile), "--private", str(self.private)]
        for module, name in ((playtest.installed, "load"), (playtest.evidence, "verify")):
            mock = patch.object(module, name)
            mock.start()
            self.addCleanup(mock.stop)

    def test_record_only_creates_a_new_independent_archive(self):
        before = content(self.profile)
        result = playtest.record(*self.args)
        self.assertEqual(result["verified_private_copies"], 3)
        self.assertEqual(result["campaigns_unchanged"], 2)
        self.assertFalse(result["live_reload_verified"])
        self.assertEqual(playtest.verify(*self.args), result)
        self.assertEqual(content(self.profile), before)
        for name, data in before.items():
            self.assertEqual((self.private / name).read_bytes(), data)
            self.assertFalse((self.private / name).samefile(self.profile / name))
        originals = content(self.private)
        with self.assertRaises(ValueError):
            playtest.record(*self.args)
        with self.assertRaises(ValueError):
            playtest.record(self.game, self.profile, self.private / "nested")
        self.assertEqual(content(self.private), originals)

    def test_exactly_one_slot_exception_without_writes(self):
        playtest.record(*self.args)
        saved = content(self.private)
        self.slot.write_bytes(b"fresh calibration")
        self.settings.write_bytes(b"updated")
        current = content(self.profile)
        with self.assertRaisesRegex(ValueError, "Protected"):
            playtest.verify(*self.args)
        result = playtest.verify(*self.args, test_slot=1)
        self.assertEqual(result["campaigns_unchanged"], 1)
        self.assertEqual(result["auxiliary_changes"], 1)
        self.assertTrue(result["test_slot_changed"])
        self.assertEqual(result["verified_private_copies"], 3)
        self.assertFalse(result["live_reload_verified"])
        self.assertEqual(content(self.private), saved)
        self.assertEqual(content(self.profile), current)
        self.other.write_bytes(b"unexpected save change")
        with self.assertRaisesRegex(ValueError, "Protected"):
            playtest.verify(*self.args, test_slot=1)

    def test_auxiliary_additions_and_removals_are_reported(self):
        playtest.record(*self.args)
        self.settings.unlink()
        (self.profile / "preferences.BIN").write_bytes(b"new")
        result = playtest.verify(*self.args, test_slot=1)
        self.assertEqual(result["auxiliary_changes"], 2)
        self.assertFalse(result["test_slot_changed"])

    def test_no_missing_empty_or_added_slot(self):
        playtest.record(*self.args)
        for slot in (self.slot, self.other):
            previous = slot.read_bytes()
            for replacement in (None, b""):
                with self.subTest(slot=slot.name, data=replacement), self.assertRaises(ValueError):
                    if replacement is None:
                        slot.unlink()
                    else:
                        slot.write_bytes(replacement)
                    playtest.verify(*self.args, test_slot=1)
            slot.write_bytes(previous)
        (self.profile / "SAVE_4.BIN").write_bytes(b"new")
        with self.assertRaisesRegex(ValueError, "unexpected campaign"):
            playtest.verify(*self.args, test_slot=1)

    def test_slot_must_have_preexisting_backup(self):
        self.slot.unlink()
        playtest.record(*self.args)
        with self.assertRaisesRegex(ValueError, "original private backup"):
            playtest.verify(*self.args, test_slot=1)
        self.slot.write_bytes(b"new")
        with self.assertRaises(ValueError):
            playtest.verify(*self.args, test_slot=1)

    def test_all_archived_files_remain_protected(self):
        playtest.record(*self.args)
        self.slot.write_bytes(b"new campaign")
        for file in (self.slot, self.other, self.settings):
            archived = self.private / file.name
            original = archived.read_bytes()
            archived.write_bytes(b"modified")
            with self.subTest(name=file.name), self.assertRaisesRegex(ValueError, "Damaged private"):
                playtest.verify(*self.args, test_slot=1)
            archived.unlink()
            with self.assertRaisesRegex(ValueError, "inventory"):
                playtest.verify(*self.args, test_slot=1)
            archived.write_bytes(original)
        (self.private / "extra.bin").write_bytes(b"extra")
        with self.assertRaisesRegex(ValueError, "inventory"):
            playtest.verify(*self.args, test_slot=1)

    def test_receipt_rejects_invalid_names_duplicates_and_nonstock(self):
        playtest.record(*self.args)
        saved = self.receipt.read_text(encoding="utf8")
        for name in ("../save_1.bin", r"..\save_0.bin", "file:save.bin", "NUL.bin", "SAVE_0.BIN"):
            data = json.loads(saved)
            data["files"][name] = "a" * 64
            self.receipt.write_text(json.dumps(data), encoding="utf8")
            with self.subTest(name=name), self.assertRaises(ValueError):
                playtest.verify(*self.args, test_slot=1)
        for field, value in (("build", 0), ("switches", {}), ("files", []), ("unknown", True)):
            data = dict(json.loads(saved), **{field:value})
            self.receipt.write_text(json.dumps(data), encoding="utf8")
            with self.subTest(field=field), self.assertRaises(ValueError):
                playtest.verify(*self.args, test_slot=1)
        for replacement in ("true", "0", "null", "false, \"tracing\": false"):
            self.receipt.write_text(saved.replace("false", replacement, 1), encoding="utf8")
            with self.subTest(replacement=replacement), self.assertRaises(ValueError):
                playtest.verify(*self.args, test_slot=1)

    def test_unsafe_paths_rejected_before_copying(self):
        checkout = self.root / "mock-project"
        checkout.mkdir()
        for destination in (self.game / "backup", self.profile / "backup",
                            self.root / "held" / ".." / "outside", checkout / "unsafe"):
            with self.subTest(path=destination.name), patch.object(playtest, "ROOT", checkout), self.assertRaises(ValueError):
                playtest.record(self.game, self.profile, destination)
        with self.assertRaises(ValueError):
            playtest.record(self.game, self.game, self.private)
        self.assertFalse(self.private.exists())

    def test_link_to_another_file_cannot_be_a_backup_or_test_slot(self):
        playtest.record(*self.args)
        self.slot.unlink()
        self.slot.hardlink_to(self.other)
        with self.assertRaisesRegex(ValueError, "independent"):
            playtest.verify(*self.args, test_slot=1)
        self.slot.unlink()
        self.slot.write_bytes(b"new")
        copy = self.private / self.other.name
        copy.unlink()
        copy.hardlink_to(self.other)
        with self.assertRaisesRegex(ValueError, "independent"):
            playtest.verify(*self.args, test_slot=1)

    def test_unsupported_build_and_loader_block_verification(self):
        playtest.record(*self.args)
        previous = self.manifest.read_bytes()
        self.manifest.write_bytes(b'"buildid" "1"')
        with self.assertRaisesRegex(ValueError, "Unsupported"):
            playtest.verify(*self.args, test_slot=1)
        self.manifest.write_bytes(previous)
        (self.game / "moDS").mkdir()
        with self.assertRaisesRegex(ValueError, "loader"):
            playtest.verify(*self.args, test_slot=1)

    def test_cli_exception_is_verification_only(self):
        with redirect_stderr(StringIO()):
            for mode, slot in (("record", "1"), ("verify", "2"), ("verify", "0")):
                with self.assertRaises(SystemExit):
                    playtest.main([mode, *self.cli, "--test-slot", slot])
        self.assertFalse(self.private.exists())
        playtest.record(*self.args)
        for slot in (True, 1.0, "1", 0, 2):
            with self.assertRaises(ValueError):
                playtest.verify(*self.args, test_slot=slot)
        self.slot.write_bytes(b"new")
        output = StringIO()
        with redirect_stdout(output):
            playtest.main(["verify", *self.cli, "--test-slot", "1"])
        self.assertTrue(json.loads(output.getvalue())["test_slot_changed"])
        self.assertNotIn(str(self.private), output.getvalue())


if __name__ == "__main__":
    unittest.main()
