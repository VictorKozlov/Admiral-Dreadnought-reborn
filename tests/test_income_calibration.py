"""ECO-04. Published 1890 facts and invented boundaries only. No live inputs."""
from collections import Counter
from copy import deepcopy
from hashlib import sha256
import json
from math import inf, nextafter
from pathlib import Path
from shutil import rmtree
from tempfile import gettempdir
from uuid import uuid4
import unittest
from unittest.mock import patch

from campaign import income_calibration as audit, installed, transport_timing


def shown(value,step):
    return dict(value=round(value/step)*step,step=step)


def generated(difficulty,italy=1.,spain=1.,*,bonus=None,scale=7):
    """Construct two fictional major powers, no game table or save fixtures."""
    hard = difficulty=="hard"
    bonus = (1.15 if hard else 1.) if bonus is None else bonus
    name = "generated_"+difficulty
    doc = dict(audit.template(difficulty),campaign=name,family=name,
               opening_hash=sha256(name.encode()).hexdigest(),arrival_hash=sha256((name+"1").encode()).hexdigest(),
               fresh_stock=True,uninterrupted=True,unchanged_controls=True,witnessed=True)
    doc["finance"].update(capacity_percent=100,transport_percent=0)
    provinces,ports = {},{}
    tables = installed.Tables(dict(italy={},spain={}),provinces,Counter(),
                              {"ConstitutionalMonarchy":[1,1,1,1],"CentreParty":[1,1,1.2,1]},
                              frozenset(("italy","spain")),ports)
    raw = [None]*35
    raw[1],raw[3],raw[5],raw[26],raw[27],raw[34] = 53,1920,[0],False,int(hard),1
    raw[24],raw[25],raw[32] = [],False,1
    for k in (6,9,12,13,14,15,16,33):
        raw[k] = []
    raw[15].append([None,b"italy",b"spain",0,False,0,0,0,0,0,0,False])
    vessel = [None]*92
    vessel[1],vessel[62],vessel[66],vessel[74] = name.encode(),b"italy",1,b""
    vessel[67:71] = [0.,False,0.,False]
    raw[13].append(vessel)
    for n,regions,docks,development in (("italy",14,20,127.5),("spain",7,12,38.4)):
        p = [None]+[0.]*59
        p[1:6] = [n.encode(),n=="italy",n!="italy",True,False]
        p[10],p[11],p[14],p[15],p[16] = 1,2,.02 if n=="italy" else .04,.0033,1.
        p[21],p[22],p[24],p[26],p[31],p[32] = 0,0,50,.25,1.,0
        p[49],p[50],p[59] = False,False,100.
        raw[6].append(p)
        for i in range(regions):
            key = n+str(i)
            provinces[key]=dict(development=str(development/regions),population="1000000",isHome="1",
                                oilCapacity="",controller=n,controller_1920="")
            linked = []
            for j in range(i,docks,regions):
                harbor = "port"+n+str(j)
                ports[harbor] = key
                linked.append(harbor.encode())
                raw[12].append([None,harbor.encode(),0,0,key.encode(),0.,0,False,0])
            raw[9].append([None,key.encode(),n.encode(),b"",n.encode(),0.,0.,0.,0.,False,False,0,linked,0.])
    after = deepcopy(raw)
    after[5] = [1]
    for p in after[6]:
        n = p[1].decode()
        human = n=="italy"
        national = 3825000000 if human else 3040000000
        regional = (127.5*italy if human else 38.4*spain)*1.1*scale*100000000
        annual = (national+regional)*7*(1. if human else bonus)
        gdp = annual*(1+p[14])
        doc["politics"][n] = shown(gdp,100000)
        if human:
            fee = .00075*annual*(1-.25*annual/1e12)*(.75+1.125*gdp/5e12)
            doc["finance"]["shipping"] = shown(fee,100)
        else:
            p[30] = .625
            p[31] = transport_timing.capacity_quote(1,.625,annual*1.005)
        p[52] = national*.005
        for r in after[9]:
            if r[4]==p[1]:
                r[5] = regional*.005/(14 if human else 7)
    return doc,tables,raw,after


def dump(path,record):
    path.write_text(json.dumps(record,allow_nan=False),encoding="utf-8")
    return sha256(path.read_bytes()).hexdigest()


