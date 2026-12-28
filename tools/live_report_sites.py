"""ECO-03. Distinguish a live message window, a serialized window and a cash ledger.

The default run uses two released aggregates only. --game additionally verifies
reviewed call sites and configuration in a pinned installation, read as data.
"""
from argparse import ArgumentParser
import csv
from hashlib import sha256
import io
import json
from pathlib import Path
import re

from campaign import evidence, invoice_rollup as inv, ledger_settlement, posting_bounds
from campaign import settlement1920, transport_timing as bits
from campaign.config import check, number, read
from campaign.fleet import single as f
from . import invoice_study as base, posting_sites, transfer_sites as prior
from .design_sites import CC, FLEET, TURN, _Sites
from .opportunity_sites import COLLECTION, LINQ, _Metadata


WINDOWS = Path(__file__).resolve().parents[1] / "research" / "report-windows.json"
PIN = "46aa06411a8943584356c306b2b2547d39e24acfb0ef5c0849511617e1d03b2d"
SAVE_LIMIT = 32
REUSE_ABOVE = 10_000
LOG = prior.LOG
ELEMENT = "CampaignLogReporterElement"
LIST = COLLECTION + "List`1."
MANAGER = "GameManager."
MULTIPLIERS = {"initial_player_cash_multiplier": .7, "initial_cash_without_fleet_multiplier": .35,
               "cash_start_part": .0035, "cash_start_randomness": .05}


def retention(messages):
    """Single clear, then n ordinary insertions with distinct element instances.

    Count objects, not distinct text strings. No reload or other list mutation.
    The optional deletion marker is extra and is not an original event.
    """
    number(messages, "message count", 0, 2**31 - 1, True)
    live = min(messages, REUSE_ABOVE + 1)
    saved = min(live, SAVE_LIMIT)
    return dict(live=live, evicted=messages-live, saved_messages=saved, marker=live > saved,
                omitted_from_copy=live-saved, serialized_rows=saved+int(live > saved))


def coverage(source):
    """Checked public summary. A zero overlap is not an estimate of how many rows were lost."""
    digest = sha256(json.dumps(source, sort_keys=True, separators=(",", ":"), allow_nan=False)
                    .encode("ascii")).hexdigest()
    check(digest == PIN and source["build"] == evidence.BUILD, "Different history release")
    positions = [r for rows in source["arms"].values() for r in rows]
    histories = [r["history"] for r in positions if r["turn"]]
    check(all(r["retained"] == SAVE_LIMIT and r["marker"] is True for r in positions)
          and all(h["complete_payment_history"] is False for h in histories), "Unexpected windows")
    return dict(campaigns=len(source["arms"]), positions=len(positions), comparisons=len(histories),
                retained_rows=sum(r["retained"] for r in positions),
                marker_rows=sum(r["marker"] for r in positions),
                nonempty_overlaps=sum(bool(h["positive_overlap_lengths"]) for h in histories),
                observed_live_depth=None, recovered_omitted_messages=None, gross_payments=None)


def _macro():
    # Borrow only the scales of the released Italian Hard example. The actual
    # orders, expenses, cash movement and successor quote are not fit targets.
    row, arrival = settlement1920.evidence()["arms"]["hard"][:2]
    screen = dict(assigned=0, policy=-1.)
    regional = settlement1920.YEAR_FACTOR * (arrival["regional"]-row["regional"])
    troops = posting_bounds.army(row["home"], arrival["population"])
    check(row["ratio"] == 1 and row["loss"] == 0, "Require an undamaged opening")
    labels = {k: base.candidates(row[k], expanded=False) for k in ("army","gdp","netState","budget")}
    macro = []
    for annual in base._annual_floats(*posting_bounds.annual(row).limits()):
        for army in labels["army"]:
            parts = base._parts(row, screen, annual, army)
            if (parts["state"] in labels["gdp"] and f(parts["state"]-army) in labels["netState"]
                    and parts["budget"] in labels["budget"]):
                macro.append((annual, army, parts["state"], parts["naval_percent"]))
    check(macro and len({(x[2], x[3]) for x in macro}) == 1, "Ambiguous opening scale")
    posts = []
    for annual in sorted({x[0] for x in macro}):
        half = (bits._value(bits._bits(annual)+1)-annual)/2
        shifted = annual+regional
        for value in base._annual_floats(shifted-half, shifted+half):
            for army in base._annual_floats(*troops.limits()):
                posts.append(base._parts(row, screen, value, army))
    check(posts, "No conditional repricing cases")
    return macro, posts, row["crew"]


