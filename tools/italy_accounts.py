"""Detached verification for the Italian accounts, build 20510515.

These two stock campaigns are calibration evidence. No save writer.
Only the signed-off study layout is understood. Never enumerate other campaigns.
"""
from collections import Counter
from datetime import datetime
from hashlib import sha256
import json
from pathlib import Path

from campaign import conscription, evidence, income_calibration as income, installed, snapshot
from campaign.config import check
from . import playtest, save_summary


PAGES = {
    "hard": (("opening",), ("arrival", "neutral", "dip"), ("postchoice", "hold"),
             ("arrival", "recover"), ("arrival",)),
    "normal": (("opening",), ("arrival",))
}
FAMILIES = {key:"it1920"+key[0] for key in PAGES}

STATE = ("active", "building", "repair", "refit", "work", "limit", "maxYard", "prestige", "unrest")
# Fleet screen crew per ready Italian surface design on the Normal opening.
# Use recorded base tons only to distinguish the seven disjoint designs.
NORMAL_CREW = {1876:149,1920.524169921875:220,8451:675,9559:648,10000:656,12000:944,31332:1541}

RECORD = "observations-480.json"


def date(i):
    return f"1920-{i+1:02}"


def base(i):
    return "opening" if i == 0 else f"after-{i:03}"


def expected():
    keys = {"registration.json","closed-protection.json","opening-calibration.json","excluded-saves.txt",
            "sequence-interrupted.json","conditional-policy.json","march-choice-plan.json"}
    for d, months in PAGES.items():
        keys.add(d+"-exit.json")
        folder = FAMILIES[d]+"/"
        keys.update(folder+k for k in ("scenario.json","origin.json","income-opening.json"))
        for i, names in enumerate(months):
            keys.update(f"{d}-{i:03}-{name}.json" for name in names)
            keys.update((folder+base(i)+".bin",f"{d}-{base(i)}-boundary.json"))
    return keys


def checked(path, digest, maximum=2_000_000):
    playtest.location(path.parent)
    playtest.plain(path)
    with path.open("rb") as stream:
        data = stream.read(maximum+1)
    check(0 < len(data) <= maximum and sha256(data).hexdigest()==digest,
          "Private recording missing, oversized or changed")
    return data


class Record:
    """An externally pinned manifest over calibration positions and observations."""
    def __init__(self, root, witness):
        self.root = playtest.location(Path(root))
        record = json.loads(checked(self.root/RECORD, witness))
        check(record["version"]==1 and record["split"]=="retrospective-calibration" and
              record["build"]==evidence.BUILD and set(record["pins"])==expected(),
              "Expected the complete two-family study")
        self.pins = record["pins"]
        for name in self.pins:
            self.payload(name)
        closure = self.read("closed-protection.json")
        check(closure["build"]==evidence.BUILD and closure["installation_files"]==86 and
              closure["comparison"]==self.pins["opening-calibration.json"] and
              closure["registration"]==self.pins["registration.json"] and
              closure["exclusion"]==self.pins["excluded-saves.txt"] and
              all(closure["exits"][d]==self.pins[d+"-exit.json"] for d in FAMILIES),
              "Incomplete closure")
        denied = set(self.payload("excluded-saves.txt").decode("ascii").split())
        admitted = [v for k,v in self.pins.items() if k.endswith(".bin")]
        check(len(denied)==54 and len(set(admitted))==len(admitted)==7 and not denied.intersection(admitted),
              "Missing exclusion or reused position")

    def payload(self, name):
        return checked(self.root/name, self.pins[name], save_summary.LIMIT if name.endswith(".bin") else 2_000_000)

    def read(self, name):
        return json.loads(self.payload(name))

    def binary(self,d,i):
        return self.payload(FAMILIES[d]+"/"+base(i)+".bin")

    def sequence(self,d):
        last = None
        for i,names in enumerate(PAGES[d]):
            opening = f"{d}-{base(i)}-boundary.json"
            receipt = self.read(opening)
            pin = self.pins[FAMILIES[d]+"/"+base(i)+".bin"]
            check(receipt["build"]==evidence.BUILD and receipt["turn"]==i and
                  receipt["registration"]==self.pins["registration.json"] and
                  receipt["sha256"]==pin and receipt["difficulty"]==d,"Wrong arrival")
            start = datetime.fromisoformat(receipt["collected"])
            check(last is None or last < start, "Month overlap")
            pages = []
            last = start
            for tag in names:
                wrapper = self.read(f"{d}-{i:03}-{tag}.json")
                end = datetime.fromisoformat(wrapper["written"])
                reading = wrapper["data"]
                check(wrapper["boundary"]==self.pins[opening] and wrapper["sha256"]==pin and
                      wrapper["difficulty"]==d and wrapper["campaign"]==FAMILIES[d] and
                      wrapper["build"]==evidence.BUILD and last<end and
                      reading["when"]==date(i) and reading["nation"]=="italy" and
                      reading["kind"]==tag and reading["source"]=="direct UI transcription",
                      "Mismatched screen or ordering")
                pages.append(reading)
                last = end
            yield i, snapshot.unpack(self.binary(d,i)), pages


