"""PERF-13. Detached synthetic closures only. No private inputs or application files."""
from copy import deepcopy
from hashlib import sha256
import json
import os
from pathlib import Path
import shutil
import tempfile
import unittest
from unittest.mock import patch
from uuid import uuid4

from tools import construction_receipt as receipt
from tools import construction_trace as visitor

if __package__:
    from .test_construction_trace import Trace
else:
    from test_construction_trace import Trace


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def dump(path, data):
    path.write_text(json.dumps(data, allow_nan=False), encoding="utf-8")


def update(path, **fields):
    dump(path, json.loads(path.read_bytes()) | fields)


def state(turn, pending=False):
    data = [None]*35
    data[1:6] = [53, True, 1920, b"fixture-world", [turn]]
    data[25:28] = [False, False, 1]
    data[29], data[32], data[34] = 1234, 1, 1
    data[18] = [[None, b"notice", b"usa", True, [turn], None, None, None]] if pending else []
    data[6] = []
    for owner in ["italy", *sorted(visitor.OPPONENTS)]:
        p = [None]*60
        p[1:6] = [owner.encode(), owner == "italy", owner != "italy", True, False]
        p[7], p[24], p[26], p[30] = 7787338240.+1024*(turn-3), 50., .25, .2548842430114746
        p[31], p[50], p[59] = .9959357380867004 if turn == 3 else 1., False, 100.
        data[6].append(p)
    return data


def reading(world, opening):
    p = world[6][0]
    return dict(schema=2, build=20510515, split="instrumented-construction-only",
                mode="notice", index=2, year=1920, turn=world[5][0], player="italy", designs=1,
                difficulty=1, shared=1, historical=False, cash=p[7], events=len(world[18]),
                tech_percent=50, training=.25, transport=.25488424, capacity=round(p[31], 8),
                army_funding_percent=100, opening=opening)


def lines(path, items):
    path.write_text("\n".join(items)+"\n", encoding="utf-8")


class Turn(Trace):
    """Extend the local management fixture with its refit and opening markers."""
    def scope(self, *args, **kwargs):
        if args == ("Turn",) and kwargs["state"] == 0:
            super().scope("Turn", state=0, nxt=1)
            self.rows[-1]["reported"] = 0
            self.tick += 20000
            super().scope("Turn", state=1, nxt=16)
            self.rows[-1]["reported"] = 11
            super().scope("Turn", state=16, nxt=17)
            self.rows[-1]["reported"] = 11
            kwargs["state"] = 17
        super().scope(*args, **kwargs)


