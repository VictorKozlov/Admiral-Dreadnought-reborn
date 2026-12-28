"""In-memory failure and screening tests. No installation or private archives required."""
from contextlib import redirect_stderr, redirect_stdout
from hashlib import sha256
from io import BytesIO, StringIO
from pathlib import Path
from types import SimpleNamespace
import struct
import unittest
from unittest.mock import patch

from tools import opportunity_sites as o


def tech(year, effect, component=""):
    return [""]*4+[str(year),"","",effect,component]


def part(key, countries="usa", cls="bb", minimum="12000", enabled=""):
    return [key,enabled,"hull"]+[""]*10+[countries,"type("+cls+")"]+[""]*7+[minimum]


class Effects(unittest.TestCase):
    def test_token_membership_progress_and_component(self):
        catalogue = {"a":tech(1919,"unlock(shallow; deep, other),obsolete(deep_two)"),
                     "b":tech(1927,"obsolete(deep); unlock(new)"),
                     "c":tech(1930,"obsolete(new)","component"),
                     "d":tech(1931,"unlock(pending)"),
                     "e":tech(1932,"preunlock(fake),obsolete_already(already)")}
        rows = [[name.encode(),99.99 if name == "d" else 100.,-1] for name in catalogue]
        complete, available, unlock, obsolete = o._effects(rows,catalogue)
        self.assertEqual(complete,{"a","b","c","e"})
        self.assertEqual(available,{"a","b","e"})
        self.assertEqual(unlock,{"shallow":{"a"},"deep":{"a"},"other":{"a"},"new":{"b"}})
        self.assertEqual(obsolete,{"deep_two":{"a"},"deep":{"b"}})

    def test_unrecognized_evidence_is_not_a_zero(self):
        row = [b"t",100.,-1]
        for rows in ([],[row,row],[[b"x",100.,0]],[[b"t",100.,1]],[[b"t",100.,False]],
                     [[b"t",101.,-1]],[[b"t",float("nan"),0]],[[b"t",False,0]],
                     [[b"t",100.]],[[b"t",10.,-2]],[["t",100.,0]]):
            with self.subTest(rows=rows),self.assertRaises(ValueError):
                o._effects(rows,{"t":tech(1900,"")})

    def test_raw_yard_comparison_does_not_claim_availability(self):
        hulls = {r[0]:r for r in (part("a","germany, usa"),part("b",""),part("c","austria"),
                                   part("d","usa_extra"),part("e","usa",minimum="13000"),
                                   part("f","usa","bc"),part("g","usa"))}
        forms = o._forms(hulls,{k:{"x"} for k in "abcdef"},{"b":{"y"}},12000)
        self.assertEqual(forms["BB"],dict(forms=4,matched_unlock=3,also_obsolete=1,screened=2,
                                           min_over_raw_yard=1,runtime_available=None))
        self.assertEqual(forms["BC"]["screened"],1)
        self.assertEqual(forms["TB"]["screened"],0)
        hulls["a"][22] = "inf"
        with self.assertRaises(ValueError):
            o._forms(hulls,{"a":{"x"}},{},12000)

    def test_new_hull_must_link_to_the_same_technology(self):
        def design(name, month, status="None"):
            row = [None]*67
            row[10],row[15:18],row[64],row[66] = name.encode(),[28000,0,0],[month],status
            return row
        old = {"x":design("a",-44),"y":design("b",-46)}
        new = {k:r[:66]+["Erased"] for k,r in old.items()} | {"z":design("c",4)}
        techs = {"t":tech(1919,"unlock(a;b)"),"u":tech(1927,"obsolete(a;b),unlock(c)"),
                 "v":tech(1928,"")}
        players = {"usa":{20:40000,37:[[t.encode(),100.,0] for t in techs]}}
        hulls = {c:part(c) for c in "abc"}
        def project():
            with patch.object(o.fleet,"fleet",side_effect=[SimpleNamespace(designs=old),
                                                           SimpleNamespace(designs=new)]), \
                    patch.object(o.fleet,"_label",return_value=("usa","BB")), \
                    patch.object(o.fleet,"MAJORS",{"usa"}), \
                    patch.object(o.fleet,"status",side_effect=lambda r:r[66]), \
                    patch.object(o.snapshot,"index",return_value=players):
                return o._april({6:None},{6:None},hulls,techs,{k.encode():(.6,.5) for k in hulls})
        result = project()
        self.assertEqual(result["usa_bb"]["prior_ages"],[48,50])
        self.assertTrue(result["usa_tech"]["same_completion_set"])
        self.assertIsNone(result["stock_generator_count"])
        self.assertFalse(result["usa_bb"]["decision_observed"])
        yard = result["adjusted_displacement_screen"]
        self.assertEqual((yard["minimum_headroom_t"],yard["over_raw_yard"]),(12000,0))
        self.assertIsNone(yard["runtime_values"])
        new["x"][66] = "None"
        with self.assertRaises(ValueError):
            project()
        new["x"][66] = "Erased"
        techs["u"][7] = "obsolete(a;b)"
        techs["v"][7] = "unlock(c)"
        with self.assertRaises(ValueError):
            project()