def screen(page):
    out = {k:page[k] for k in ("kind","monthly","cash","orders")}
    if "expenses" in page:
        out.update(pp=page["pp"],fee=page["expenses"]["fee"],direct=page["expenses"]["direct"],
                   total=page["expenses"]["total"])
    return out


def allies(raw, people, powers):
    seen = {}
    for entry in snapshot.items(raw[16],5,"minor alliance"):
        nation,other = map(snapshot.text_id,entry[1:3])
        check(other not in seen and other in people and nation in powers and other not in powers,
              "Unknown or duplicate partner")
        seen[other] = nation
    return sorted(k for k,n in seen.items() if n=="italy" and people[k][5])


def _hulls(raw, people, ports, previous):
    ships = snapshot.fleet(raw,people,ports)
    fleet = {k:s for k,s in ships.items() if s["owner"]=="italy" and s["status"]!="None"}
    check(all(not v["paused_build"] and not v["paused_repair"] for v in fleet.values()),
          "Changed work status")
    counts = Counter(v["status"] for v in fleet.values())
    check(counts.keys() <= {"Normal","Building","Commissioning"}, "Unexpected intervention")
    if previous:
        check(previous.keys()==fleet.keys(),"Changed hull roster")
        allowed = {("Building","Commissioning"), ("Commissioning","Normal")}
        for k,r in fleet.items():
            before = previous[k]
            pair = (before["status"],r["status"])
            check(before["kind"]==r["kind"] and (pair[0]==pair[1] or pair in allowed),
                  "Invalid transition")
    return fleet,counts


def _normal_crew(raw):
    return {label:sum(NORMAL_CREW[s[15]] for s in raw[13] if s[62]==b"italy" and s[66]==state)
            for state,label in ((1,"ready"),(11,"commissioning"))}