def _quote(parts, pool, upkeep=0., *, tech=0., training=0., transport=-1.):
    inputs = dict(parts, tech_percent=tech, training_fraction=training, transport=transport,
                  training_max=base._crew(0, pool))
    return inv.invoice(inputs, dict(dict.fromkeys(inv.GROUPS, 0.), upkeep=upkeep))


def _small_fleet(parts, pool, hulls):
    """Toy invoices with exact equal unit prices and one displayed aggregate."""
    def total(unit):
        value = 0.
        for _ in range(hulls):
            value = inv.add(value, unit)
        return value
    group = set(base.candidates(1_000_000*hulls, expanded=False))
    units = [u for u in base.candidates(1_000_000, expanded=False) if total(u) in group]
    totals = {total(u) for u in units}
    income = {_quote(parts, pool, charge)["income"] for charge in totals}
    return dict(hulls=hulls, matching_unit_prices=len(units), group_totals=len(totals),
                operating_addends=sorted(income))


def precision():
    """Synthetic zero-draw illustration. Neither the capital nor a hull quote was observed."""
    macro, posts, pool = _macro()
    _, _, state, percent = macro[0]
    params = MULTIPLIERS
    factor = inv.blend(1., params["initial_player_cash_multiplier"], inv.div(30.,70.))
    purchase = inv.mul(inv.mul(inv.mul(state, inv.mul(percent,.01)), factor),
                       params["initial_cash_without_fleet_multiplier"])
    grant = inv.mul(state, params["cash_start_part"])  # identity draw for this example only
    funds = inv.add(purchase, grant)
    quotes = [_quote(parts, pool) for parts in posts]
    check(all(q["expenses"] == 0 for q in quotes), "Unexpected modeled empty-fleet charge")
    credits = sorted({q["income"] for q in quotes})
    def outcomes(before):
        return [dict(after=after, possible_addends=ledger_settlement.possible_net(before, after))
                for after in sorted({inv.add(before, c) for c in credits})]
    first = min(posts, key=lambda p: p["budget"])
    return dict(split="synthetic-italy-1920-scale", opening_cases=len(macro), opening_state=state,
                opening_army_range=[min(x[1] for x in macro),max(x[1] for x in macro)],
                repricing_cases=len(posts), post_states=sorted({p["state"] for p in posts}),
                purchase_funds=purchase, nominal_grant=grant, opening=funds, credits=credits,
                empty=outcomes(funds), artificial_million_opening=outcomes(1e6),
                small_at_lower_budget=[_small_fleet(first, pool, h) for h in (1,5)],
                isolated_costs_at_lower_budget=dict(
                    research_1pct=_quote(first,pool,tech=1.)["lines"]["research"],
                    training_quarter=_quote(first,pool,training=.25)["lines"]["training"],
                    transport_neutral=_quote(first,pool,transport=0.)["lines"]["fee"]),
                manual_opening_observed=False, unique_gross_payments=False)


def _segment(s, method, start, end, anchors):
    """Mandatory sites on successful in-segment flow, excluding exits to other regions.

    Calls return normally. This proves nothing about callers entering halfway
    through a region, exceptions or what a call does to other objects.
    """
    origin = s.address(method)+start
    first = s.offset(origin)
    graph = {}
    for op in s.cpu.disasm(s.image[first:first+end-start], origin):
        idx = op.address-origin
        dest = [idx+op.size]
        if op.mnemonic.startswith("j"):
            check(op.operands[0].type == s.imm, "Unsupported indirect branch")
            if op.mnemonic == "jmp":
                dest = []
            dest.append(op.operands[0].imm-origin)
        else:
            check(op.mnemonic not in ("ret","int3","ud2"), "Unexpected block end")
        graph[idx] = [k for k in dest if 0 <= k <= end-start]
    graph[end-start] = []
    prior._mandatory(graph,end-start,[k-start for k in anchors])


