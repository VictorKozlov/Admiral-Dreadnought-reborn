"""Generated schema 53 records and public Italy quotes only. No private data or installation."""
from hashlib import sha256
import json
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import mock_open, patch

from campaign import army_timing, cash_response, italy_inputs as reader, population_step
from campaign.config import read


EXAMPLES = Path(__file__).resolve().parents[1] / "examples"
APRIL = read(EXAMPLES / "italy-april.json")
MAY = read(EXAMPLES / "italy-may.json")
RECEIPT = dict(campaign="it1890a", build=20510515, schema=53, human="italy", difficulty="normal",
               mode="Mixed", year=1890, provenance="clean-confirmed", split="calibration")


def sample(case=APRIL):
    turn = case["month"] - 1
    save = [None] * 35
    save[1], save[3], save[5], save[26], save[27], save[34] = 53, 1890, [turn], False, 0, 1
    p = [None] + [0.] * 59
    p[1:6] = [b"italy", True, False, True, False]
    p[6], p[7], p[8], p[10], p[11] = case["budget_mod"], case["cash"], 7, 1, 2
    p[14], p[15], p[16] = case["wealth"], case["raw_growth"], 1
    p[21], p[22], p[24], p[26] = 0, 0, 50., .25
    p[31], p[32], p[49], p[50], p[52], p[59] = 1., case["pool"], False, False, case["national_stock"], 100
    save[6], save[9], save[13], save[14], save[16], save[18] = [p], [], [], [], [], []
    provinces, ships = {}, {}
    for i in range(9):
        name = f"private_region_{i}"
        r = [None] * 14
        r[1], r[2], r[4], r[5], r[7], r[9] = name.encode(), b"italy", b"italy", 0, 0., False
        r[6] = {0: case["home"] - 36250000, 8: case["other"] - 620000}.get(i, 0.)
        save[9].append(r)
        provinces[name] = dict(population="4531250" if i < 8 else "620000", isHome=str(int(i < 8)))
    for i, status in enumerate((1, 2 if turn < 4 else 11 if turn == 4 else 1)):
        r = [None] * 92
        r[1], r[62], r[66] = f"private_ship_{i}".encode(), b"italy", status
        save[13].append(r)
        ships[sha256(r[1]).hexdigest()] = {"owner": "italy"}
    captured = dict(receipt=dict(RECEIPT), vessels=ships, owners=dict.fromkeys(provinces, "italy"))
    mods = {"ConstitutionalMonarchy": [1.75, 1, 1, 1], "CentreParty": [1.07, 1, 1, 1]}
    tables = SimpleNamespace(provinces=provinces, captured=captured, mods=mods)
    ui = {k: case[k] for k in ("month", "quiet", *reader.OPEN_UI)}
    return save, tables, turn, ui


