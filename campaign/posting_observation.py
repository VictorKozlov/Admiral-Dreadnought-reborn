"""ECO-15. Reduce an ordered passive, private finance sidecar, offline.

    python -B -m campaign.posting_observation observation.json

The caller independently verifies the observer, session, opening and arrival.
No field in this document establishes archive provenance or stock evidence.
"""
from argparse import ArgumentParser
from dataclasses import dataclass, field
from fractions import Fraction
import json
from math import isfinite
from pathlib import Path
from struct import Struct

from .config import check, read
from .evidence import BUILD
from .fleet import single
from .posting_trace import GUARDS


SPLIT = "instrumented-finance-only"
HEADER = set("schema build split from_turn to_turn count dropped errors off_thread depth complete answers".split())
COLUMNS = set("seq id parent kind edge state actor ai changed turn cash human value".split())
FLAGS = {"pct","transfer","friend"}
RESULTS = {"Income","Growth","Desired","Budget","Expenses","Maintenance"}
KINDS = RESULTS | {"Turn","Save","Answer","Unrest"}
I32,F32 = Struct("<i"),Struct("<f")
MAX_FLOAT = float.fromhex("0x1.fffffep127")


def _integer(x, minimum=-(2**31), maximum=2**31-1):
    return type(x) is int and minimum<=x<=maximum


def _float(bits):
    check(_integer(bits), "Expected signed binary32 bits")
    value = F32.unpack(I32.pack(bits))[0]
    check(isfinite(value), "Nonfinite sample")
    return value


def _rounded(value):
    try:
        result = single(value)
    except OverflowError as exc:
        raise ValueError("Overflow in financial arithmetic") from exc
    check(isfinite(result), "Nonfinite calculation")
    return result


def _same(a,b):
    return F32.pack(a)==F32.pack(b)


def _difference(after,before):
    return Fraction(after)-Fraction(before)


def _header(meta,rows):
    check(type(meta) is dict and set(meta)==HEADER and type(rows) is list and 0<len(rows)<=131072, "Incomplete sidecar")
    expected = dict(schema=1,build=BUILD,from_turn=0,to_turn=1,count=len(rows),
                    dropped=0,errors=0,off_thread=0,depth=0)
    check(all(_integer(meta[k]) and meta[k]==v for k,v in expected.items())
          and meta["split"]==SPLIT and meta["complete"] is True and type(meta["answers"]) is bool,
          "Wrong cohort or interrupted capture")


def _sample(raw,seq,answers):
    check(type(raw) is dict and type(raw.get("kind")) is str and raw["kind"] in KINDS,"Unknown scope")
    kind = raw["kind"]
    check(set(raw)==(COLUMNS | FLAGS if kind=="Answer" else COLUMNS),"Unexpected sample columns")
    check(answers or kind not in ("Answer","Unrest"),"Undeclared answer observation")
    check(all(_integer(raw[k]) for k in ("seq","id","parent","state","actor","ai","changed","turn"))
          and raw["seq"]==seq and raw["edge"] in ("in","out") and raw["turn"] in (0,1)
          and 0<=raw["actor"]<=10 and (kind=="Turn" or raw["state"]==-1), "Invalid sample identity")
    row = dict(raw,human=_float(raw["human"]))
    if kind in ("Turn","Save"):
        check(row["actor"]==0,"Unexpected envelope actor")
    if kind=="Turn":
        check(-1<=row["state"]<=24,"Unsupported NextTurn state")
    if not row["actor"]:
        check(row["cash"] is None and row["ai"]==row["changed"]==-1,"Ambiguous actor fallback")
    else:
        check(row["ai"] in (0,1),"Unknown AI flag")
        if row["actor"]==1:
            check(row["ai"]==0 and row["cash"]==raw["human"],"Changed human identity or balance")
        elif row["actor"]<=10:
            check(row["ai"]==1,"Changed major identity")
        row["cash"] = _float(raw["cash"])
    if row["edge"]=="out" and kind in RESULTS:
        row["value"] = _float(raw["value"])
    elif row["edge"]=="in" and kind=="Desired":
        check(_integer(row["value"]),"Missing desired-growth year")
    else:
        check(row["value"] is None,"Unexpected method value")
    if kind=="Answer":
        row["pct"] = _float(raw["pct"])
        check(all(_integer(row[k],0,1) for k in ("transfer","friend")),"Bad answer flags")
    return row