class StaticChecks(unittest.TestCase):
    def test_generic_method_and_argument_bindings(self):
        # Synthetic method spec and class context with offsets as addresses.
        buf = bytearray(256)
        struct.pack_into("<iii",buf,0,0,0,-1)
        struct.pack_into("<Q",buf,32,48)
        struct.pack_into("<I4xQ",buf,48,1,64)
        struct.pack_into("<Q",buf,64,80)
        struct.pack_into("<Q",buf,80,1)
        methods, types = bytes(32),bytes(176)
        def name(t, k):
            return "Except" if t is methods else {0:"Enumerable",4:"System.Linq",88:"ShipType"}[k]
        meta = object.__new__(o._Metadata)
        meta.specs, meta.inst, meta.generic_count = 0,32,0
        meta.s = SimpleNamespace(image=buf,token=lambda *_:0,offset=lambda x:x,methods=methods,
                                 types=types,name=name)
        meta.generic("m",0,o.LINQ+"Except","ShipType")
        for key,arg in (("Where","ShipType"),("Except","Ship")):
            with self.assertRaises(ValueError):
                meta.generic("m",0,o.LINQ+key,arg)
        struct.pack_into("<iii",buf,0,0,0,0)
        with self.assertRaises(ValueError):
            meta.generic("m",0,o.LINQ+"Except","ShipType")
        self.assertEqual(meta.generic_count,1)

    def test_reject_unpinned_or_duplicate_text_asset_before_use(self):
        for name in o.ASSETS:
            with patch.object(o,"text_assets",return_value=[(name,1,BytesIO(b"x"))]),self.assertRaises(ValueError):
                o._tables(Path("unused"))
        with patch.object(o,"text_assets",return_value=[]),self.assertRaises(ValueError):
            o._tables(Path("unused"))

    def test_live_hulls_only_and_no_duplicate_shadowing(self):
        def load(second):
            classes = [[k.lower()]+[""]*9+["-1"]+[""]*15 for k in o.CLASSES]
            classes.append(["tr"]+[""]*24+["no_build"])
            data = dict(parts=[part("k"),second],technologies=[["test"]],shipTypes=classes,
                        params=[["tonnage_step","1"]])
            serialized = {k:"\n".join(",".join(row) for row in v).encode() for k,v in data.items()}
            assets = [(k,len(b),BytesIO(b)) for k,b in serialized.items()]
            pins = {k:sha256(b).hexdigest() for k,b in serialized.items()}
            with patch.object(o,"ASSETS",pins),patch.object(o,"text_assets",return_value=assets):
                return o._tables(Path("unused"))[0]
        self.assertEqual(load(part("k",enabled="0")),{"k":part("k")})
        with self.assertRaises(ValueError):
            load(part("k"))

    def test_changed_build_and_archive_are_rejected_before_followup(self):
        with patch.object(o,"_Sites",side_effect=ValueError("unverified")),patch.object(o,"_tables") as tables:
            with self.assertRaises(ValueError):
                o.verify("fixture")
        tables.assert_not_called()
        with patch.object(o.fleet.verify,"folder",return_value=Path("fixture")), \
                patch.object(o.fleet,"report",side_effect=ValueError("unverified")), \
                patch.object(o.snapshot,"unpack") as decode:
            with self.assertRaises(ValueError):
                o._stock(Path("fixture"),{}, {}, {})
        decode.assert_not_called()

    def test_cli_error_hides_private_paths(self):
        stderr, stdout = StringIO(),StringIO()
        with patch("sys.argv",["verify","--game","private-directory","--archive","private-archive"]), \
                patch.object(o,"verify",side_effect=OSError("private-directory")), \
                redirect_stderr(stderr),redirect_stdout(stdout),self.assertRaises(SystemExit):
            o.main()
        self.assertNotIn("private",stderr.getvalue())
        self.assertEqual(stdout.getvalue(),"")
