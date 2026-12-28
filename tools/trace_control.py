"""PERF-04. Check anonymous managed callback replay. No game execution or timing admission."""
from argparse import ArgumentParser
from collections import Counter
from hashlib import sha256
from itertools import permutations
import json
from math import gcd
from pathlib import Path
from statistics import median

from campaign.config import check, keys, read
from campaign.engine import digest
from . import refit_comparison, timing_attribution as audit, verify_study as verify


SHAPES = audit.PUBLIC.parent/"examples"/"trace-control.tsv"
PUBLIC = audit.PUBLIC/"trace-control.json"
SHAPE_DIGEST = "31567c4fb47c0f682f9c59eb7e0730bd2b51072c29708aad3f05b86dd178f415"
RECEIPT_DIGEST = "c51bacc397e2508a417eb6c73e6930878b4a84a4620d2e22f6bee78555b264fd"
PUBLIC_DIGEST = "9dcc7c8fa4a3c892efbd60434e8091306f50ccfd1298724dd079c866785ee4e1"
ARCHIVES = (("P006","quiet",198,"aa2b11a1ed02bc5debc201b87a77d50ee1efaf477b526a6c6ca0139640e2f4f3"),
            ("R003","pressure",404,"67bd2a26f996401ca4927a42111219e4cda050b189dfb740d3cbf894b4552f9e"))
STEPS = set("Turn Refit Manage GenerateDesigns GenerateShip Move Tasks Navmesh Battle".split())
NAMED = set("Refit Manage GenerateDesigns GenerateShip Move Navmesh Advance Build CheckTech".split())
ALLOWED = STEPS | NAMED | set("Cache Clone Model Reduce Save StartRefit Tonnage UpdateCost".split())
HEADER = "shape\tkind\tdepth\tstate\tnext\tflags\tattempt\tlimit"
WARMUPS, RUNS, TARGET = 12, 60, 262144
ARMS = ("off","ledger","callbacks")
ORDERS = tuple(permutations(ARMS))
CONTRASTS = (("callbacks","off"),("ledger","off"),("callbacks","ledger"))


def anonymous(label,rows):
    """Project sealed records to a call tree. Preserve nesting with tied edge times."""
    check(label in ("quiet","pressure"),"Unknown replay")
    depth,lines = 0,[]
    for event in refit_comparison.events(rows):
        if event<0:
            depth -= 1
            continue
        row = rows[event-1]
        kind = row["kind"]
        check(kind in ALLOWED and type(row["nation"]) is str and row["nation"] and
              (kind in NAMED)==(row["nation"]!="-"),"Unsupported operation")
        check(type(row["result"]) is int and
              row["result"]==(int(row["next"]>0) if kind in STEPS else -1),"Different result")
        columns = [row[k] for k in ("state","next","flags","attempt","limit")]
        check(all(type(v) is int and -1<=v<=24 for v in columns),"Unexpected control value")
        lines.append("\t".join(map(str,(label,kind,depth,*columns))))
        depth += 1
    check(depth==0,"Unbalanced shape")
    return lines


def detached(root):
    """Only the two existing sealed studies. The pressure arm remains a strict rejection."""
    root = verify.folder(root)
    lab = root/"Playtest-188"
    opening = verify.checked_file(root/"Logs"/"timing-180"/"c02-opening.bin")
    stamp = verify.fingerprint(opening)
    lines = [HEADER]
    for key,label,count,seal in ARCHIVES:
        path = verify.folder(lab/"Evidence"/key)
        tools = verify.folder(lab/"Tools"/("probe-off-"+key))
        args = path,opening,verify.checked_file(tools/"AdmiralProbe.dll"),verify.checked_file(tools/"winhttp.dll")
        check(verify.fingerprint(path/"close.json")==seal,"Unregistered trial")
        if key=="P006":
            check(digest(audit.detached(*args))==audit.OBSERVATION_DIGEST,"Changed observation")
        else:
            doc = verify.verify_assignments(*args)
            verify.exact(doc,dict(assignment_diagnostics=1,strict_rejection=True,usable_turns=0,
                version="0.6.1",partial=False,runtime_error=False,save_error=False,same_on_close=True))
            measurement, = doc["measurements"]
            check(measurement["refit_study"]["variant"]=="nine-trace","Different pressure trace")
        _,rows = verify.turn_profile.read(path/"m001")
        verify.archive(path,*args[2:],verify.SPLIT if key=="P006" else verify.PRESSURE_SPLIT)
        check(verify.fingerprint(path/"close.json")==seal and len(rows)==count and
              verify.fingerprint(opening)==stamp,"Changed evidence")
        lines.extend(anonymous(label,rows))
    projection = "\n".join(lines)+"\n"
    check(sha256(projection.encode("ascii")).hexdigest()==SHAPE_DIGEST,"Different projection")
    return projection


