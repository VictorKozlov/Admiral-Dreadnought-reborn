"""ECO-03. Compare an excluded private pilot's live news with its own save.

Do not publish the inputs or a list of report authors. Active text components
are not evidence that each row was visible on screen or recorded a payment.
"""
from collections import Counter
from campaign.config import check, keys, number


def validate(view,month):
    check(type(view) is dict and type(view.get("available")) is bool, "Report availability")
    fields = "schema month available"
    if view["available"]:
        fields += " count cap attached scrollbar can_scroll size pending complete rows"
    keys(view,fields)
    number(view["schema"],"schema",1,1,True)
    number(view["month"],"month",month,month,True)
    number(month,"month",1,2,True)
    if not view["available"]:
        return
    number(view["count"],"count",0,10001,True)
    number(view["cap"],"cap",0,10001,True)
    if view["attached"] is not None:
        number(view["attached"],"attached",0,100000,True)
    if view["size"] is not None:
        number(view["size"],"size",0,1)
    rows = view["rows"]
    check(all(type(view[k]) is bool for k in ("scrollbar","can_scroll","pending","complete"))
          and type(rows) is list and len(rows)<=view["count"] and
          view["complete"]==(len(rows)==view["count"]), "Invalid live coverage")
    for i,row in enumerate(rows):
        keys(row,"index alignment player text active enabled")
        number(row["index"],"row",i,i,True)
        if row["alignment"] is not None:
            number(row["alignment"],"alignment",0,2**31-1,True)
        check(all(type(row[k]) is bool for k in ("active","enabled")) and
              all(row[k] is None or type(row[k]) is str and len(row[k])<=limit
                  for k,limit in (("player",256),("text",65536))),"Invalid live row")


def compare(view,month,save):
    validate(view,month)
    check(type(save) is list and len(save)==35 and all(type(save[s]) is int for s in (1,3,27,32,34))
          and save[1]==53 and save[3]==1890 and save[5]==[month]
          and type(save[5][0]) is int and save[27]==0 and save[32]==1 and save[34] in (1,2),
          "Unsupported mode save")
    result = dict(month=month,available=view["available"])
    if not view["available"]:
        return result
    rows = view["rows"]
    saved = save[23]
    cap = view["cap"]
    check(type(saved) is list and len(saved)<=cap+1 and
          all(type(r) is list and len(r)==3 for r in saved),"Unexpected saved list")
    marker = len(saved)==cap+1
    if marker:
        check(type(saved[0][0]) is int and saved[0][0]==514 and saved[0][1] is None and type(saved[0][2]) is bytes,
              "Unrecognized cut marker")
    def unpack(v):
        a,p,t = v
        check(type(a) is int and (p is None or type(p) is bytes) and type(t) is bytes,"Invalid stored item")
        return (p.decode("utf8") if p is not None else None,t.decode("utf8"))
    kept = [unpack(v) for v in saved[int(marker):]]
    live = [(v["player"],v["text"]) for v in rows]
    overlap = sum((Counter(live)&Counter(kept)).values())
    forward = bool(kept) and live[:len(kept)]==kept
    backward = bool(kept) and live[-len(kept):]==kept
    extra = live[len(kept):] if forward else live[:-len(kept)] if backward else None
    complete = view["complete"] and all(text for _,text in live)
    return dict(**result,live_count=view["count"],inspected=len(live),stored=len(kept),marker=marker,
                configured_limit=cap,active=sum(r["active"] and r["enabled"] for r in rows),
                pending_refresh=view["pending"],scrollbar_active=view["scrollbar"],
                scrollbar_interactable=view["can_scroll"],content_complete=complete,
                ordered_prefix=forward,ordered_suffix=backward,same_author_and_text=overlap,
                additional_ordered_rows=len(extra) if extra is not None and complete else None,
                additional_with_dollar_sign=sum("$" in text for _,text in extra)
                    if extra is not None and complete else None)

# Retain category counts, never arbitrary titles, countries, names or design identifiers.
EXTRA = {
    "refit_start":"0startedRefittingDp1ShipsOf2",
    "refit_complete":"0completedRefitOf1",
    "ignored_provocation":"TheRecentProvocat0of1were2",
    "failed_diplomacy":"ChiefAdmiral0of1effort2haveFailed",
}


def extra_templates(game):
    from hashlib import sha256
    from pathlib import Path
    from . import notice_terms as terms
    raw = (Path(game)/"Ultimate Admiral Dreadnoughts_Data"/"StreamingAssets"/"Languages"/"English.lng").read_bytes()
    check(sha256(raw).hexdigest()==terms.ENGLISH,"Wrong language file")
    data = {k:v for k,sep,v in (s.partition(";") for s in raw.decode("utf-8-sig").splitlines()) if sep}
    return {k:terms.template(data["$Ui_World_"+v]) for k,v in EXTRA.items()}


