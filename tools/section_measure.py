"""PERF-17. Read a sealed 0.9.1 section study, retaining every earlier hull and pressure gate."""
import argparse
from collections import Counter, defaultdict
from hashlib import sha256
import json
import math
from pathlib import Path
import re
import struct

from campaign import evidence
from campaign.config import check, keys, number, read
from campaign.engine import digest
from . import hull_measure as h, hull_reuse as prior, turn_profile as profile, verify_study as v

VERSION = "0.9.1"
SPLIT = "section-diagnostic-only"
PREVIOUS = "30555fb53c9c030841ecd61bf9ecc94c6f0d2f76a609f5ddd21aa0a07815774c"
SITES = ("PartRefresh", "Mounts", "DeckSizes", "SizeLimits", "SizeRatio",
         "HullStats", "Mounted", "RendererChange", "SetupLod")
LIMIT, EVENTS, STATES = 12000, 8192, 1024
# Residuals are named by endpoints. Each interval also contains recording overhead.
GAPS = {None:"before_part", "PartRefresh":"part_to_mounts", "Mounts":"mounts_to_deck",
        "DeckSizes":"deck_to_limits", "SizeLimits":"limits_to_first_ratio",
        "SizeRatio":"after_ratio_before_stats", "HullStats":"stats_to_mounted",
        "Mounted":"mounted_to_render", "RendererChange":"after_render"}


def verify_sites(game):
    """Pin the method links and fields underlying the candidate, without invoking the game."""
    previous = h.verify_sites(game)
    s = h._Sites(game)
    data = (Path(game)/"Ultimate Admiral Dreadnoughts_Data/il2cpp_data/Metadata/global-metadata.dat").read_bytes()
    check(sha256(data).hexdigest()==evidence.METADATA, "Changed metadata")
    m = prior._Metadata(s,data)
    m.fields("Ship", modelState=0x140, tonnage=0x230, beam=0x234, draught=0x238,
             beamDraughtBonus=0x920, weight=0x4d0, cost=0x4d4, weightCache=0x88c,
             costCahce=0x890, cachedSizeRatio=0x910, hullPartSizeZ=0x3d0, hullPartSizeY=0x3d4,
             hullPartMinZ=0x3d8, hullPartMaxZ=0x3dc, weightsValid=0x889, statsValid=0x88a)
    hull,ratio = prior.gen.HULL,"Ship.SizeRatio"
    for k,name in ((3362,"Part.Refresh"),(3372,"Ship.RefreshMounts"),(4493,"Part.RegrabDeckSizes"),
                   (5910,"Ship.CheckHullSizeMaxMin"),(8988,ratio),(10484,ratio),(10651,ratio),
                   (10761,"DeckProp.Init"),(10778,"DeckProp.Init"),(10920,"Ship.RefreshHullStats"),
                   (10933,"Ship.RefreshMountedParts"),(10956,prior.TAIL)):
        s.call(hull,k,name)
    s.call(prior.TAIL,163,prior.LOD,"jmp")
    for k,op,end in ((9283,"je",10850),(9344,"jge",10840),(10052,"jne",9255),
                     (10835,"jmp",9255),(10911,"jne",11149),(10948,"je",11158)):
        s.branch(hull,k,op,end)
    check(s.at(hull,11045).mnemonic=="ret","Unexpected normal return")
    s.exact(hull,{3360:"mov dl, 1",4491:"xor edx, edx"})
    lib = prior._runtime(s,m)
    lib(hull,8396,"BoxCollider.set_center",1)
    lib(hull,8528,"BoxCollider.set_size",1)
    prior.gen._virtual(s,hull,8582,22)
    s.branch(ratio,54,"je",97)
    s.call(ratio,88,"GameManager.get_IsBattle")
    s.branch(ratio,95,"jne",157)
    s.exact(ratio,{37:"movss xmm0, dword ptr [rbx + 0x910]",100:"xor r8d, r8d",103:"xor edx, edx",
                   140:"movss dword ptr [rbx + 0x910], xmm1"})
    prior.gen._virtual(s,ratio,115,22)
    check(s.at(ratio,124).mnemonic=="addss" and s.at(ratio,132).mnemonic=="divss" and
          [s.referenced(ratio,k,"f") for k in (124,132)]==[5000.,25000.],"Changed scaling")
    return dict(build=v.BUILD,previous=previous,fields=m.field_count,calls=s.calls,branches=s.branches,
                instructions=len(s.observed),weight_virtual_sites=2,ratio_sites=3,measured_calls=None)


