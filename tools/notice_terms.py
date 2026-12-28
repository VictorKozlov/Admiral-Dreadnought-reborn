"""ECO-03. Test positive matches in seven independently registered stock windows.

Read only. Never export a report, ship name, user identifier or unrecognized
value. This is a coverage check. A player's ledger cannot be derived from text.
"""
from argparse import ArgumentParser
from collections import Counter, defaultdict
import csv
from hashlib import sha256
import io
import json
from pathlib import Path
import re

from campaign import evidence, installed, snapshot
from campaign.config import check
from . import italy_accounts as ia, posting_sites as ps, report_windows as rw

# Pinned English file. Supply the private archive receipt separately.
ENGLISH = "84cfc2baf71b7aeea7f5037eee7031b61be1f12795f7baf82aee0845194518c5"
# The notification templates represented in this archive. Never fit an
# arbitrary UI popup or treat an unsupported record as zero transfers.
TEMPLATES = {
    "laid_down": "0laiddownnewship1of2",
    "completed": "0finishedConstructionOf1",
    "discarded_design": "0discardedDesignsOf1",
    "technology": "0discoveredtechnologySn1",
    "commissioned": "0completedCommissioningOf1",
    "design": "0reatedplansofnewdesign1",
    "provocation": "ChiefAdmiral0of1provokedDirectly2",
    "diplomacy": "ChiefAdmiral0sEffortsOf1to2",
    "order": "0sold1ships2to3estimate4months",
    "answer": "0hadthefollowingevent1andresponded2",
}
ROLES = {"ENEMY", "FRIEND", "MINOR"}
MODIFIERS = {"FRIEND_MONEY","ENEMY_MONEY","FRIEND_WEALTH","FRIEND_BUDGET"}
TAGS = ROLES | MODIFIERS | {"ENEMIES","FRIENDS","WAR"}
COLOR = re.compile(r"<color=#[a-fA-F0-9]{6}>|</color>")
SLOT = re.compile(r"\{([0-9]+)\}")
MARK = re.compile(r"\[([A-Z_0-9]+)\]")


def plain(text):
    check(type(text) is str and 0<len(text)<=4096, "Unsupported text length")
    depth = 0
    for tag in COLOR.finditer(text):
        depth += -1 if tag.group()=="</color>" else 1
        check(0<=depth<=8, "Unbalanced presentation markup")
    result = COLOR.sub("",text)
    check(not depth and result and not re.search(r"[<>\x00\r\n]", result), "Unknown presentation markup")
    return result


def template(value):
    """Compile only fixed installed templates with monotonically numbered slots."""
    v = plain(value)
    n = [int(x) for x in SLOT.findall(v)]
    check(1<=len(n)<=5 and n==list(range(len(n))), "Changed report signature")
    parts = re.split(r"\{\d+\}",v)
    check(all(parts[1:-1]) and all("{" not in x and "}" not in x for x in parts),
          "Ambiguous report layout")
    return re.compile("(.+?)".join(re.escape(x) for x in parts))


def _expression(value):
    """One question or answer. Nonprinting effect markers are stripped, not names."""
    tokens = MARK.findall(value)
    check(set(tokens)<=TAGS and len(tokens)<=8, "Unrecognized event token")
    def remove(m):
        return "" if m[1] in MODIFIERS else m[0]
    body = MARK.sub(remove,value)
    parts = re.split(r"\[[A-Z_0-9]+\]", body)
    # Some other events have adjacent plural markers. Accept their shape
    # only for candidate detection. A match with a plural is rejected below.
    roles = MARK.findall(body)
    check(len(parts)<=5 and all(x or {roles[i],roles[i+1]}=={"FRIENDS","ENEMIES"}
                                for i,x in enumerate(parts[1:-1])), "Ambiguous roles")
    return re.compile("(.{1,200}?)".join(re.escape(x) for x in parts)),MARK.findall(body),tokens


