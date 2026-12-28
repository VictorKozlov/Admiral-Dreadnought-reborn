"""ECO-18. Offline admission, nonleakage and published aggregate checks."""
from collections import Counter
from contextlib import redirect_stderr
from copy import deepcopy
from dataclasses import replace
from io import StringIO
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import patch

from campaign import national_transition as growth, posting_bounds, province_ledger as model
from campaign.fleet import single as f
from tools import province_study as study


def synthetic():
    def person(label,major):
        p = [None]*60
        p[1],p[4],p[5],p[10],p[11] = label,major,not major,0,0
        p[14],p[15],p[28],p[31],p[52] = 0.,f(.005),0.,1.,0.
        p[18] = growth.effective(p[15],1.,0.)
        return p
    def area(key,owner):
        row = [None]*14
        row[1],row[2],row[4],row[5],row[6],row[7],row[9],row[12] = key,owner,owner,0.,0.,0.,False,[]
        return row
    major,small = person(b"italy",True),person(b"aux",False)
    one,two = area(b"one",major[1]),area(b"two",small[1])
    save = {3:1890,5:[0],6:[major,small],9:[one,two],12:[],16:[],27:0,33:[]}
    areas = {r[1].decode():dict(controller_1890="",controller=r[4].decode(),population="100",
                              development="1",oilCapacity="500",oilReservesInTurns="100",isHome="1")
             for r in save[9]}
    tables = SimpleNamespace(players={"italy","aux"},powers={"italy"},port_map={},provinces=areas,
                             mods={"AbsoluteMonarchy":[1.]*4})
    return save,tables


def parse(s,t):
    return study._boundary(s,t,"1890-normal",0)


