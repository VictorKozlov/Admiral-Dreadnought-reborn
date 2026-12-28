"""PERF-03. Offline limits on design work and a six-request fleet sensitivity.

python -B -m campaign.design_tradeoff [--game PATH]
"""
from argparse import ArgumentParser
from collections import Counter
from itertools import product
import json
from math import fsum, isclose
from pathlib import Path

from economy.model import DEFAULTS
from tools import timing_attribution as timing, turn_budget, turn_evidence
from . import config, engine, evidence
from .config import check
from .design_modes import WINDOWS


def verify_routes(game):
    """Optional, read-only. File positions in the checked build's single code section."""
    from capstone import Cs, CS_ARCH_X86, CS_MODE_64
    from tools.inspect_build import game_types
    data = evidence.verify_build(game)
    index = game_types(data/"il2cpp_data/Metadata/global-metadata.dat")
    enum = index["CampaignController+DesignsUsage"].fields
    check(enum[1:4] == ["FullGenerated", "Mixed", "FullPredefined"]
          and index["CampaignController+<AiManageFleet>d__201"].fields[-1] == "prewarming",
          "Design mode or setup field changed")
    # Method positions resolved with the Assembly-CSharp method index in
    # tools/verify_edges.py. Relative branch displacements are unchanged here.
    setup, turn, factory, manage = 6265456, 8924080, 2936720, 8915760
    generated, stored, shared = 3054592, 3063344, 3164080
    anchors = {
        setup+1145: ("mov","r8b, 1"), setup+1154: ("call",hex(factory)),
        turn+23369: ("xor","r8d, r8d"), turn+23378: ("call",hex(factory)),
        factory+27: ("movzx","ebp, r8b"), factory+129: ("mov","byte ptr [rbx + 0x30], bpl"),
        manage+82: ("movzx","r8d, byte ptr [rbx + 0x30]"),
        manage+122: ("movzx","r8d, byte ptr [rbx + 0x30]"),
        manage+127: ("mov","ecx, dword ptr [rdi + 0x20]"), manage+130: ("cmp","ecx, 1"),
        manage+133: ("sete","dl"), manage+136: ("test","r8b, dl"),
        manage+139: ("jne",hex(manage+201)), manage+141: ("cmp","ecx, 2"),
        manage+144: ("je",hex(manage+201)), manage+156: ("call",hex(generated)),
        manage+211: ("call",hex(stored)), manage+244: ("call",hex(7016176)),
        manage+270: ("call",hex(2953616)), stored+1787: ("call",hex(shared)),
        8920144+2846: ("call",hex(shared)), 8916144+2947: ("call",hex(32808512))}
    cpu = Cs(CS_ARCH_X86, CS_MODE_64)
    with (game/"GameAssembly.dll").open("rb") as stream:
        for pos, expected in anchors.items():
            stream.seek(pos)
            op = next(cpu.disasm_lite(stream.read(16), pos, count=1), ())
            check(op[2:] == expected, "Unexpected design branch")
    return dict(checked_sites=len(anchors), setup_predefined=["mixed","fast"], turn_predefined=["fast"],
                shared_lookup_on_both_routes=True, separate_refit_generation=True)


def clock_bounds():
    """Reprice only the indicated internal interval. Never add pilot and stock data."""
    doc = turn_evidence.replay(timing.STOCK, 12)
    check(engine.digest(doc) == timing.STOCK_DIGEST, "Changed public clock series")
    rows = doc["attempts"]
    check(all(r["mode"] == 1 and r["month"] == 1 for r in rows), "Different mode or month")
    def ceiling(selected):
        timers = [dict(Version=doc["build"], Total=r["timer_ms"], ManageFleet=r["passes_ms"]["ManageFleet"])
                  for r in selected]
        budget = turn_budget.estimate(timers)
        return dict(advances=len(selected), internal_ms=budget["measured"]["total_ms"],
                    manage_ms=sum(t["ManageFleet"] for t in timers),
                    refit_ms=sum(r["passes_ms"]["RefitShips"] for r in selected),
                    max_fraction_removed=budget["share"], floor_ms=budget["ideal_floor_ms"])
    pilot = timing.pilot()["months"][0]
    kinds = pilot["trace"]["by_kind"]
    source = kinds["GenerateDesigns"]
    check(source["calls"] == source["terminals"] == 9 and source["yields"] == 0,
          "Different pilot workload")
    total = pilot["timer"]["total_ms"]
    measured = source["exclusive_ms"]
    return dict(mixed_openings=len({r["case"] for r in rows}), fast_openings=0, eligible_pairs=0,
                stock={str(y):ceiling([r for r in rows if r["year"] == y]) for y in (1890,1940)},
                pooled=ceiling(rows), slowest=ceiling([max(rows, key=lambda r:r["timer_ms"])]),
                instrumented=dict(internal_ms=total, manage_ms=pilot["phases_ms"]["ManageFleet"],
                    generation_visits=source["calls"], exclusive_generation_ms=measured,
                    max_fraction_from_those_calls=measured/total, equal_cost_ms_per_visit=measured/source["calls"],
                    exclusive_build_clone_ms=kinds["Build"]["exclusive_ms"]+kinds["Clone"]["exclusive_ms"]))


