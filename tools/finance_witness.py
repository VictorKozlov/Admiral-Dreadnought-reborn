"""ECO-15. Cross-check one independently admitted C02 observation in memory.

Only the caller can verify the archive, build, observer, controls and split.
No recording, file access or certification of timing or clean play here.
"""
from fractions import Fraction

from campaign import posting_observation as finance, snapshot
from campaign.config import check, number
from campaign.fleet import single
from . import turn_profile


# The observer's explicit mapping differs from player-table order. Zero has
# no resolved actor. Never derive a country from a capture string for output.
MAJORS = ("germany","britain","france","usa","russia","italy","austria","japan","spain","china")
REFERENCES = ("Cache","Advance","CheckTech")


def _roster(save,turn):
    check(type(save) is list and len(save)==35 and
          all(type(save[k]) is int and save[k]==expected for k,expected in
              ((1,snapshot.SCHEMA),(3,1940),(27,0),(34,1))) and
          type(save[5]) is list and save[5]==[turn] and type(save[5][0]) is int,
          "Different opening or arrival controls")
    people = snapshot.index(save[6],60,"power")
    for name,p in people.items():
        check(p[2] is (name=="germany") and p[4] is (name in MAJORS),"Unexpected human or major")
    check(set(MAJORS)<=people.keys(),"Incomplete major roster")
    for name in MAJORS:
        p = people[name]
        check(p[3] is (name!="germany") and p[50] is False,"Inactive or reassigned major")
        number(p[7],"major cash",-finance.MAX_FLOAT,finance.MAX_FLOAT)
        check(single(p[7])==p[7],"Expected exact binary32 cash")
        number(p[48],"AI replacement turn",-(2**31),2**31-1,True)
    return {name:people[name] for name in MAJORS}


def _clock(samples,rows,order,postings):
    check(type(rows) is list and rows and all(type(r) is dict for r in rows),"Missing turn clock")
    issues = set()
    nodes = turn_profile.tree(rows,issues)
    turns = [r for r in nodes if r["kind"]=="Turn"]
    check(not issues and turn_profile.series(turns) and all(r["parent"]==0 for r in turns),
          "Incomplete clock or nested Turn")
    # The validated finance stack pairs every Turn and forbids nested turns.
    # IDs belong to their own observer and need not agree across instruments.
    states = [r["state"] for r in samples if r["kind"]=="Turn"]
    check(states==[state for r in turns for state in (r["state"],r["next"])],
          "Different Turn sequence")
    saves = [r for r in nodes if r["kind"]=="Save"]
    check(len(saves)==1 and saves[0]["parent"]==turns[-1]["id"]
          and saves[0]["state"]==saves[0]["result"]==saves[0]["next"]==-1,
          "Missing or misplaced terminal Save")

    if not any(r["kind"] in REFERENCES for r in nodes):
        return None
    step, = (r for r in turns if r["state"]==3)
    markers = [r for r in nodes if r["root"]==step["root"] and r["kind"] in REFERENCES]
    # tree() maps any unknown label to None. Check the unowned literal
    # independently so it cannot be forged by an unrecognized country.
    owners = {r["id"]:r["nation"] for r in rows}
    expected = [(kind,"-" if kind=="Cache" else name) for name in order for kind in REFERENCES]
    check([(r["kind"],owners[r["id"]]) for r in markers]==expected and
          all(r["parent"]==step["id"] and r["state"]==r["result"]==r["next"]==-1
              for r in markers),"Incomplete or inconsistent player-step references")
    # Q-series flags in these three rows are counts of finance samples
    # completed on the owner thread at marker entry. Tied counts are valid.
    # The three direct calls cannot begin halfway through a financial
    # calculation. Reconstruct the sampled call stack at each cut.
    positions=set()
    stack=[]
    for sample in samples:
        if sample["edge"]=="in":
            stack.append((sample["kind"],sample["state"]))
        else:
            stack.pop()
        if len(stack)==1 and stack[0]==("Turn",3):
            positions.add(sample["seq"])
    end=next(r["seq"] for r in samples if r["kind"]=="Turn" and r["edge"]=="out" and r["state"]==4)
    for i,p in enumerate(postings):
        early=p["anchors"]["late_growth"]+1
        late=postings[i+1]["observed"]["seq"] if i+1<len(postings) else end
        cache,advance,tech=(m["flags"] for m in markers[i*3:i*3+3])
        check(early<=cache<=advance<=tech<late and {cache,advance,tech}<=positions,
              "Payment and clock reference positions disagree")
        # No other payment-shaped sibling belongs between the late growth
        # witness and this player's cache marker on the pinned path.
        check(not any(r["edge"]=="in" and r["seq"]-1 in positions and
                      r["kind"] in ("Income","Growth","Desired")
                      for r in samples[early:cache]),"Ambiguous direct quote before cache")
    return len(order)


