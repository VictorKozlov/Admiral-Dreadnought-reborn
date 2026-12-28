"""PERF-04. Synthetic boundary and failure controls. No installed game required."""
from contextlib import redirect_stderr, redirect_stdout
import io
import json
from types import SimpleNamespace
from unittest import TestCase, main
from unittest.mock import Mock, patch

from tools import generator_sites as g


class GeneratorSites(TestCase):
    def test_strict_binary32_boundaries(self):
        # For 13000 t, the upper limit rounds one float above 13013.
        step = 1/1024
        for weight,expected in ((12896-step,"add"),(12896,"refresh"),(12896+step,"refresh"),
                                (13013,"refresh"),(13013+step,"refresh"),(13013+2*step,"reduce")):
            with self.subTest(weight=weight):
                self.assertEqual(g.screen(weight,13000),expected)
        self.assertEqual(g.screen(12896-step/4,13000),"refresh")
        self.assertEqual(g.screen(13013+step*1.25,13000),"refresh")

    def test_invalid_readings_never_become_refresh(self):
        for bad in (None,False,"1",-1,float("nan"),float("inf"),10**1000):
            for pair in ((1,bad),(bad,1)):
                with self.assertRaises(ValueError):
                    g.screen(*pair)
        for bad in (0,1e-50):
            with self.assertRaises(ValueError):
                g.screen(1,bad)

    def test_slot_substitution_and_direct_target_rejected(self):
        site = Mock(mem=3)
        operand = SimpleNamespace(type=3,mem=SimpleNamespace(disp=0x138+16*22))
        site.at.return_value = SimpleNamespace(mnemonic="call",operands=[operand])
        g._virtual(site,g.GEN,0,22)
        with self.assertRaises(ValueError):
            g._virtual(site,g.GEN,0,24)
        operand.type = 2
        with self.assertRaises(ValueError):
            g._virtual(site,g.GEN,0,22)

    def test_threshold_order_reversal_and_precision_rejected(self):
        site = Mock()
        product = SimpleNamespace(mnemonic="mulss",reg_name=lambda r:r,
                                  operands=[SimpleNamespace(reg="xmm0")])
        compare = SimpleNamespace(mnemonic="comiss",reg_name=lambda r:r,
                                  operands=[SimpleNamespace(reg=v) for v in ("xmm0","xmm6")])
        site.at.side_effect = lambda _,k:{46:product,54:compare}[k]
        site.referenced.return_value = g.LOW
        g._comparison(site,46,g.LOW,99)
        site.branch.assert_called_once_with(g.GEN,57,"jbe",99)
        site.referenced.return_value = g.HIGH
        with self.assertRaises(ValueError):
            g._comparison(site,46,g.LOW,99)
        with self.assertRaises(ValueError):
            g._comparison(site,46,g.HIGH,99)
        compare.operands.reverse()
        g._comparison(site,46,g.HIGH,99)
        product.mnemonic = "mulsd"
        with self.assertRaises(ValueError):
            g._comparison(site,46,g.HIGH,99)

    def test_changed_build_or_path_fails_without_private_output(self):
        for issue in (ValueError("private build"),FileNotFoundError("private path")):
            out,err = io.StringIO(),io.StringIO()
            with patch("tools.design_sites._index",side_effect=issue), \
                    patch("sys.argv",["check","--game","private input"]), \
                    redirect_stdout(out),redirect_stderr(err),self.assertRaises(SystemExit) as fail:
                g.main()
            self.assertEqual(fail.exception.code,2)
            self.assertFalse(out.getvalue())
            self.assertNotIn("private",err.getvalue())
            self.assertIn("No sites accepted",err.getvalue())

    def test_static_shape_never_proves_equivalence_or_time(self):
        fake = SimpleNamespace(observed={},calls=0,branches=0)
        with patch.object(g,"_Sites",return_value=fake),patch.object(g,"_signatures",return_value=0), \
                patch.object(g,"_dispatch"),patch.object(g,"_generator"),patch.object(g,"_children"):
            result = g.verify_game("private input")
        self.assertNotIn("private",json.dumps(result,allow_nan=False))
        self.assertEqual(result["admitted_trials"],0)
        self.assertFalse(result["eligible_for_timing"])
        for key in ("observed_calls","observed_ms","cache_hits","equivalence"):
            self.assertIsNone(result[key])


if __name__=="__main__":
    main()
