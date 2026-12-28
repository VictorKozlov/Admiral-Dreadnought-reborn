"""PERF-04. Verify or replay the equality patterns of the Q002 pricing step.

python -B -m tools.budget_reuse [--archive-root ROOT] [--game GAME]
"""
from argparse import ArgumentParser
from collections import Counter
from fractions import Fraction
from itertools import groupby
import json
from pathlib import Path
import struct

from campaign import evidence, posting_observation as finance
from campaign.config import check, number, read
from campaign.engine import digest
from campaign.fleet import single
from . import verify_study as verify
from .design_sites import TURN, _Sites


PUBLIC = Path(__file__).resolve().parents[1]/"research"/"budget-reuse.json"
PIN = "ee13afc548f7212a2ba78a20f4c281fd57156ded2013e82f51b77326f879fa91"
SEAL = "bc8e5bafc620d4161c4b1a07724e2743f6ff9864cebf4cbd22b04bbddad50d0f"
KINDS = ("Budget","Expenses","Maintenance")
PREFIX = ("Income","Growth","Desired","Growth")
TAIL = ("Budget","Expenses")*4


def _symbols(items):
    """Local equality classes, reset for each actor and operation. Preserve signed zero."""
    classes = {}
    return "".join(classes.setdefault(x,chr(65+len(classes))) for x in items)


def _arithmetic(cash,b,e):
    """The deployed order rounds the difference before adding to cash."""
    net = single(b-e)
    final = single(cash+net)
    return dict(subtraction_rounded=Fraction(net)!=Fraction(b)-Fraction(e),
                addition_rounded=Fraction(final)!=Fraction(cash)+Fraction(net),
                reassociation_changes_close=not finance._same(final,single(single(cash+b)-e)))


def summarize(doc,markers):
    """Reduce only the observed subtree. Full session and clock admission belong to detached."""
    finance.reduce(doc)
    check(doc["meta"]["answers"] is False and all(type(n) is int for _,n in markers),
          "Different capture scope or marker positions")
    _,calls,_,step = finance._parse(doc["meta"],doc["rows"])
    raw = doc["rows"]
    def bits(c):
        return raw[c.end["seq"]-1]["value"]
    groups = [(actor,list(group)) for actor,group in groupby(step.children,key=lambda c:c.actor)]
    check(sorted(a for a,_ in groups)==list(range(1,11)) and len(markers)==30,"Changed player schedule")
    patterns,stats,rounding,projection = Counter(),Counter(),Counter(),Counter()
    for index,(actor,roots) in enumerate(groups):
        roles = tuple(c.kind for c in roots)
        tail = roles[4:]
        check(roles[:4]==PREFIX and (tail in (TAIL,TAIL[:4]+("Budget",)+TAIL[4:]) if actor!=1 else not tail),
              "Different posting or later query order")
        cut = roots[3].end["seq"]
        check(markers[index*3:index*3+3]==[(name,cut) for name in ("Cache","Advance","CheckTech")],
              "Changed independent marker cuts")
        income = roots[0]
        check(tuple(c.kind for c in income.children)==("Budget","Expenses") and
              all(not c.children for c in roots[1:4]),"Different posting shape")
        queries = income.children+roots[4:]
        seen = {k:[] for k in KINDS}
        pairs = 0
        for i,q in enumerate(queries):
            check(q.actor==actor,"Mixed actor")
            seen[q.kind].append(bits(q))
            if q.kind=="Budget":
                check(not q.children,"Expected observed Budget leaf")
                continue
            check(q.kind=="Expenses" and i and queries[i-1].kind=="Budget" and
                  tuple(x.kind for x in q.children)==("Budget","Maintenance") and
                  all(not x.children for x in q.children),"Unexpected expenses shape")
            source = queries[i-1]
            inner,maintenance = q.children
            check(q.start["seq"]==source.end["seq"]+1 and inner.start["seq"]==q.start["seq"]+1,
                  "Nonadjacent query")
            for r in raw[source.start["seq"]-1:q.end["seq"]]:
                check(all(r[k]==raw[source.start["seq"]-1][k] for k in
                          ("actor","turn","ai","changed","cash","human")),"Changed sampled controls")
            seen["Budget"].append(bits(inner))
            seen["Maintenance"].append(bits(maintenance))
            stats["pairs"] += 1
            stats["bit_equal_pairs"] += int(bits(inner)==bits(source))
            cash,b,e = source.start["cash"],source.end["value"],q.end["value"]
            if pairs==0:
                stats["income_pairs"] += 1
                rounding.update(_arithmetic(cash,b,e))
            elif pairs==2:
                # A conditional projection only. The caller was not recorded.
                positive = single(cash+min(0.,single(b-e)))>0
                projection["positive_second_review"] += int(positive)
                projection["extra_matches_positive"] += int(positive==(len(tail)==9))
            pairs += 1
        shape = (len(tail),*(_symbols(seen[k]) for k in KINDS))
        patterns[shape] += 1
    counts = Counter(c.kind for c in calls if step.start["seq"]<c.start["seq"]<step.end["seq"])
    check(set(counts)==set(finance.RESULTS),"Unexpected observed method")
    return dict(step_calls=dict(counts),pairs=dict(stats),income_arithmetic=dict(rounding),
                conditional_ai_screen=dict(projection),
                patterns=[dict(actors=n,review_roots=length,budget=b,expenses=e,maintenance=m)
                          for (length,b,e,m),n in sorted(patterns.items())])