def _boundaries(samples,opening,arrival):
    # Slot 48 is Player.Store.AiChangedTurn in schema 53. A transition may
    # occur before or after a bracket. Neither instant can be assumed.
    changed = {name:p[48] for name,p in opening.items()}
    posting=False
    for row in samples:
        if row["kind"]=="Turn":
            posting=row["edge"]=="in" and row["state"]==3
        elif row["kind"]!="Save":
            check(posting,"Financial quotation outside the registered player step")
        actor = row["actor"]
        check(actor<=len(MAJORS),"Unregistered actor")
        if actor:
            name = MAJORS[actor-1]
            marker = row["changed"]
            check(marker in (changed[name],arrival[name][48]),"Inconsistent replacement marker")
            changed[name] = marker
    def bits(p):
        return finance.I32.unpack(finance.F32.pack(p[7]))[0]
    first,last = bits(opening["germany"]),bits(arrival["germany"])
    check(samples[0]["human"]==first and samples[-1]["human"]==last and
          all(r["human"]==last for r in samples if r["kind"]=="Save"),
          "Saved treasury disagrees with observed boundaries")


def _posting(p,name,opening,arrival):
    # The saved difference may include movements outside this interval.
    # Do not label residuals as transfers or require exact AI reconciliation.
    before,after = opening[7],arrival[7]
    pre = Fraction(p["observed"]["before"])-Fraction(before)
    post = Fraction(after)-Fraction(p["after"])
    def quote(q):
        return None if q is None else {k:v for k,v in q.items() if k!="seq"}
    return dict(country=name,observed=quote(p["observed"]),second=quote(p["second"]),
                saved_opening=before,saved_arrival=after,pre_change=float(pre),
                post_change=float(post),unexplained_change=float(pre+post),
                changed_opening=opening[48],changed_arrival=arrival[48],
                **{k:v for k,v in p.items() if k not in ("actor","observed","second","anchors")})


def assess(document,rows,first,last):
    """Match the finance subdocument to an admitted clock and two decoded positions."""
    result = finance.reduce(document)
    check(document["meta"]["answers"] is False,"Answers not observed in this experiment")
    samples = document["rows"]
    opening,arrival = _roster(first,0),_roster(last,1)
    _boundaries(samples,opening,arrival)
    postings = sorted(result["postings"],key=lambda p:p["observed"]["seq"])
    order = [MAJORS[p["actor"]-1] for p in postings]
    references = _clock(samples,rows,order,postings)
    result["coverage"].update(turn_pairs=len([r for r in rows if r["kind"]=="Turn"]),
                              nested_saves=1,reference_triplets=references,linked_triplets=references,
                              independent_order_match=True if references is not None else None,
                              german_cash_bits_match=True,quote_scope="turn_step_3_only")
    result["postings"] = [_posting(p,name,opening[name],arrival[name])
                          for p,name in zip(postings,order,strict=True)]
    result["save"] = {k:result["save"][k] for k in ("before","after")}
    result["movements"] = [{k:v for k,v in move.items() if k not in ("first_seq","last_seq")}
                           for move in result["movements"]]
    # Boundary comparison does not establish payment identity or the
    # provenance of the archive. Preserve the reducer's exclusions.
    result["unavailable"]["payment_identity"] = None
    return result