def _entry(d,i,raw,pages,tables,previous,held):
    first,last = pages[0],pages[-1]
    check(len(raw)==35 and raw[5]==[i] and raw[1]==53 and raw[3]==1920 and
          raw[27]==int(d=="hard") and raw[34]==1 and raw[26] is False and raw[24]==[],
          "Unexpected month, controls or blockade")
    income._controls(raw)
    income._peace(raw,"italy")
    terms = conscription.diplomacy(raw, "italy")
    check(terms["peace_rate"] == .015 and terms["high_tension_relations"] == 0 and
          terms["war_relations"] == 0 and terms["active_relations"] == 9,
          "Changed conscription branch")
    people = snapshot.index(raw[6],60,"power")
    p = people["italy"]
    check([n for n,s in people.items() if s[2]]==["italy"] and not p[3] and p[4],
          "Incorrect player")
    record = snapshot.navy(p)
    h = record["recorded"]
    governments = {n:snapshot.politics(s,tables,n in tables.powers) for n,s in people.items()}
    terms = governments["italy"]
    check(terms["system"]=="ConstitutionalMonarchy" and terms["party"]=="CentreParty" and
          terms["naval_gov"]==(1.75+1.07)/2 and h["budget_mod"]==-2 and record["army_fraction"]==1 and
          h["training"]==.25 and h["tech"]==.5 and not h["revolution"] and h["penalty"]==0 and
          h["loss_gdp"]==0 and record["shipyard"]["remaining"]==0,
          "Unexpected fiscal controls")
    regions,owners,ports = snapshot.areas(raw,tables,people,1920,governments)
    r = regions["italy"]
    keys = {k for k,n in owners.items() if n=="italy"}
    check((not held or keys==held) and len(keys)==14 and r["ports"]==20 and r["oil"]==0,
          "Territory, ports or oil changed")
    partners = allies(raw,people,tables.powers)
    check(partners == (["argentina"] if d=="hard" and i else []),"Changed partner set")
    queue = [[snapshot.text_id(e[1]),snapshot.text_id(e[2])] for e in snapshot.items(raw[18],8,"events")]
    check(queue==([["13","italy"],["5","italy"],["83","russia"]] if i==2 else []),
          "Unexpected event queue")
    roster,counts = _hulls(raw,people,ports,previous)
    check(counts["Building"]==last["building"] and counts["Normal"]==last["active"] and
          last["crew"]==p[32] and last["crewChange"]==47 and last["repair"]==last["refit"]==0 and
          last["training"]==25 and last["research"]==50 and last["politics"]["italy"]["cash"]==last["cash"],
          "Conflicting fiscal or fleet display")
    for page in pages:
        check(all(page[k]==last[k] for k in (*STATE,"cash")), "Intervening state change")
        if "expenses" in page:
            check(all(page[k]==last[k] for k in ("crew","budget","netState","capacity","training",
                                                "research","growth","annual","naval","politics")) and
                  all(v==last["expenses"][k] for k,v in page["expenses"].items() if k not in ("total","fee")),
                  "Only ordinary fee may move with the order")
    if d=="hard" and i==1:
        check(first["pending"]=="warship trade" and first["offer"]["advance"]==304439800
              and first["offer"]["tons"]==51784 and pages[1]["orders"]==["decline trade"]
              and pages[1]["pending"] is None and first["monthly"]==pages[1]["monthly"],
              "Unaccounted trade")
    if i==2:
        check(first["orders"]==["13b","5b"] and first["middle"]["cash"]==first["cash"] and
              first["middle"]["monthly"]==first["monthly"] and first["pending"] is None,
              "Changed responses")
    balances = {}
    for n,politics in last["politics"].items():
        if n=="russia" and i==2:
            continue  # the UI has already reflected the positive relief event
        if n in tables.powers:
            money = politics["cash"]
            check(abs(people[n][7]-money) <= .5*10**max(0,len(str(abs(money)))-7),
                  "Screen cash outside quoted precision")
            balances[n]=[money,int(people[n][7])]
    entry = {k:last[k] for k in (*STATE,"crew","crewChange","growth","annual","naval",
                                 "budget","netState","capacity","expenses")}
    entry.update(turn=i,policy=h["transport"],funds=int(h["cash"]),ratio=h["capacity"],
                 loss=h["loss_income"],growth_loss=h["loss_gdp"],raw=h["raw_growth"],
                 wealth=h["wealth"],stock=p[52],regional=r["province_growth"],
                 home=r["home_population"],population=r["population"],partners=partners,
                 normal_crew=_normal_crew(raw) if d=="normal" else None,
                 commissioning=counts["Commissioning"],balances=balances,
                 gdp=last["politics"]["italy"]["gdp"],army=last["politics"]["italy"]["army"],
                 queue=queue,pages=[screen(page) for page in pages],previews=last.get("previews",[]))
    return entry,roster,keys


def aggregate(record,game):
    receipts = [(record.root/folder,record.pins[folder+"/income-opening.json"])
                for folder in FAMILIES.values()]
    report = income.captures(receipts,game,record.root/"excluded-saves.txt")
    check(report==record.read("opening-calibration.json"),"Opening reconstruction changed")
    quiet = record.read("sequence-interrupted.json")["result"]
    choice = record.read("march-choice-plan.json")
    check(quiet["complete_quiet_path"] is False and quiet["settlement_verified"] is False and
          not quiet["transitions"] and choice["answer"]==["13_b","5_b"] and
          len(choice["simulations"])==9,"The original stop and decision register are required")
    _,tables = installed.load(game)
    out = {}
    for d in PAGES:
        previous = held = None
        out[d]=[]
        for i,raw,pages in record.sequence(d):
            item,previous,held = _entry(d,i,raw,pages,tables,previous,held)
            out[d].append(item)
    return dict(schema=1,build=evidence.BUILD,nation="italy",year=1920,mode="Mixed",
                scope="calibration",original_path_complete=False,arms=out)