def detached(root):
    root = verify.folder(root)
    lab = root/"Playtest-188"
    folder = verify.folder(lab/"Evidence"/"Q002")
    tools = lab/"Tools"/"probe-off-Q002"
    args = (folder,root/"Logs"/"timing-180"/"c02-opening.bin",tools/"AdmiralProbe.dll",tools/"winhttp.dll")
    def admit():
        check(verify.fingerprint(folder/"close.json")==SEAL,"Different diagnostic")
        result = verify.verify_finance(*args)
        verify.exact(result,dict(build=evidence.BUILD,split=verify.FINANCE_SPLIT,version="0.7.1",
            mode="notice",committed=1,requested=1,finance_diagnostics=1,usable_turns=0,partial=False,
            runtime_error=False,save_error=False,same_on_close=True,clean_calibration=False,
            timer_control=False,timing_acceptance_eligible=False))
        check(len(result["measurements"])==1 and verify.fingerprint(folder/"close.json")==SEAL,
              "Unverified measurement")
        return result
    verified = admit()
    receipt = read(verify.regular(folder/"close.json"))["files"]
    doc = read(verify.regular(folder/"observer.json"))["finance"]
    _,rows = verify.turn_profile.read(folder/"m001")
    check(all(verify.fingerprint(folder/entry)==receipt[entry] for entry in
              ("observer.json",r"m001\slices.tsv",r"m001\meta.json")) and admit()==verified,
          "Changed finance evidence")
    markers = [(r["kind"],r["flags"]) for r in rows if r["kind"] in ("Cache","Advance","CheckTech")]
    return summarize(doc,markers)


def _schedule(patterns):
    """Expand anonymous equality symbols. A pair never spans an actor or a marker."""
    total = 0
    for p in patterns:
        n,length = p["actors"],p["review_roots"]
        check(type(n) is int and 1<=n<=10 and type(length) is int and length in (0,8,9),"Invalid group")
        total += n
        b,e,m = p["budget"],p["expenses"],p["maintenance"]
        check(all(type(x) is str and x==_symbols(x) for x in (b,e,m)) and
              len(b)==2+length and len(e)==len(m)==(5 if length else 1),"Invalid equality pattern")
        # (source, nested) records, with one standalone query between the
        # second and third reviews in the longer schedule.
        spans = [(0,1)] if not length else [(0,1),(2,3),(4,5),(length-2,length-1),(length,length+1)]
        for _ in range(n):
            yield b,e,m,spans
    check(total==10,"Incomplete actor set")


def _forward(events,mutation=None,*,invalidation=False,proof=False):
    """Model a single-use result handed only to the immediately nested call.

    A synthetic mutation changes the next read alone. The version signal
    is a hypothetical complete invalidator, absent from the real trace.
    """
    check(type(proof) is type(invalidation) is bool,"Unknown proof status")
    if mutation is not None:
        number(mutation,"mutation",0,len(events)-1,True)
    # Map each equality class to a distinct positive synthetic single. Leave
    # a spare representable value above each one for the one-ULP fault.
    def value(symbol,changed=False):
        return finance._float(0x3f800000+2*(ord(symbol)-65)+int(changed))
    hits = wrong = 0
    for index,(source,nested) in enumerate(events):
        changed = index==mutation
        expected = value(nested,changed)
        use = proof and not (changed and invalidation)
        hits += int(use)
        wrong += int(use and not finance._same(value(source),expected))
    return dict(reuses=hits,wrong_returns=wrong)