def _reporter(s, m):
    # Existing verifiers prove selected answer anchors and the saved prefix filter.
    prior._events(s,m)
    prior._history(s,m)
    m.fields("Ui", LogReporter=440)
    m.fields("CampaignLogReporterUI", m_Scrollbar=48, needRefresh=64)
    m.fields(ELEMENT, Aligement=48)
    s.exact("Ui.ReportEventAnswer", {500:"mov rcx, qword ptr [rbp + 0x1b8]"})
    s.exact(CC+"GetStore", {7236:"mov rcx, qword ptr [rcx + 0x1b8]"})
    s.exact(TURN,{4820:"test rax, rax",4831:"mov rcx, rax",4839:"test rbx, rbx",
                  4850:"lea rcx, [rbx + 0x2c]"})
    s.branch(TURN,4823,"je",32722)
    s.call(TURN,4834,"Ui.ClearReportWorld")
    s.branch(TURN,4842,"je",32717)
    s.call(TURN,4854,"GameDate.NextTurn")
    _segment(s,TURN,4813,4854,(4823,4834,4842))
    s.exact("Ui.ClearReportWorld",{4:"mov rcx, qword ptr [rcx + 0x1b8]"})
    s.call("Ui.ClearReportWorld",22,LOG+"Clear","jmp")
    clear = LOG+"Clear"
    s.exact(clear,{73:"mov rcx, qword ptr [rbp + 0x38]",101:"mov ebx, dword ptr [rcx + 0x18]",
                   225:"mov rcx, qword ptr [rbp + 0x38]",261:"mov byte ptr [rbp + 0x40], 1"})
    s.branch(clear,106,"jle",234)
    s.branch(clear,223,"jns",128)
    m.generic(clear,234,LIST+"Clear",ELEMENT)
    prior._ordinary_exit(s,clear,270,(73,234,241,261))
    for method, delegate, listener, action in (("OnEnable",132,155,"AddListener"),
                                                ("OnDisable",137,160,"RemoveListener")):
        m.delegate(LOG+method,delegate,LOG+"scrollbarMove")
        m.generic(LOG+method,listener,"UnityEngine.Events.UnityEvent`1."+action,"Single")
    report = LOG+"Report"
    s.exact(report,{156:"mov rbx, qword ptr [rbp + 0x38]",179:"movsxd rdi, dword ptr [rbx + 0x18]",
                    183:f"cmp edi, {REUSE_ABOVE:#x}",299:"lea eax, [rdi - 1]",302:"mov rcx, rbx",
                    324:"mov rdi, qword ptr [rax + rdi*8 + 0x18]",338:"mov edx, dword ptr [rcx + 0x18]",
                    348:"dec edx",355:"mov rcx, qword ptr [rbp + 0x38]",375:"mov r8, rdi",
                    465:"cmp ecx, dword ptr [rax + 0x18]",541:"inc esi",543:"add r14, 8"})
    s.branch(report,189,"jg",299)
    s.branch(report,297,"jmp",355)
    s.branch(report,561,"jmp",465)
    m.generic(report,341,LIST+"RemoveAt",ELEMENT)
    _segment(s,report,299,355,(324,338,341,348,350))
    prior._ordinary_exit(s,report,877,(156,179,183,189,355,368,378,380,465))
    for method,pos in ((report,350),(report,380),(clear,241)):
        s.destination(method,pos,"call")


