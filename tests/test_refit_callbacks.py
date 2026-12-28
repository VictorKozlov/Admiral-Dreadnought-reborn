"""PERF-11. No native libraries or private campaigns required."""
from contextlib import redirect_stderr, redirect_stdout
import io
import json
from pathlib import Path
from types import SimpleNamespace
from unittest import TestCase, main
from unittest.mock import patch

from tools import refit_callbacks as callbacks


COMPARISON = Path(__file__).resolve().parents[1]/"research/refit-comparison.json"


def graph(*rows):
    """Anonymous control flow. One unit per instruction and no native code."""
    def at(method,k):
        op,*args = rows[k]
        operands = [SimpleNamespace(type=int(n is not None),imm=n) for n in args]
        return SimpleNamespace(size=1,mnemonic=op,operands=operands)
    sites = SimpleNamespace(imm=1,at=at,address=lambda _:0)
    return callbacks._graph(sites,"fixture",len(rows))[1]


class RefitCallbacks(TestCase):
    def test_argument_required_even_after_early_return_branch(self):
        ok=graph(("jne",2),("ret",),("mov",),("call",),("ret",))
        callbacks._required_argument(ok,2,3)
        bad=graph(("jne",2),("jmp",3),("mov",),("call",),("ret",))
        self.assertNotIn(3,callbacks._cut(bad,[0],{1,2}))
        with self.assertRaisesRegex(ValueError,"Bypassed"):
            callbacks._required_argument(bad,2,3)

    def test_optional_delivery_is_distinct_from_normal_return(self):
        # The absent arm and the subscribed arm reach the same return.
        edges = graph(("je",2),("call",),("ret",))
        self.assertEqual(callbacks._cut(edges,[0],{1,2}),{0,1,2})
        self.assertEqual(callbacks._cut(edges,[2],{2}),{2})
        with self.assertRaisesRegex(ValueError,"Unaccounted return"):
            callbacks._cut(edges,[0],{1})

    def test_trap_is_not_an_alternative_normal_result(self):
        edges = graph(("jne",3),("call",),("int3",),("ret",))
        self.assertEqual(callbacks._cut(edges,[0],{3}),{0,1,2,3})
        with self.assertRaisesRegex(ValueError,"Missing path"):
            callbacks._cut(edges,[1],{3})

    def test_bypass_or_unreachable_witness(self):
        edges = graph(("jne",3),("call",),("jmp",4),("call",),("ret",))
        self.assertEqual(callbacks._cut(edges,[0],{1,3}),{0,1,3})
        with self.assertRaisesRegex(ValueError,"Unaccounted return"):
            callbacks._cut(edges,[0],{3})
        with self.assertRaisesRegex(ValueError,"Missing path"):
            callbacks._cut(edges,[0],{1,3,4})

    def test_loop_and_unknown_edge(self):
        self.assertEqual(callbacks._cut({0:(0,1),1:()},[0],{1}),{0,1})
        with self.assertRaisesRegex(ValueError,"Unknown path"):
            callbacks._cut({0:(1,)},[0],{1})
        with self.assertRaisesRegex(ValueError,"Missing path"):
            callbacks._cut({0:(0,),1:()},[0],{1})

    def test_unresolved_control_flow_rejected(self):
        for fixture in ((("jmp",None),),(("jne",3),("ret",)),(("int3",),)):
            with self.subTest(fixture=fixture), self.assertRaises(ValueError):
                graph(*fixture)

    def test_narrow_write_can_destroy_argument(self):
        instruction = SimpleNamespace(regs_access=lambda:([],[1]),reg_name=lambda _: "dl")
        callbacks._unchanged({0:instruction},[0],("rcx","cl"))
        with self.assertRaisesRegex(ValueError,"register origin"):
            callbacks._unchanged({0:instruction},[0],("rdx","edx","dx","dl","dh"))

    def test_published_denominators_and_unavailable_evidence(self):
        result = callbacks.published(callbacks.read(COMPARISON))
        arms = result["arms"]
        self.assertFalse(result["strict_complete"])
        self.assertEqual([r["strict_eligible"] for r in arms],[True,False,False,True])
        self.assertEqual([r["terminals_in_state_20"] for r in arms],[1,8,8,0])
        self.assertEqual([r["within_budget"] for r in arms],[1,7,7,0])
        self.assertEqual([r["within_budget_without_order"] for r in arms],[0,1,1,0])
        for key in ("exhausted","exhausted_with_order"):
            self.assertEqual([r[key] for r in arms],[0,1,1,0])
        for key in ("linked_starts_on_exhaustion","erased_target_starts_on_exhaustion"):
            self.assertEqual([r[key] for r in arms],[0,7,11,0])
        for key in ("observed_subscribers","explicit_callback_failures","observed_rejection_reasons"):
            self.assertIsNone(result[key])
        self.assertNotIn("nation",json.dumps(result,allow_nan=False))

    def test_cannot_promote_or_fill_unknowns(self):
        for key,value in (("strict_eligible",True),("explicit_callback_failures",0),
                          ("generator_states",{})):
            doc = callbacks.read(COMPARISON)
            doc["arms"][1][key] = value
            with self.subTest(key=key), self.assertRaisesRegex(ValueError,"Different comparison"):
                callbacks.published(doc)

    def test_cli_no_silent_fallback_or_path_leak(self):
        out,err = io.StringIO(),io.StringIO()
        with patch("sys.argv",["refit_callbacks","--game","private-install"]), \
                patch.object(callbacks,"_Sites",side_effect=ValueError("private-install")), \
                redirect_stdout(out),redirect_stderr(err),self.assertRaises(SystemExit) as stopped:
            callbacks.main()
        self.assertEqual(stopped.exception.code,2)
        self.assertEqual(out.getvalue(),"")
        self.assertNotIn("private-install",err.getvalue())


if __name__=="__main__":
    main()