def wealth_fragment(wealth):
    """Isolated StateBudget tail with a synthetic unit basis. No other game terms."""
    number(wealth,"synthetic wealth",-1.,1.)
    before = single(wealth)
    stored = max(0.,before)
    returned = max(0.,single(single(before*1.)+1.))
    return returned,stored


def replay(observed):
    """Count equal and stale query returns. Never convert call savings to elapsed time."""
    episodes = list(_schedule(observed["patterns"]))
    events = [(b[i],b[j]) for b,_,_,spans in episodes for i,j in spans]
    check(len(events)==observed["pairs"]["pairs"]==46 and
          sum(u==v for u,v in events)==observed["pairs"]["bit_equal_pairs"] and
          all(sum(len(ep[i]) for ep in episodes)==observed["step_calls"][name]==expected
              for i,(name,expected) in enumerate(zip(KINDS,(99,46,46)))) and
          sum(len(ep[0])==2 for ep in episodes)==1,
          "Inconsistent pair coverage")
    def broader(split):
        counts = {}
        for k,kind in enumerate(KINDS):
            hits = wrong = 0
            for episode in episodes:
                prices = episode[k]
                boundary = 2 if k==0 else 1
                batches = (prices[:boundary],prices[boundary:]) if split else (prices,)
                for batch in batches:
                    hits += max(0,len(batch)-1)
                    wrong += sum(x!=batch[0] for x in batch[1:])
            counts[kind] = dict(reuses=hits,wrong_returns=wrong)
        return counts
    def stress(signal):
        runs = [_forward(events,i,invalidation=signal,proof=True) for i in range(len(events))]
        return dict(trials=len(runs),wrong_trials=sum(r["wrong_returns"]>0 for r in runs),
                    reuses_per_trial=min(r["reuses"] for r in runs))
    states = [wealth_fragment(w) for w in (-.25,0.,.25)]
    return dict(adjacent_budget=_forward(events,proof=True),without_purity_proof=_forward(events),
                first_per_actor=broader(False),first_per_actor_and_stage=broader(True),
                synthetic_mutation=dict(invisible=stress(False),complete_invalidation=stress(True)),
                synthetic_wealth=dict(trials=len(states),changed_second_returns=sum(
                    first!=wealth_fragment(stored)[0] for first,stored in states)))