@dataclass
class _Call:
    start: dict
    end: dict | None = None
    children: list = field(default_factory=list)

    @property
    def kind(self):
        return self.start["kind"]

    @property
    def actor(self):
        return self.start["actor"]


def _parse(meta,rows):
    _header(meta,rows)
    samples,calls,stack,turns = [],[],[],[]
    state = turn = 0
    for seq,raw in enumerate(rows,1):
        row = _sample(raw,seq,meta["answers"])
        check(row["turn"]>=turn,"Turn index regressed")
        turn = row["turn"]
        samples.append(row)
        if row["edge"]=="in":
            check(row["id"]==len(calls)+1 and row["parent"]==(stack[-1].start["id"] if stack else 0),
                  "Missing, duplicated or misparented call")
            call = _Call(row)
            if call.kind=="Turn":
                check(not stack and state>=0 and row["state"]==state and (state>0 or not turns),
                      "Invalid Turn resumption")
                turns.append(call)
            else:
                check(turns and state>=0,"Sample outside the turn")
            if stack:
                stack[-1].children.append(call)
            calls.append(call)
            stack.append(call)
        else:
            check(stack,"Unpaired exit")
            call = stack.pop()
            start = call.start
            check(all(start[k]==row[k] for k in ("id","parent","kind","actor","ai","changed")),
                  "Mismatched call exit or changed flags")
            if call.kind=="Turn":
                state = row["state"]
                check(state==-1 or state>0,"Invalid Turn exit")
            else:
                check(start["turn"]==turn,"Index changed inside method")
            if call.kind=="Answer":
                check(all(start[k]==row[k] for k in FLAGS),"Changed answer flags")
            call.end = row
    check(not stack and state==-1 and turn==1 and samples[0]["turn"]==0,
          "Missing first or terminal boundary")
    steps = [c for c in turns if c.start["state"]==3]
    check(len(steps)==1 and steps[0].end["state"]==4 and steps[0].start["turn"]==1,
          "Missing or repeated 3 to 4 step")
    return samples,calls,turns,steps[0]


def _credit(call,samples):
    """Distinguish the outer Budget from the Budget evaluated by Expenses."""
    start,end = call.start,call.end
    check([c.kind for c in call.children]==["Budget","Expenses"],"Missing or reordered Income children")
    budget,expenses = call.children
    check([c.kind for c in expenses.children if c.kind!="Growth"]==["Budget","Maintenance"],
          "Missing or reordered expense children")
    second,maintenance = [c for c in expenses.children if c.kind!="Growth"]
    observed = samples[start["seq"]-1:end["seq"]]
    check(all(all(r[k]==start[k] for k in ("actor","ai","changed","turn","cash","human"))
              for r in observed),"Changed identity, cash or flags during Income")
    check(sum(r["edge"]=="in" and r["kind"]!="Growth" for r in observed)==5,
          "Unexpected payment subtree")
    b,e,i = (c.end["value"] for c in (budget,expenses,call))
    check(_same(_rounded(b-e),i),"Income differs from the rounded allocation less expenses")
    return dict(seq=start["seq"],before=start["cash"],income=i,budget=b,expenses=e,
                nested_budget=second.end["value"],maintenance=maintenance.end["value"],
                subtraction_rounding=float(Fraction(i)-_difference(b,e)))


