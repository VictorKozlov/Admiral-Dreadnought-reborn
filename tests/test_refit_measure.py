"""PERF-11. Synthetic windows only. No archive, game or interop required."""
from unittest import TestCase
from uuid import UUID
import json
from tools import refit_measure as rm, verify_study as v


def ship(uid, design, status=1, nation="france"):
    item=[None]*92
    item[1]=str(UUID(int=uid)).encode()
    item[2]=str(UUID(int=design)).encode()
    item[3]=b"bb"
    item[6:9]=[0,False,status==10]
    item[62]=nation.encode()
    item[66]=status
    return item


def fixture(arm="nine-light"):
    forced=arm.startswith("nine-")
    proof=dict(schema=1,split=v.PRESSURE_SPLIT,variant=arm,complete=True,failed=False,
               handling_ticks=90,failure_site=0,visits=[])
    before,after=[],[]
    calls,players=[],[]
    def row(kind, state=-1, nxt=-1, nation="-", flags=0, parent=0,limit=-1,attempt=-1):
        ix=len(calls)+1
        calls.append(dict(id=ix,kind=kind,nation=nation,state=state,next=nxt,result=int(nxt>0),
                          parent=parent,flags=flags,start=ix*100,stop=ix*100+50,limit=limit,attempt=attempt))
        return ix
    if arm.endswith("-trace"):
        for tag in ("Cache","Advance","CheckTech","Manage"):
            row(tag)
    shared=False
    for i,n in enumerate("britain france usa russia italy austria japan spain china".split()):
        row("Turn",18 if i else 17,18)
        players.append(dict(nation=n,consistent_owner=True,attributed_ms=1.,span_ms=4.))
        generate=forced and i<5 or n=="france"
        order=generate and i in (1,2,4)
        r=dict(nation=n,rotation=i,shared_before=shared,shared_after=shared or (not forced and i==1),
               isolated=forced,calls=1,first_return=1 if generate else -1,generation_calls=0,
               final_try=None,limit=None,requested=0,target=None,entered=0,links=[],closed=True,handling_ticks=10)
        shared=r["shared_after"]
        proof["visits"].append(r)
        row("Refit",0,r["first_return"],n,10 if forced else 2)
        if not generate: continue
        row("Refit",1,2,n,2)
        row("GenerateShip",0,9,n,7,limit=0,attempt=0)
        row("GenerateShip",9,-1,n,7,limit=1,attempt=0)
        row("Refit",2,3,n,2)
        parent=row("Refit",3,4,n,2)
        r.update(calls=5,generation_calls=2,final_try=int(i==0),limit=1)
        if order:
            row("StartRefit",parent=parent)
            actual=i!=4
            h=100+10*i
            a,b=ship(h,h+1,1,n),ship(h,h+2 if actual else h+1,10 if actual else 1,n)
            before.extend([a,ship(h+1,500,0,n)])
            after.extend([b,ship(h+2,500,0,n)])
            r.update(requested=1,entered=int(actual),target=rm._tag(after[-1][1]),
                     links=[dict(hull=rm._tag(a[1]),before=rm._tag(a[2]),
                                 after=rm._tag(b[2]),started=actual,simple=actual)])
        row("Refit",4,-1,n,2)
    row("Turn",18,19)
    row("Save")
    return proof,arm,calls,dict(players=players),before,after,10000000