def projection(data):
    """Pinned preorder. Release only operation names, control fields and depth."""
    check(type(data) is bytes and len(data)<=65536,"Unexpected projection")
    raw = data.replace(b"\r\n",b"\n")
    check(sha256(raw).hexdigest()==SHAPE_DIGEST,"Unregistered shape")
    header,*lines = raw.decode("ascii").splitlines()
    check(header==HEADER,"Wrong replay fields")
    result = []
    for _,label,count,_ in ARCHIVES:
        kinds,depths = Counter(),Counter()
        for line in lines[:count]:
            shape,kind,depth,*controls = line.split("\t")
            check(shape==label and kind in ALLOWED and len(controls)==5,"Unexpected scope")
            kinds[kind] += 1
            depths[int(depth)] += 1
        check(sum(kinds.values())==count,"Partial projection")
        result.append(dict(shape=label,calls=count,edges=2*count,kinds=dict(sorted(kinds.items())),
                           depth_counts=[depths[d] for d in range(max(depths)+1)]))
        lines = lines[count:]
    check(not lines,"Additional scopes")
    return result


def _sequence(values,length):
    check(type(values) is list and len(values)==length,"Missing or additional observations")


def _validate(raw):
    keys(raw,"schema split source frequency warmups triples target eligible_for_timing shapes")
    verify.exact(raw,dict(schema=1,split="managed-trace-control",source=SHAPE_DIGEST,
                          warmups=WARMUPS,triples=RUNS,target=TARGET,eligible_for_timing=False))
    hz = raw["frequency"]
    check(type(hz) is int and 1_000_000<=hz<=10**10,"Invalid stopwatch")
    _sequence(raw["shapes"],len(ARCHIVES))
    for k,(_,shape,calls,_) in enumerate(ARCHIVES):
        trial = raw["shapes"][k]
        keys(trial,"shape calls turns samples")
        verify.exact(trial,dict(shape=shape,calls=calls,turns=(TARGET+calls-1)//calls))
        _sequence(trial["samples"],RUNS)
        for i,sample in enumerate(trial["samples"]):
            keys(sample,"order off ledger callbacks")
            verify.exact(sample,dict(order=(i+3*k)%len(ORDERS)))
            for arm in ARMS:
                values = sample[arm]
                _sequence(values,6)
                check(all(type(value) is int and 0<=value<2**63 for value in values)
                      and values[0]>0,"Missing or invalid counter")


def distribution(values,scale):
    """Type-7 interpolation with no trimming. Includes signed paired differences."""
    ordered = sorted(values)
    def percentile(pct):
        left,fraction = divmod((len(ordered)-1)*pct,100)
        right = min(left+1,len(ordered)-1)
        return ((100-fraction)*ordered[left]+fraction*ordered[right])*scale/100
    return dict(minimum=ordered[0]*scale,p05=percentile(5),median=median(ordered)*scale,
                p95=percentile(95),maximum=ordered[-1]*scale)


def _contrast(rows,first,second,us_per_tick,turns,calls):
    scale = us_per_tick/turns
    wall = [r[first][0]-r[second][0] for r in rows]
    cpu = [r[first][1]-r[second][1] for r in rows]
    by_order = [[w for r,w in zip(rows,wall) if r["order"]==order] for order in range(len(ORDERS))]
    medians = [median(group)*scale for group in by_order]
    middle = len(wall)//2
    return dict(wall_us_per_turn=distribution(wall,scale),
                median_ns_per_scope=median(wall)*scale*1000/calls,
                cpu_us_per_turn=distribution(cpu,.1/turns),
                positive_pairs=sum(n>0 for n in wall),zero_pairs=wall.count(0),
                negative_pairs=sum(n<0 for n in wall),
                order_medians_us=medians,order_median_span_us=max(medians)-min(medians),
                second_minus_first_half_median_us=(median(wall[middle:])-median(wall[:middle]))*scale)


def _summary(trial,hz):
    rows,turns,calls = trial["samples"],trial["turns"],trial["calls"]
    scale = 1_000_000/hz
    arms = {}
    for arm in ARMS:
        points = [row[arm] for row in rows]
        sums = [sum(column) for column in zip(*points)]
        arms[arm] = dict(wall_us_per_turn=distribution([pt[0] for pt in points],scale/turns),
                         cpu_us_per_turn=distribution([pt[1] for pt in points],.1/turns),
                         allocated_bytes=sums[2],gc_collections=sums[3:],
                         batches_with_gc=sum(any(p[3:]) for p in points),
                         batches_with_allocations=sum(p[2]>0 for p in points))
    return dict(shape=trial["shape"],turns_per_batch=turns,scopes_per_batch=turns*calls,
                timed_turns_per_arm=RUNS*turns,timed_scopes_per_arm=RUNS*turns*calls,
                wall_tick_ns_per_turn=1000*scale/turns,
                observed_cpu_counter_gcd_100ns=gcd(*(r[a][1] for r in rows for a in ARMS)),
                arms=arms,contrasts={a+"_minus_"+b:_contrast(rows,a,b,scale,turns,calls)
                                     for a,b in CONTRASTS})


def assemble(raw):
    """A caller-supplied receipt is structurally checked. Its provenance is external."""
    _validate(raw)
    return dict(schema=1,split="offline-managed-trace-control",eligible_for_timing=False,
                stock_overhead_ms=None,game_overhead_ms=None,matched_game_outcomes=None,
                projection=projection(SHAPES.read_bytes()),
                orders=[list(order) for order in ORDERS],pairs_per_order=RUNS//len(ORDERS),
                summary=[_summary(trial,raw["frequency"]) for trial in raw["shapes"]],raw=raw)


def report():
    publication = read(PUBLIC)
    check(digest(publication)==PUBLIC_DIGEST,"Unregistered replay")
    # The frozen .NET receipt was one ASCII record without a line terminator.
    # Preserve its original key order inside the publication for an independent byte check.
    body = json.dumps(publication["raw"],allow_nan=False,separators=(",",":")).encode("ascii")
    check(sha256(body).hexdigest()==RECEIPT_DIGEST,"Different raw receipt")
    rebuilt = assemble(publication["raw"])
    check(digest(rebuilt)==PUBLIC_DIGEST,"Changed replay summary")
    return rebuilt


def main():
    parser = ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--receipt",type=Path,help="Reduce a separate raw TraceControl receipt")
    mode.add_argument("--check-shapes",action="store_true",help="Check only the pinned projection")
    parser.add_argument("--archive-root",type=Path,help="Also reverify both detached archives")
    args = parser.parse_args()
    try:
        if args.archive_root is not None:
            check(detached(args.archive_root)==SHAPES.read_text(encoding="ascii"),"Projection differs")
        if args.check_shapes:
            result = dict(split="projection-only",eligible_for_timing=False,
                          projection=projection(SHAPES.read_bytes()))
        elif args.receipt is None:
            result = report()
        else:
            path = verify.checked_file(args.receipt)
            check(path.stat().st_size<=262144,"Oversized receipt")
            result = assemble(read(path))
        print(json.dumps(result,allow_nan=False,separators=(",",":")))
    except (ImportError,ArithmeticError,AttributeError,IndexError,KeyError,OSError,RecursionError,
            TypeError,ValueError,verify.CsvError):
        parser.error("Invalid or incomplete detached replay. No measurement accepted.")


if __name__=="__main__":
    main()