def request(text, key, opening):
    check(type(text) is str and len(text)<=192,"Missing explicit section request")
    match = re.fullmatch(r"([^\r\n]+)\|sections(?:\r?\n)?",text)
    check(match,"Dedicated section request required")
    arm = v.pressure_request(match[1], key, opening)
    check(arm in ("nine-trace","control-trace"),"Full pressure trace required")
    return arm


def _float(bits):
    number(bits,"single bits",-(2**31),2**31-1,True)
    value, = struct.unpack("<f",struct.pack("<i",bits))
    check(math.isfinite(value),"Nonfinite single")
    return value


def _bits(value):
    return struct.unpack("<i",struct.pack("<f",value))[0]


def _matches(state, bits):
    """Necessary screen on a candidate path. This field need not be the virtual return value."""
    value = _float(state[4])
    return _bits(_float(_bits(value+5000.))/25000.)==bits


def receipt(proof, *, complete):
    """Check even rejected captures for the bounded, typed inventory. Keep partial clocks out."""
    keys(proof,"schema attached count entries exits states records open indirect_ratios")
    v.exact(proof,dict(schema=1))
    number(proof["attached"],"installed",0,len(SITES),True)
    number(proof["count"],"count",0,LIMIT,True)
    number(proof["indirect_ratios"],"indirect ratios",0,LIMIT,True)
    for k in ("entries","exits"):
        values = proof[k]
        check(type(values) is list and len(values)==len(SITES),"Bad section inventory")
        for value in values:
            number(value,k,0,LIMIT,True)
    check(type(proof["open"]) is bool and sum(proof["entries"])==proof["count"] and
          all(a>=b for a,b in zip(proof["entries"],proof["exits"])),"Unbalanced section inventory")
    if complete:
        check(not proof["open"] and proof["attached"]==len(SITES) and
              proof["entries"]==proof["exits"],"Missing section hook or exit")
    states, records = proof["states"],proof["records"]
    check(type(states) is list and type(records) is list and len(states)<=STATES and
          len(records)<=EVENTS,"State record limit")
    for i,state in enumerate(states):
        check(type(state) is list and len(state)==16 and (not i or states[i-1]!=state),
              "Noncanonical state sequence")
        for bits in state[:13]:
            _float(bits)
        for flag in state[13:15]:
            number(flag,"validity",0,1,True)
        number(state[15],"model",0,2,True)
    last = 0
    for record in records:
        check(type(record) is list and len(record)==4,"Malformed state reference")
        index,before,after,value = record
        number(index,"witness",last+1,48000,True)
        number(before,"before",1,len(states),True)
        number(after,"after",int(complete),len(states),True)
        number(value,"value",-(2**31),2**31-1,True)
        last = index


def project(meta, rows):
    """After validating raw rows, remove the nine added markers and relink their original children."""
    result, known = [],{0:0}
    for row in rows:
        parent = known[row["parent"]]
        if row["kind"] in SITES:
            known[row["id"]] = parent
        else:
            known[row["id"]] = len(result)+1
            result.append(dict(row,parent=parent,id=len(result)+1))
    return dict(meta,count=len(result)),result