def _payment(group,samples):
    """An uninterrupted sequence of sibling calls in the confirmed player step."""
    first = group[0]
    actor = first.actor
    ai,changed = first.start["ai"],first.start["changed"]
    check(1<=actor<=10 and all(c.actor==actor and c.start["ai"]==ai and
          c.start["changed"]==changed for c in group),"Unresolved payment identity")
    replacement = bool(ai and changed!=0 and first.start["turn"]-changed<=1)
    expected = ["Income"]*(1+replacement)+["Growth","Desired","Growth"]
    check([c.kind for c in group]==expected,"Missing, repeated or misplaced posting anchor")
    growth,desired,late = group[-3:]
    check(desired.start["value"]==0 and not growth.children and not late.children
          and all(c.kind=="Growth" for c in desired.children),
          "Wrong growth marker or nested witness")
    payment = _credit(first,samples)
    bonus = second = None
    after = growth.start["cash"]
    ordinary = group[1].start["cash"]
    before,i = payment["before"],payment["income"]
    check(_same(_rounded(before+i),ordinary),"First post-credit witness differs from addition")
    if replacement:
        second = _credit(group[1],samples)
        bonus = min(MAX_FLOAT,max(0.,4*second["income"]))
        check(_same(_rounded(ordinary+bonus),after),"Changed replacement branch")
    check(growth.end["cash"]==after==desired.start["cash"],"Cash changed before desired growth")
    for r in samples[growth.start["seq"]-1:late.end["seq"]]:
        check((r["kind"] in ("Growth","Desired") and
               all(r[k]==growth.start[k] for k in ("actor","ai","changed","turn")) and
               _same(r["cash"],after) and _same(r["human"],growth.start["human"])),
              "Changed actor, balance or flags inside growth witnesses")
    check(desired.end["cash"]==after==late.start["cash"]==late.end["cash"],
          "Different late growth balance")
    if actor!=1:
        check(all(r["human"]==first.start["human"] for r in samples[first.start["seq"]-1:late.end["seq"]]),
              "Human cash moved during another posting")
    movement = _difference(ordinary,before)
    return dict(actor=actor,ai=bool(ai),changed=changed,observed=payment,second=second,
                anchors=dict(ordinary=group[1].start["seq"],growth=growth.start["seq"],
                             desired=desired.start["seq"],late_growth=late.start["seq"]),
                desired_entry_cash=desired.start["cash"],late_growth_entry_cash=late.start["cash"],
                ordinary_after=ordinary,ordinary_change=float(movement),
                ordinary_rounding=float(movement-Fraction(i)),after=after,
                inferred_replacement=bonus,replacement_change=float(_difference(after,ordinary)),
                replacement_rounding=None if bonus is None else float(_difference(after,ordinary)-Fraction(bonus)),
                observed_store=None)


def _players(step,samples):
    children = step.children
    anchors = [(i,c) for i,c in enumerate(children) if c.kind=="Desired"]
    check(sorted(c.actor for _,c in anchors)==list(range(1,11)),"Missing or ambiguous major player")
    postings = []
    seen = set()
    left = 0
    for i,desired in anchors:
        s = desired.start
        bonus = s["ai"] and s["changed"]!=0 and s["turn"]-s["changed"]<=1
        j = i-2-int(bonus)
        check(j>=left and i+1<len(children),"Incomplete posting anchors")
        # Once a payment has finished, further AI or UI quotations may occur.
        # A second potential first payment before its own marker is ambiguous.
        check(all(c.actor in seen or c.kind not in ("Income","Growth")
                  for c in children[left:j]),"Unmatched opening payment call")
        postings.append(_payment(children[j:i+2],samples))
        seen.add(desired.actor)
        left = i+2
    return postings


def _answer(call,samples):
    """Observe a payment-sized bracket only. Dictionary success is unobserved."""
    actor = call.actor
    check(2<=actor<=10 and call.start["turn"]==1 and call.start["ai"]==1,
          "Unknown or unapproved decision actor")
    priced = [v for v in call.children if v.kind=="Budget"]
    unrest = [v for v in call.children if v.kind=="Unrest"]
    check(len(priced)==len(unrest)==1 and priced[0].actor==unrest[0].actor==actor,
          "Unrecognized answer pricing")
    first,last = priced[0].end,unrest[0].start
    check(last["seq"]==first["seq"]+1 and first["changed"]==last["changed"]==call.start["changed"]
          and all(r["kind"]!="Answer" for r in samples[call.start["seq"]:call.end["seq"]-1]),
          "Ambiguous answer interval")
    pct,b = call.start["pct"],first["value"]
    amount = _rounded(_rounded(b*pct)/100)
    check(_rounded(first["cash"]+amount)==last["cash"],"Unresolved actor payment")
    transfer = bool(call.start["transfer"])
    h0,h1 = first["human"],last["human"]
    none,other = h0==h1, transfer and _rounded(h0-amount)==h1
    check(none or other,"Unexpected human movement during answer")
    return dict(actor=actor,first_seq=first["seq"],last_seq=last["seq"],transfer=transfer,
                friend=bool(call.start["friend"]),pct=pct,budget=b,inferred_amount=amount,
                actor_before=first["cash"],actor_after=last["cash"],
                actor_rounding=float(_difference(last["cash"],first["cash"])-Fraction(amount)),
                human_before=h0,human_after=h1,human_change=float(_difference(h1,h0)),
                zero_human_movement_compatible=none,opposite_amount_compatible=other,
                lookup_succeeded=None,observed_counterparty=None)


