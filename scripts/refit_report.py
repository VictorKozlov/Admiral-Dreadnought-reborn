"""PERF-11. Offline summary of four private observations and a separate timing experiment."""
import argparse
import csv
import hashlib
import io
import json
from math import ceil, isclose
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from campaign.config import check
from tools import refit_comparison as rc

SHAPE_HASH="2289b363e768ea931cff33be57850698328346d231882b21d10106bc55274caa"
PUBLIC_HASH="6c01433bdae70239c6182e6928ecf833308c3c969b1a040a42dcca82c8b04ce0"
CLOCK_HASH="608d85f3a23215181f13ab1ec440b9501067018ee7e75ba2097100aa88ae1f3c"
LABELS={"control-light":"Normal · basic","nine-trace":"Pressure · detailed",
        "nine-light":"Pressure · basic","control-trace":"Normal · detailed"}
NAMES={"britain":"Britain","france":"France","usa":"United States","russia":"Russia",
       "italy":"Italy","austria":"Austria-Hungary","japan":"Japan","spain":"Spain","china":"China"}


def distribution(samples):
    values=sorted(samples)
    def q(p):
        x=(len(values)-1)*p
        return values[int(x)]+(values[ceil(x)]-values[int(x)])*(x-int(x))
    return {"p05":q(.05),"median":q(.5),"p95":q(.95)}


def verify_clock(edges,record):
    """Rebuild the tree sizes, window counts, pair order and reported distributions."""
    check(hashlib.sha256(edges).hexdigest()==SHAPE_HASH==record["source_sha256"]
          and record["schema"]==1 and record["split"]=="engine-free-clock-replay"
          and record["eligible_for_timing"] is False and record["warmup_pairs"]==6
          and record["measured_pairs"]==40 and record["target_calls_per_batch"]==131072
          and type(record["frequency"]) is int and record["frequency"]>0,"Changed clock source or settings")
    frequency=record["frequency"]
    shapes={k:[] for k in sorted(rc.ORDER)}
    for line in edges.decode("ascii").splitlines()[1:]:
        name,edge=line.split("\t")
        shapes[name].append(int(edge))
    check(rc.shape_table(shapes).encode("ascii")==edges and len(record["shapes"])==4,"Shape mismatch")
    for i,(s,(name,events)) in enumerate(zip(record["shapes"],shapes.items(),strict=True)):
        depth=peak=roots=0
        for e in events:
            roots+=int(depth==0)
            depth+=1 if e>0 else -1
            peak=max(peak,depth)
        calls=len(events)//2
        turns=ceil(131072/calls)
        batch=calls*turns
        check(s["shape"]==name and s["calls"]==calls and s["roots"]==roots and s["max_depth"]==peak
              and s["turns_per_batch"]==turns and s["calls_per_batch"]==batch
              and s["frame_reads_per_recorded_batch"]==batch*2 and len(s["pairs"])==40,"Replay size mismatch")
        for j,pair in enumerate(s["pairs"]):
            check(pair["index"]==j+1 and pair["recorded_first"] is ((i+j)%2==0),"Changed order")
            for key in ("control","recorded"):
                b=pair[key]
                check(set(b)=={"wall_ticks","cpu_100ns","allocated_bytes","gc0","gc1","gc2"}
                      and all(type(x) is int and x>=0 for x in b.values()) and b["wall_ticks"]>0,
                      "Missing timing counter")
        units={"ms_per_turn":("wall_ticks",1000/frequency/turns),
               "ns_per_call":("wall_ticks",1e9/frequency/batch),
               "cpu_ms_per_turn":("cpu_100ns",.0001/turns),
               "allocated_bytes_per_turn":("allocated_bytes",1/turns)}
        for unit,(counter,scale) in units.items():
            plain=[x["control"][counter] for x in s["pairs"]]
            active=[x["recorded"][counter] for x in s["pairs"]]
            diff=[a-b for a,b in zip(active,plain,strict=True)]
            for k,data in (("control",plain),("recorded",active),("paired",diff)):
                expected=distribution([x*scale for x in data])
                check(all(isclose(s[k][unit][q],v,abs_tol=1e-9) for q,v in expected.items()),
                      "Reported timing interval changed")
    return {s["shape"]:s for s in record["shapes"]}


def checked(path,digest):
    raw=(ROOT/path).read_bytes()
    check(hashlib.sha256(raw).hexdigest()==digest,"Frozen public study changed")
    return json.loads(raw)


def load():
    result=checked("research/refit-comparison.json",PUBLIC_HASH)
    clock=checked("research/refit-clock.json",CLOCK_HASH)
    replay=verify_clock((ROOT/"examples/refit-clock.tsv").read_bytes(),clock)
    # Only comparison flags survive publication. Distinct stand-ins check the
    # stored negative equalities without claiming to reverify private exits.
    check(rc.summarize(result["arms"],[bytes([i]) for i in range(4)])==result,"Changed summary")
    return result,replay


