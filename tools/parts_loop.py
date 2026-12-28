"""PERF-04. Localize repeated work without equating yields with failed designs."""
from argparse import ArgumentParser
import json
from pathlib import Path

from campaign.config import check
from tools import matched_turns as mt, mode_integrity as mi

METHOD = "Ship+<AddRandomPartsNew>d__591.MoveNext"
CAP = 125


def installed(game):
    from tools.design_sites import _Sites
    from tools.opportunity_sites import _Metadata
    s = _Sites(game)
    path = Path(game)/"Ultimate Admiral Dreadnoughts_Data/il2cpp_data/Metadata/global-metadata.dat"
    meta = _Metadata(s,path.read_bytes())
    n = METHOD
    meta.fields(n.split(".")[0],**{"<>1__state":16,"needWait":49,"<randPartsWaitCounter>5__8":124,
                                  "<desiredAmount>5__10":152,"<n>5__15":184})
    s.exact(n,{2255:"xor ebx, ebx",2334:"mov edx, dword ptr [r12 + 0x10]",2360:"test edx, edx",
               2364:"sub edx, 1",2369:"cmp edx, 1",2379:"mov dword ptr [r12 + 0x10], 0xfffffffd",
               2388:"mov dword ptr [rsp + 0x70], ebx",4387:"inc dword ptr [r12 + 0x7c]",
               4392:"cmp dword ptr [r12 + 0x7c], 0x7d",4400:"mov dword ptr [r12 + 0x7c], ebx",
               4405:"cmp byte ptr [r12 + 0x31], 0",4476:"mov dword ptr [r12 + 0x10], 1",
               6433:"mov dword ptr [rsp + 0x70], ebx",6437:"mov dword ptr [r12 + 0xb8], ebx",
               6445:"mov eax, ebx",6447:"cmp eax, 0x7d",6456:"mov eax, dword ptr [rsp + 0x70]",
               6460:"inc eax",6462:"mov dword ptr [rsp + 0x70], eax",6466:"cmp eax, 0x7d",
               6571:"cmp eax, dword ptr [r12 + 0x98]",21325:"inc dword ptr [r12 + 0xb8]",
               21333:"mov eax, dword ptr [r12 + 0xb8]",21426:"mov dword ptr [r12 + 0x10], 2",
               21435:"mov cl, 1"})
    for pos,op,dest in [(2362,"je",2483),(2367,"je",2433),(2372,"je",2379),(2428,"jmp",6483),
                        (2478,"jmp",4507),(4398,"jl",4499),(4411,"je",4499),(4494,"jmp",22586),
                        (6450,"jge",21449),(6469,"jge",21363),(6579,"jge",21449),
                        (21341,"jmp",6447),(21444,"jmp",22586),(21515,"jmp",4282)]:
        s.branch(n,pos,op,dest)
    for pos,callee in [(11318,"Part.CanPlaceGeneric"),(11407,"Part.Create"),(11437,"Ship.AddPart"),
                        (11463,"Part.LoadModel"),(11519,"Part.UpdateCollidersSize"),
                        (11952,"Part.TryFindMount"),(14387,"Ship.FindDeckAtPoint"),
                        (15556,"Part.CanPlace"),(15701,"Part.CanPlace"),(15893,"Part.CanPlace"),
                        (16497,"Part.Mount"),(16766,"Util.Range"),(18575,"Part.Place"),
                        (19151,"Part.CanPlace"),(20781,"Ship.RemovePart")]:
        s.call(n,pos,callee)
    return dict(recorded_limit=CAP,per_resume_limit=CAP,outer_wait_limit=CAP,
                checked_calls=s.calls,checked_branches=s.branches)


def model(groups):
    """Restricted path. Each group ends early or advances n on every pass.

    A value of 0 means the first pass takes the desired-amount exit. No
    claim about live pass counts or the cause of an early exit.
    """
    path = []
    state = visits = 0
    for group,limit in enumerate(groups):
        check(type(limit) is int and 0<=limit<=CAP,"Unknown progression")
        n = local = 0
        while n<CAP:
            local += 1
            if local>=CAP:
                path.append(dict(group=group,n=n,visits=visits,state=state,next=2))
                # Resume enters the body directly. Neither counter test
                # is repeated until control returns to the increment.
                local = visits = 0
                state = 2
            visits += 1
            if n>=limit:
                break
            n += 1
    path.append(dict(group=None,n=None,visits=visits,state=state,next=-1))
    return path


def project(nodes,detail):
    """Follow consecutive roots, never assume an enclosing generator."""
    steps = [r for r in nodes if r["kind"]=="Parts"]
    check(steps and all(r["parent"]==0 for r in steps),"Unobserved or nested work")
    chains = []
    pending = -1
    for r in steps:
        if pending==-1:
            check(r["state"]==0,"Missing entry")
            chains.append([])
        else:
            check(pending==r["state"] and r["nation"]==chains[-1][0]["nation"],"Interrupted placement")
        chains[-1].append(r)
        pending = r["next"]
        check(pending in (-1,1,2),"Unexpected transition")
    check(pending==-1,"Missing terminal")
    def total(rows):
        return dict(calls=len(rows),ticks=sum(r["ticks"] for r in rows),
                    thread_100ns=sum(r["cpu"] for r in rows) if detail else None)
    def repeats(rows):
        return [r for r in rows if r["state"]==r["next"]==2]
    def longest(rows):
        length = best = 0
        for r in rows:
            length = length+1 if r["state"]==r["next"]==2 else 0
            best = max(length,best)
        return best
    equal = repeats(steps)
    return dict(parts=total(steps),repeat=total(equal),yields_to_two=sum(r["next"]==2 for r in steps),
                place_sequences=[dict(nation=c[0]["nation"],all=total(c),repeat=total(repeats(c)),
                                      longest=longest(c)) for c in chains],
                generator_two=total([r for r in nodes if r["kind"]=="GenerateShip" and r["state"]==2]))


def verify(lab,pins,ref,game):
    sites = installed(game)
    check(ref["key"]=="V001","Unexpected opening")
    tools,ev = lab/"Tools",lab/"Evidence"
    _,_,folder,files,_,_ = mi._archive(tools,ev,ref)
    digest = files["m27.bin"]
    opening = mt.snapshot.unpack(mi._data(folder/"m27.bin",digest))
    expected = [(arm,case) for arm,a,b in mt.PAIRS for case in (a,b)]
    rows = []
    first = None
    for pin,(arm,case) in zip(pins,expected,strict=True):
        sample = mt._read(tools,ev,opening,digest,pin,case,arm)
        public = sample["public"]
        if first is None:
            first = sample["path"]
        profile = project(sample["nodes"],case[1])
        check(profile["parts"]["ticks"]==public["calls"]["Parts"]["ticks"] and
              profile["parts"]["calls"]==public["calls"]["Parts"]["calls"],"Time mismatch")
        rows.append(dict(key=case[0],frequency=public["frequency"],game_ms=public["game_ms"],
                         dispatch_ticks=public["dispatch_ticks"],matches_first=first==sample["path"],
                         phase_rejected=public["phase_rejected"] is not None,**profile))
    return dict(schema=1,split="modified-randomness",performance_credit=False,sites=sites,
                model=model([125,125]),runs=rows)


if __name__=="__main__":
    p = ArgumentParser(description=__doc__)
    for field in ("lab","pins","original","game"):
        p.add_argument("--"+field,type=Path,required=True)
    args = p.parse_args()
    ref = mi._load(args.original)["pins"]["attempts"][0]
    print(json.dumps(verify(args.lab,mi._load(args.pins),ref,args.game),indent=2,allow_nan=False))