def _catalog(players,events,language):
    aliases = defaultdict(set)
    for p in players:
        if len(p)>2 and p[0] and not p[0].startswith("#"):
            for label in [p[2],*p[30:34]]:
                if label:
                    aliases[label].add(p[0])
    questions,answers = {},defaultdict(dict)
    for row in events:
        if len(row)<13 or row[3] not in ("event","answer"):
            continue
        code = row[0]
        check(row[12] in language, "Missing event text")
        if row[3]=="event":
            check(code.isdecimal() and code not in questions, "Ambiguous event")
            questions[code] = _expression(language[row[12]])
        else:
            check(re.fullmatch(r"[0-9]+_[a-z]+",code), "Unsupported answer id")
            parent = code.split("_")[0]
            check(code not in answers[parent], "Ambiguous answer")
            answers[parent][code] = (_expression(language[row[12]]),
                                      float(row[6] or 0),float(row[7] or 0),float(row[10] or 0))
    check(set(answers)<=set(questions), "Unpaired answers")
    messages = {k:template(language["$Ui_World_"+key]) for k,key in TEMPLATES.items()}
    return dict(aliases=dict(aliases),questions=questions,answers=dict(answers),messages=messages)


def catalog(game):
    data = Path(game)/"Ultimate Admiral Dreadnoughts_Data"
    file = (data/"StreamingAssets"/"Languages"/"English.lng").read_bytes()
    check(sha256(file).hexdigest()==ENGLISH, "Different English language file")
    raw = {}
    for key,n,src in ps.text_assets(data/"resources.assets",re.compile(r"^(events|players)$")):
        payload = src.read(n)
        pin = installed.HASHES["players"] if key=="players" else ps.ASSETS["events"]
        check(key not in raw and sha256(payload).hexdigest()==pin, "Changed event or nation table")
        raw[key] = list(csv.reader(io.StringIO(payload.decode("utf-8-sig"))))
    check(set(raw)=={"events","players"}, "Incomplete tables")
    keys = {"$Ui_World_"+x for x in TEMPLATES.values()}
    keys.update(row[12] for row in raw["events"] if len(row)>12 and row[3] in ("event","answer"))
    language = {}
    for row in file.decode("utf-8-sig").splitlines():
        key,sep,text = row.partition(";")
        if key in keys:
            check(sep and key not in language, "Duplicate message key")
            language[key] = text
    check(language.keys()==keys, "Incomplete language table")
    book = _catalog(raw["players"],raw["events"],language)
    check(len(book["questions"])==98 and sum(map(len,book["answers"].values()))==265,
          "Event table scope changed")
    return book


def nation(book,value):
    possible = book["aliases"].get(value,())
    check(len(possible)==1, "Unknown or ambiguous country")
    return next(iter(possible))


def match_answer(book,actor,text,answer):
    matches = []
    for key,(pattern,roles,_) in book["questions"].items():
        q = pattern.fullmatch(text)
        if not q:
            continue
        for code,((response,other,markers),money,budget,prestige) in book["answers"].get(key,{}).items():
            a = response.fullmatch(answer)
            if not a:
                continue
            people = {}
            for role,value in zip(roles+other,q.groups()+a.groups()):
                check(role in ROLES, "Unsupported plural or unbound reference")
                who = nation(book,value)
                check(who!=actor and people.setdefault(role,who)==who, "Inconsistent participant")
            check(len(set(people.values()))==len(people),"Conflicting participant roles")
            direction = [x.split("_")[0] for x in markers if x.endswith("_MONEY")]
            check(not direction or len(direction)==1 and direction[0] in people,
                  "No unambiguous rendered money role")
            friend = people.get(direction[0]) if direction else None
            matches.append(dict(actor=actor,event=key,answer=code,actor_percent=money,
                                budget_points=budget,prestige=prestige,named_roles=people,
                                rendered_money_role=friend,posted_amount=None))
    check(len(matches)==1, "Unknown or ambiguous question and answer")
    return matches[0]


def parse(book,tag,line):
    text = plain(line)
    found = [(kind,m.groups()) for kind,pattern in book["messages"].items()
             if (m:=pattern.fullmatch(text))]
    check(len(found)==1, "Unclassified or ambiguous report")
    kind,parts = found[0]
    later = kind in ("provocation","diplomacy")
    check(nation(book,parts[int(later)])==tag, "Tag differs from named actor")
    if later:
        check(nation(book,parts[2])!=tag,"Invalid diplomatic parties")
    if kind=="answer":
        return kind,match_answer(book,tag,parts[1],parts[2])
    if kind=="order":
        buyer = nation(book,parts[3])
        check(tag!=buyer and all(re.fullmatch(r"[1-9]\d{0,3}",parts[i]) for i in (1,4)),
              "Unsupported order or estimate")
        return kind,dict(seller=tag,buyer=buyer,count=int(parts[1]),months=int(parts[4]),
                         receipt=None,identity_matched=False)
    return kind,None