class Detached:
    def __init__(self, home, *, key="C091", oil=False, pending=False, reject=None):
        self.home = home
        self.root = home/key
        self.root.mkdir(parents=True)
        self.month = self.root/"m004"
        self.probe, self.loader = home/"observer.dll", home/"loader.dll"
        self.probe.write_bytes(b"fixture observer")
        self.loader.write_bytes(b"fixture loader")
        self.opening = home/"april.bin"
        self.opening.write_bytes(b"x"*2204681)
        self.before, self.after = state(3), state(4, pending)
        self.reason = reject or ("pending decisions" if pending else "limit")
        self.start = digest(self.opening).upper()
        self.opts = dict(key=key, opening_sha256=self.start, probe_sha256=digest(self.probe),
                         loader_sha256=digest(self.loader))
        (self.root/"request.txt").write_bytes(
            f"{key}|notice|manual|1920|3|1|{self.start}|construction".encode())
        (self.root/"stop.txt").write_bytes(self.reason.encode())
        header = ["Game Name: Admiral Dreadnoughts Test 188", "MelonLoader v0.7.5 Open-Beta",
                  "Admiral turn probe v0.8.0", f"SHA256 Hash: '{digest(self.probe).upper()}'"]
        events = []
        player = ["--- game start, version:1.7.0.0 Live ---"]
        initialization = self.reason.startswith("initialization ")
        if not initialization:
            events.append(f"Bounded observer ready {key} notice manual")
        proof = dict(schema=2, version="0.8.0", build=20510515, split="instrumented-construction-only",
                     key=key, mode="notice", index=2, year=1920, from_turn=3, requested=1,
                     completed=int(not reject), reason=self.reason, interrupted=self.reason == "interrupted",
                     opening=self.start, last_exit=None, rejection=None, construction=None,
                     notice=None, notice_steps=0)
        if not initialization and reject != "session timeout":
            self.month.mkdir()
            events.append("Monitoring private turn 3")
            dump(self.month/"input.json", reading(self.before, self.start))
            self.trace = x = Turn()
            if reject:
                x.rows = x.rows[:3]
                x.meta.update(count=3, complete=False, to_turn=-1)
                proof.update(rejection="Running/Popup/-1/Other/1")
            else:
                tags = receipt.v.NOTICE if oil else receipt.QUIET
                save = x.row("Save")
                ticks = {tag: save["start"]-300+i*10 for i, tag in enumerate(tags)}
                ticks.update(Saved=save["stop"]+1, HideProgress=save["stop"]+8,
                             HiddenAgain=save["stop"]+20, Timer=save["stop"]+50)
                x.notice.update(callbacks=0, shows=int(oil), yields=0, ticks=ticks,
                                kind="oil-close-only" if oil else "construction-quiet")
                x.side["map_ready"] = not (oil or pending)
                (self.month/"exit.bin").write_bytes(b"exit")
                last = digest(self.month/"exit.bin").upper()
                dump(self.month/"exit.json", dict(reading(self.after, self.start), digest=last))
                proof.update(last_exit=last, notice_steps=len(tags), construction=x.side, notice=x.notice)
                phases = ["[NextTurn]: Date: 4/1/1920"]
                phases.extend(f"{k}: {v}ms" for k, v in x.block["phases_ms"])
                phases.append(f"Total: {x.block['total_ms']}ms")
                lines(self.month/"phases.txt", phases)
                player.extend(phases)
                events.append(f"Captured turn 4 slices {len(x.rows)}")
            dump(self.month/"meta.json", x.meta)
            lines(self.month/"slices.tsv", ["\t".join(visitor.COLUMNS),
                  *["\t".join(str(row[k]) for k in visitor.COLUMNS) for row in x.rows]])
        events.append("Observer stop "+self.reason)
        lines(self.root/"Latest.log", ["[12:34:56.789] "+s for s in
              [*header, *["[Admiral_turn_probe] "+e for e in events]]])
        lines(self.root/"Player.log", player)
        dump(self.root/"observer.json", proof)
        (self.root/"closed.bin").write_bytes(b"closed")
        self.closed = deepcopy(self.before if reject else self.after)
        self.closed[29] += 1
        self.seal()

    def seal(self):
        hashes = {str(path.relative_to(self.root)).replace("/", "\\"): digest(path)
                  for path in self.root.rglob("*") if path.is_file() and path.name != "close.json"}
        dump(self.root/"close.json", dict(key=self.root.name, split="instrumented-construction-only",
             stop=self.reason, files=hashes, dll=digest(self.probe), loader=digest(self.loader)))
        self.opts["close_sha256"] = digest(self.root/"close.json")

    def run(self, **overrides):
        decoded = {self.opening.read_bytes(): self.before, b"exit": self.after, b"closed": self.closed}
        with patch.object(receipt.snapshot, "unpack", side_effect=decoded.__getitem__):
            return receipt.verify(self.root, self.opening, self.probe, self.loader, **(self.opts | overrides))


