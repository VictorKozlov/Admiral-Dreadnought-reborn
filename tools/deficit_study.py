"""ECO-03. Audit one Russian AI deficit from Italy's February–April 1920 calibration.

python -B -m tools.deficit_study [--archive-root DIRECTORY]
The default pass checks the public reduction. Optional detached verification
admits only six pinned captures and never opens a live game or writes a file.
"""
from argparse import ArgumentParser
from hashlib import sha256
from itertools import product
import json
from pathlib import Path

from campaign import ai_spending, army_quote, conscription, evidence, relief, relief_evidence
from campaign import snapshot, transport_timing
from campaign.config import check, number, read
from campaign.fleet import single as f
from economy.model import DEFAULTS, capacity_factor, effective, government
from . import playtest, save_summary


FILE = Path(__file__).resolve().parents[1]/"research"/"deficit-study.json"
DIGEST = "b2e96eea08ca1940f5cbfbc784e93bd1abd1dd9fab426c36b1b46ba65466ae1f"
PINS = {
    "it1920h/after-001.bin":"871066817b172d61bda0033cc302f4cf2e9b76cb5f6d34ad69325bfd770056f6",
    "it1920h/after-002.bin":"09905374ec88128b71c8a9275873270bd8800cba546b31defe865f5805d8793f",
    "it1920h/after-003.bin":"9c6f940dc302ad11c52d576aeda03b39670f8ced4dba5067c0ab39e6f24fbc7e",
    "hard-001-neutral.json":"9b6afa752891fdea9a062babe45fe8ac225207897ca9ac63d801126984bf11d3",
    "hard-002-postchoice.json":"27d8cb8cbea7c49c7174a5e32d6bccc39f2ae2be233b4d15321565ed8e8e4507",
    "hard-003-arrival.json":"5b8b6982f5634b26c95186f2a6554793b1558baaef670b99f05915290da0fb78",
}
STAGES = ("neutral","postchoice","arrival")
QUEUE = [("13","italy"),("5","italy"),("83","russia")]
# Separate direct March sighting reported by the observer. The Politics JSON
# has money columns but no Russian prestige field. April is a later check.
REPORTED_PRESTIGE = -30


def canonical(value):
    return json.dumps(value,sort_keys=True,separators=(",",":"),allow_nan=False).encode("ascii")


def _span(values):
    return [min(values),max(values)]


def _values(low, high):
    start, end = army_quote._bits(low), army_quote._bits(high)
    check(0 < start <= end and end-start < 100, "Unbounded precision search")
    return [army_quote._float(i) for i in range(start,end+1)]


def display_values(shown):
    """All compatible positive floats, assuming seven significant digits."""
    number(shown,"money label",100000,10**12,True)
    step = 10**max(0,len(str(shown))-7)
    check(shown%step == 0, "Excess precision in money label")
    # GDP can have a $100,000 quantum, beyond army_quote.display's study range.
    return [x for x in _values(shown-step/2,shown+step/2) if abs(x-shown)<=step/2]


def _cells(values):
    """Real interval before a single float rounding. Include both endpoint ties."""
    low, high = _span(values)
    return [(low+army_quote._float(army_quote._bits(low)-1))/2,
            (high+army_quote._float(army_quote._bits(high)+1))/2]


def allocations(annual, before, after, monthly_first=False):
    """Conditional bases from a post-answer navy label, without cash as input."""
    annual_values = display_values(annual)
    low, high = _cells(annual_values)
    if monthly_first:
        months = [b for b in _values(low/12,high/12) if f(b*12) in annual_values]
        check(months, "No compatible monthly navy figure")
        if before==after:
            # Identical monthly values must round identically. Re-expanding
            # their endpoint cells would admit the neighbors at midpoint ties.
            return months
        low, high = _cells(months)
    else:
        low, high = low/12, high/12
    scale = DEFAULTS.budget_mod_mult
    ratio = (1+scale*before)/(1+scale*after)
    return _values(low*ratio,high*ratio)


def compare(posted, screen, modifier, answer):
    """Compare fixed interpretations without fitting a multiplier to the jump."""
    after = f(modifier+answer["budget"])
    seen = display_values(screen["cash"])
    tests = {}
    for order in ("annual","monthly_first"):
        pre = allocations(screen["navy"],modifier,after,order=="monthly_first")
        post = allocations(screen["navy"],after,after,order=="monthly_first")
        prices = (("pre_83",pre,answer["money"]),("post_83",post,answer["money"]),
                  ("player_money_only",pre,relief.TERMS["81_a"]["money"]),("no_transfer",pre,0))
        result = {}
        for label,amounts,percent in prices:
            outcomes = [(b,relief.pay(posted,b,percent)) for b in amounts]
            matches = [(b,c) for b,c in outcomes if c in seen]
            result[label] = dict(allocations=len(amounts), tested_range=_span(amounts),
                                 hits=[b for b,c in matches],
                                 cash_minus_label=_span([c-screen["cash"] for b,c in outcomes]))
        tests[order] = result
    return tests


