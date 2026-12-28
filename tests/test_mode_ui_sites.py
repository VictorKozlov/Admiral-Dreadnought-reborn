"""PERF-03. Synthetic rejection tests and an opt-in, read-only installed audit."""
from contextlib import redirect_stderr, redirect_stdout
import io
import json
import os
import struct
from types import SimpleNamespace as Obj
from unittest import TestCase, main, skipUnless
from unittest.mock import Mock, patch

from tools import mode_ui_sites as ui


def register(name):
    return Obj(type=1, reg=name)


def memory(base, displacement, size=8):
    return Obj(type=3, mem=Obj(base=base, index=0, disp=displacement), size=size)


def operation(name, *args):
    return Obj(mnemonic=name, operands=list(args), reg_name=lambda reg: reg)


class RoutingChecks(TestCase):
    def test_same_body_wrong_owner_or_method_rejected(self):
        layout = object.__new__(ui._Layout)
        s = layout.s = Mock(mem=3, callbacks=0, methods=bytearray(32))
        layout.ids = {"Receiver+Group":2}
        s.info = {"Receiver+Group":Obj(methods=["Selected", "Cancelled"], tokens=[31, 32])}
        s.address.return_value = 7
        s.token.return_value = 0
        s.at.return_value = operation("mov", register("r8"), memory("rip", 21))
        for i, (owner, label, token) in enumerate(((2, "Selected", 31), (1, "Selected", 31),
                                                 (2, "Cancelled", 32), (2, "Selected", 32))):
            struct.pack_into("<I", s.methods, 4, owner)
            struct.pack_into("<I", s.methods, 20, token)
            s.name.return_value = label
            if i == 0:
                layout.delegate("Selector", 0, "Receiver+Group.Selected")
            else:
                with self.subTest(owner=owner, name=label, token=token), self.assertRaises(ValueError):
                    layout.delegate("Selector", 0, "Receiver+Group.Selected")
        self.assertEqual(s.callbacks, 1)

    def test_confirm_cancel_swap_indirection_and_store_width_are_not_equivalent(self):
        site = Mock(mem=3)
        store = operation("mov", memory("rsp", 48), register("rdi"))
        site.at.return_value = store
        ui._stack(site, "Issuer", 1, 48, "rdi")
        for invalid in (operation("mov", memory("rsp", 56), register("rdi")),
                        operation("mov", memory("rsp", 48, 4), register("rdi")),
                        operation("mov", register("rdi"), memory("rsp", 48)),
                        operation("mov", memory("rsp", 48), register("rsi")),
                        operation("lea", memory("rsp", 48), register("rdi"))):
            site.at.return_value = invalid
            with self.assertRaises(ValueError):
                ui._stack(site, "Issuer", 1, 48, "rdi")
        site.at.return_value = store
        store.operands[0].mem.index = 1
        with self.assertRaises(ValueError):
            ui._stack(site, "Issuer", 1, 48, "rdi")

    def test_enum_identity_and_actual_values_both_required(self):
        layout = object.__new__(ui._Layout)
        s = layout.s = Obj(info={"Report":Obj(fields=["value__", "A", "B"])},
                           types=bytearray(88), values=bytearray(struct.pack("<ii", 0, 1)),
                           defaults=struct.pack("<6i", 1, 0, 0, 2, 0, 4))
        layout.ids = {"Report":0}
        layout.enum("Report", ("A", "B"))
        with self.assertRaises(ValueError):
            layout.enum("Report", ("B", "A"))
        struct.pack_into("<i", s.values, 4, 0)
        with self.assertRaises(ValueError):
            layout.enum("Report", ("A", "B"))

    def test_extra_alias_or_split_body_never_inherits_permission(self):
        labels = {ui._alias(j) for j in (5, 6, 7, 8, 9, 11, 12, 15, 22)}
        labels.update({ui.BLOCKADE, "Ui.ShipListSelect", "Ui.SubmarineListSelect"})
        s = Mock(targets={1:labels | {"Ui.Other"}})
        s.address.return_value = 1
        with self.assertRaisesRegex(ValueError, "shared callback"):
            ui._flag_body(s, Mock())
        s.targets[1] = labels
        s.address.side_effect = lambda name: 2 if name == ui._alias(15) else 1
        with self.assertRaisesRegex(ValueError, "shared callback"):
            ui._flag_body(s, Mock())

    def test_wrong_build_or_incomplete_route_exits_without_partial_results(self):
        for problem in (OSError("private path"), ValueError("private mismatch")):
            out, err = io.StringIO(), io.StringIO()
            with patch.object(ui, "_Sites", side_effect=problem), patch("sys.argv", ["check", "--game", "private"]), \
                    redirect_stderr(err), redirect_stdout(out), self.assertRaises(SystemExit) as failure:
                ui.main()
            self.assertEqual(failure.exception.code, 2)
            self.assertFalse(out.getvalue())
            self.assertNotIn("private", err.getvalue())
            self.assertIn("No sites accepted", err.getvalue())
        with patch.object(ui, "_Sites"), patch.object(ui, "_Layout"), patch.object(ui, "_menu"), \
                patch.object(ui, "_message", side_effect=ValueError("queue")), patch.object(ui, "_bulletins") as next_step:
            with self.assertRaisesRegex(ValueError, "queue"):
                ui.verify("private")
            next_step.assert_not_called()