def _classify(row,month,book,extra):
    from . import notice_terms as terms
    import re
    content,author = row["text"],row["player"]
    if not content:
        return "unknown",0
    try:
        line = terms.plain(content)
    except ValueError:
        return "unknown",0
    label = {1:"February",2:"March"}[month]
    if not author and row["alignment"]==514 and line==f"----- {label} 1890 -----":
        return "calendar",0
    try:
        what,payload = terms.parse(book,author,content)
        return what,int(what=="answer" and payload["actor_percent"]!=0)
    except ValueError:
        pass
    # Recognize the event envelope separately. A failed inner parse cannot
    # be converted to a known answer, country, monetary term or payment.
    if book["messages"]["answer"].fullmatch(line):
        return "unresolved_answer",0
    selected = [(name,match.groups()) for name,rx in extra.items() if (match:=rx.fullmatch(line))]
    if len(selected)!=1:
        return "unknown",0
    name,parts=selected[0]
    try:
        actor=terms.nation(book,parts[int(name in ("ignored_provocation","failed_diplomacy"))])
    except ValueError:
        return "unknown",0
    if actor!=author:
        return "unknown",0
    if name=="refit_start":
        if not re.fullmatch("[1-9][0-9]{0,3}",parts[1]):
            return "unknown",0
        return name,int(parts[1])
    return name,0


def distribution(view,month,comparison,book,extra):
    validate(view,month)
    check(comparison.get("available") and comparison["month"]==month and
          comparison["ordered_prefix"] and comparison["content_complete"] and
          view["count"]==comparison["live_count"] and not comparison["pending_refresh"],
          "No complete ordered comparison")
    result = {}
    for group,rows in (("saved",view["rows"][:comparison["stored"]]),("extra",view["rows"][comparison["stored"]:])):
        counts = Counter()
        ordered = money = 0
        for row in rows:
            name,value=_classify(row,month,book,extra)
            counts[name]+=1
            if name=="refit_start":
                ordered+=value
            if name=="answer":
                money+=value
        result[group]=dict(rows=len(rows),kinds=dict(sorted(counts.items())),refit_hulls_reported=ordered,
                           answer_terms_with_money=money)
    return result


def _hulls(save):
    from campaign import snapshot, fleet_census
    result={}
    for r in (*save[13],*save[14]):
        status=fleet_census.status(r)
        if status not in ("None","Erased"):
            check(r[1] not in result,"Duplicate live hull")
            result[r[1]]=(snapshot.text_id(r[62]),status)
    return result


def transitions(before,after):
    old,new = _hulls(before),_hulls(after)
    common = {k for k in old.keys()&new.keys() if old[k][0]==new[k][0]}
    entering = {k for k in common if old[k][1]!="Refit" and new[k][1]=="Refit"}
    leaving = {k for k in common if old[k][1]=="Refit" and new[k][1]!="Refit"}
    return dict(common=len(common),entered=len(entering),left=len(leaving)),entering,leaving


def survey(tools,evidence,pin,game):
    """Two matched monthly records in an excluded, externally sealed diagnostic."""
    from campaign import snapshot
    from . import mode_integrity as integrity, notice_terms as terms
    verified = integrity.verify_pilot(tools,evidence,pin,hardware="same-host",protocol="diagnostic",
                                      game=game)["excluded_pilot"]
    check(verified["admitted"] and verified["loader"]["covered"] and verified["copied"]==3 and
          verified["counters_enabled"] and not verified["independent"],"Missing diagnostic coverage")
    _,_,path,files,_,_ = integrity._archive(tools,evidence,pin)
    def take(name):
        return integrity._data(path/name,files[name])
    book,extra=terms.catalog(game),extra_templates(game)
    rows=[]
    previous = snapshot.unpack(take("m00.bin"))
    entered = set()
    for month in (1,2):
        save = snapshot.unpack(take(f"m{month:02d}.bin"))
        view = integrity._json(take(f"r{month:02d}.log"))
        comparison = compare(view,month,save)
        parts = distribution(view,month,comparison,book,extra)
        counts = f"c{month:02d}.json"
        observed = None
        if counts in files and month<verified["completed_maps"]:
            data = integrity._json(take(counts))
            integrity.counters(data,month)
            booking = data["ai"]["booking"]
            observed = dict(ai_calls=booking["calls"],requested_hulls=booking["requested_hulls"],
                            direct_refits=booking["direct_refit_calls"])
        metric,new,leaving = transitions(previous,save)
        metric["left_after_previous_entry"] = len(entered&leaving) if month>1 else None
        rows.append(dict(comparison=comparison,distribution=parts,booking=observed,refits=metric,
                         free_map=month<verified["completed_maps"]))
        entered,previous = new,save
    return dict(schema=1,build=20510515,stock=False,pilot=True,split="instrumented-report-diagnostic",
                mode=verified["mode"],rows=rows,
                limits=["A live list can contain rows absent from the archive.",
                        "Content and component activity cannot prove every row was seen.",
                        "A report, hull state change and callback can agree in count without sharing an identity.",
                        "No gross payments or clean validation results can be inferred."])