def _copy(s, m):
    init = LOG+".ctor"
    m.generic(init,89,LIST+".ctor",ELEMENT)
    m.generic(init,141,LIST+".ctor","Store")
    s.exact(init,{107:"lea rcx, [rdi + 0x38]",114:"mov qword ptr [rcx], rbx",
                  122:f"mov dword ptr [rdi + 0x48], {SAVE_LIMIT:#x}",
                  159:"lea rcx, [rdi + 0x50]",166:"mov qword ptr [rcx], rbx"})
    get = LOG+"GetAllReports"
    m.generic(get,302,LIST+"Clear","Store")
    m.generic(get,402,LINQ+"LastOrDefault",ELEMENT)
    m.generic(get,854,LINQ+"Select",ELEMENT,"Store")
    m.generic(get,872,LINQ+"ToList","Store")
    s.exact(get,{269:"mov rcx, qword ptr [rdi + 0x50]",314:"mov rsi, qword ptr [rdi + 0x38]",
                 327:"mov eax, dword ptr [rsi + 0x18]",409:"mov rcx, rsi",412:"mov rbp, qword ptr [rdi + 0x50]",
                 428:"mov r14, rax",572:"mov dword ptr [r14 + 0x30], 0x202",610:"mov rcx, rbp",
                 618:"mov rsi, qword ptr [rdi + 0x38]",629:"mov rbp, qword ptr [rdi + 0x50]",
                 676:"mov rcx, rsi",902:"mov rcx, rbp",910:"mov rax, qword ptr [rdi + 0x50]"})
    s.branch(get,332,"jg",393)
    s.branch(get,914,"jmp",367)
    _segment(s,get,402,622,(416,469,561,572,600,613))
    _segment(s,get,622,914,(629,648,666,679,854,867,872,882,892,905,910))
    for k in (309,416,613,679,867,882,905):
        s.destination(get,k,"call")
    load = LOG+"FromStore"
    m.generic(load,273,LIST+"GetEnumerator","Store")
    s.call(load,474,ELEMENT+".FromStore")
    s.branch(load,517,"jmp",320)
    prior._ordinary_exit(s,load,639,(252,259,273,332))


def _manual(s, m):
    m.fields("CampaignController", CurrentDate=44, CreateOwnFleet=64, IsFinished=66)
    m.fields("GameDate", turn=16)  # metadata includes the value type's boxed header
    m.fields("CampaignController+Store", CreateOwnFleet=200)
    m.fields("Player", isMain=24, cash=52, cashAfterStartCampaign=56)
    m.fields("VesselEntity", vesselType=48, status=208)
    gate = CC+"CreatingOwnShipsStage"
    s.exact(gate,{0:"cmp dword ptr [rcx + 0x2c], 0",6:"xor al, al",8:"ret ",
                  9:"movzx eax, byte ptr [rcx + 0x40]",13:"ret "})
    s.branch(gate,4,"je",9)
    s.call(TURN,3890,gate)
    s.branch(TURN,3897,"jne",4113)
    setup = CC+"<NextTurn>b__108_2"
    m.delegate(TURN,4156,setup)
    prior._singleton(s,TURN,4199)
    s.call(TURN,4227,"Player.get_fleet")
    m.generic(TURN,4232,LINQ+"Count","Ship")
    s.destination(TURN,4242,"call")
    s.exact(TURN,{3895:"test al, al",4150:"mov r14, rax",4183:"mov qword ptr [rdi + 0x10], r14",
                  4239:"mov rcx, rax",4247:"test eax, eax",4251:"mov rcx, qword ptr [rdi + 0x10]",
                  4458:"mov r14, rax",4471:"mov rdx, rdi",4589:"mov rbx, rax",
                  4719:"mov qword ptr [rsp + 0x38], rbx",4724:"mov qword ptr [rsp + 0x30], r14"})
    s.branch(TURN,4249,"je",4276)
    s.branch(TURN,4271,"jmp",4761)
    for k, text in ((4327,"NewGame_Start Campaign"),(4365,"World_YouHaveNotBuiltAnyShipsWantStartCampaign"),
                    (4398,"Popup_Generic_Yes"),(4431,"Popup_Generic_No")):
        m.literal(TURN,k,"$Ui_"+text)
    closure = "CampaignController+<>c__DisplayClass108_0"
    yes, no = closure+".<NextTurn>b__3", "CampaignController+<>c.<NextTurn>b__108_4"
    m.fields(closure,startCampaign=16)
    m.delegate(TURN,4464,yes)
    m.delegate(TURN,4595,no)
    s.call(TURN,4756,"MessageBoxUI.Show")
    s.branch(TURN,4770,"jmp",32499)
    s.exact(yes,{4:"mov rcx, qword ptr [rcx + 0x10]"})
    check(s.destination(yes,19,"jmp") == s.destination(TURN,4266,"call"),
          "Different setup continuation")
    s.call(no,171,"BasePopupWindow.Hide","jmp")
    # The predicate counts a filtered surface fleet, not physical objects of all kinds.
    predicate = "Player+<>c.<get_fleet>b__23_0"
    s.call("Player.get_fleet",99,"Player.get_fleetAll")
    m.delegate("Player.get_fleet",227,predicate)
    m.generic("Player.get_fleet",274,LINQ+"Where","Ship")
    kind = "Player+<>c.<get_fleetAll>b__13_0"
    m.delegate("Player.get_fleetAll",492,kind)
    m.generic("Player.get_fleetAll",539,LINQ+"Where","VesselEntity")
    m.generic("Player.get_fleetAll",557,LINQ+"Cast","Ship")
    m.delegate("Player.get_fleetAll",695,FLEET)
    m.generic("Player.get_fleetAll",742,LINQ+"Where","Ship")
    s.exact(kind,{9:"cmp dword ptr [rdx + 0x30], 0",13:"sete al"})
    s.call(FLEET,17,"Ship.get_isDesign")
    s.exact(FLEET,{24:"sete al"})
    s.call(predicate,19,"VesselEntity.get_isSunk")
    s.call(predicate,33,"VesselEntity.get_isScrapped")
    s.exact(predicate,{42:"mov eax, dword ptr [rbx + 0xd0]",48:"cmp eax, 8",53:"cmp eax, 9",
                       56:"setne al",65:"xor al, al"})
    for k in (26,40,51):
        s.branch(predicate,k,"je" if k == 51 else "jne",65)
    s.exact(setup,{94:"xor edx, edx",96:"mov cl, 1",103:"mov byte ptr [rbx + 0x40], 0",
                   133:"movss xmm0, dword ptr [rax + 0x38]",141:"addss xmm0, dword ptr [rax + 0x34]",
                   162:"movss dword ptr [rax + 0x34], xmm0"})
    prior._singleton(s,setup,107)
    s.call(setup,98,MANAGER+"Save")
    s.call(setup,184,CC+"AdvanceShips")
    s.call(setup,329,"BasePopupWindow.Hide","jmp")
    _segment(s,setup,0,329,(98,103,133,141,162,184))