class ConstructionReceipt(unittest.TestCase):
    def example(self, **options):
        path = Path(tempfile.gettempdir())/("construction-test-"+uuid4().hex)
        path.mkdir()
        self.addCleanup(shutil.rmtree, path)
        return Detached(path, **options)

    def test_two_terminal_paths_and_scope_accounting(self):
        for oil, pending in ((False, False), (False, True), (True, True), (True, False)):
            case = self.example(oil=oil, pending=pending)
            result = case.run()
            self.assertEqual(result["committed"], 1)
            self.assertEqual(result["rejections"], [])
            self.assertEqual(result["usable_turns"], 1)
            self.assertFalse(result["timing_acceptance_eligible"] or result["clean_calibration"])
            m, = result["measurements"]
            self.assertEqual(m["pending_events"], int(pending))
            self.assertEqual(m["terminal"]["steps"], 19 if oil else 13)
            self.assertIs(m["map_ready"], not (oil or pending))
            self.assertIsNone(m["click_to_control_ms"])
            self.assertIsNone(m["terminal"]["wait_to_input_ms"])
            self.assertTrue(m["terminal"]["timer_to_sample_ms"] > 0)
            self.assertEqual(m["scope_count"], len(case.trace.rows))
            self.assertAlmostEqual(m["observed_thread_cpu_ms"], m["observed_ms"]/2)
            self.assertAlmostEqual(m["observed_dotnet_bytes"], m["observed_ms"]*1000)
            self.assertGreaterEqual(m["capture_ms"], m["timer_ms"])
            self.assertEqual(m["io_read_bytes"], 1)
            self.assertGreater(m["manage"]["attributed_ms"], 0)
            for hidden in ("fixture", case.start, "C091", "april.bin", "exit.bin", str(case.root),
                           "7787338240", "construction-test", case.opts["probe_sha256"]):
                self.assertNotIn(hidden, json.dumps(result, allow_nan=False))

    def test_partial_and_pre_arm_failure_release_no_timings(self):
        for stop in ("unresolved popup", "interrupted", "initialization TypeLoadException", "session timeout"):
            case = self.example(reject=stop, key="C002")
            result = case.run()
            self.assertEqual(result["usable_turns"], 0)
            self.assertEqual(result["measurements"], [])
            self.assertEqual(result["committed"], 0)
            self.assertTrue(result["same_on_close"])
            self.assertIs(result["partial"], case.month.exists())
            self.assertEqual(result["recorded_scopes"], 3 if case.month.exists() else None)
            self.assertIn("not_committed", result["rejections"])
            if stop.startswith("initialization"):
                self.assertIn("initialization", result["rejections"])
            if case.month.exists():
                self.assertIn("manual_gate", result["rejections"])
                update(case.month/"meta.json", complete=True)
                case.seal()
                self.assertRaises(ValueError, case.run)

    def test_runtime_fault_post_capture_and_changed_close_are_rejections(self):
        for log, text, flag in (("Latest.log", "GameManager.SaveInternal", "save_error"),
                                ("Player.log", "Fatal error: fixture", "runtime_error"),
                                ("Latest.log", "System.IO.InvalidDataException", "runtime_error")):
            case = self.example()
            with (case.root/log).open("a", encoding="utf8") as f:
                f.write(text+"\n")
            case.seal()
            result = case.run()
            self.assertTrue(result[flag])
            self.assertEqual((result["committed"], result["usable_turns"], result["measurements"]), (1, 0, []))
        case = self.example()
        case.closed[2] = 1  # True == 1 in Python, a different serialized type.
        result = case.run()
        self.assertFalse(result["same_on_close"])
        self.assertIn("closed_state_changed", result["rejections"])
        self.assertEqual(result["measurements"], [])

    def test_external_anchors_and_replay(self):
        case = self.example()
        for field in ("probe_sha256", "loader_sha256", "opening_sha256", "close_sha256"):
            self.assertRaises(ValueError, case.run, **{field: "e"*64})
        for key in ("C001", "C000", "C100", "C09a", "C091\n"):
            self.assertRaises(ValueError, case.run, key=key)
        # Even a completely resealed archive cannot replace an external pin.
        original = case.opts["close_sha256"]
        with (case.root/"Latest.log").open("a", encoding="utf8") as f:
            f.write("extra line\n")
        self.assertRaises(ValueError, case.run)
        case.seal()
        self.assertRaises(ValueError, case.run, close_sha256=original)
        command = case.root/"request.txt"
        command.write_bytes(command.read_bytes()+b"\n")
        case.seal()
        self.assertRaises(ValueError, case.run)

    def test_header_and_commit_identity(self):
        case = self.example()
        for file, edits in (("observer.json", (dict(completed=True), dict(notice_steps=19),
                            dict(split="instrumented-timing-only"), dict(version="0.7.1"),
                            dict(last_exit=case.start), dict(from_turn=4), dict(rejection="Running/Poll/0/None/0"))),
                            ("m004/input.json", (dict(opening=case.start.lower()), dict(index=True),
                            dict(cash=0), dict(transport=.25), dict(historical=True))),
                            ("m004/exit.json", (dict(events=2), dict(digest=case.start), dict(shared=True))),
                            ("m004/meta.json", (dict(dropped=1), dict(depth=True), dict(extra=1),
                            dict(complete=False), dict(to_turn=-1), dict(read_bytes=-1), dict(frequency=0)))):
            path = case.root/file
            raw = path.read_bytes()
            for changes in edits:
                with self.subTest(file=file, changes=tuple(changes)):
                    path.write_bytes(raw)
                    update(path, **changes)
                    case.seal()
                    self.assertRaises(ValueError, case.run)
            path.write_bytes(raw)
        (case.month/"meta.json").write_bytes(raw.replace(b"{", b'{"count":1,', 1))
        case.seal()
        self.assertRaises(ValueError, case.run)

    def test_arrival_ownership_configuration_and_pending_stop(self):
        case = self.example()
        for i, val in ((1, 46), (3, 1940), (4, b"switched"), (5, [4.]), (27, True), (32, 0), (25, True)):
            old = case.after[i]
            case.after[i] = val
            self.assertRaises(ValueError, case.run)
            case.after[i] = old
        case.before[6][-1][3] = False
        self.assertRaises(ValueError, case.run)
        case.before[6][-1][3] = True
        case.before[6][0][7] += 1024
        self.assertRaises(ValueError, case.run)
        case = self.example(pending=True)
        case.trace.side["map_ready"] = True
        update(case.root/"observer.json", construction=case.trace.side)
        case.seal()
        self.assertRaises(ValueError, case.run)

    def test_reversed_stamps_and_counter_clock_changes(self):
        for oil in (False, True):
            case = self.example(oil=oil)
            path = case.root/"observer.json"
            x = case.trace
            for mutation in ({"OilDone": x.notice["ticks"]["Oil"]},
                             {"Oil": x.notice["ticks"]["OilDone"]+1},
                             {"Timer": x.row("Turn", -1)["stop"]+1},
                             {"Save": x.row("Save")["start"]},
                             {"Oil": True}, {"Fake": 1}):
                notice = dict(x.notice, ticks=x.notice["ticks"] | mutation)
                update(path, notice=notice)
                case.seal()
                self.assertRaises(ValueError, case.run)
            update(path, notice=x.notice)
            update(case.month/"meta.json", frequency=4_000_000)
            case.seal()
            self.assertRaises(ValueError, case.run)

    def test_outer_clock_and_refit_markers(self):
        case = self.example()
        path = case.month/"slices.tsv"
        orig = path.read_text().splitlines()
        for row, field, value in ((2, "reported", 10), (3, "next", 16),
                                  (len(orig)-3, "reported", 7777)):
            altered = orig.copy()
            cells = altered[row].split("\t")
            cells[visitor.COLUMNS.index(field)] = str(value)
            altered[row] = "\t".join(cells)
            lines(path, altered)
            case.seal()
            self.assertRaises(ValueError, case.run)

    def test_log_and_phase_mismatches(self):
        case = self.example()
        for file, before, after in (
                ("Latest.log", "v0.8.0", "v0.8.1"), ("Latest.log", "v0.7.5", "v0.7.0"),
                ("Latest.log", "Test 188", "Test 189"), ("Latest.log", "Monitoring private turn 3", "changed"),
                ("Latest.log", "Captured turn 4", "Captured turn 5"), ("Latest.log", "C091", "C099"),
                ("Latest.log", digest(case.probe).upper(), "A"*64), ("Player.log", "1.7.0.0", "1.8.0.0"),
                ("Player.log", "4/1/1920", "3/1/1920"), ("m004/phases.txt", "Save: 1ms", "Save: 2ms")):
            path = case.root/file
            raw = path.read_bytes()
            self.assertIn(before.encode(), raw)
            path.write_bytes(raw.replace(before.encode(), after.encode()))
            case.seal()
            self.assertRaises(ValueError, case.run)
            path.write_bytes(raw)
        for log in ("Latest.log", "Player.log"):
            path = case.root/log
            raw = path.read_bytes()
            path.write_bytes(raw*2)
            case.seal()
            self.assertRaises(ValueError, case.run)
            path.write_bytes(raw)

    def test_missing_excess_and_shared_files(self):
        case = self.example()
        extra = case.root/"m003"
        extra.mkdir()
        case.seal()
        self.assertRaises(ValueError, case.run)
        extra.rmdir()
        (case.month/"exit.json").unlink()
        case.seal()
        self.assertRaises(ValueError, case.run)
        case = self.example()
        old = case.root
        case.root = case.root/".."/case.root.name
        self.assertRaises(ValueError, case.run)
        case.root = old
        try:
            os.link(case.month/"meta.json", case.home/"other")
        except OSError:
            self.skipTest("Hard links unavailable in fixture location")
        self.assertRaises(ValueError, case.run)

    def test_mid_read_seal_change_is_caught(self):
        case = self.example()
        original = visitor.reduce

        def change(*args):
            result = original(*args)
            with (case.root/"request.txt").open("ab") as request:
                request.write(b"\n")
            return result

        with patch.object(visitor, "reduce", side_effect=change):
            self.assertRaises(ValueError, case.run)


if __name__ == "__main__":
    unittest.main()