def _changes(first, posted, cash_label, last):
    # Each possible post-answer balance determines BOTH adjacent differences.
    levels = display_values(cash_label)
    return dict(post_answer_cash=_span(levels),compatible_cash_levels=len(levels),
                feb_to_mar_arrival=posted-first, mar_arrival_to_apr=last-posted,
                mar_response_window=[c-posted for c in _span(levels)],
                feb_to_mar_postchoice=[c-first for c in _span(levels)],
                mar_postchoice_to_apr=[last-c for c in reversed(_span(levels))],
                feb_to_apr=last-first)


def projection(saved, screen, modifier, answer=None):
    """GDP/army cross-check independent of the displayed navy and ending funds.

    Vary only the power calculation. Preserve each paired prediction before
    comparing either figure. Only March has a same-month response screen.
    """
    growth = effective(saved["raw_growth"],saved["capacity"],saved["loss_gdp"])
    party = government(saved["system"],saved["party"])
    base = DEFAULTS.naval_budget_percent*party/100
    post_share = base*(1+DEFAULTS.budget_mod_mult*modifier)
    pre_share = base*(1+DEFAULTS.budget_mod_mult*saved["modifier"])
    terms = list(product(display_values(screen["gdp"]),display_values(screen["army"])))
    allowed_navy = display_values(screen["navy"])
    allowed_cash = display_values(screen["cash"]) if answer else []
    result = {}
    for name,factor in (("model",(1+growth)**12),("rounded_power",f(f(1+f(growth))**12))):
        bases = [gdp*factor-army for gdp,army in terms]
        navies = [f(x*post_share) for x in bases]
        accepted = [v in allowed_navy for v in navies]
        row = dict(navy_minus_label=_span([v-screen["navy"] for v in navies]),
                   navy_overlap=any(accepted))
        if answer is not None:
            balances = [relief.pay(saved["cash"],f(x*pre_share/12),answer["money"]) for x in bases]
            row.update(cash_minus_label=_span([x-screen["cash"] for x in balances]),
                       joint_overlap=any(ok and b in allowed_cash
                                         for ok,b in zip(accepted,balances)))
        result[name] = row
    return result


def _transition(old, new, gdp):
    # Under no extra state modifiers, the Politics GDP implies national income.
    # No treasury change is used here. Test the earlier order as a rival.
    annual = gdp/capacity_factor(new["capacity"],new["loss_income"])
    def quote(row):
        return transport_timing.capacity_quote(old["capacity"],row["transport"],annual)
    return dict(yard=ai_spending.transition(old["yard"],new["yard"]),
                stored_loss_matches=transport_timing.loss_step(old["capacity"],old["loss_income"])
                                    == new["loss_income"],
                capacity_match_arriving_order=quote(new)==new["capacity"],
                capacity_match_old_order=quote(old)==new["capacity"])


def summarize(observations):
    terms = relief.verified(read(relief.REFERENCE))["terms"]
    check(terms==relief.TERMS,"Different stock event terms")
    answer = terms["83_a"]
    feb, mar, apr = [r["saved"] for r in observations]
    screen = observations[1]["politics"]
    check(feb["cash"]>0>mar["cash"] and apr["cash"]>0 and
          [r["pending_83"] for r in observations]==[False,True,False],
          "Expected exactly one queued deficit")
    expected = f(mar["modifier"]+answer["budget"])
    check(mar["prestige"]+answer["reputation"]==REPORTED_PRESTIGE==apr["prestige"]
          and expected==apr["modifier"], "Unmatched prestige or later modifier")
    for r in (observations[0],observations[2]):
        check(r["saved"]["cash"] in display_values(r["politics"]["cash"]),
              "Politics and saved cash disagree outside the decision window")
    change = _changes(feb["cash"],mar["cash"],screen["cash"],apr["cash"])
    measures = compare(mar["cash"],screen,mar["modifier"],answer)
    predictions = [projection(r["saved"],r["politics"],mod,answer if i==1 else None)
                   for i,(r,mod) in enumerate(zip(observations,(feb["modifier"],expected,apr["modifier"])))]
    return dict(net=change, stock_terms={"83_a":answer,"81_a_money":terms["81_a"]["money"]},
                conditional_price_tests=measures, gdp_checks=predictions,
                expected_modifier=expected,
                ai_emergency_settings=[(r["saved"]["tech_percent"],r["saved"]["training"],
                                        r["saved"]["transport"])==(f(.3),f(.1),f(.2)) for r in observations],
                transitions=[_transition(a["saved"],b["saved"],b["politics"]["gdp"])
                             for a,b in zip(observations,observations[1:])])