class Measurements(TestCase):
    def test_control_and_stress(self):
        for arm in rm.ARMS:
            data=fixture(arm)
            r=rm.reconcile(*data)
            self.assertEqual(r["variant"],arm)
            self.assertEqual(len(r["visits"]),9)
            self.assertEqual(r["handling_ms"],.009)
            forced=arm.startswith("nine-")
            self.assertEqual(r["totals"],dict(checks=9,generator_dispatches=5 if forced else 1,
                generator_steps=10 if forced else 2,exhausted=int(forced),within_budget=4 if forced else 1,
                terminal_without_order=2 if forced else 0,requested=3 if forced else 1,
                started=2 if forced else 1,without_transition=int(forced)))
            self.assertIsNone(r["explicit_callback_failures"])
            self.assertNotIn('target',json.dumps(r))
            self.assertNotIn(rm._tag(data[4][0][1]),json.dumps(r))

    def test_explicit_separate_manual_request(self):
        h="d"*64
        base=f"R001|notice|manual|1940|0|1|{h.upper()}"
        for name in rm.ARMS:
            text=base+"|"+name
            self.assertEqual(v.pressure_request(text,"R001",h),name)
            with self.assertRaises(ValueError):
                v.request(text,"R001",h)
        for src in [base,base+"|nine",base+"|nine-trace\nX",base.replace("1940","1890")+"|nine-light",
                    base.replace("manual","engine")+"|nine-light",base.replace("|1|","|2|")+"|nine-light",
                    base.replace("notice","detail")+"|nine-light"]:
            with self.subTest(src=src), self.assertRaises(ValueError):
                v.pressure_request(src,"R001",h)
        for key in ("P001","R000","R100","R0A3"):
            with self.assertRaises(ValueError):
                v.pressure_request(base.replace("R001",key)+"|nine-trace",key,h)

    def test_corrupt_proof_cannot_claim_a_result(self):
        for field,bad in [("complete",1),("failed",True),("handling_ticks",91),("schema",True),
                          ("split",v.SPLIT),("variant","control-light"),("extra","extra"),("failure_site",1)]:
            a=fixture()
            a[0][field]=bad
            with self.subTest(field=field),self.assertRaises(ValueError): rm.reconcile(*a)
        for field,bad in [("nation","germany"),("nation","britain"),("rotation",0),("isolated",False),
                          ("shared_after",True),("closed",False),("calls",3),("first_return",0),
                          ("generation_calls",0),("final_try",2),("limit",4),("handling_ticks",-1),
                          ("requested",0),("entered",0),("links",[]),("target","0"*64)]:
            a=fixture()
            a[0]["visits"][1][field]=bad
            with self.subTest(field=field),self.assertRaises(ValueError): rm.reconcile(*a)

    def test_booking_identity_and_phase(self):
        for field,bad in [("hull","f"*64),("before","f"*64),("after","f"*64),
                          ("simple",False),("started",False)]:
            a=fixture()
            a[0]["visits"][1]["links"][0][field]=bad
            with self.subTest(field=field),self.assertRaises(ValueError): rm.reconcile(*a)
        for where,idx,key,value in [(4,0,66,2),(5,0,66,1),(5,0,6,1),(5,0,7,True),(5,0,8,False),
                                    (5,0,62,b"usa"),(5,1,62,b"usa"),(5,0,3,b"cl"),(5,1,66,1),
                                    (4,1,62,b"usa"),(5,0,1,b"wrong")]:
            a=fixture()
            a[where][idx][key]=value
            with self.subTest(idx=idx,field=key),self.assertRaises(ValueError): rm.reconcile(*a)
        a=fixture()
        a[5].append(ship(520,521,10))
        with self.assertRaises(ValueError): rm.reconcile(*a)

    def test_unlinked_dispatch_or_order(self):
        for kind,key,value in [("Refit","flags",2),("Turn","next",17),("StartRefit","parent",2),
                               ("GenerateShip","nation","unknown"),("GenerateShip","state",3),
                               ("GenerateShip","flags",1),("GenerateShip","parent",1),
                               ("GenerateShip","attempt",2),("GenerateShip","limit",4)]:
            a=fixture()
            next(r for r in a[2] if r["kind"]==kind)[key]=value
            with self.subTest(kind=kind,key=key),self.assertRaises(ValueError): rm.reconcile(*a)
        a=fixture("control-light")
        a[0]["visits"][1]["rotation"]=9
        with self.assertRaises(ValueError): rm.reconcile(*a)
        a=fixture()
        a[3]["players"][0]["consistent_owner"]=False
        with self.assertRaises(ValueError): rm.reconcile(*a)

    def test_attempt_progress_only(self):
        for first,limit,second in [(1,0,0),(1,1,1),(0,0,-1)]:
            a=fixture()
            g=[r for r in a[2] if r["kind"]=="GenerateShip"]
            g[0].update(attempt=first,limit=limit)
            g[1]["attempt"]=second
            with self.subTest(first=first,limit=limit),self.assertRaises(ValueError): rm.reconcile(*a)
        a=fixture()
        rows=a[2]
        second=next(r for r in rows if r["kind"]=="GenerateShip" and r["state"]==9)
        i=rows.index(second)
        rows.insert(i,dict(second,attempt=1,next=9,result=1,start=second["start"]-40,stop=second["start"]-10))
        a[0]["visits"][0]["generation_calls"]=3
        with self.assertRaisesRegex(ValueError,"attempt counter"): rm.reconcile(*a)
        second["attempt"]=1
        self.assertEqual(rm.reconcile(*a)["totals"]["generator_steps"],11)

    def test_generator_dispatch_table_includes_register_yield(self):
        for state in range(1,22):
            data=fixture()
            first,second=[x for x in data[2] if x["kind"]=="GenerateShip"][:2]
            first["next"]=second["state"]=state
            if state==21:
                with self.assertRaises(ValueError): rm.reconcile(*data)
            else:
                self.assertEqual(rm.reconcile(*data)["totals"]["generator_steps"],10)

    def test_installed_hooks_and_non_refit_work(self):
        for tag in rm.profile.KINDS-rm.TRACE:
            a=fixture("control-trace")
            a[2].append(dict(a[2][-1],kind=tag))
            with self.subTest(tag=tag), self.assertRaises(ValueError): rm.reconcile(*a)
        for arm in rm.ARMS:
            a=fixture(arm)
            before=rm.reconcile(*a)
            self.assertEqual(before["non_refit_generator_steps"],0)
            a[2].append(dict(next(r for r in a[2] if r["kind"]=="GenerateShip"),nation="germany"))
            after=rm.reconcile(*a)
            self.assertEqual(after["non_refit_generator_steps"],1)
            self.assertEqual(after["totals"],before["totals"])
