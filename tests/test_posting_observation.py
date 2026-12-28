"""ECO-15. Generated passive-observer examples. No game or archive required."""
from contextlib import contextmanager
from copy import deepcopy
import io
import json
from struct import pack, unpack
from unittest import TestCase, main
from unittest.mock import patch

from campaign import posting_observation as observe
from campaign.fleet import single


def bits(x):
    return unpack("<i",pack("<f",x))[0]


class Capture:
    """Produce actual call pairs, including irrelevant quotes and a yield gap."""
    def __init__(self,initial,answers,changed):
        self.rows,self.stack = [],[]
        self.money = {**{i:1_000_000. for i in range(2,11)},1:initial}
        self.changed = changed
        self.calls = self.turn = 0
        self.answers = answers

    @contextmanager
    def call(self,kind,actor=0,value=None,states=(-1,-1),year=None,**flags):
        self.calls += 1
        key = self.calls
        parent = self.stack[-1] if self.stack else 0
        def sample(edge,state,data):
            self.rows.append(dict(seq=len(self.rows)+1,id=key,parent=parent,kind=kind,edge=edge,
                                  state=state,actor=actor,turn=self.turn,ai=int(actor!=1) if actor else -1,
                                  changed=self.changed.get(actor,0) if actor else -1,
                                  cash=bits(self.money[actor]) if actor else None,human=bits(self.money[1]),
                                  value=data,**flags))
        sample("in",states[0],year)
        self.stack.append(key)
        yield
        self.stack.pop()
        sample("out",states[1],bits(value) if value is not None else None)

    def leaf(self,kind,actor=0,value=None,**kw):
        with self.call(kind,actor,value,**kw):
            pass

    def earn(self,actor,amount):
        expense = 2_000_000.
        allocation = single(expense+amount)
        with self.call("Income",actor,amount):
            with self.call("Budget",actor,allocation):
                self.leaf("Growth",actor,.007)  # Cannot be the post-payment witness.
            with self.call("Expenses",actor,expense):
                self.leaf("Budget",actor,allocation+16)
                self.leaf("Maintenance",actor,240_000)

    def pay(self,actor,nominal,second):
        self.earn(actor,nominal)
        self.money[actor] = single(self.money[actor]+nominal)
        if second is not None:
            self.earn(actor,second)
            self.money[actor] = single(self.money[actor]+max(0.,second*4))
        self.leaf("Growth",actor,.008)
        self.leaf("Desired",actor,.006,year=0)
        self.leaf("Growth",actor,.0081)
        self.leaf("Budget",actor,5_000_000.)

    def answer(self,pct,move,transfer):
        with self.call("Answer",2,pct=bits(pct),friend=0,transfer=transfer):
            self.leaf("Budget",2,1_000_000.)
            amount = single(single(pct*1_000_000)/100)
            self.money[2] = single(self.money[2]+amount)
            if move:
                self.money[1] = single(self.money[1]-amount)
            self.leaf("Unrest",2)


def fixture(*,initial=8_000_000,nominal=700_000,pre=0,late=0,answers=False,decision=None,
            second=None,changed=None,after_save=0,scoped=False):
    second = second or {}
    changed = changed if changed is not None else {k:1 for k in second}
    c = Capture(initial,answers,changed)
    for state in range(25):
        with c.call("Turn",states=(state,-1 if state==24 else state+1)):
            if state==1:
                c.turn = 1
            if state==2:
                c.money[1] = single(c.money[1]+pre)
            if state==3:
                for actor in (4,1,2,3,5,6,7,8,9,10):
                    c.pay(actor,nominal if actor==1 else 50_000,second.get(actor))
            if state==21 and decision:
                c.answer(*decision)
            if state==24:
                c.money[1] = single(c.money[1]+late)
                with c.call("Save"):
                    if not scoped:
                        c.leaf("Budget",1,4_000_000.)
                c.money[1] = single(c.money[1]+after_save)
        if state==10 and not scoped:
            c.leaf("Growth",0,.002)
            c.earn(1,150_000)  # A quote outside the root, with no cash posting.
    return dict(meta=dict(schema=1,split="instrumented-finance-only",build=20510515,
                         count=len(c.rows),complete=True,from_turn=0,to_turn=1,
                         dropped=0,errors=0,depth=0,off_thread=0,answers=answers),rows=c.rows)