def _tree(meta,rows,block,proof):
    receipt(proof,complete=True)
    check(type(rows) is list and 0<len(rows)<=48000,"Unbounded trace")
    v.exact(meta,dict(count=len(rows)))
    issues = set()
    nodes = profile.tree(rows,issues)
    check(not issues,"Invalid trace tree")
    counts = Counter()
    for i,(node,row) in enumerate(zip(nodes,rows,strict=True),1):
        name = row["kind"]
        check(node["id"]==i==row["id"] and 0<=row["parent"]<i,"Missing or unordered scope")
        node["kind"] = name
        if name in SITES:
            counts[name] += 1
            check(profile.FRAMES<=row.keys() and row["parent"] and row["nation"]=="-" and row["frame0"]==row["frame1"] and
                  0<=row["frame0"]<2**31 and row["cpu0"]>=0 and row["bytes0"]>=0 and
                  row["flags"] in ((0,1) if name in ("PartRefresh","DeckSizes") else (0,)) and
                  all(row[k]==-1 for k in ("state","next","attempt","limit","result","reported")),
                  "Invalid child arguments or clock")
        else:
            check(name in h.ORIGINAL|h.EXTRA,"Unexpected method")
    check([counts[k] for k in SITES]==proof["entries"],"Section counter mismatch")
    raw = profile.analyze(meta,rows,block)
    check(not raw["quality_issues"] and not raw["outside_turn_calls"],"Unbound trace")
    return nodes,raw["refit"]


def _bind(nodes,projected,phase,proof):
    """Bind compressed states to a complete, depth-first trace and verify all three counter projections."""
    owners,_ = h._visits(nodes,phase)
    groups, children, stack = {},defaultdict(list),[]
    bases = defaultdict(list)
    for row in nodes:
        ident, name = row["id"],row["kind"]
        while stack and stack[-1]["id"]!=row["parent"]:
            stack.pop()
        check(bool(stack)==bool(row["parent"]),"Unexpected unwind")
        children[row["parent"]].append(row)
        parent = stack[-1] if stack else {}
        active = parent.get("refresh")
        if name=="HullRefresh":
            check(active is None and ident in owners,"Recursive or unbound hull")
            active = ident
            role = h._scope(row,stack)
            if role=="other_refresh":
                role = h._window(parent)
            groups[ident] = dict(root=row,role=role,owner=owners[ident],descendants=[])
        elif name in SITES:
            check(active and len(stack)<64 and
                  (name!="SizeRatio" or active==row["parent"]) and
                  (name!="SetupLod" or parent["kind"]=="RendererChange"),"Misplaced section")
        if active and ident!=active:
            groups[active]["descendants"].append(row)
        row["refresh"] = active
        row["base"] = parent["base"] if name in SITES else ident
        bases[row["base"]].append(row)
        stack.append(row)
    for before,group in zip(projected,bases.values(),strict=True):
        check(all(before[k]==sum(r[k] for r in group) for k,_,_ in profile.COUNTERS),
              "Projected parent clock mismatch")
    observed = [r["id"] for r in nodes if r["kind"] in ("HullRefresh","SizeRatio")]
    check(observed==[r[0] for r in proof["records"]],"Missing, reordered or extra state witness")
    check(groups or not proof["indirect_ratios"],"Indirect ratios outside any refresh")
    # Pointers never leave the process. The match bit alone cannot certify identity.
    records = {r[0]:r[1:] for r in proof["records"]}
    cursor = 0
    def read_state(index):
        nonlocal cursor
        check(index>0 and index in (cursor,cursor+1),"Nonchronological state reference")
        cursor = index
        return proof["states"][index-1]

    for i,(ident,group) in enumerate(groups.items()):
        before,after,same = records[ident]
        check(same in (0,1) and (i or not same),"Unsupported receiver relation")
        group.update(opening=read_state(before),same=bool(same),direct=children[ident])
        for row in group["descendants"]:
            if row["kind"]=="RendererChange":
                check(sum(c["kind"]=="SetupLod" for c in children[row["id"]])<=1,"Ambiguous LOD tail")
            if row["kind"]!="SizeRatio":
                continue
            first,last,bits = records[row["id"]]
            row.update(before=read_state(first),after=read_state(last),value=bits,
                       nested=bool(children[row["id"]]))
            check(row["after"][8]==bits,"Ratio return disagrees with observed cache")
        group["closing"] = read_state(after)
    check(cursor==len(proof["states"]),"Unbound state data")
    return list(groups.values())