# All vessels are fictional. Each wave uses the same request dates.
DATES = (1,6,11,16,21,26)
ROLES = ("line","cruiser","escort")*2
BASE = dict(line=(7500,108_000_000,400), cruiser=(3750,39_000_000,180), escort=(1000,12_000_000,50))
# Relative tonnage/weight/crew and price, in percent. These are stress inputs.
PROFILES = dict(same=(100,100), cheaper=(100,80), dearer=(100,120), compact=(80,80), large=(120,120))
SHARED = dict(none="000000", line="100100", all="111111")
FULL = "111111"
METRICS = ("available","ready_tons","profiles","delivered_tons","accepted_price","cash")


def _validate(mask, shared):
    check(type(mask) is str and len(mask)==len(DATES) and set(mask)<={"0","1"} and shared in SHARED,
          "Expected a six-bit supply pattern and named shared pool")
    check(all(s=="0" or m=="1" for s,m in zip(SHARED[shared],mask)), "A shared hit cannot be missing")


def workload(mask, shared, source, wave):
    """Assume at most three search attempts. These counts are not game timers."""
    _validate(mask,shared)
    check(source in ("catalog","search") and wave in (1,2), "Unsupported source or wave")
    part = slice((wave-1)*3, wave*3)
    hits = SHARED[shared][part].count("1")
    returned = mask[part].count("1")-hits
    missing = 3-hits-returned
    search = source=="search"
    return dict(requests=3, shared_hits=hits, missing_quotes=missing,
                catalog_lookups=0 if search else 3-hits, catalog_restores=0 if search else returned,
                search_calls=[3*missing+returned, 3*(3-hits)] if search else [0,0],
                search_retries=[2*missing, 2*(3-hits)] if search else [0,0],
                exhausted_searches=missing if search else 0)


def _ship(tons, price, crew, status="Normal"):
    return dict(kind="ship", tons=tons, weight=tons, price=price, crew=crew, status=status)