def which(d,kind,actor=1,edge="in",occurrence=0):
    return [r for r in d["rows"] if r["kind"]==kind and r["actor"]==actor and r["edge"]==edge][occurrence]


def omit(d,ident):
    """Remove a complete scope and renumber. Sequence-counter checks alone would pass."""
    removed = {ident}
    for r in d["rows"]:
        if r["parent"] in removed:
            removed.add(r["id"])
    d["rows"] = [r for r in d["rows"] if r["id"] not in removed]
    mapping = {0:0}
    for seq,r in enumerate(d["rows"],1):
        r["seq"] = seq
        r["id"] = mapping.setdefault(r["id"],len(mapping))
        r["parent"] = mapping[r["parent"]]
    d["meta"]["count"] = len(d["rows"])


class Observation(TestCase):
    def rejected(self,d):
        with self.assertRaises(ValueError):
            observe.reduce(d)

    def test_reconcile_only_leaf_differences(self):
        d = fixture(pre=5000,late=-2000,after_save=100)
        raw = deepcopy(d)
        result = observe.reduce(d)
        self.assertEqual(d,raw)
        h = result["human"]
        self.assertEqual(h,dict(first=8_000_000,last=8_703_100,before=8_005_000,after=8_705_000,
                                pre_change=5000,post_change=-1900,unexplained_change=3100,
                                ordinary_change=700_000,rounding=0,signed_return=700_000,total_change=703_100))
        self.assertEqual(result["save"]["after"],8_703_000)
        self.assertEqual(result["coverage"]["unbound_calls"],1)
        self.assertEqual(sum(x["change"] for x in result["movements"]),h["total_change"])
        self.assertEqual([x["interval"] for x in result["movements"]],
                         ["unassigned","ordinary_bracket","unassigned","unassigned"])
        self.assertIsNone(result["answers"])
        self.assertFalse(result["timing_acceptance_eligible"])
        self.assertTrue(all(not result[k] for k in observe.GUARDS))
        self.assertTrue(all(x is None for x in result["unavailable"].values()))
        self.assertEqual(result["postings"][1]["observed"]["budget"],2_700_000)
        self.assertEqual(result["postings"][1]["observed"]["nested_budget"],2_700_016)
        self.assertEqual(result["postings"][1]["observed"]["maintenance"],240_000)
        self.assertEqual(result["postings"][1]["actor"],1)
        self.assertTrue(all(p["observed_store"] is None for p in result["postings"]))
        json.dumps(result,allow_nan=False)

    def test_same_closing_two_mechanisms(self):
        fixed = dict(initial=56_529_352)
        x = observe.reduce(fixture(**fixed,nominal=18_314_002))["human"]
        y = observe.reduce(fixture(**fixed,nominal=18_144_560,late=169_440))["human"]
        self.assertEqual(x["last"],y["last"])
        self.assertEqual((x["after"],x["rounding"],x["unexplained_change"]),(74_843_352,-2,0))
        self.assertEqual((y["after"],y["unexplained_change"]),(74_673_912,169_440))

    def test_losses_and_invisible_credits_remain_observed(self):
        for nominal,delta in ((-5_000_000,-5_000_000),(1,0),(-1,0),(0,0)):
            r = observe.reduce(fixture(initial=2**26,nominal=nominal))
            h = r["human"]
            self.assertEqual((h["signed_return"],h["ordinary_change"],h["rounding"]),(nominal,delta,delta-nominal))
            self.assertEqual(len(r["movements"]),1)

    def test_positive_negative_and_zero_replacement(self):
        r = observe.reduce(fixture(second={2:4000,3:-4000,7:0},changed={2:1,3:1,7:1,9:-1}))
        by = {p["actor"]:p for p in r["postings"]}
        self.assertEqual(by[2]["ordinary_after"],1_050_000)
        self.assertEqual(by[2]["second"]["income"],4000)
        self.assertEqual(by[2]["replacement_change"],16000)
        self.assertEqual(by[3]["second"]["income"],-4000)
        self.assertEqual(by[3]["replacement_change"],0)
        self.assertEqual(by[7]["inferred_replacement"],0)
        self.assertIsNone(by[9]["second"])
        self.assertIsNone(by[1]["second"])
        self.rejected(fixture(changed={2:1}))
        self.rejected(fixture(changed={2:0},second={2:1}))
        self.rejected(fixture(second={1:1}))

    def test_answer_compatibility_never_identifies_a_recipient(self):
        r = observe.reduce(fixture(answers=True,decision=(-10,True,1)))
        a, = r["answers"]
        self.assertEqual(a["inferred_amount"],-100_000)
        self.assertTrue(a["opposite_amount_compatible"])
        self.assertFalse(a["zero_human_movement_compatible"])
        self.assertIsNone(a["observed_counterparty"])
        self.assertIsNone(a["lookup_succeeded"])
        self.assertEqual(r["human"]["unexplained_change"],100_000)
        self.assertEqual([x["interval"] for x in r["movements"]],["ordinary_bracket","answer_bracket"])
        other = observe.reduce(fixture(answers=True,decision=(-10,False,1)))["answers"][0]
        self.assertTrue(other["zero_human_movement_compatible"])
        self.assertFalse(other["opposite_amount_compatible"])
        tiny = observe.reduce(fixture(answers=True,decision=(0,True,1)))["answers"][0]
        self.assertTrue(tiny["zero_human_movement_compatible"] and tiny["opposite_amount_compatible"])
        self.assertEqual(observe.reduce(fixture(answers=True))["answers"],[])

    def test_changed_event_flags_or_missing_witness(self):
        for field,value in (("transfer",0),("friend",1),("pct",bits(-11)),("actor",4)):
            d = fixture(answers=True,decision=(-10,True,1))
            which(d,"Answer",2,"out")[field] = value
            self.rejected(d)
        self.rejected(fixture(answers=False,decision=(-10,True,1)))
        self.rejected(fixture(answers=True,decision=(-10,True,0)))
        d = fixture(answers=True,decision=(-10,True,1))
        omit(d,which(d,"Unrest",2)["id"])
        self.rejected(d)

    def test_reject_incomplete_or_contaminated_sidecar(self):
        for key,value in (("count",1),("schema",True),("split","stock"),("build",1),
                          ("complete",1),("complete",False),("answers",None),("to_turn",2),("from_turn",1),
                          ("depth",1),("errors",1),("off_thread",1),("dropped",1),("unexpected",0)):
            d = fixture()
            d["meta"][key] = value
            self.rejected(d)
        self.rejected({"meta":{},"rows":[]})
        self.rejected(dict(fixture(),unknown=[]))

    def test_bad_parent_crossed_exit_row_keys_and_flag_drift(self):
        for field,value in (("seq",0),("id",0),("parent",0),("edge","out"),("kind",None),("actor",0),
                            ("changed",1),("state",3),("value",0),("ai",True),("cash",True),
                            ("human",None),("unknown",1),("turn",0)):
            d = fixture()
            which(d,"Income")[field] = value
            self.rejected(d)
        d = fixture()
        a,b = which(d,"Expenses",edge="out"),which(d,"Income",edge="out")
        a["id"],b["id"] = b["id"],a["id"]
        self.rejected(d)

    def test_omit_complete_scopes_even_with_rewritten_counters(self):
        for kind,actor,i in (("Income",1,0),("Budget",1,0),("Budget",1,1),("Expenses",1,0),
                             ("Maintenance",1,0),("Growth",1,1),("Growth",1,2),("Desired",1,0),
                             ("Income",2,0),("Desired",7,0),("Save",0,0)):
            with self.subTest(kind=kind,actor=actor,i=i):
                d = fixture()
                omit(d,which(d,kind,actor,occurrence=i)["id"])
                self.rejected(d)

    def test_nested_growth_cannot_change_identity_or_hide_temporary_movement(self):
        for kind in ("valid","actor","balance"):
            d=fixture()
            # Insert a complete nested Growth at the first human Desired entry.
            parent=which(d,"Desired")
            at=parent["seq"]
            token=parent["id"]+1
            for row in d["rows"][at:]:
                for k in ("id","parent"):
                    if row[k]>=token: row[k]+=1
            row=dict(parent,kind="Growth",id=token,parent=parent["id"],value=None)
            if kind=="actor": row.update(actor=2,ai=1)
            if kind=="balance": row.update(cash=bits(123),human=bits(123))
            d["rows"][at:at]=[row,dict(row,edge="out",value=bits(.01))]
            for i,obs in enumerate(d["rows"],1): obs["seq"]=i
            d["meta"]["count"]=len(d["rows"])
            if kind=="valid": observe.reduce(d)
            else: self.rejected(d)

    def test_enforce_buffer_capacity_and_no_unassigned_major(self):
        d=fixture()
        for row in d["rows"]:
            if row["actor"]==0 and row["kind"]=="Growth":
                row.update(actor=11,ai=1,changed=0,cash=bits(100))
        self.rejected(d)
        d=fixture()
        d["rows"]=[d["rows"][0]]*131073
        d["meta"]["count"]=len(d["rows"])
        self.rejected(d)

    def test_reject_wrong_year_misassigned_actor_or_interrupted_root(self):
        for field,wrong in (("value",1),("actor",2)):
            d = fixture()
            which(d,"Desired")[field] = wrong
            self.rejected(d)
        for edge,n,state in (("in",0,1),("in",9,8),("out",3,5),("out",24,25),("out",8,-1)):
            d = fixture()
            which(d,"Turn",0,edge,n)["state"] = state
            self.rejected(d)
        d = fixture()
        for edge in ("in","out"):
            which(d,"Growth",2,edge,1)["actor"] = 3
        self.rejected(d)

    def test_mismatched_or_repeated_actors_and_altered_anchors(self):
        d = fixture()
        for row in d["rows"]:
            if row["actor"]==8:
                row["actor"] = 6
        self.rejected(d)
        d = fixture()
        for edge in ("in","out"):
            which(d,"Growth",2,edge,1)["changed"] = 1
        self.rejected(d)
        d = fixture()
        for row in d["rows"]:
            if row["actor"]==5:
                row.update(actor=0,ai=-1,changed=-1,cash=None)
        self.rejected(d)
        d = fixture()
        for edge in ("in","out"):
            which(d,"Growth",2,edge,1)["cash"] = bits(1_050_001)
        self.rejected(d)
        d = fixture(second={2:5000})
        for edge in ("in","out"):
            which(d,"Growth",2,edge,2)["cash"] = bits(1_050_000)
        self.rejected(d)

    def test_one_dollar_below_a_large_balance_cannot_validate_a_wrong_return(self):
        d = fixture(initial=5_057_259_520,nominal=1)
        valid = observe.reduce(d)["human"]
        self.assertEqual(valid["ordinary_change"],0)
        self.assertEqual(valid["rounding"],-1)
        which(d,"Income",edge="out")["value"] = bits(-1)
        self.rejected(d)

    def test_hidden_scope_or_global_counts_cannot_replace_order(self):
        d = fixture()
        for edge in ("in","out"):
            budget = which(d,"Budget",edge=edge,occurrence=1)
            upkeep = which(d,"Maintenance",edge=edge)
            budget["kind"],upkeep["kind"] = upkeep["kind"],budget["kind"]
        self.rejected(d)
        d = fixture()
        for row in d["rows"]:
            if row["kind"]=="Save":
                row["actor"] = 1
                row["cash"],row["ai"],row["changed"] = row["human"],0,0
        self.rejected(d)
        d = fixture()
        d["rows"].append(dict(d["rows"][-1],seq=len(d["rows"])+1))
        d["meta"]["count"] += 1
        self.rejected(d)

    def test_offsetting_intervals_do_not_prove_zero_transfers(self):
        r = observe.reduce(fixture(pre=10000,late=-10000,answers=True))
        self.assertEqual(r["human"]["unexplained_change"],0)
        self.assertEqual([v["change"] for v in r["movements"] if v["interval"]=="unassigned"],
                         [10000,-10000])
        self.assertIsNone(r["unavailable"]["gross_transfers"])

    def test_wrong_arithmetic_and_nonfinite_or_unsigned_samples(self):
        for kind in ("Income","Budget","Expenses"):
            d = fixture()
            which(d,kind,edge="out")["value"] = bits(80)
            self.rejected(d)
        for bad in (0x7f800000,-8388608,0x7fc00000,0xbf800000,0.,False,None):
            d = fixture()
            which(d,"Maintenance",edge="out")["value"] = bad
            self.rejected(d)
        d = fixture()
        which(d,"Growth",1,"in",1).update(cash=bits(123),human=bits(123))
        self.rejected(d)

    def test_cli_emits_summary_only(self):
        out = io.StringIO()
        with patch.object(observe,"read",return_value=fixture()),patch("sys.argv",["program","input.json"]), \
                patch("sys.stdout",out):
            observe.main()
        doc = json.loads(out.getvalue())
        self.assertEqual(doc["split"],"instrumented-finance-only")
        self.assertNotIn("rows",doc)


if __name__=="__main__":
    main()