def _elapsed(row):
    return {k:row[end]-row[begin] for k,begin,end in profile.COUNTERS}


def _parts(group):
    """Split the parent into scoped methods and disjoint residual windows. No inferred sub-costs."""
    direct = group["direct"]
    measured = [r for r in direct if r["kind"] in SITES]
    names = tuple(r["kind"] for r in measured)
    ratios = [r for r in measured if r["kind"]=="SizeRatio"]
    check(names==SITES[:4]+("SizeRatio",)*len(ratios)+SITES[5:8] and len(ratios)%2==1 and
          measured[0]["flags"]==1 and measured[2]["flags"]==0,"Unrecognized refresh sequence")
    group["ratios"] = ratios
    root = group["root"]
    gaps = []
    last, previous = None,None
    for child in [*direct,None]:
        gap = {"role":GAPS[last]}
        for key,begin,end in profile.COUNTERS:
            a = previous[end] if previous else root[begin]
            b = child[begin] if child else root[end]
            check(b>=a,"Negative residual")
            gap[key] = b-a
        gaps.append(gap)
        if child and child["kind"] in SITES:
            last = child["kind"]
        previous = child
    charges = []
    for row in group["descendants"]:
        kind = row["kind"]
        charges.append(dict(role=kind if kind in SITES else "original_child",
                            **{k:row[k] for k,_,_ in profile.COUNTERS}))
    whole = _elapsed(root)
    for key in whole:
        check(sum(g[key] for g in gaps)==root[key] and
              sum(item[key] for item in charges)+root[key]==whole[key],"Refresh partition lost time")
    return charges+gaps


def _totals(pieces,rate):
    grouped = defaultdict(list)
    for piece in pieces:
        grouped[piece["role"]].append(piece)
    clocks = {k:sum(r["ticks"] for r in group) for k,group in grouped.items()}
    total = sum(clocks.values())
    peak = max(clocks.values(),default=0)
    markers = sum(t for k,t in clocks.items() if k in SITES)
    brackets = sum(t for k,t in clocks.items() if k in GAPS.values())
    older = clocks.get("original_child",0)
    check(markers+brackets+older==total,"Unallocated refresh time")
    return dict(**h._totals(pieces,rate),by_scope={k:h._totals(v,rate) for k,v in sorted(grouped.items())},
                added_markers_ms=markers*1000/rate,brackets_ms=brackets*1000/rate,
                original_children_ms=older*1000/rate,
                largest_scopes=sorted(k for k,t in clocks.items() if t and t==peak),
                largest_fraction=peak/total if total else None)