class ProvinceStudy(TestCase):
    def test_calendar_and_difficulty_require_exact_integers(self):
        for field,value in ((3,1890.),(5,[False]),(5,[0.]),(5,[]),(5,(0,)),(27,False),(27,0.)):
            s,t = synthetic()
            s[field] = value
            with self.subTest(field=field,value=value),self.assertRaisesRegex(ValueError,"calendar"):
                parse(s,t)
        s,t = synthetic()
        s[5],s[27] = [True],True
        with self.assertRaisesRegex(ValueError,"calendar"):
            study._boundary(s,t,"1890-hard",1)
        s[5] = [1]
        with self.assertRaisesRegex(ValueError,"calendar"):
            study._boundary(s,t,"1890-hard",1)
        s[27] = 1
        self.assertTrue(study._boundary(s,t,"1890-hard",1).rows["one"].eligible)

    def test_claimant_is_not_a_controller(self):
        s,t = synthetic()
        s[9][0][3] = b"aux"
        self.assertEqual(parse(s,t).rows["one"].owner,"italy")

    def test_bad_ownership_duplicate_and_missing_world_are_rejected(self):
        for damage in ("acting","ambiguous","missing","duplicate","eligible","player","date","difficulty","reserve"):
            s,t = synthetic()
            a = s[9][0]
            if damage=="acting":
                a[2] = a[4] = b"aux"
            elif damage=="ambiguous":
                a[2] = b"aux"
            elif damage=="missing":
                s[9].pop()
            elif damage=="duplicate":
                s[9].append(a)
            elif damage=="eligible":
                s[6][1][4] = True
            elif damage=="player":
                s[6].pop()
            elif damage=="date":
                s[5] = [1]
            elif damage=="difficulty":
                s[27] = 1
            else:
                a[9] = True
                t.provinces["one"]["oilReservesInTurns"] = "0"
            with self.subTest(damage=damage),self.assertRaises(ValueError):
                parse(s,t)

    def test_allied_partner_is_never_reclassified_or_duplicated(self):
        s,t = synthetic()
        s[16] = [[None,b"italy",b"aux",[],0]]
        x = parse(s,t)
        self.assertEqual(x.partners,{"aux":"italy"})
        self.assertFalse(x.rows["two"].eligible)
        estimate = study._predict(x,None,False)
        self.assertEqual(estimate[2]["two"]["certain"],0.)
        s[16].append(s[16][0])
        with self.assertRaises(ValueError):
            parse(s,t)

    def test_completed_stock_cannot_modify_forecast_or_previous_domain(self):
        s,t = synthetic()
        x = parse(s,t)
        prior = {k:model.Support() for k in x.rows}
        estimate = study._predict(x,prior,False)
        frozen = deepcopy(estimate)
        next_domains = []
        for side in ("low","high"):
            z = deepcopy(s)
            z[9][0][5] = estimate[2]["one"][side]
            _,next_domain,_ = study._score("1890-normal",x,parse(z,t),estimate,prior,False)
            next_domains.append(next_domain)
            self.assertEqual(estimate,frozen)
            self.assertEqual(prior["one"],model.Support())
        self.assertNotEqual(*next_domains)
        z[9][0][5] = 0.
        with self.assertRaisesRegex(ValueError,"No compatible"):
            study._score("1890-normal",x,parse(z,t),estimate,prior,False)
        z = replace(x,rows=dict(x.rows,one=replace(x.rows["one"],owner="aux")))
        with self.assertRaisesRegex(ValueError,"changed"):
            study._score("1890-normal",x,z,estimate,prior,False)

    def test_reload_separates_cached_advance_from_measured_distance(self):
        s,t = synthetic()
        s[33] = [[0,[None,b"aux",b"italy",b"two",b"one",None,None,None,None,15.,None,None]]]
        x = parse(s,t)
        prior = {k:model.Support(1.,1.) for k in x.rows}
        study._carry(prior,{},x.advance)
        continued = study._predict(x,prior,False)
        restarted = study._predict(x,prior,True)
        self.assertEqual(continued[0]["one"].advance,15.)
        self.assertEqual(continued[1]["one"].damage,(15.,))
        self.assertEqual(restarted[0]["one"].advance,0.)
        self.assertEqual(restarted[1]["one"],model.Support())
        identity = ("aux","italy","two","one")
        self.assertEqual(x.advance,{identity:15.})
        moved = study._carry(restarted[1],x.advance,{identity:16.})
        self.assertEqual(moved["one"].damage,(1.,))
        with self.assertRaises(ValueError):
            study._carry(moved,x.advance,{})
        s[33].append(s[33][0])
        with self.assertRaises(ValueError):
            parse(s,t)

    def test_same_defender_different_source_or_attacker_is_not_continuous(self):
        owners = {"one":"italy","two":"aux","three":"aux","four":"other"}
        def front(name,source,distance):
            row = [None,name,b"italy",source,b"one",None,None,None,None,distance,None,None]
            return study._fronts({33:[[0,row]]},owners)
        opening = front(b"aux",b"two",10.)
        x = parse(*synthetic())
        for name,source in ((b"aux",b"three"),(b"other",b"four")):
            changed = front(name,source,12.)
            with self.assertRaisesRegex(ValueError,"Changed or resolved"):
                study._carry({"one":model.Support()},opening,changed)
            with self.assertRaisesRegex(ValueError,"Changed or resolved"):
                study._single_round(x.rows,None,opening,replace(x,advance=changed))

    def test_independent_single_round_control_retains_its_own_failure(self):
        s,t = synthetic()
        x = parse(s,t)
        failing,_ = study._single_round(x.rows,None,{},x)
        self.assertEqual(failing,{})
        s[9][0][5] = model.forecast(x.rows["one"],model.Support(1.,1.))["certain"]
        z = parse(s,t)
        self.assertEqual(study._single_round(x.rows,failing,{},z)[0],{})
        self.assertIn("one",study._single_round(x.rows,None,{},z)[0])

    def test_release_is_bound_and_aggregate_must_reconcile(self):
        doc = study.released()
        self.assertFalse(doc["holdout_eligible"] or doc["verified_game_replay"])
        totals = Counter()
        comparisons = 0
        for arm in doc["arms"].values():
            totals.update(arm["totals"])
            for row in arm["italy"]+list(arm["ai_openings"].values()):
                comparisons += 1
                self.assertLessEqual(row["low"],row["observed"])
                self.assertLessEqual(row["observed"],row["high"])
                self.assertLessEqual(abs(row["table_rounding"]),row["stock_rounding_bound"])
        self.assertEqual(comparisons,16)
        for k,n in (("eligible",2025),("supported",2025),("ineligible_unchanged",1295),
                    ("no_port_changed",330),("point",717),("point_match",717),("continuing",817),
                    ("stale_rejected",597),("one_round_rejected",116),("alternative_first_conflict",108),
                    ("port_repetition_rejected",505),("fresh_with_advance_rejected",1)):
            self.assertEqual(totals[k],n)
        doc["arms"]["1920-hard"]["italy"][0]["observed"] += 1
        with self.assertRaisesRegex(ValueError,"aggregate"):
            study._published_movements(doc)
        with patch.object(study,"read",return_value=doc),self.assertRaisesRegex(ValueError,"summary"):
            study.released()

    def test_signed_continuity_comparisons_use_the_first_screen(self):
        pairs = study.released()["arms"]["1890-normal"]["continuity"]
        self.assertEqual([x["monthly_gap"] for x in pairs],[-927190,-493090,0,1712410])
        self.assertIsNone(pairs[0]["first_gdp"])
        for pair in pairs:
            if pair["first_gdp"] is not None:
                prior = posting_bounds.Band(*pair["prior_gdp"])
                self.assertTrue(prior.overlaps(posting_bounds.display(pair["first_gdp"])))
                self.assertEqual(prior.overlaps(posting_bounds.display(pair["selected_gdp"])),not pair["reload"])
            self.assertEqual(pair["monthly_gap"]*12,pair["constant_quote_12x"])
            self.assertEqual(pair["inside"],0 if pair["reload"] else 199)
            self.assertEqual(pair["below"]+pair["above"]+pair["inside"],199)

    def test_partial_private_arguments_are_rejected_before_access(self):
        with patch("sys.argv",["study","--game","missing"]),redirect_stderr(StringIO()):
            with patch.object(study,"study") as private,self.assertRaises(SystemExit):
                study.main()
            private.assert_not_called()