def extract(save, witness, turn):
    """Check a single pinned observation. Only reduce the Russian AI seat."""
    check(len(save)==35 and save[1]==snapshot.SCHEMA and save[3]==1920 and save[5]==[turn]
          and save[26] is False and snapshot.enum(save_summary.MODES,save[34],"mode")=="Mixed"
          and snapshot.enum(save_summary.DIFFICULTIES,save[27],"difficulty")=="Hard",
          "Unexpected calibration boundary")
    players = snapshot.index(save[6],60,"player")
    check({n for n,p in players.items() if p[2]}=={"italy"}
          and {n for n,p in players.items() if p[4]}==set(transport_timing.NAMES),
          "Wrong observer or major powers")
    p = players["russia"]
    check(p[3] is True and p[10:12]==[2,4] and p[13]==p[14]==p[28]==p[29]==0
          and p[49] is False and p[53:55]==[-1,-1] and not conscription.diplomacy(save,"russia")["war_relations"],
          "Unsupported government, income modifiers or war")
    events = []
    for e in snapshot.items(save[18],8,"event"):
        check(e[3] is True and e[4]==[turn],"Different event time")
        events.append((snapshot.text_id(e[1]),snapshot.text_id(e[2])))
    check(events==(QUEUE if turn==2 else []),"Wrong special-event queue")
    data = witness["data"]
    check(witness["sha256"]==PINS[f"it1920h/after-{turn:03}.bin"]
          and witness["build"]==evidence.BUILD and witness["campaign"]=="it1920h"
          and witness["difficulty"]=="hard" and data["nation"]=="italy"
          and data["source"]=="direct UI transcription" and data["kind"]==STAGES[turn-1]
          and data["when"]==f"1920-{turn+1:02}","Unmatched Politics witness")
    if turn==2:
        check("Soviet deficit warning" in data["notices"] and data["orders"]==["13b","5b"]
              and data["pending"] is None,"Missing warning or unresolved decisions")
    saved = {name:p[i] for name,i in relief_evidence.EXPOSE.items()}
    saved.update(system=p[10],party=p[11],raw_growth=p[15],loss_income=p[27],loss_gdp=p[28],
                 capacity=p[31],yard=snapshot.navy(p)["shipyard"])
    screen = {k:data["politics"]["russia"][k] for k in ("cash","gdp","army","navy")}
    return dict(month=turn+1,save_stage="before_answers" if events else "arrival",
                saved=saved,pending_83=bool(events),politics_stage=STAGES[turn-1],politics=screen)


def detached(root):
    root = Path(root)
    check(playtest.GAME.casefold() not in {s.casefold() for s in root.parts}
          and root.name=="italy-1920-r448","Only the registered detached study")
    root = playtest.location(root)
    playtest.plain(root/"it1920h",directory=True)
    raw = {}
    for leaf,digest in PINS.items():
        file = root/leaf
        playtest.plain(file)
        with file.open("rb") as stream:
            value = stream.read(save_summary.LIMIT+1)
        check(len(value)<=save_summary.LIMIT and sha256(value).hexdigest()==digest,
              "Unrecognized or altered detached measurement")
        raw[leaf] = value
    rows = [extract(snapshot.unpack(raw[f"it1920h/after-{i:03}.bin"]),
                    json.loads(raw[f"hard-{i:03}-{stage}.json"].decode("utf-8-sig")),i)
            for i,stage in enumerate(STAGES,1)]
    return dict(schema=1,build=evidence.BUILD,split="calibration",year=1920,mode="Mixed",
                difficulty="hard",observer="italy",ai="russia",independent_campaigns=1,
                march_deficit_warning=True,italian_answers=["13b","5b"],
                separately_reported_march_prestige=REPORTED_PRESTIGE,
                observations=rows,summary=summarize(rows),observed_gross_grant=None,
                itemized_payments=None,same_turn_post_answer_save=None,player_forced_cut=None,
                verified_game_replay=False,holdout_eligible=False)


def validate(document):
    check(sha256(canonical(document)).hexdigest()==DIGEST,"Changed deficit study")
    check(canonical(summarize(document["observations"]))==canonical(document["summary"]),
          "Stale deficit reduction")
    return document


def report(root=None):
    result = validate(read(FILE))
    if root is not None:
        check(canonical(detached(root))==canonical(result),"Detached evidence and public table differ")
    return result


def main(argv=None):
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--archive-root",type=Path)
    print(json.dumps(report(parser.parse_args(argv).archive_root),indent=2,allow_nan=False))


if __name__ == "__main__":
    main()