def _screen(groups,rate,indirect):
    """Only the second adjacent call in each pinned pair is a reuse candidate."""
    seconds, stable = [],[]
    counts = Counter()
    compared = Counter()
    last = None
    for group in groups:
        a,b = group["opening"],group["closing"]
        counts["changed_hulls"] += int(a!=b)
        if group["same"]:
            counts["same_address"] += 1
            if last["root"]["root"]==group["root"]["root"] and last["root"]["frame1"]==group["root"]["frame0"]:
                counts["same_step"] += 1
                if last["closing"]==a:
                    counts["same_boundary_state"] += 1
        last = group
        calls = group["ratios"]
        for r in calls:
            counts["changed_calls"] += int(r["before"]!=r["after"])
            counts["changed_cache"] += int(r["before"][8]!=r["after"][8])
            counts["changed_other"] += int(r["before"][:8]+r["before"][9:]!=r["after"][:8]+r["after"][9:])
            counts["unexpected_weight"] += int(not _matches(r["after"],r["value"]))
        for x,y in zip(calls[1::2],calls[2::2],strict=True):
            seconds.append(y)
            cursors = [x["before"],x["after"],y["before"],y["after"]]
            same_value = x["value"]==y["value"]
            same_state = all(z==cursors[0] for z in cursors)
            conditions = {"equal_returns":same_value, "unchanged_witness":same_state,
                          "no_observed_children":not x["nested"] and not y["nested"] and y["id"]==x["id"]+1,
                          "constructor":all(z[15]==1 for z in cursors),
                          "valid_weight_and_stats":all(z[13] and z[14] for z in cursors),
                          "matches_weight":all(_matches(z,v) for z,v in zip(cursors,
                                             (x["value"],x["value"],y["value"],y["value"]),strict=True))}
            for key,ok in conditions.items():
                compared[key] += int(ok)
            counts["equal_but_changed"] += int(same_value and not same_state)
            if not indirect and all(conditions.values()):
                stable.append(y)
    return dict(first_calls=len(groups),paired_calls=len(seconds)*2,indirect_calls=indirect,
                pairs=len(seconds),equal_returns=compared["equal_returns"],
                equal_returns_but_changed_state=counts["equal_but_changed"],
                stable_states=compared["unchanged_witness"],adjacent_leaves=compared["no_observed_children"],
                constructor_pairs=compared["constructor"],valid_pairs=compared["valid_weight_and_stats"],
                consistent_with_weight=compared["matches_weight"],
                changed_during_call=counts["changed_calls"],changed_ratio_cache=counts["changed_cache"],
                changed_other_fields=counts["changed_other"],weight_mismatch=counts["unexpected_weight"],
                changed_during_refresh=counts["changed_hulls"],same_previous_address=counts["same_address"],
                same_address_and_step=counts["same_step"],same_step_and_fields=counts["same_boundary_state"],
                all_second_calls=h._totals(seconds,rate),screened_second_calls=h._totals(stable,rate),
                safe_reuse=None,unobserved_mutations=None,savings_ms=None)


def partition(meta,rows,block,hull,proof):
    """Verify raw and collapsed ledgers. Return both reductions and the unchanged 0.9.0 projection."""
    nodes,phase = _tree(meta,rows,block,proof)
    compact,old = project(meta,rows)
    diagnostic = h.reduce(compact,old,block,hull)
    issues = set()
    previous = profile.tree(old,issues)
    check(not issues and diagnostic["refit_gaps"]==phase["gaps"] and
          diagnostic["outer_recorded_ms"]==phase["operations_ms"] and
          diagnostic["marker_residual_ms"]==phase["marker_residual_ms"],"Changed refit boundary")
    groups = _bind(nodes,previous,phase,proof)
    rate = meta["frequency"]
    pieces,roles = [],defaultdict(list)
    by_visit,by_cost = defaultdict(list),defaultdict(list)
    counts = Counter()
    for group in groups:
        costs = _parts(group)
        pieces.extend(costs)
        roles[group["role"]].extend(costs)
        by_visit[group["owner"]].append(group)
        by_cost[group["owner"]].extend(costs)
        counts[group["role"]] += 1
    result = _totals(pieces,rate)
    check(len(groups)==diagnostic["counts"]["HullRefresh"] and
          result["exclusive_ms"]<=phase["operations_ms"],"Unbalanced hull clocks")
    visit_leaders = {k:_totals(p,rate)["largest_scopes"] for k,p in by_cost.items()}
    out = dict(schema=1,refreshes=len(groups),all_refreshes=result,
               positions={k:dict(refreshes=counts[k],**_totals(vals,rate)) for k,vals in sorted(roles.items())},
               calls=dict(zip(SITES,proof["entries"],strict=True)),
               visits={power:dict(refreshes=len(items),
                                 ms=sum(_elapsed(g["root"])["ticks"] for g in items)*1000/rate,
                                 ratio_calls=sum(len(g["ratios"]) for g in items),
                                 largest_scopes=visit_leaders[power])
                       for power,items in sorted(by_visit.items())},
               ratio_screen=_screen(groups,rate,proof["indirect_ratios"]),
               other_recorded_ms=phase["operations_ms"]-result["exclusive_ms"],
               original_projection_verified=True,hook_overhead_ms=None,
               geometry_only_ms=None,weight_only_ms=None,engine_lod_ms=None,
               safe_to_skip_refresh=None,eligible_for_timing=False)
    return out,diagnostic,compact,old