class Calibration(unittest.TestCase):
    def setUp(self):
        self.root = Path(gettempdir())/("income-test-"+uuid4().hex)
        self.root.mkdir()
        self.addCleanup(rmtree,self.root)
        self.install = self.root/"empty"
        self.install.mkdir()
        self.registry = self.root/"excluded.txt"
        self.registry.write_text("a"*64)
        self.decoded = {}
        self.tables = None

    def family(self,difficulty,*,change=None,**options):
        doc,self.tables,raw,arrival = generated(difficulty,**options)
        if change:
            change(doc,raw,arrival)
        folder = self.root/doc["campaign"]
        folder.mkdir()
        first = doc["campaign"].encode()
        (folder/"opening.bin").write_bytes(first)
        self.decoded[first] = raw
        if doc["arrival_hash"]:
            (folder/"after-001.bin").write_bytes(first+b"1")
            self.decoded[first+b"1"] = arrival
        origin = dict(version=1,campaign=folder.name,split="calibration",build=20510515,schema=53,
                      opening_hash=doc["opening_hash"],provenance="clean-confirmed",year=1920,
                      difficulty=difficulty,human="italy",mode="Mixed")
        dump(folder/"origin.json",origin)
        dump(folder/"scenario.json",dict(version=1,start="1920-01",months=120,seed=0,events=[],
             opening=dict(human="italy",difficulty=difficulty,snapshot=doc["opening_hash"])))
        return folder,dump(folder/audit.RECORD,doc)

    def compare(self,*sources):
        with patch.object(audit.playtest,"preflight"),patch.object(audit.installed,"load",return_value=(None,self.tables)),\
             patch.object(audit.snapshot,"unpack",side_effect=self.decoded.__getitem__):
            return audit.captures(sources,self.install,self.registry)

    def test_public_italy_preserves_missing_politics_and_independent_channels(self):
        report = audit.public_report()
        self.assertFalse(report["verified_game_replay"])
        self.assertEqual(report["stock_1920_families"],0)
        opening = report["italy_1890"]
        self.assertEqual(opening["finance_shipping"],9100343)
        self.assertIsNone(opening["politics_gdp"])
        self.assertAlmostEqual(opening["retrospective_annual"],16164651182.149002,places=3)
        lo,hi = opening["shipping_annual_interval"]
        self.assertLess(lo,opening["retrospective_annual"])
        self.assertGreater(hi,opening["retrospective_annual"])
        self.assertEqual(report["planning"]["normal"]["italy"],report["planning"]["hard"]["italy"])

    def test_whole_dollar_padding_and_step_guards(self):
        point = audit._table()[1920,"italy"]
        doc = generated("normal")[0]
        doc["politics"]["italy"] = dict(value=674_200_200_000,step=100_000)
        doc["finance"]["shipping"] = dict(value=371_384_500,step=100)
        audit._validate(doc)
        result = audit._opening(doc,"italy",point,audit.f(.026))
        self.assertTrue(result["screens_overlap"])
        self.assertEqual(result["readings"]["gdp"],doc["politics"]["italy"])
        self.assertLess(result["annual_interval"][0],657_115_143_029)
        self.assertGreater(result["annual_interval"][1],657_115_143_029)
        for shown,step in ((674_200_200_000,1),(371_384_500,10),(371_384_501,100),
                           (10_000_000,1),(999_999_999_999,1)):
            with self.subTest(value=shown,step=step),self.assertRaises(ValueError):
                audit._display(dict(value=shown,step=step))
        self.assertTrue(audit._display(dict(value=9_999_999,step=1)))
        self.assertTrue(audit._display(dict(value=10_000_000,step=10)))

    def test_error_threshold_is_strict(self):
        for nation,role in audit.SEATS.items():
            bands = audit._bands(audit._table()[1920,nation],"hard",role)
            mid = bands["conditional_midpoint"]
            for divisor,away in ((1.01,-inf),(.99,inf)):
                edge = mid/divisor
                outside = nextafter(edge,away)
                for interval,flag in (([edge,edge],False),([outside,outside],True),
                                      (sorted([edge,outside]),False)):
                    r = audit._support(interval,bands)
                    self.assertIs(r["entirely_over_one_percent"],flag)

    def test_unequal_development_draws_not_a_raw_ratio_test(self):
        normal = self.family("normal",spain=1.08,italy=.95)
        hard = self.family("hard",spain=.92,italy=1.08)
        files = {p:p.read_bytes() for p in self.root.rglob("*") if p.is_file()}
        report = self.compare(normal,hard)
        self.assertEqual(files,{p:p.read_bytes() for p in self.root.rglob("*") if p.is_file()})
        self.assertFalse(report["verified_game_replay"])
        self.assertEqual(report["comparison"]["spain"]["compatible"],["normal","hard_bonus"])
        self.assertLess(report["comparison"]["spain"]["hard_over_normal"][1],1)
        contrast = report["retrospective_contrast"]
        self.assertEqual(contrast["missing"],[])
        self.assertEqual(contrast["common_scale"],"double")
        self.assertLess(contrast["normalized_interval"][0],1.15)
        self.assertGreater(contrast["normalized_interval"][1],1.15)
        self.assertEqual(contrast["ratio_compatible"],["hard_bonus"])
        self.assertEqual(contrast["all_four_compatible"],["hard_bonus"])
        for d,expected in (("hard","hard_bonus"),("normal","normal")):
            first = report["opening"][d]
            self.assertIn("double."+expected,first["spain"]["politics"]["compatible"])
            self.assertTrue(first["italy"]["screens_overlap"])
            self.assertTrue(first["spain"]["politics"]["entirely_over_one_percent"])
            self.assertEqual(first["spain"]["politics"]["distance_outside_target"],0)
            later = report["retrospective"][d]
            self.assertEqual(later["spain"]["within_one_percent"],[expected])
            self.assertEqual(later["spain"]["local_scale_support"],["double"])
            self.assertTrue(later["spain"]["capacity_points"][expected]["exact"])
        self.assertEqual(json.loads(json.dumps(report,allow_nan=False)),self.compare(hard,normal))
        self.assertNotIn("generated_",json.dumps(report))

    def test_no_bonus_and_normalized_ratio_cannot_mask_absolute_errors(self):
        normal = self.family("normal")
        hard = self.family("hard",bonus=1)
        r = self.compare(normal,hard)["retrospective_contrast"]
        self.assertEqual(r["all_four_compatible"],["normal"])
        self.assertLess(r["model_bounds"]["normal"][1],r["model_bounds"]["hard_bonus"][0])
        # Same 5% overstatement everywhere. It cancels in the ratio.
        changed = []
        for folder,_ in (normal,hard):
            record = folder/audit.RECORD
            doc = json.loads(record.read_text())
            for name in audit.SEATS:
                doc["politics"][name] = shown(doc["politics"][name]["value"]*1.05,100_000)
            a = 714e9*1.05
            doc["finance"]["shipping"] = shown(.00075*a*(1-.25*a/1e12)*(.75+1.125*a*1.02/5e12),100)
            changed.append((folder,dump(record,doc)))
        r = self.compare(*changed)["retrospective_contrast"]
        self.assertEqual(r["ratio_compatible"],["normal"])
        self.assertEqual(r["all_four_compatible"],[])

    def test_contrast_requires_direct_screens_and_supported_stocks(self):
        normal = self.family("normal")
        hard = self.family("hard",change=lambda d,o,a:d["politics"].update(italy=None))
        report = self.compare(normal,hard)
        self.assertIsNotNone(report["opening"]["hard"]["italy"]["annual_interval"])
        self.assertEqual(report["retrospective_contrast"]["missing"],["hard.italy.politics"])
        self.assertIsNone(report["retrospective_contrast"]["all_four_compatible"])
        self.decoded[b"generated_normal1"][6][1][52] *= 1.01
        r = self.compare(normal,hard)["retrospective_contrast"]
        self.assertIn("normal.spain.national_margin",r["missing"])
        self.assertIsNone(r["normalized_interval"])

    def test_contrast_keeps_all_four_exact_ties(self):
        report = self.compare(self.family("normal"),self.family("hard"))
        late = report["retrospective"]
        for model,factor in (("normal",1.),("hard_bonus",1.15)):
            for lo,hi in ((.99,1.01),(1.01,.99)):
                for d,n,value in (("hard","spain",hi*factor),("normal","spain",lo),
                                  ("hard","italy",lo),("normal","italy",hi)):
                    late[d][n]["conditional_factor_interval"] = [value,value]
                    late[d][n]["within_one_percent"] = [model if (d,n)==("hard","spain") else "normal"]
                contrast = audit._contrast(report["opening"],late)
                self.assertEqual(contrast["all_four_compatible"],[model])

    def test_inconsistent_local_scales_and_missing_arm(self):
        normal = self.family("normal")
        hard = self.family("hard",scale=1)
        r = self.compare(normal,hard)["retrospective_contrast"]
        self.assertEqual(r["missing"],["common_local_scale"])
        self.assertIsNone(r["normalized_interval"])
        first = self.compare(normal)["retrospective_contrast"]
        self.assertEqual(first["missing"],["hard.opening"])
        self.assertIsNone(first["ratio_compatible"])

    def test_revised_ai_order_is_separate_from_opening_and_missing_movement(self):
        hard = self.family("hard",change=lambda d,o,a:o[6][1].__setitem__(30,-.25))
        row = self.compare(hard)["retrospective"]["hard"]["spain"]
        self.assertEqual((row["opening_order"],row["investment_order"]),(-.25,.625))
        self.assertEqual(row["capacity_blockers"],[])
        self.assertTrue(row["capacity_points"]["hard_bonus"]["exact"])
        self.decoded[b"generated_hard1"][6][1][30:32] = [0.,1.]
        row = self.compare(hard)["retrospective"]["hard"]["spain"]
        self.assertEqual(row["capacity_blockers"],["zero_order","unchanged_capacity"])
        self.assertIsNone(row["capacity_points"])

    def test_missing_ai_screen_preserves_secondary_only(self):
        source = self.family("hard",change=lambda d,o,a:d["politics"].update(spain=None,italy=None))
        result = self.compare(source)
        self.assertIsNone(result["comparison"])
        self.assertEqual(result["missing_difficulties"],["normal"])
        first = result["opening"]["hard"]
        self.assertIsNone(first["spain"]["annual_interval"])
        self.assertEqual(first["italy"]["annual_interval"],first["italy"]["finance"]["annual_interval"])
        follow = result["retrospective"]["hard"]["spain"]
        self.assertIsNone(follow["within_one_percent"])
        self.assertTrue(follow["capacity_points"]["hard_bonus"]["exact"])
        self.assertFalse(follow["capacity_points"]["normal"]["exact"])

    def test_after_turn_cannot_change_opening_and_is_optional(self):
        source = self.family("hard")
        first = self.compare(source)
        self.decoded[b"generated_hard1"][9][0][5] *= 20
        second = self.compare(source)
        self.assertEqual(first["opening"],second["opening"])
        self.assertEqual(second["retrospective"]["hard"]["italy"]["local_scale_support"],[])
        self.assertIsNone(second["retrospective"]["hard"]["italy"]["conditional_factor_interval"])
        standalone = self.family("normal",change=lambda d,o,a:d.update(arrival_hash=None))
        self.assertEqual(self.compare(standalone)["retrospective"]["normal"],dict(italy=None,spain=None))
        self.assertIn("normal.spain.first_arrival",self.compare(standalone)["retrospective_contrast"]["missing"])

    def test_single_scale_and_missing_bonus_are_not_hidden(self):
        result = self.compare(self.family("hard",scale=1,bonus=1))
        spain = result["opening"]["hard"]["spain"]
        self.assertEqual(spain["politics"]["compatible"],["single.normal"])
        self.assertGreater(spain["politics"]["distance_outside_target"],0)
        self.assertEqual(result["retrospective"]["hard"]["spain"]["within_one_percent"],["normal"])
        self.assertEqual(result["retrospective"]["hard"]["spain"]["local_scale_support"],["single"])

    def test_canceling_local_errors_do_not_look_like_valid_development(self):
        def cancel(d,o,a):
            a[9][-1][5] *= 1.20
            a[9][-2][5] *= .80
        source = self.family("hard",change=cancel)
        result = self.compare(source)["retrospective"]["hard"]["spain"]
        checks = result["development_checks"]["double"]
        self.assertAlmostEqual(checks["aggregate"],1.)
        self.assertEqual(checks["outside"],2)
        self.assertEqual(result["local_scale_support"],[])
        self.assertIsNone(result["within_one_percent"])
        self.assertIsNone(result["capacity_points"])

    def test_national_mismatch_blocks_bonus_credit(self):
        source = self.family("hard",change=lambda d,o,a:a[6][1].__setitem__(52,5000))
        result = self.compare(source)["retrospective"]["hard"]["spain"]
        self.assertEqual(result["local_scale_support"],["double"])
        self.assertFalse(result["national_within_one_percent"])
        self.assertIsNone(result["within_one_percent"])
        self.assertIsNone(result["capacity_points"])

    def test_disagreeing_screens_remain_visible_without_combining(self):
        source = self.family("normal",change=lambda d,o,a:d["politics"].update(italy=shown(700e9,100000)))
        first = self.compare(source)["opening"]["normal"]["italy"]
        self.assertFalse(first["screens_overlap"])
        self.assertIsNone(first["annual_interval"])
        self.assertIsNotNone(first["politics"])
        self.assertIsNotNone(first["finance"])

    def test_overlapping_coarse_politics_cannot_discard_a_narrow_fee(self):
        def screens(d,o,a):
            d["politics"]["italy"] = shown(700e9,100_000_000_000)
            annual = 640e9
            fee = .00075*annual*(1-.25*annual/1e12)*(.75+1.125*annual*1.02/5e12)
            d["finance"]["shipping"] = shown(fee,100)
        report = self.compare(self.family("hard",change=screens))
        italy = report["opening"]["hard"]["italy"]
        self.assertTrue(italy["screens_overlap"])
        self.assertIn("double.normal",italy["politics"]["compatible"])
        self.assertEqual(italy["finance"]["compatible"],[])
        self.assertEqual(italy["annual_interval"],italy["finance"]["annual_interval"])
        self.assertEqual(report["retrospective"]["hard"]["italy"]["within_one_percent"],[])

    def test_development_endpoints_and_outside_neighbors(self):
        source = self.family("hard")
        for draw in (.90,1.10,.899999,1.100001):
            for rounded in (False,True):
                with self.subTest(draw=draw,rounded=rounded):
                    _,_,start,end = generated("hard",italy=draw,spain=draw)
                    if rounded:
                        for raw in (start,end):
                            for p in raw[6]:
                                p[15],p[52] = audit.f(p[15]),audit.f(p[52])
                            for region in raw[9]:
                                region[5] = audit.f(region[5])
                    self.decoded[b"generated_hard"] = start
                    self.decoded[b"generated_hard1"] = end
                    for n,row in self.compare(source)["retrospective"]["hard"].items():
                        detail = row["development_checks"]["double"]
                        count = 14 if n=="italy" else 7
                        if .90<=draw<=1.10:
                            self.assertEqual(row["local_scale_support"],["double"])
                            self.assertEqual((detail["boundary"],detail["outside"]),(count,0))
                        else:
                            self.assertEqual(row["local_scale_support"],[])
                            self.assertEqual(detail["outside"],count)

    def test_national_endpoints_and_outside_neighbors(self):
        source = self.family("hard")
        for factor in (.99,1.01,.989999,1.010001):
            for rounded in (False,True):
                with self.subTest(factor=factor,rounded=rounded):
                    end = generated("hard")[3]
                    for p in end[6]:
                        p[52] *= factor
                        if rounded:
                            p[15],p[52] = audit.f(p[15]),audit.f(p[52])
                    self.decoded[b"generated_hard1"] = end
                    for row in self.compare(source)["retrospective"]["hard"].values():
                        self.assertEqual(row["national_within_one_percent"],.99<=factor<=1.01)
                        self.assertEqual(row["national_boundary"],.99<=factor<=1.01)

    def test_every_province_must_admit_the_same_growth_rate(self):
        rates = [.99,1.01]
        detail = audit._regional([(.895,1.),(1.105,1.)],rates,1.)
        self.assertEqual(detail["outside"],0)
        self.assertEqual(detail["boundary"],2)
        self.assertIsNone(detail["common_rate"])
        self.assertIsNone(detail["compatible_flow"])

    def test_reject_nonopening_and_missing_controls(self):
        doc = generated("hard")[0]
        for name,value in (("split","timing-only"),("split","instrumented-timing-only"),("split","holdout"),
                           ("turn",1),("mode","unknown"),("mode","Fast"),("mode","Slow"),
                           ("year",1940),("human","germany"),("ai","italy"),
                           ("fresh_stock",False),("uninterrupted",False),("unchanged_controls",False),
                           ("witnessed",1),("forecast",100),("regional_draw",1.01),("arrival_hash",doc["opening_hash"])):
            with self.subTest(name=name),self.assertRaises(ValueError):
                audit._validate(dict(doc,**{name:value}))
        for change in (lambda d:d["finance"].pop("shipping"),lambda d:d["politics"].pop("spain"),
                       lambda d:d["finance"].update(capacity_percent=99),
                       lambda d:d["finance"].update(transport_percent=1),
                       lambda d:d["finance"]["shipping"].update(step=20),
                       lambda d:d["politics"]["spain"].update(value=float("nan"))):
            bad = deepcopy(doc)
            change(bad)
            with self.assertRaises(ValueError):
                audit._validate(bad)

    def test_aliases_and_excluded_inputs_fail_before_decode(self):
        normal,hard = (generated(d)[0] for d in ("normal","hard"))
        for field,value in (("opening_hash",normal["opening_hash"]),("arrival_hash",normal["opening_hash"]),
                            ("family",normal["campaign"]),("campaign",normal["family"]),
                            ("difficulty","normal"),("mode","Fast")):
            with self.subTest(field=field),self.assertRaises(ValueError):
                audit._batch([normal,dict(hard,**{field:value})],{"a"*64})
        for denied in (set(),{normal["opening_hash"]},{normal["arrival_hash"]}):
            with self.assertRaises(ValueError):
                audit._batch([normal],denied)
        source = self.family("hard")
        self.registry.write_text(hard["opening_hash"])
        with patch.object(audit.snapshot,"unpack",side_effect=AssertionError("Decoded excluded save")):
            with self.assertRaises(ValueError):
                audit.captures([source],self.install,self.registry)

    def test_pinned_record_origin_scenario_and_binary_integrity(self):
        folder,pin = source = self.family("hard")
        for name in (audit.RECORD,"origin.json","scenario.json","opening.bin","after-001.bin"):
            p = folder/name
            previous = p.read_bytes()
            p.write_bytes(b"{}")
            with self.subTest(name=name),self.assertRaises(ValueError):
                self.compare(source)
            p.write_bytes(previous)
        with self.assertRaises(ValueError):
            self.compare((folder,"0"*64))
        dump(folder/"opening.json",dict(split="timing-only"))
        with self.assertRaises(ValueError):
            self.compare((folder,pin))

    def test_saved_setup_and_surviving_seats_at_both_boundaries(self):
        source = self.family("hard")
        for key in (b"generated_hard",b"generated_hard1"):
            good = self.decoded[key]
            for field,value in ((25,True),(25,0),(27,0),(32,0),(32,2),(32,True),(34,2)):
                bad = self.decoded[key] = deepcopy(good)
                bad[field] = value
                with self.subTest(boundary=key,field=field,value=value),self.assertRaises(ValueError):
                    self.compare(source)
            for field,value in ((2,True),(3,1),(4,False),(50,True)):
                bad = self.decoded[key] = deepcopy(good)
                bad[6][1][field] = value
                with self.subTest(boundary=key,player_field=field),self.assertRaises(ValueError):
                    self.compare(source)
            self.decoded[key] = good
        self.decoded[b"generated_hard"][24] = [["unresolved"]]
        with self.assertRaisesRegex(ValueError,"blockade"):
            self.compare(source)

    def test_reject_mixed_families_and_broken_control_boundaries(self):
        normal = self.family("normal")
        hard = self.family("hard")
        a,b = self.decoded[b"generated_hard"],self.decoded[b"generated_hard1"]
        for change in (lambda x,y:x[6][0].__setitem__(30,.5),lambda x,y:x[9][0].__setitem__(9,True),
                       lambda x,y:x[9][0].__setitem__(5,5),lambda x,y:y[5].__setitem__(0,2),
                       lambda x,y:x[6][1].__setitem__(27,.1),lambda x,y:y[6][0].__setitem__(24,25),
                       lambda x,y:y[13][0].__setitem__(1,b"other"),
                       lambda x,y:[z[13][0].__setitem__(1,b"generated_normal") for z in (x,y)],
                       lambda x,y:[z[6][0].__setitem__(26,.3) for z in (x,y)]):
            x,y = deepcopy(a),deepcopy(b)
            change(x,y)
            self.decoded[b"generated_hard"],self.decoded[b"generated_hard1"] = x,y
            with self.assertRaises(ValueError):
                self.compare(normal,hard)


if __name__=="__main__":
    unittest.main()