def report():
    result,replay=load()
    rows=io.StringIO(newline="")
    writer=csv.writer(rows,lineterminator="\n")
    writer.writerow(("trial","variant","strict","nation","generator_steps","exhausted",
                     "terminal_without_order","requested","unmatched","ordinary","erased","ship_type",
                     "named_work_ms","gap_ms","whole_turn_cash_change","whole_turn_available_change"))
    charts,detail,costs=[],[],[]
    high=max(r["total_ms"] for r in result["arms"])
    for key,r in zip(rc.REGISTERED,result["arms"],strict=True):
        tag=r["variant"]
        label=LABELS[tag]
        audit=r["target_audit"]
        totals=r["totals"]
        badge="Accepted" if r["strict_eligible"] else "Excluded"
        check(r["steps"]==replay[tag]["calls"],"Clock arm mismatch")
        width=r["refit_ms"]*100/high
        wide=r["total_nonrefit_ms"]*100/high
        charts.append(f"""<div class="run"><div><strong>{label}</strong> <small>{key}</small></div>
<div class="track" aria-hidden="true"><i style="width:{width:.5f}%"></i><b style="width:{wide:.5f}%"></b></div>
<div class="time"><strong>{r['total_ms']/1000:.2f} s</strong> · {r['refit_ms']/1000:.2f} s refits</div>
<div class="summary">{totals['generator_dispatches']} design{'s' if totals['generator_dispatches']!=1 else ''} attempted · {audit['ordinary']} ordinary links · {audit['erased']} erased links · {badge} under strict review</div></div>""")
        table=[]
        for v in r["visits"]:
            ordinary=v["started"] if v["target_status"]=="None" else 0
            erased=v["started"]-ordinary
            kind=next(iter(v["classes"]),"")
            note="Limit reached" if v["exhausted"] else "No order" if v["terminal_without_order"] else (
                kind.replace("_"," ").capitalize() if kind else "No generator")
            if v["exhausted"] and kind:
                note+=" · "+kind.replace("_"," ")
            table.append(f"""<tr><th scope="row">{NAMES[v['nation']]}</th><td>{v['generator_steps']}</td>
<td>{v['requested']}</td><td>{ordinary}</td><td>{erased}</td><td>{v['attributed_ms']/1000:.3f}</td>
<td>{v['untraced_ms']/1000:.3f}</td><td>{note}</td></tr>""")
            writer.writerow((key,tag,int(r["strict_eligible"]),v["nation"],v["generator_steps"],v["exhausted"],
                             v["terminal_without_order"],v["requested"],v["without_transition"],ordinary,erased,
                             kind,round(v["attributed_ms"],4),round(v["untraced_ms"],4),
                             v["cash_change"],v["available_surface_change"]))
        detail.append(f"""<details{' open' if key=='R003' else ''}><summary>{key} · {label} · {totals['generator_steps']} steps</summary>
<div class="table"><table><thead><tr><th>Power</th><th>Steps</th><th>Proposed</th><th>Ordinary</th><th>Erased</th>
<th>Named, s</th><th>Gaps, s</th><th>Outcome</th></tr></thead><tbody>{''.join(table)}</tbody></table></div></details>""")
        t=replay[tag]["paired"]["ms_per_turn"]
        costs.append(f"""<tr><th scope="row">{key}</th><td>{r['steps']}</td><td>{r['handling_ms']:.3f}</td>
<td>{t['median']:.4f}</td><td>{t['p05']:.4f} – {t['p95']:.4f}</td></tr>""")
    trial=result["arms"][1]
    labels={"GenerateShip":"Design generation","Reduce":"Weight reduction","Model":"Load and unload model",
            "Tonnage":"Adjust tonnage","Refit":"Refit decisions","StartRefit":"Place orders","Clone":"Copy design"}
    ops=[(name,trial["operations"][k]["exclusive_ms"]) for k,name in labels.items()]
    ops.append(("Other time and gaps",trial["refit_ms"]-trial["recorded_operation_ms"]))
    bars=[]
    for name,duration in sorted(ops,key=lambda pair:-pair[1]):
        share=100*duration/trial["refit_ms"]
        bars.append(f"""<div class="part"><span>{name}</span><div class="track" aria-hidden="true">
<i style="width:{share:.5f}%"></i></div><span>{duration/1000:.2f} s · {share:.1f}%</span></div>""")
    template=Path(__file__).with_name("refit.html").read_text(encoding="utf8")
    for k,parts in (("CHART",charts),("DETAIL",detail),("COST",costs),("BARS",bars)):
        marker="__"+k+"__"
        check(template.count(marker)==1,"Template section missing")
        template=template.replace(marker,"\n".join(parts))
    return {"Admiral-Refit.html":template,"Admiral-Refit-Nations.csv":rows.getvalue()}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out",type=Path,required=True,help="New output directory")
    folder=parser.parse_args().out
    payload=report()
    folder.mkdir()
    for name,text in payload.items():
        with (folder/name).open("x",encoding="utf8",newline="\n") as f:
            f.write(text)


if __name__=="__main__":
    main()