def verify_game(game):
    """Direct sites on build 20510515. Conditional callees are not a dynamic trace."""
    s = _Sites(game)
    budget,expense,state,army = ("Player."+k for k in ("Budget","Expenses","StateBudget","YearlyArmyBudget"))
    for method,first in (("Player.Income",16),("Player.CashAndIncome",23)):
        s.call(method,first,budget)
        s.exact(method,{first+7:"mov rcx, rbx",first+10:"movaps xmm6, xmm0",first+18:"subss xmm6, xmm0"})
        s.call(method,first+13,expense)
    s.call(expense,67,budget)
    s.exact(expense,{85:"movaps xmm6, xmm0",163:"mulss xmm7, xmm6"})
    s.memory(expense,72,"rdi",0x8c)
    s.call(expense,499,"Player.ExpensesShipMaintenance")
    for k,m in ((131,state),(148,"Player.NavalBudgetPercent"),(210,army)):
        s.call(budget,k,m)
    s.call(state,410,"Player.NationYearIncome")
    s.exact(state,{427:"xorps xmm1, xmm1",445:"movss xmm7, dword ptr [rbx + 0x44]",
                   450:"movaps xmm0, xmm7",466:"movaps xmm2, xmm6",474:"mulss xmm7, xmm8",
                   482:"movss dword ptr [rbx + 0x44], xmm0",493:"addss xmm7, xmm8"})
    clamp = s.destination(state,469,"call")
    check(s.referenced(state,458,"f")==finance.MAX_FLOAT and s.destination(state,543,"jmp")==clamp,
          "Changed wealth normalization")
    s.exact(clamp,{0:"comiss xmm1, xmm0",5:"comiss xmm0, xmm2",10:"movaps xmm0, xmm2",14:"movaps xmm0, xmm1"})
    s.branch(clamp,3,"ja",14)
    s.branch(clamp,8,"jbe",17)
    # Bind the persistent field via slot 14 of Player.Store.
    reader = "MessagePack.Formatters.Player_StoreFormatter.Deserialize"
    s.exact(reader,{464:"lea eax, [rsi - 1]",467:"cmp eax, 0x3a",486:"add rcx, r12",489:"jmp rcx"})
    tab = s.at(reader,478).operands[1].mem
    field, = struct.unpack_from("<I",s.image,s.offset(s.base+tab.disp+13*4))
    check(tab.scale==4 and field+s.base==s.address(reader)+1018 and
          s.info["Player+Store"].fields[13]=="wealth","Different player layout")
    s.memory(reader,1037,"rbx",0x44)
    s.memory("Player.FromStore",1565,"r14",0x44)
    s.memory("Player.FromStore",1571,"rsi",0x44)
    s.exact(army,{61:"movss xmm6, dword ptr [rbx + 0x180]",134:"movss xmm0, dword ptr [rbx + 0x184]",
                  229:"movss dword ptr [rbx + 0x180], xmm0",388:"movss dword ptr [rbx + 0x184], xmm0"})
    s.branch(army,132,"jne",161)
    s.branch(army,155,"jne",396)
    check(s.referenced(army,142,"f")==-1,"Unexpected army cache sentinel")
    s.call(army,331,state)
    # Selector order is data-dependent. The relative locations of the
    # four case bodies are not a chronological record of the choices.
    for k,op,target in ((8336,"je",8452),(8341,"je",8417),(8346,"je",8385),(8351,"jne",8476),
                        (8383,"jmp",8304),(8415,"jmp",8304),(8447,"jmp",8304),(8482,"jmp",8304)):
        s.branch(TURN,k,op,target)
    for outer,ai,inner in ((8372,"AiCrewTrainingBudget",207),(8404,"AiTryBuildShipyard",181),
                           (8436,"AiTransportCapacityBudget",90),(8471,"AiTechBudget",71)):
        method = "CampaignController."+ai
        s.call(TURN,outer,method)
        s.exact(method,{inner-5:"mov dl, 1"})
        s.call(method,inner,"Player.CashAndIncome")
    money = "Player.CashAndIncome"
    s.exact(money,{48:"movss xmm0, dword ptr [rbx + 0x34]",53:"comiss xmm1, xmm6",58:"test dil, dil",
                   63:"xorps xmm6, xmm6",71:"addss xmm0, xmm6"})
    s.branch(money,56,"ja",66)
    s.branch(money,61,"je",66)
    s.exact("CampaignController.AiTechBudget",{76:"movaps xmm7, xmm0",79:"xorps xmm1, xmm1",
                                              82:"comiss xmm7, xmm1"})
    s.branch("CampaignController.AiTechBudget",85,"ja",108)
    s.call("CampaignController.AiTechBudget",205,"Player.ExpensesTechBudget")
    s.call("Player.ExpensesTechBudget",21,budget)
    return dict(direct_calls=s.calls,ai_decision_sites=4,wealth_write=True,conditional_army_cache_writes=True,
                purity_established=False,observed_cache_hits=None)


def assemble(observed,sites):
    return dict(schema=1,build=evidence.BUILD,split="offline-budget-reuse",observed=observed,
                static_sites=sites,replay=replay(observed),eligible_for_timing=False,clean_calibration=False,
                live_change=False,estimated_speedup=None)


def report(archive_root=None,game=None):
    stored = read(PUBLIC)
    check(digest(stored)==PIN,"Changed publication")
    observed = stored["observed"] if archive_root is None else detached(archive_root)
    sites = stored["static_sites"] if game is None else verify_game(game)
    result = assemble(observed,sites)
    check(digest(result)==PIN,"Changed diagnostic")
    return result


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--archive-root",type=Path)
    parser.add_argument("--game",type=Path)
    args = parser.parse_args()
    try:
        print(json.dumps(report(args.archive_root,args.game),sort_keys=True,indent=2,allow_nan=False))
    except (ImportError,OSError,ValueError,TypeError,ArithmeticError,IndexError,KeyError,struct.error):
        parser.error("Invalid or different finance archive, aggregate or build. No results accepted.")


if __name__=="__main__":
    main()