def analyze(meta,rows):
    samples,calls,turns,step = _parse(meta,rows)
    saves = [c for c in calls if c.kind=="Save"]
    check(turns[0].end["state"]==1 and turns[-1].start["state"]==24 and len(saves)==1 and
          saves[0].start["parent"]==turns[-1].start["id"] and saves[0].start["turn"]==1,
          "Missing first continuation or final save")
    save, = saves
    postings = _players(step,samples)
    human, = [r for r in postings if r["actor"]==1]
    events = [_answer(c,samples) for c in calls if c.kind=="Answer"]
    # Charge only adjacent differences. The containing scopes and the Save
    # bracket may report the same movement and cannot be added to the total.
    events_at = {a["last_seq"] for a in events}
    post = human["anchors"]["ordinary"]
    first,last = samples[0]["human"],samples[-1]["human"]
    before,after = human["observed"]["before"],human["ordinary_after"]
    moves = []
    total = _difference(last,first)
    ordinary = _difference(after,before)
    pre,tail = _difference(before,first),_difference(last,after)
    check(total==pre+ordinary+tail,"Unbalanced treasury")
    seen = Fraction(0)
    for a,b in zip(samples,samples[1:]):
        if a["human"]==b["human"] and b["seq"]!=post:
            continue
        change = _difference(b["human"],a["human"])
        if b["seq"]==post:
            check(a["kind"]=="Income" and a["edge"]=="out" and a["actor"]==1 and
                  a["human"]==before and b["human"]==after,"Ambiguous human store")
            cause = "ordinary_bracket"
        elif b["seq"] in events_at:
            cause = "answer_bracket"
        else:
            cause = "unassigned"
        moves.append(dict(first_seq=a["seq"],last_seq=b["seq"],first_kind=a["kind"],last_kind=b["kind"],
                          first_edge=a["edge"],last_edge=b["edge"],before=a["human"],after=b["human"],
                          change=float(change),interval=cause))
        seen += change
    check(total==seen,"Unreconciled chronological differences")
    return dict(schema=1,build=BUILD,split=SPLIT,timing_acceptance_eligible=False,**GUARDS,
                coverage=dict(samples=len(samples),calls=len(calls),turn_steps=len(turns),majors=len(postings),
                              answers_enabled=meta["answers"],unbound_calls=sum(
                                  c.kind not in ("Turn","Save") and not 1<=c.actor<=10 for c in calls)),
                human=dict(first=first,last=last,before=before,after=after,
                           signed_return=human["observed"]["income"],ordinary_change=float(ordinary),
                           rounding=human["ordinary_rounding"],total_change=float(total),
                           pre_change=float(pre),post_change=float(tail),unexplained_change=float(pre+tail)),
                save=dict(first_seq=save.start["seq"],last_seq=save.end["seq"],
                          before=save.start["human"],after=save.end["human"]),
                postings=postings,answers=events if meta["answers"] else None,movements=moves,
                unavailable=dict(verified_opening=None,verified_arrival=None,observed_stores=None,
                                  independent_write_register=None,gross_transfers=None,
                                  individual_hull_charges=None,expiry_indices=None))


def reduce(document):
    check(type(document) is dict and set(document)=={"meta","rows"},"Expected a finance sidecar")
    return analyze(document["meta"],document["rows"])


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("sidecar",type=Path)
    args = parser.parse_args()
    try:
        print(json.dumps(reduce(read(args.sidecar)),indent=2,allow_nan=False))
    except (ValueError,ArithmeticError,OSError) as exc:
        parser.error(str(exc))


if __name__=="__main__":
    main()