def _menu(s,m):
    m.fields("GameManager",CurrentState=32,isCampaign=40,currentCampaignSlotIndex=64)
    s.exact(MANAGER+"get_IsWorld",{87:"cmp dword ptr [rcx + 0x20], 7",91:"sete al"})
    s.exact(MANAGER+"get_IsActualGame",{84:"cmp dword ptr [rdx + 0x20], 7",198:"mov al, 1"})
    s.branch(MANAGER+"get_IsActualGame",88,"je",198)
    menu, save, inner = (MANAGER+x for x in ("ToMainMenu","Save","SaveInternal"))
    s.exact(menu,{640:"cmp dword ptr [rdi + 0x20], 7",679:"xor edx, edx",681:"mov cl, 1"})
    s.branch(menu,644,"jne",688)
    s.call(menu,683,save)
    s.call(menu,927,"Ui.OnCampaignLeave")
    s.call(save,120,inner,"jmp")
    s.exact(save,{17:"movzx ebx, dl",20:"movzx edi, cl",102:"movzx r8d, bl",106:"movzx edx, dil"})
    s.call(inner,169,MANAGER+"get_IsActualGame")
    s.exact(inner,{26:"movzx ebx, dl",334:"cmp byte ptr [rdi + 0x28], 0",340:"test bl, bl",
                   407:"cmp byte ptr [rdx + 0x42], 0",553:"mov edx, dword ptr [rdi + 0x40]"})
    s.branch(inner,176,"jne",334)
    for k in (338,342,411):
        s.branch(inner,k,"jne" if k==411 else "je",318)
    s.call(inner,465,CC+"GetStore")
    s.exact(CC+"GetStore",{7277:"movzx eax, byte ptr [r14 + 0x40]",7282:"mov byte ptr [rbp + 0xc8], al"})
    s.call(inner,633,"Storage.WriteByte")
    _segment(s,inner,334,653,(338,342,411,465,633))