@skipUnless(os.environ.get("ADMIRAL_GAME"), "Optional pinned installation, read as data")
class InstalledRoutes(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.sites = ui._Sites(os.environ["ADMIRAL_GAME"])
        cls.layout = ui._Layout(cls.sites)

    def test_full_pinned_routing_only_returns_public_counts(self):
        with patch.object(ui, "_Sites", return_value=self.sites):
            result = ui.verify("private")
        self.assertEqual(result["build"], 20510515)
        self.assertEqual(result["admitted_trials"], 0)
        self.assertFalse(result["eligible_for_timing"])
        for key in ("runtime_admission", "observed_choices", "equivalence"):
            self.assertIsNone(result[key])
        self.assertEqual(result["reports"]["presentation_order"][-1], "TechDiscovery")
        popup = result["popups"]
        self.assertEqual(popup["single_button_candidates"], [5, 6, 7, 8, 9, 12])
        self.assertEqual(popup["additional_on_show"], [9])
        self.assertEqual(popup["trade_and_conquest_cancel"], [15, 22])
        self.assertEqual(popup["separate_canal_confirm"], [11])
        self.assertEqual(popup["shared_flag_aliases"], 9)
        self.assertEqual(popup["simple_wrapper_pairs"], [[17, 18], [19, 20]])
        self.assertEqual(result["checked"]["named_fields"], 58)
        text = json.dumps(result, allow_nan=False)
        for forbidden in ("private", "0x", ".dll", "<>", "offset", "address", "sha256"):
            self.assertNotIn(forbidden, text)

    def test_substituted_sites_rejected_in_memory_only(self):
        s, t = self.sites, self.layout
        at = s.at
        # Substitute existing inspected sites in the reader. No image writes.
        for part, name, original, other in (
                (ui._menu, ui.START, 327, 333),
                (ui._message, "MessageBoxUI.ShowMessage", 438, 434),
                (ui._bulletins, ui.REPORT, 7478, 6357),
                (ui._event, "CampaignEventUI.Init", 1872, 1856),
                (ui._flag_body, ui._alias(5), 37, 50),
                (ui._flag_body, ui._alias(5), 50, 37),
                (ui._popups, ui.POP, 7577, 7582),
                (ui._active, ui.POP, 11524, 11560),
                (ui._active, ui.POP, 13768, 13804),
                (ui._active, ui.POP, 12612, 12617)):
            def changed(method, k):
                return at(method, other if (method, k) == (name, original) else k)
            with self.subTest(part=part.__name__, site=original), patch.object(s, "at", side_effect=changed), \
                    self.assertRaises(ValueError):
                part(s, t)


if __name__ == "__main__":
    main()