class ItalyInputsTests(unittest.TestCase):
    def test_generated_inputs_match_public_openings_and_downstream_contracts(self):
        for case in (APRIL, MAY):
            report = reader.extract(*sample(case))
            opening = reader.view(report, "opening")
            self.assertEqual(opening, case)
            self.assertEqual(len(army_timing.forecast(opening)["grid"]), 12)
            self.assertEqual(len(population_step.forecast(opening)["scenarios"]), 3)
            state = reader.view(report, "state")
            self.assertEqual(set(state), set(cash_response.FIELDS))
            self.assertEqual(state["tech"], .5)
            self.assertIsNone(state["budget"])
            self.assertNotIn("private_", json.dumps(report))

    def test_display_rounding_and_model_checks_are_independent_of_cash(self):
        save, tables, turn, ui = sample()
        row = next(x for x in read(EXAMPLES / "italy-reload.json")["finance"] if x["case"] == "apr_first")
        ui.update(army=row["army"], budget=row["allocation"], income=row["balance"], expenses=row["total"],
                  training=row["training"], shipping=row["transport"], research=row["research"], other_expenses=0)
        report = reader.extract(save, tables, turn, ui)
        quote = report["quote"]
        self.assertEqual(quote["displayed_line_sum"], 62925190)
        self.assertEqual(quote["expenses_minus_lines"], -10)
        self.assertEqual(quote["income_minus_budget_less_expenses"], -10)
        self.assertEqual(quote["model_minus_displayed"]["income"], -16.77)
        self.assertEqual(quote["model_minus_displayed"]["budget"], -42.02)
        self.assertEqual(report["opening"]["training"], .25)
        self.assertEqual(report["opening"]["transport"], 0)
        save[6][0][7] += 500000
        self.assertEqual(reader.extract(save, tables, turn, ui)["quote"], quote)
        ui["other_expenses"] = None
        missing = reader.extract(save, tables, turn, ui)["quote"]
        self.assertIsNone(missing["displayed_line_sum"])
        self.assertIsNone(missing["model_minus_displayed"])

    def test_unknowns_stay_missing_and_response_can_still_read_the_state(self):
        save, tables, turn, ui = sample()
        blank = reader.extract(save, tables, turn)
        self.assertEqual(blank["missing_opening"], list(reader.OPEN_UI))
        self.assertIsNone(blank["opening"]["quiet"])
        self.assertIsNone(blank["opening"]["commissioning"])
        self.assertEqual(reader.view(blank, "state")["cash"], APRIL["cash"])
        for override in (dict(gdp=None), dict(quiet=False), dict(assigned=None), dict(other_expenses=2),
                         dict(commissioning=3), dict(construction=0)):
            result = reader.extract(save, tables, turn, dict(ui, **override))
            with self.assertRaises(ValueError):
                reader.view(result, "opening")

    def test_arrival_is_witnessed_and_pending_answer_blocks_a_new_opening(self):
        save, tables, turn, ui = sample(MAY)
        save[18] = [[None, b"15", b"italy", True, [], 0, [], None]]
        ui.update(first_arrival=True, army=974238300)
        with self.assertRaises(ValueError):
            reader.extract(save, tables, turn, ui)
        report = reader.extract(save, tables, turn, ui, first_copy=True)
        self.assertEqual(report["pending_events"], ["15"])
        with self.assertRaises(ValueError):
            reader.view(report, "opening")
        arrival = reader.view(report, "arrival")
        scored = army_timing.score(army_timing.forecast(APRIL), arrival)
        self.assertEqual(scored["observed_cash_change"], MAY["cash"] - APRIL["cash"])
        ui.pop("army")
        missing = reader.extract(save, tables, turn, ui, first_copy=True)
        with self.assertRaises(ValueError):
            reader.view(missing, "arrival")
        cash = reader.view(missing, "cash-arrival")
        self.assertEqual(cash["boundary"], "first-arrival-before-choice")
        self.assertEqual(cash["cash"], MAY["cash"])

    def test_july_supported_and_later_turns_excluded(self):
        example = dict(MAY, month=7, budget_mod=.5, commissioning=0)
        save, tables, turn, ui = sample(example)
        save[18] = [[None, b"81", b"italy", True, [], 1, [], None]]
        report = reader.extract(save, tables, turn, dict(ui, first_arrival=True), first_copy=True)
        self.assertEqual(report["pending_events"], ["81"])
        self.assertEqual(report["cash_arrival"]["month"], 7)
        with self.assertRaises(ValueError):
            reader.extract(save, tables, 7)

    def test_reject_drift_wrong_family_and_bad_readings(self):
        for slot, field, value in ((None, 34, 2), (None, 27, 1), (None, 5, [4]), (6, 2, False),
                                   (6, 8, float("inf")), (6, 27, .1), (9, 7, 1),
                                   (9, 4, b"foreign"), (13, 1, b"new ship")):
            save, tables, turn, ui = sample()
            (save if slot is None else save[slot][0])[field] = value
            with self.assertRaises(ValueError):
                reader.extract(save, tables, turn, ui)
        save, tables, turn, ui = sample()
        for override in (dict(month=5), dict(quiet=1), dict(assigned=2.5), dict(training=True),
                         dict(upkeep=-1), dict(gdp=float("nan")), dict(next_cash=1)):
            with self.assertRaises(ValueError):
                reader.extract(save, tables, turn, dict(ui, **override))
        tables.captured["receipt"]["split"] = "holdout"
        with self.assertRaises(ValueError):
            reader.extract(save, tables, turn, ui)

    def test_file_guard_before_decoding_unregistered_or_ambiguous_sources(self):
        with patch.object(reader.playtest, "location", side_effect=lambda p: p), \
             patch.object(reader.playtest, "plain"), patch.object(reader.installed, "load") as load, \
             patch.object(reader, "read", return_value=dict(RECEIPT, split="holdout")):
            for name in ("after-003.bin", "save_0.bin", "../after-003.bin", "after-007.bin"):
                with self.assertRaises(ValueError):
                    reader.study("it1890a", name, "install")
            load.assert_not_called()

    def test_archive_must_match_both_receipt_and_selected_detached_bytes(self):
        raw = b"detached calibration fixture"
        save, tables, _, ui = sample()
        digest = sha256(raw).hexdigest()
        receipt = {"build": 20510515, "files": {"save_0.bin": digest}}
        with patch.object(reader.playtest, "location", side_effect=lambda p: p), \
             patch.object(reader.playtest, "plain"), patch.object(reader.installed, "load", return_value=(None, tables)), \
             patch.object(reader.snapshot, "attach", return_value=tables), \
             patch.object(reader.snapshot, "unpack", return_value=save) as decode, \
             patch.object(reader, "read", side_effect=lambda p: RECEIPT if p.name == "origin.json" else receipt), \
             patch.object(Path, "open", mock_open(read_data=raw)), \
             patch.object(Path, "read_text", return_value="f"*64) as registry:
            args = ("it1890a", "after-003.bin", "install", ui)
            self.assertEqual(reader.study(*args, archive="archive")["opening"], APRIL)
            with patch.object(Path, "open", side_effect=[mock_open(read_data=raw)(),
                                                        mock_open(read_data=b"changed")()]):
                with self.assertRaisesRegex(ValueError, "content differs"):
                    reader.study(*args, archive="archive")
            receipt["files"]["save_0.bin"] = "0"*64
            with self.assertRaisesRegex(ValueError, "receipt differs"):
                reader.study(*args, archive="archive")
            registry.return_value = digest
            with self.assertRaisesRegex(ValueError, "Excluded"):
                reader.study(*args)
            decode.assert_called_once_with(raw)
