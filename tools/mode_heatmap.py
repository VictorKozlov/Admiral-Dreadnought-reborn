"""PERF-03. Static wait heatmap for the GitHub report. No private inputs."""
from csv import DictReader
from io import StringIO
from pathlib import Path
from statistics import median
from xml.etree import ElementTree as xml

from campaign.config import check
from campaign.design_modes import WINDOWS


MODES = ("mixed","fast","fast","mixed","mixed","fast")
COLORS = ((3000,"#e2f1ee"), (5000,"#a8d8cd"), (10000,"#59b1a9"),
          (30000,"#226d81"), (float("inf"),"#243955"))


def group(turns,windows):
    """Reject duplicates, wrong arms, holes and inconsistent window summaries."""
    check(len(windows)==18, "Need all three windows per campaign")
    series = [dict() for _ in MODES]
    for row in turns:
        n,t,ms = (int(row[k]) for k in ("start","month","wall_ms"))
        check(1<=n<=6 and MODES[n-1]==row["mode"] and 1<=t<=30 and ms>0, "Bad interval")
        check(t not in series[n-1],"Repeated month")
        series[n-1][t] = ms
    summaries = {}
    for r in windows:
        n,k = int(r["start"]),r["window"]
        check(1<=n<=6 and MODES[n-1]==r["mode"] and k in WINDOWS and (n,k) not in summaries,
              "Bad window")
        lo,hi = WINDOWS[k]
        value = float(r["wall_ms"]) if r["wall_ms"] else None
        if int(r["captured"]):
            check(value is not None and 0<value<float("inf"), "Invalid median")
            if lo:
                ms = [v for t,v in series[n-1].items() if lo<=t<=hi]
                check(len(ms)==15 and value==median(ms),"Mismatch between windows and advances")
        else:
            check(value is None,"Incomplete window has a value")
        summaries[n,k] = value
    check(all(sorted(row)==list(range(1,len(row)+1)) for row in series),"Internal gap")
    return series,summaries


def draw(turns,windows):
    series,summary = group(turns,windows)
    svg = xml.Element("svg",xmlns="http://www.w3.org/2000/svg",viewBox="0 0 1500 552",
                      width="1500",height="552",role="img")
    xml.SubElement(svg,"title").text = "End-turn wait in seconds across six instrumented campaigns"
    xml.SubElement(svg,"desc").text = ("Rows follow launch order. Color shows wall time per completed turn. "
                                       "A dash means no measurement. Right columns give full-window medians.")
    def box(x,y,w,h,fill,r=0):
        return xml.SubElement(svg,"rect",x=str(x),y=str(y),width=str(w),height=str(h),fill=fill,rx=str(r))
    def text(x,y,label,size=16,color="#183143",weight=400,anchor="middle"):
        node = xml.SubElement(svg,"text",x=str(x),y=str(y),fill=color,
            **{"font-family":"Segoe UI,Arial,sans-serif","font-size":str(size),
               "font-weight":str(weight),"text-anchor":anchor})
        node.text=str(label)
    def left(x,y,s,size=16,color="#183143",weight=400):
        text(x,y,s,size,color,weight,"start")
    def position(t):
        return 211+(t-1)*34+int(t>15)*14
    box(0,0,1500,552,"#fafbf9")
    left(28,42,"How long each turn took",30,weight=700)
    left(28,74,"Germany, 1890   /   Six instrumented starts   /   Seconds of elapsed time including prompts",18)
    text(1470,44,f"{sum(map(len,series))} of 180 turns observed",19,"#215969",600,"end")
    left(28,123,"Start",16,weight=600)
    text(159,123,"Setup",16,weight=600)
    for g in (0,1):
        center = position(8+g*15)+16
        text(center,111,("Months 1–15","Months 16–30")[g],17,weight=600)
        box(position(1+g*15),118,508,1,"#adbec3")
    text(1380,111,"Median wait",17,weight=600)
    for t in range(1,31):
        text(position(t)+16,141,t,14,"#405967")
    text(1334,141,"1–15",15)
    text(1426,141,"16–30",15)
    def seconds(ms):
        return "—" if ms is None else f"{ms/1000:.2f}"
    for j,values in enumerate(series):
        n = j+1
        y = 152+46*j+9*(j//2)
        left(28,y+25,str(n),16,"#60737c")
        left(56,y+25,MODES[j].title(),17,weight=600)
        text(159,y+25,seconds(summary[n,"setup"]),16)
        for t in range(1,31):
            ms=values.get(t)
            x=position(t)
            if ms is None:
                node=box(x,y,32,39,"#ecefee",3)
                text(x+16,y+25,"–",15,"#71818b")
                tip = "Unobserved"
            else:
                fill = next(color for limit,color in COLORS if ms<limit)
                node=box(x,y,32,39,fill,3)
                label = "<1" if ms<1000 else str((ms+500)//1000)
                text(x+16,y+25,label,14 if len(label)<3 else 12,
                     "#ffffff" if ms>=10000 else "#0f3040",600)
                tip = f"{ms/1000:.3f} s"
            xml.SubElement(node,"title").text = f"Start {n}, month {t} · {tip}"
        for x,k in ((1334,"months_1_15"),(1426,"months_16_30")):
            text(x,y+25,seconds(summary[n,k]),17,weight=600)
    for j,(label,color) in enumerate(zip(("<3 s","3 to <5","5 to <10","10 to <30","≥30 s","Unobserved"),
                                          [v for _,v in COLORS]+["#ecefee"],strict=True)):
        x = 28+143*j
        box(x,469,26,20,color,3)
        left(x+35,485,label,15)
    left(28,525,"Cells show rounded seconds. Colors use unrounded times. Medians require all 15 turns. Data from mode-turns.csv and mode-windows.csv.",16,"#426070")
    return xml.tostring(svg,encoding="unicode")+"\n"


def render(folder):
    def rows(name):
        data=(folder/name).read_text(encoding="utf-8-sig")
        return list(DictReader(StringIO(data)))
    return draw(rows("mode-turns.csv"),rows("mode-windows.csv"))


if __name__=="__main__":
    print(render(Path(__file__).resolve().parents[1]/"research"),end="")
