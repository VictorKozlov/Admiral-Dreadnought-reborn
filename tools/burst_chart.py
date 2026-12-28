"""Render the PERF-20 fleet intervals from the anonymous four-run report."""
from pathlib import Path
import json

from campaign.config import check
from tools.burst_profile import compare

ROOT = Path(__file__).resolve().parents[1]/"research"


def render(report):
    runs = report["runs"]
    check(report["pairs"]==compare(runs) and report["performance_credit"] is False,"Unexpected study")
    out = ['<svg xmlns="http://www.w3.org/2000/svg" width="1120" height="512" viewBox="0 0 1120 512" '
           'role="img" aria-labelledby="title desc">',
           '<title id="title">Fleet management in two German campaign replays</title>',
           '<desc id="desc">Two bars on the same time scale compare exclusive step costs. '
           'The first run spent more time in parts placement. The second spent more in generation. '
           'The work differed, so this is not a speed comparison.</desc>',
           '<rect width="1120" height="512" rx="14" fill="#f7f6f1"/>',
           '<g font-family="Segoe UI,Arial,sans-serif">']
    def label(x,y,content,size=16,color="#183a47",weight=400,anchor="start"):
        out.append(f'<text x="{x:.2f}" y="{y}" fill="{color}" font-weight="{weight}" '
                   f'font-size="{size}" text-anchor="{anchor}">{content}</text>')
    def box(x,y,w,h,color):
        out.append(f'<rect x="{x:.2f}" y="{y}" width="{w:.2f}" height="{h}" fill="{color}"/>')
    label(44,44,"GERMANY   /   APRIL 1892     •     MIXED DESIGNS",15,"#14695e",700)
    label(44,89,"Where the fleet managers spent their time",34,weight=700)
    label(44,122,"Both runs started from the same save. The AI produced different designs and orders.",19)
    palette = ("#126c61","#26476b","#d89a39","#d5dce0")
    for i,(x,caption) in enumerate(zip((44,270,512,742),
            ("Part placement","Ship generation","Weight reduction","Other work and gaps"))):
        box(x,152,16,16,palette[i])
        label(x+25,166,caption,17)
    for seconds in range(0,61,10):
        x=194+seconds*13
        box(x,220,1,178,"#c1cfd0")
        label(x,209,f"{seconds} s",15,"#41606a",anchor="middle")
    for row,y in zip((runs[0],runs[3]),(236,324),strict=True):
        p=row["profile"]
        hz=p["frequency"]
        span=p["span_ticks"]
        parts=[p["operations"][k]["ticks"] for k in ("Parts","GenerateShip","Reduce")]
        parts.append(span-sum(parts))
        check(min(parts)>0 and span<=60*hz and
              sum(p["managed_ticks"].values())+p["gap_ticks"]+p["other_ticks"]==span,
              "Invalid fleet breakdown")
        label(44,y+22,"Run "+row["key"],19,weight=700)
        label(44,y+45,str(p["starts"])+" searches",15,"#41606a")
        at=194
        for i,ticks in enumerate(parts):
            w=13*ticks/hz
            box(at,y,w,56,palette[i])
            if w>=44:
                label(at+w/2,y+35,f"{ticks/hz:.1f}",18,"white" if i<2 else "#173240",700,"middle")
            at+=w
        label(1074,y+35,f"{span/hz:.1f} s",21,weight=700,anchor="end")
    box(44,415,1030,1,"#cfdbd8")
    label(44,449,"One French parts step took 20.05 seconds in the first replay.",20,weight=700)
    label(44,479,"Values are exclusive elapsed seconds. Separate timing controls had different workloads.",16,"#41606a")
    out.append('</g></svg>')
    return "\n".join(out)+"\n"


if __name__=="__main__":
    print(render(json.loads((ROOT/"burst-profile.json").read_bytes())),end="")
