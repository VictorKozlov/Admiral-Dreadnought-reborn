"""ECO-15. Invented paired records and decoded positions. No private inputs."""
from copy import deepcopy
import json
from unittest import TestCase, main
from unittest.mock import patch

from campaign import posting_observation as finance
from campaign.fleet import single
from tools import finance_witness as witness, turn_profile
if __package__:
    from .test_fleet_census import player
    from .test_player_routine import fixture as marker_fixture
    from .test_posting_observation import fixture as sidecar, bits
    from .test_verify_study import fake_state
else:
    from test_fleet_census import player
    from test_player_routine import fixture as marker_fixture
    from test_posting_observation import fixture as sidecar, bits
    from test_verify_study import fake_state


ORDER = "usa germany britain france russia italy austria japan spain china".split()


def clock(markers=True):
    rows = []
    def event(kind,start,stop,parent=0,nation="-",**kwargs):
        r = dict.fromkeys(turn_profile.NUMERIC,-1)
        r.update(id=len(rows)+1,parent=parent,kind=kind,nation=nation,start=start,stop=stop,**kwargs)
        rows.append(r)
        return r["id"]
    for state in range(25):
        t = 1000*state
        root = event("Turn",t,t+900,state=state,next=state+1 if state<24 else -1,
                     result=int(state<24),reported=state)
        if state==3 and markers:
            _,refs = marker_fixture()
            for j,r in enumerate(refs[1:]):
                name = "-" if r["kind"]=="Cache" else ORDER[j//3]
                event(r["kind"],t+r["start"],t+r["stop"],root,name)
        if state==24:
            event("Save",t+300,t+400,root)
    return rows


def fixture(*,markers=True,initial=5_057_259_520.,nominal=1024.,pre=0,late=0,scoped=True,**kwargs):
    document = sidecar(initial=initial,nominal=nominal,pre=pre,late=late,scoped=scoped,**kwargs)
    first,last = fake_state(0,False),fake_state(1,False)
    for turn,save in enumerate((first,last)):
        save[6] = [save[6][0],save[6][-1]]
        save[6][0][7] = initial if not turn else single(single(single(initial+pre)+nominal)+late)
        for name in ORDER:
            if name!="germany":
                save[6].append(player(name.encode(),cash=1_000_000+turn*50_000))
        for p in save[6]:
            p[48],p[50] = 0,False
    rows=clock(markers)
    if markers:
        starts=[r["seq"]+2 for r in document["rows"] if r["kind"]=="Desired" and r["edge"]=="out"]
        for i,marker in enumerate(r for r in rows if r["kind"] in witness.REFERENCES):
            marker["flags"]=starts[i//3]
    return document,rows,first,last


def country(save,name):
    return next(p for p in save[6] if p[1]==name.encode())


class FinanceWitness(TestCase):
    def test_scope_excludes_workers_and_save_quotes(self):
        self.assertEqual(witness.assess(*fixture())["coverage"]["quote_scope"],"turn_step_3_only")
        with self.assertRaisesRegex(ValueError,"outside the registered player step"):
            witness.assess(*fixture(scoped=False))

    def test_different_interleaving_is_not_accepted(self):
        for index in (0,1,2,29):
            for delta in (-1,99999):
                doc,rows,first,last=fixture()
                [r for r in rows if r["kind"] in witness.REFERENCES][index]["flags"]+=delta
                with self.assertRaises(ValueError): witness.assess(doc,rows,first,last)

    def test_unrecognized_turn_state_in_both_streams(self):
        d,rows,first,last=fixture()
        for row in d["rows"]+rows:
            if row["kind"]=="Turn":
                if row["state"]==6: row["state"]=999
                if row.get("next")==6: row["next"]=999
        with self.assertRaisesRegex(ValueError,"NextTurn state"): witness.assess(d,rows,first,last)

    def test_unexpected_direct_quote_before_cache(self):
        for name in ("Income","Growth"):
            doc,rows,first,last=fixture()
            refs=[r for r in rows if r["kind"] in witness.REFERENCES][3:6]
            start=refs[0]["flags"]
            for sample in doc["rows"][start:start+2]:
                self.assertEqual(sample["kind"],"Budget")
                sample["kind"]=name
            for ref in refs:
                ref["flags"]+=2
            with self.assertRaisesRegex(ValueError,"Ambiguous direct quote"):
                witness.assess(doc,rows,first,last)

    def test_country_marker_must_be_outside_quote(self):
        for offset in (0,1,2):
            inputs=fixture()
            refs=[r for r in inputs[1] if r["kind"] in witness.REFERENCES][3:6]
            for ref in refs:
                ref["flags"]+=offset
            if offset==1:
                with self.assertRaisesRegex(ValueError,"reference positions"):
                    witness.assess(*inputs)
            else:
                self.assertEqual(witness.assess(*inputs)["coverage"]["linked_triplets"],10)

    def test_agreement_and_safe_chronology(self):
        inputs = fixture(initial=8_000_000.,nominal=700_000.,pre=5000.,late=-2000.)
        original = deepcopy(inputs)
        result = witness.assess(*inputs)
        self.assertEqual(inputs,original)
        self.assertEqual(result["coverage"]["turn_pairs"],25)
        self.assertEqual(result["coverage"]["nested_saves"],1)
        self.assertEqual(result["coverage"]["reference_triplets"],10)
        self.assertTrue(result["coverage"]["independent_order_match"])
        self.assertTrue(result["coverage"]["german_cash_bits_match"])
        self.assertEqual([p["country"] for p in result["postings"]],ORDER)
        self.assertEqual(result["human"]["unexplained_change"],3000.)
        self.assertEqual(result["save"],dict(before=8_703_000.,after=8_703_000.))
        self.assertEqual([r["change"] for r in result["movements"]],[5000.,700_000.,-2000.])
        self.assertEqual(result["movements"][1]["first_kind"],"Income")
        self.assertEqual(result["movements"][1]["after"],8_705_000.)
        self.assertIsNone(result["unavailable"]["payment_identity"])
        self.assertTrue(all(p["observed_store"] is None for p in result["postings"]))
        self.assertFalse(any(result[key] for key in (*finance.GUARDS,"timing_acceptance_eligible")))
        text = json.dumps(result,allow_nan=False)
        for key in ('"actor"', '"id"', '"seq"', '"parent"', '"first_seq"', '"last_seq"', 'private'):
            self.assertNotIn(key,text)

    def test_absent_markers_preserve_only_supported_evidence(self):
        result = witness.assess(*fixture(markers=False,nominal=1))
        self.assertIsNone(result["coverage"]["reference_triplets"])
        self.assertIsNone(result["coverage"]["independent_order_match"])
        self.assertEqual(result["human"]["signed_return"],1.)
        self.assertEqual(result["human"]["ordinary_change"],0.)
        self.assertEqual(result["human"]["rounding"],-1.)

    def test_no_fixed_power_or_reducer_order(self):
        document,rows,first,last = fixture()
        first[6].reverse()
        reduced = finance.reduce(document)
        reduced["postings"].sort(key=lambda p:p["actor"])
        with patch.object(finance,"reduce",return_value=reduced):
            result = witness.assess(document,rows,first,last)
        self.assertEqual([p["country"] for p in result["postings"]],ORDER)

    def test_exact_binary32_boundaries_and_unstable_save(self):
        for initial,position,amount in ((0.,0,-0.),(5_057_259_520.,0,5_057_259_521.),
                                        (5_057_259_520.,1,5_057_259_520.)):
            doc,rows,first,last = fixture(initial=initial)
            country((first,last)[position],"germany")[7] = amount
            with self.assertRaises(ValueError):
                witness.assess(doc,rows,first,last)
        for edge in ("in","out"):
            inputs = fixture()
            next(r for r in inputs[0]["rows"] if r["kind"]=="Save" and r["edge"]==edge)["human"] = bits(0)
            with self.assertRaises(ValueError):
                witness.assess(*inputs)
        with self.assertRaises(ValueError):
            witness.assess(*fixture(after_save=2048.))

    def test_major_roster_and_actor_fallback(self):
        for turn in (0,1):
            for field,bad in ((1,b"new"),(2,True),(3,False),(4,False),(7,float("inf")),
                              (48,True),(50,True)):
                inputs = fixture()
                country(inputs[turn+2],"italy")[field] = bad
                with self.subTest(turn=turn,field=field),self.assertRaises(ValueError):
                    witness.assess(*inputs)
        inputs = fixture()
        for r in inputs[0]["rows"]:
            if r["kind"]=="Growth" and r["actor"]==10:
                r.update(actor=11,ai=1,changed=0,cash=bits(50.))
        with self.assertRaises(ValueError):
            witness.assess(*inputs)

    def test_observed_ai_marker_and_unattributed_gap(self):
        inputs = fixture(second={2:4000.})
        with self.assertRaises(ValueError):
            witness.assess(*inputs)
        country(inputs[3],"britain")[48] = 1
        p = witness.assess(*inputs)["postings"][2]
        self.assertEqual(p["second"]["income"],4000.)
        self.assertEqual(p["replacement_change"],16000.)
        self.assertEqual(p["unexplained_change"],-16000.)
        self.assertIsNone(p["observed_store"])

    def test_missing_or_reordered_reference_triplets(self):
        for problem in ("partial","unknown","swap","nested","missing","changed"):
            doc,rows,first,last = fixture()
            refs = [r for r in rows if r["kind"] in witness.REFERENCES]
            if problem=="partial":
                refs[2]["kind"] = "Stats"
            elif problem=="unknown":
                refs[0]["nation"] = "private"
            elif problem=="swap":
                for i in (1,2):
                    refs[i]["nation"],refs[i+3]["nation"] = refs[i+3]["nation"],refs[i]["nation"]
            elif problem=="nested":
                refs[0]["stop"] = refs[1]["stop"]
                refs[1]["parent"] = refs[0]["id"]
            elif problem=="missing":
                refs[-1]["kind"] = "Budget"
            else:
                refs[2]["nation"] = "japan"
            with self.subTest(problem=problem),self.assertRaises(ValueError):
                witness.assess(doc,rows,first,last)

    def test_turn_path_and_unique_nested_save(self):
        for problem in ("path","result","missing","duplicate","different_parent","save_state"):
            doc,rows,first,last = fixture()
            turns = [r for r in rows if r["kind"]=="Turn"]
            if problem=="path":
                turns[6]["next"] = turns[7]["state"] = 9
            elif problem=="result":
                turns[12]["result"] = 0
            elif problem=="missing":
                rows.pop()
            elif problem=="duplicate":
                rows.append(dict(rows[-1],id=len(rows)+1,start=24500,stop=24600))
            elif problem=="different_parent":
                rows[-1].update(parent=turns[23]["id"],start=23300,stop=23400)
            else:
                rows[-1]["next"] = 1
            with self.subTest(problem=problem),self.assertRaises(ValueError):
                witness.assess(doc,rows,first,last)

    def test_answers_or_wrong_controls(self):
        with self.assertRaises(ValueError):
            witness.assess(*fixture(answers=True))
        for field,value in ((1,52),(3,1890),(5,[True]),(27,1),(34,0)):
            inputs = fixture()
            inputs[3][field] = value
            with self.assertRaises(ValueError):
                witness.assess(*inputs)


if __name__=="__main__":
    main()