def _scenario(mask, shared, profile):
    units=dict(lead=_ship(2800,35_000_000,150), watch=_ship(850,11_000_000,50))
    roles=dict(lead="cruiser",watch="escort")
    commands=[dict(month=m, vessel="lead", kind="refit", months=3, simple=True) for m in (3,18)]
    for i,(date,role) in enumerate(zip(DATES,ROLES)):
        if mask[i]=="0":
            continue
        name="q"+str(i)
        tons,price,crew=BASE[role]
        size,cost=PROFILES["same" if SHARED[shared][i]=="1" else profile]
        units[name]=_ship(tons*size//100,price*cost//100,crew*size//100,"Planned")
        roles[name]=role
        commands.append(dict(month=date,vessel=name,kind="build"))
    plan=dict(crew_pool=1500,yard_tons=8500,home_capacity=35000,units=units,actions=commands)
    country=dict(annual=8.5e9, army=1e9, cash=40e6, raw_growth=0, capacity=1,
                 transport=0, training=.5, tech=.5, gov=1, orders=0, fleet=0)
    powers=[dict(id=n,inputs=dict(country),slots=3) for n in ("coast","neutral")]
    return dict(version=1,start="1910-01",months=30,seed=17,nations=powers,events=[],
                fleets=dict(coast=plan)),roles


def simulate(mask=FULL, shared="none", profile="same"):
    """One supply path. No actual mode, RNG, timing, game save or designer is invoked."""
    _validate(mask,shared)
    check(profile in PROFILES,"Unknown quote profile")
    scenario,roles=_scenario(mask,shared,profile)
    units=scenario["fleets"]["coast"]["units"]
    run=engine.run(config.resolve(scenario,DEFAULTS))
    rows=[r for r in run["rows"] if r["nation"]=="coast"]
    result={}
    for window,(start,end) in WINDOWS.items():
        ledger=rows[start-1:end] if end else []
        if end:
            states={h["vessel"]:h["next_status"] for h in run["vessels"] if h["month"]==end}
        else:
            states={k:u["status"] for k,u in units.items()}
        ready=[k for k,v in states.items() if v in ("Normal","InSea")]
        pending=[k for k,v in states.items() if v in ("Building","Commissioning")]
        deliveries=[h["vessel"] for h in run["vessels"] if start<=h["month"]<=end
                    and h["status"]=="Commissioning" and h["next_status"]=="Normal"]
        events=[e.split() for r in ledger for e in r["actions"].split("|") if e]
        orders=[e[1] for e in events if e[0]=="started"]
        refused=Counter(e[2] for e in events if e[0]=="rejected")
        count=sum(start<=m<=end and bit=="1" for m,bit in zip(DATES,mask))
        check(len(orders)+sum(refused.values())==count,"Unaccounted proposal")
        check(not ledger or len(ready)==ledger[-1]["operational"],"Status mismatch")
        cash=ledger[-1]["cash"] if ledger else rows[0]["opening"]
        check(not ledger or isclose(cash-ledger[0]["opening"],fsum(r["net"] for r in ledger),abs_tol=.01),
              "Treasury mismatch")
        result[window]=dict(available=len(ready), ready_tons=sum(units[k]["tons"] for k in ready),
            roles=len({roles[k] for k in ready}), profiles=len({(roles[k],units[k]["tons"]) for k in ready}),
            delivered=len(deliveries), delivered_tons=sum(units[k]["tons"] for k in deliveries),
            pending=len(pending), pending_tons=sum(units[k]["tons"] for k in pending),
            accepted=len(orders), accepted_price=sum(units[k]["price"] for k in orders),
            rejected=dict(refused), refits=sum(e[0]=="refit" for e in events),
            construction_paid=fsum(r["unit_construction"] for r in ledger),
            commissioning_paid=fsum(r["unit_commissioning"] for r in ledger),
            vessel_bills=fsum(r["unit_total"] for r in ledger), cash=cash,
            negative_cash_months=sum(r["cash"]<0 for r in ledger))
    return result


def _envelope(catalog, variants, window):
    """Compare the same masks, then permit different misses at equal counts in each wave."""
    masks=[m for m in catalog if window=="months_16_30" or m[3:]=="111"]
    def availability(mask):
        return mask[:3].count("1"),mask[3:].count("1")
    pairs=[(a,b) for a,b in product(masks,repeat=2) if availability(a)==availability(b)]
    def compare(pairs):
        summary={}
        for metric in METRICS:
            delta=[(variants[b][window][metric]-catalog[a][window][metric],a,b) for a,b in pairs]
            summary[metric]=dict(minimum=min(delta)[0],maximum=max(delta)[0])
            if metric=="ready_tons":
                summary[metric].update(low_pair=list(min(delta)[1:]),high_pair=list(max(delta)[1:]))
        return dict(pairs=len(pairs),search_minus_catalog=summary)
    return dict(same_supply=compare([(m,m) for m in masks]),equal_counts=compare(pairs))


def study(details=False):
    """A finite sensitivity grid. There is no distribution over design success, source or quality."""
    groups={}
    for shared,forced in SHARED.items():
        masks=["".join(bits) for bits in product("01",repeat=6)
               if all(f=="0" or bit=="1" for bit,f in zip(bits,forced))]
        profiles={}
        catalog={m:simulate(m,shared) for m in masks}
        for profile in PROFILES:
            paths=catalog if profile=="same" else {m:simulate(m,shared,profile) for m in masks}
            summary={w:_envelope(catalog,paths,w) for w in WINDOWS if w!="setup"}
            summary["full_supply"]=paths[FULL]
            if details:
                summary["paths"]=paths
            profiles[profile]=summary
        work={}
        for mask in masks:
            work[mask]={route:[workload(mask,shared,route,wave) for wave in (1,2)]
                        for route in ("catalog","search")}
        groups[shared]=dict(shared_mask=forced,supply_patterns=len(masks),profiles=profiles,
                            work=work if details else {m:work[m] for m in sorted({forced,FULL})})
    return dict(build=evidence.BUILD, evidence=clock_bounds(), mode_effect_ms=None,
                independent_starts_in_simulation=0, request_months=list(DATES),
                scope="Fictional supply and quote sensitivities. No game mode was timed or simulated in full.",
                groups=groups)


def main():
    parser=ArgumentParser(description=__doc__)
    parser.add_argument("--game",type=Path,help="Optional read-only stock build and mode branch checks")
    parser.add_argument("--details",action="store_true",help="Include every supply pattern")
    args=parser.parse_args()
    try:
        checks=verify_routes(args.game) if args.game else None
        print(json.dumps(dict(study(args.details),static_checks=checks),indent=2,allow_nan=False,sort_keys=True))
    except (OSError,ImportError,ValueError) as exc:
        parser.error(str(exc))


if __name__=="__main__":
    main()