def reduce(meta,rows,block,hull,proof):
    """Clock and state arithmetic only. Archive and outcome checks require verify()."""
    return partition(meta,rows,block,hull,proof)[0]


def compare(current):
    """Compare a released set of aggregate workload descriptors, never infer equivalent inputs."""
    reference = read(prior.PUBLIC/"hull-observation.json")
    check(digest(reference)==PREVIOUS,"Changed released 0.9.0 comparison")
    changed = [k for k in ("variant","strict_eligible","counts","calls_by_flag","totals","assigned")
               if not h._same(current[k],reference[k])]
    left,right = reference["visits"],current["visits"]
    check(left.keys()==right.keys()==h.pressure.AI,"Incomplete visit comparison")
    fields = {}
    for power in sorted(right):
        x,y = left[power],right[power]
        d = [k for k in ("start_calls","ships_started","exhausted") if not h._same(x[k],y[k])]
        if {k:r["calls"] for k,r in x["windows"].items()}!={k:r["calls"] for k,r in y["windows"].items()}:
            d.append("refresh_windows")
        if d:
            fields[power] = d
    return dict(changed_totals=changed,changed_by_power=fields,same_descriptors=not changed and not fields,
                matched_input=None,matched_outcome=None,eligible_speed_comparison=False)


def verify(study,opening,probe,loader,close):
    """Require a separately pinned 0.9.1 closure and the usual registered evidence."""
    result = h._verify(study,opening,probe,loader,close,sections=True)
    if result["sections"] is not None:
        result["against_R006"] = compare(h.summary(result))
    return result


def summary(result):
    check(result["version"]==VERSION and result["split"]==SPLIT and
          result["usable_turns"]==0 and result["eligible_for_timing"] is False,"Unexpected study")
    keep = {k:result[k] for k in ("section_attached","section_entries","usable_turns","runtime_error")}
    if result["sections"] is None:
        check(result["status"] in ("runtime_failure","incomplete","initialization_failure")
              and result["diagnostic"] is None and not result["strict_eligible"],"Unexpected partial result")
        keep.update({k:result[k] for k in ("schema","build","version","variant","split","committed",
                     "status","strict_eligible","eligible_for_timing","observed_entries","stock_speedup")})
        return keep
    return dict(**h.summary(result),**keep,sections=result["sections"],against_R006=result["against_R006"])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    choice = parser.add_mutually_exclusive_group(required=True)
    choice.add_argument("--game",type=Path,help="Check only the pinned static sites")
    choice.add_argument("--study",type=Path)
    for field in ("opening","probe","loader"):
        parser.add_argument("--"+field,type=Path)
    parser.add_argument("--close",help="Independent SHA-256 of close.json")
    parser.add_argument("--summary",action="store_true",help="Print only aggregate results")
    args = parser.parse_args()
    supplied = [args.opening,args.probe,args.loader,args.close]
    if args.study and not all(supplied) or args.game and (args.summary or any(supplied)):
        parser.error("Use --game alone, or --study with --opening, --probe, --loader and --close")
    try:
        result = verify_sites(args.game) if args.game else verify(args.study,*supplied)
        if args.summary:
            result = summary(result)
        print(json.dumps(result,allow_nan=False,sort_keys=True,indent=2))
    except (TypeError,ValueError,IndexError,KeyError,AttributeError,ArithmeticError,
            v.CsvError,OSError,ImportError,struct.error,RecursionError):
        parser.error("Unverified section observation. No measurements accepted.")


if __name__=="__main__":
    main()