def reconcile(orders,previous,units):
    """Compare newly flagged builds by actor and buyer only, never infer identity."""
    jobs = Counter((owner,buyer) for k,(owner,buyer,status,sub) in units.items()
                   if k not in previous and buyer is not None and status=="Building" and not sub)
    requested = Counter()
    for order in orders:
        requested[order["seller"],order["buyer"]] += order["count"]
    return dict(notices=sum(requested.values()),new_jobs=sum(jobs.values()),
                matched_counts=bool(requested) and requested==jobs)


def contrast(old,current,notices):
    """Compare two stored fields with visible answer terms, with no causal attribution."""
    check(old.keys()==current.keys() and len(current)==10,"Changed major roster")
    fields = ("budget_points","prestige")
    out = []
    check(all(row["actor"] in current for row in notices),"Unrecognized responding nation")
    for key in sorted(current):
        by = [row for row in notices if row["actor"]==key]
        seen = [sum(row[k] for row in by) for k in fields]
        delta = [new-prev for prev,new in zip(old[key],current[key])]
        out.append(dict(actor=key,answers=[row["answer"] for row in by],
                        budget_change=delta[0],listed_budget=seen[0],prestige_change=delta[1],
                        listed_prestige=seen[1],difference=delta!=seen))
    return out


def audit(book,record,coverage):
    arms = {}
    kinds,italy = Counter(),Counter()
    for difficulty in ia.PAGES:
        rows = []
        old = prior = None
        for i,s,_ in record.sequence(difficulty):
            ref = coverage["arms"][difficulty][i]
            info,(_,window),units = rw.boundary(s,difficulty,i)
            check(all(ref[k]==v for k,v in info.items()) and info["marker"],"Changed report boundary")
            events,orders,tally = [],[],Counter()
            for _,who,line in window:
                tag = snapshot.text_id(who)
                kind,details = parse(book,tag,line.decode("utf8"))
                kinds[kind]+=1
                tally[kind]+=1
                if tag==rw.HUMAN:
                    italy[kind]+=1
                if kind=="answer":
                    events.append(details)
                elif kind=="order":
                    orders.append(details)
            pending = []
            for item in s[18]:
                code = item[1].decode("ascii")
                check(code in book["questions"],"Unexpected pending event")
                pending.append(dict(event=code,actor=snapshot.text_id(item[2])))
            jobs = None if old is None else reconcile(orders,old,units)
            if jobs is not None:
                check(not (orders or jobs["new_jobs"]) or jobs["matched_counts"],"Review order discrepancy")
            people = snapshot.index(s[6],60,"player")
            state = {k:(v[6],v[8]) for k,v in people.items() if v[4] is True}
            changes = None if prior is None else contrast(prior,state,events)
            prior = state
            rows.append(dict(date=info["month"],counts=dict(tally),answers=events,orders=orders,
                             stored_comparison=changes,
                             new_foreign_work=jobs,pending=pending))
            old=units
        arms[difficulty] = rows
    check(sum(kinds.values())==224 and sum(italy.values())==8, "Changed coverage")
    return dict(schema=1,build=evidence.BUILD,split=coverage["split"],arms=arms,
                counts=dict(kinds),italian=dict(italy),question_count=len(book["questions"]),
                answer_count=sum(map(len,book["answers"].values())),
                complete_register=False,proven_receipts=None,italian_ledger_accepted=False,holdout=False)


def verify(root,witness,game):
    record = ia.Record(root,witness)
    coverage = rw.verify(root,witness,game)
    check(record.pins==ia.Record(root,witness).pins, "Changed registered study")
    result = audit(catalog(game),record,coverage)
    check(record.pins==ia.Record(root,witness).pins, "Changed study during review")
    return result


def main():
    parser = ArgumentParser(description=__doc__)
    for name in ("root","witness","game"):
        parser.add_argument("--"+name,required=True)
    args = parser.parse_args()
    try:
        print(json.dumps(verify(**vars(args)),sort_keys=True,allow_nan=False,indent=2))
    except (OSError,ValueError,KeyError,IndexError,TypeError,ArithmeticError):
        parser.error("Could not verify the registered stock notification windows.")


if __name__=="__main__":
    main()