def _inputs(s,m,data):
    tables = [stream.read(size) for _,size,stream in
              posting_sites.text_assets(data/"resources.assets",re.compile("^params$"))]
    check(len(tables)==1 and sha256(tables[0]).hexdigest()==posting_sites.ASSETS["params"],
          "Changed parameters")
    rows = list(csv.reader(io.StringIO(tables[0].decode("utf-8-sig"))))
    for key, value in MULTIPLIERS.items():
        check([float(r[1]) for r in rows if r and r[0]==key]==[value],"Unexpected opening parameter")
    init = CC+"InitPlayerCash"
    s.exact(init,{318:"cmp byte ptr [rdi + 0x40], 0",337:"cmp byte ptr [rbx + 0x18], 0",
                  376:"mulss xmm7, xmm11",444:"mulss xmm6, xmm7",448:"mulss xmm6, xmm8",
                  453:"mulss xmm6, xmm0",457:"movss dword ptr [rbx + 0x34], xmm6",
                  550:"mulss xmm6, xmm8",572:"movss dword ptr [rbx + 0x38], xmm0"})
    for k in (322,341):
        s.branch(init,k,"je",582)
    factor = CC+"GetInitialPlayerCashMultiplier"
    for k, callee in ((352,"Player.StateBudget"),(368,"Player.NavalBudgetPercent"),
                      (386,factor),(490,"Player.StateBudget"),(567,"Util.ApplyRandomness")):
        s.call(init,k,callee)
    for method,k,name in ((factor,85,"initial_player_cash_multiplier"),
                          (init,432,"initial_cash_without_fleet_multiplier"),
                          (init,469,"cash_start_part"),(init,505,"cash_start_randomness")):
        m.literal(method,k,name)
        s.call(method,k+7,CC+"Param")
    check(s.referenced(init,246,"f")==f(.01) and s.referenced(factor,97,"f")==1.,"Changed capital scale")
    s.exact(factor,{105:"mov r9d, 0xffffffff",111:"xor r8d, r8d"})
    s.call(factor,123,CC+"GetBaseYearMultiplier")
    # The common slider setter has no distinct recoverable method identity.
    # Verify equal targets and arguments only. Require visible confirmation.
    ui = "CampaignFinancesWindow.Init"
    m.fields("Player",techBudget=140,trainingBudget=148,transportCapacityBudget=156)
    s.exact(ui,{1037:"xorps xmm1, xmm1",1520:"xorps xmm1, xmm1"})
    check(s.referenced(ui,1923,"f")==-1. and len({s.destination(ui,k,"call")
          for k in (1040,1523,1934)})==1,"Different slider arguments")
    for i,(k,site,field) in enumerate(((1456,230,140),(1862,230,148),(2103,181,156)),1):
        target = "CampaignFinancesWindow+<>c__DisplayClass53_0.<Init>b__"+str(i)
        m.delegate(ui,k,target)
        s.exact(target,{site:f"movss dword ptr [rax + {field:#x}], xmm6"})


def verify_game(game):
    s = _Sites(Path(game))
    data = Path(game)/"Ultimate Admiral Dreadnoughts_Data"
    m = _Metadata(s,(data/"il2cpp_data/Metadata/global-metadata.dat").read_bytes())
    _reporter(s,m)
    _copy(s,m)
    _manual(s,m)
    _menu(s,m)
    _inputs(s,m,data)
    return dict(build=evidence.BUILD, fields=m.field_count, generics=m.generic_count, segments=6,
                delegates=s.callbacks, calls=s.calls, branches=s.branches, parameters=len(MULTIPLIERS),
                reset_before_date_call=True, live_reuse_threshold=REUSE_ABOVE, default_saved_limit=SAVE_LIMIT,
                setup_save_call_before_grant=True, world_menu_save_path=True, scroll_visibility_verified=False)


def report(game=None):
    return dict(schema=1, build=evidence.BUILD, split="retrospective-and-synthetic",
                static=verify_game(game) if game is not None else None, observed=coverage(read(WINDOWS)),
                single_clear_examples={str(n):retention(n) for n in (0,32,33,10001,10002)},
                illustration=precision(), complete_transaction_register=None, unmodified_ledger_accepted=False,
                holdout_eligible=False)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--game",type=Path)
    print(json.dumps(report(parser.parse_args().game),sort_keys=True,indent=2,allow_nan=False))
