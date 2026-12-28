"""PERF-03. Read-only routing checks on the pinned installation. No game execution."""
from argparse import ArgumentParser
import json
import re
import struct

from campaign import evidence
from campaign.config import check
from .design_sites import _Sites


POP = "Ui.PopupUI"
REPORT = "Ui.RefreshReports"
SHOW = "MessageBoxUI.Show"
CC = "CampaignController."
TENSION = "Ui.<RefreshTensionMessages>b__726_0"
BLOCKADE = "Ui.<RefreshBlockadeMessages>b__727_0"
START = "Ui.<NewGameUI>b__435_4"
REPORTS = ("TechDiscovery", "War", "Peace", "Alliance", "AllianceBroke", "AllianceBrokeSpecial")
ISSUERS = ("Discovery",) + REPORTS[1:]
ONE = (5, 6, 7, 8, 9, 12)
DECLINE = (15, 22)


def _op(s, method, k, operation, *operands):
    """Check direction, argument register, immediate and field width where relevant."""
    i = s.at(method, k)
    check(i.mnemonic == operation and len(i.operands) == len(operands), "Changed operation")
    for a, wanted in zip(i.operands, operands, strict=True):
        if isinstance(wanted, tuple):
            base, disp, width = wanted
            ok = (a.type == s.mem and i.reg_name(a.mem.base) == base and not a.mem.index
                  and (disp is None or a.mem.disp == disp) and a.size == width)
        elif isinstance(wanted, str):
            ok = a.type == 1 and i.reg_name(a.reg) == wanted
        else:
            ok = a.type == s.imm and a.imm == wanted
        check(ok, "Changed routing operand")
    return i


def _move(s, method, k, to, source):
    _op(s, method, k, "mov", to, source)


def _stack(s, method, k, slot, source):
    _move(s, method, k, ("rsp", slot, 8), source)


class _Layout:
    """IL2CPP v27. Resolve exact nested owners, argument names and instance fields."""

    def __init__(self, s):
        self.s = s
        data = s.types.obj

        def table(i):
            pos, size = struct.unpack_from("<II", data, 8+8*i)
            return memoryview(data)[pos:pos+size]

        self.params = table(10)
        images, nested = table(20), table(15)
        image, = (i for i in range(0, len(images), 40) if s.name(images, i) == "Assembly-CSharp.dll")
        first, count = struct.unpack_from("<II", images, image+8)
        owners = {}
        classes = range(first, first+count)
        for i in classes:
            start, = struct.unpack_from("<i", s.types, 88*i+48)
            size, = struct.unpack_from("<H", s.types, 88*i+72)
            for j in range(start, start+size):
                owners[struct.unpack_from("<I", nested, 4*j)[0]] = i

        def label(i):
            namespace = s.name(s.types, 88*i+4)
            prefix = label(owners[i])+"+" if i in owners else (namespace+"." if namespace else "")
            return prefix + s.name(s.types, 88*i)

        names = {label(i):i for i in classes}
        check(len(names) == len(classes) and names.keys() == s.info.keys(), "Ambiguous class name")
        self.ids = names
        # Consecutive field-offset and type-size table counts in this pinned registration.
        n = struct.pack("<Q", len(s.types)//88)
        anchor, = (m.start() for m in re.finditer(re.escape(n), s.image)
                   if s.image[m.start()+16:m.start()+24] == n)
        self.fields = s.offset(struct.unpack_from("<Q", s.image, anchor+8)[0])
        self.checked = set()

    def field(self, owner, key):
        s = self.s
        i = self.ids[owner]
        j = s.info[owner].fields.index(key)
        base = s.offset(struct.unpack_from("<Q", s.image, self.fields+8*i)[0])
        disp, = struct.unpack_from("<i", s.image, base+4*j)
        check(disp >= 16, "Expected instance field")
        self.checked.add((owner, key))
        return disp

    def enum(self, owner, names):
        s = self.s
        check(tuple(s.info[owner].fields) == ("value__", *names), "Changed enum names")
        start, = struct.unpack_from("<i", s.types, 88*self.ids[owner]+32)
        positions = {i:p for i, _, p in struct.iter_unpack("<iii", s.defaults)}
        for j in range(len(names)):
            pos = positions[start+1+j]
            check(pos >= 0 and struct.unpack_from("<i", s.values, pos)[0] == j, "Changed enum value")

    def signature(self, method, names):
        s = self.s
        owner, key = method.rsplit(".", 1)
        i = self.ids[owner]
        start, = struct.unpack_from("<i", s.types, 88*i+36)
        matching = []
        for j, name in enumerate(s.info[owner].methods):
            if key != name:
                continue
            pos = 32*(start+j)
            p, = struct.unpack_from("<I", s.methods, pos+12)
            size, = struct.unpack_from("<H", s.methods, pos+30)
            matching.append([s.name(self.params, 12*k) for k in range(p, p+size)])
        check(matching == [names.split()], "Changed or overloaded arguments")

    def delegate(self, caller, k, target):
        # Token identity survives native body sharing. The body address alone does not.
        s = self.s
        _move(s, caller, k, "r8", ("rip", None, 8))
        owner, name = target.rsplit(".", 1)
        pos = s.token(caller, k, 3)*32
        actual, = struct.unpack_from("<I", s.methods, pos+4)
        token, = struct.unpack_from("<I", s.methods, pos+20)
        record = s.info[owner]
        check(self.ids[owner] == actual and s.name(s.methods, pos) == name
              and (name, token) in zip(record.methods, record.tokens, strict=True),
              "Changed delegate identity")
        s.address(target)
        s.callbacks += 1


def _menu(s, t):
    select = "Ui.<NewGameUI>b__435_2"
    owner = "Ui+<>c__DisplayClass435_0"
    begin = owner+".<NewGameUI>b__6"
    window = "UISaveLoadWindow"
    show, action = window+".ShowLoadWindow", window+".DoAction"
    t.enum(window+"+SaveWindowType", ("Missions", "Custom", "Campaign"))
    t.signature(show, "type customHeader onSelected onDelete allowLoadOnEmptySlot loadButtonText slotAmount showWaitScreen")
    s.call("Ui.Refresh", 78, "Ui.NewGameUI")
    _move(s, "Ui.NewGameUI", 949, "rax", ("rdi", t.field("Ui", "NewGameWindow"), 8))
    _move(s, "Ui.NewGameUI", 962, "rcx", ("rax", t.field("CampaignNewGame", "StartCampaign"), 8))
    t.delegate("Ui.NewGameUI", 994, select)
    t.delegate(select, 316, START)
    _move(s, select, 326, "rsi", "rax")
    _op(s, select, 423, "xor", "ecx", "ecx")
    _move(s, select, 430, "r9", "rsi")
    _op(s, select, 443, "lea", "edx", ("rcx", 2, 4))
    _move(s, select, 455, ("rsp", 40, 1), 1)
    _stack(s, select, 460, 32, "rcx")
    s.call(select, 468, show)
    chosen = t.field(window, "customSlotSelectedAciton")
    loading = t.field(window, "isSaveMode")
    category = t.field(window, "currentType")
    _move(s, show, 31, "r15", "r9")
    _move(s, show, 37, "esi", "edx")
    _move(s, show, 383, ("rdi", category, 4), "esi")
    _op(s, show, 836, "movzx", "eax", ("rsp", 104, 1))
    _move(s, show, 841, ("rdi", t.field(window, "allowLoadOnEmpty"), 1), "al")
    s.memory(show, 897, "rdi", chosen)
    _move(s, show, 904, ("rcx", 0, 8), "r15")
    _move(s, show, 937, ("rdi", loading, 1), 0)
    empty = t.field("UISaveBattleSlot", "isEmpty")
    _op(s, "UISaveBattleSlot.IsEmpty", 0, "movzx", "eax", ("rcx", empty, 1))
    _op(s, action, 356, "cmp", ("rdi", loading, 1), 0)
    s.branch(action, 360, "jne", 1089)
    _op(s, action, 378, "cmp", ("rdx", empty, 1), 0)
    s.branch(action, 382, "je", 390)
    _op(s, action, 384, "cmp", ("rdi", category, 4), 2)
    s.branch(action, 388, "jne", 411)
    _move(s, action, 390, "rcx", ("rdi", chosen, 8))
    s.destination(action, 406, "call")
    t.delegate(START, 274, begin)
    _move(s, START, 301, ("rdi", t.field(owner, "startNewCampaign"), 8), "rbx")
    _move(s, START, 314, "rax", ("rdi", t.field(owner, "slot"), 8))
    _op(s, START, 327, "cmp", ("rax", empty, 1), 0)
    s.branch(START, 331, "je", 380)
    _move(s, START, 333, "rcx", ("rdi", t.field(owner, "startNewCampaign"), 8))
    s.destination(START, 348, "call")
    s.call(START, 808, SHOW)
    _move(s, begin, 126, "rax", ("rbx", t.field(owner, "slot"), 8))
    _move(s, begin, 168, "eax", ("rax", t.field("UISaveBattleSlot", "SlotIndex"), 4))
    _move(s, begin, 171, ("rcx", t.field("GameManager", "currentCampaignSlotIndex"), 4), "eax")
    for k, target in ((202, "GameManager.OnNewCampaign"), (344, "CampaignNewGame.GetMainPlayer"),
                      (380, "CampaignNewGame.GetCreateOwnFleet"), (416, "CampaignNewGame.GetUseHistoricalAi"),
                      (522, CC+"Init")):
        s.call(begin, k, target)
    s.call(begin, 602, window+".Close", "jmp")


def _message(s, t):
    """Follow presentation callbacks through the queue. Empty cancel text is a separate channel."""
    present, setter = "MessageBoxUI.ShowMessage", "MessageBoxUI.Set"
    queue = "MessageBoxUI+MessageBoxQueue"
    closure = "MessageBoxUI+<>c__DisplayClass23_0"
    t.signature(SHOW, "header text image backround ok cancel onConfirm onCancel onShow onSliderValueChanged "
                "scrollData canBeClosed skipUiRefresh showShipToolTip ship")
    t.signature(setter, "header text image backround scrollData ok cancel onConfirm onCancel onShow "
                "onSliderValueChanged canBeClosed skipUiRefresh showShipToolTip ship widthOffset")
    s.call("Ui.Refresh", 283, present)
    s.call(present, 847, setter)
    for j, (field, put, reg) in enumerate((("Cancel", 330, "rcx"), ("OnConfirm", 347, "rdx"),
                                           ("OnCancel", 364, "r8"), ("OnShow", 398, "r9"))):
        offset = t.field(queue, field)
        _move(s, SHOW, put, "rdx", ("rsp", 88+8*j, 8))
        s.memory(SHOW, put+5, "rbx", offset)
        _move(s, SHOW, put+9, ("rcx", 0, 8), "rdx")
        _move(s, present, 430+4*j, reg, ("rbx", offset, 8))
        _stack(s, present, 824-8*j, 56+8*j, reg)
    for name, k, load in (("onConfirm", 319, 240), ("onCancel", 354, 248)):
        _move(s, setter, k, "rdx", ("rsp", load, 8))
        s.memory(setter, k+8, "rdi", t.field(closure, name))
        _move(s, setter, k+12, ("rcx", 0, 8), "rdx")
    _move(s, setter, 434, "rcx", ("rsp", 256, 8))
    s.branch(setter, 445, "je", 462)
    s.destination(setter, 457, "call")
    _move(s, setter, 1424, "rsi", ("rsp", 232, 8))
    s.branch(setter, 1444, "je", 1493)


def _notice(s, t, method, k, target, owner, register, zero, show):
    """Single confirm with empty cancel, no onShow or slider in these call slots."""
    t.delegate(method, k, target)
    _move(s, method, k+10, "rdx", owner)
    _move(s, method, k+16, register, "rax")
    s.destination(method, k+19, "call")
    for j, source in enumerate((zero, register, zero, zero, zero)):
        _stack(s, method, show-10-5*j, 40+j*8, source)
    s.call(method, show, SHOW)


def _bulletins(s, t):
    campaign = "Ui.RefreshCampaignUI"
    s.call("Ui.Refresh", 293, campaign)
    for j, target in enumerate(("TensionMessages", "BlockadeMessages", "Events", "Battles", "Reports")):
        s.call(campaign, 283+10*j, "Ui.Refresh"+target)
    tension, blockade = "Ui.RefreshTensionMessages", "Ui.RefreshBlockadeMessages"
    for method, k, end in ((tension, 168, 589), (blockade, 304, 1948)):
        s.call(method, k, "GameManager.get_IsWorld")
        s.branch(method, k+7, "je", end)
        s.call(method, k+45, "BasePopupWindow.get_IsAnyPopupActive")
        s.branch(method, k+52, "jne", end)
        s.call(method, k+90, "GameManager.get_IsWorld")
        s.branch(method, k+97, "je", end)
    s.call(CC+"CheckTension", 8730, "Ui.ReportAreaTension")
    area = t.field("Ui", "areaTension")
    s.memory("Ui.ReportAreaTension", 51, "rdi", area)
    _move(s, "Ui.ReportAreaTension", 61, ("rcx", 0, 8), "rbx")
    s.memory(tension, 271, "rbx", area)
    s.memory(tension, 459, "rbx", area)
    _op(s, tension, 489, "xor", "eax", "eax")
    _notice(s, t, tension, 428, TENSION, "rbx", "rdi", "rax", 560)
    s.memory(TENSION, 44, "rbx", area)
    _move(s, TENSION, 61, ("rcx", 0, 8), "rdx")
    _move(s, TENSION, 97, ("rbx", t.field("Ui", "refreshPending"), 1), 1)
    for k in (1339, 7087, 10586):
        s.call(CC+"CheckBlockade", k, "Ui.ReportBlockade")
    queue = t.field("Ui", "newBlockades")
    s.memory("Ui.ReportBlockade", 93, "rdi", queue)
    s.memory(blockade, 415, "r15", queue)
    s.call(blockade, 958, "CampaignCountryInfoUI.OnBlockadeRemoved")
    s.call(blockade, 1659, "CampaignBlockade.GetBlockadeStatus")
    for k in (576, 1023, 1294):
        _op(s, blockade, k, "xor", "ebx", "ebx")
    _notice(s, t, blockade, 1777, BLOCKADE, "r15", "rdi", "rbx", 1903)

    t.enum("Ui+Message+Type", REPORTS)
    queue, code = t.field("Ui", "reportMessages"), t.field("Ui+Message", "type")
    s.call(CC+"UpdatePlayerTech", 1436, "Ui.ReportDiscovery")
    s.call(CC+"AdjustAttitude", 4162, "Ui.ReportWar")
    s.call(REPORT, 695, "GameManager.get_IsWorld")
    s.branch(REPORT, 702, "je", 7648)
    s.call(REPORT, 7062, "TechnologyData.GetName")
    s.call(REPORT, 7108, "Ui.GetTechDescription")
    _op(s, REPORT, 6411, "xor", "r15d", "r15d")
    _op(s, REPORT, 6491, "xor", "r13d", "r13d")
    for j, kind in enumerate((1, 2, 3, 4, 5, 0)):
        issue = "Ui.Report"+ISSUERS[kind]
        store = (201, 186, 230, 230, 230, 238)[kind]
        _move(s, issue, store, ("rbx", code, 4), kind)
        s.memory(issue, (157, 142, 186, 186, 186, 194)[kind], "r14" if not kind else "rbp", queue)
        add = (235, 235, 264, 264, 264, 287)[kind]
        check(s.destination(issue, add, "call") == s.destination("Ui.ReportWar", 235, "call"),
              "Different report insertion")
        s.memory(REPORT, (786, 1960, 2945, 4047, 5149, 6501)[j], "rdi", queue)
        s.call(REPORT, (1007, 2180, 3165, 4267, 5369, 6721)[j], "MessageBoxUI.IsAnyActive")
        s.call(REPORT, (1052, 2225, 3210, 4312, 5414, 6811)[j], "GameManager.get_IsWorld")
        pred = "Ui+<>c.<RefreshReports>b__719_"+str(j)
        t.delegate(REPORT, (904, 2077, 3062, 4164, 5266, 6618)[j], pred)
        _op(s, pred, 9, "cmp", ("rdx", code, 4), kind)
        _op(s, pred, 13, "sete", "al")
        owner = "Ui+<>c__DisplayClass719_"+str(j)
        callback = owner+".<RefreshReports>b__"+str(j+6)
        k = (1819, 2804, 3906, 5008, 6357, 7478)[j]
        if j < 4:
            _op(s, REPORT, k+54, "xor", "eax", "eax")
        args = (("r14", "r15", "rax"),)*4 + (("r15", "rbx", "r15"), ("rsi", "rdi", "r13"))
        _notice(s, t, REPORT, k, callback, *args[j], (1945, 2930, 4032, 5134, 6486, 7603)[j])
        _move(s, callback, 37, "rax", ("rbx", t.field(owner, "<>4__this"), 8))
        _move(s, callback, 46, "rcx", ("rax", queue, 8))
        _move(s, callback, 65, "rdx", ("rbx", t.field(owner, "message"), 8))
        check(s.destination(callback, 69, "call") ==
              s.destination("Ui+<>c__DisplayClass719_0.<RefreshReports>b__6", 69, "call"),
              "Different report queue action")
        s.call(callback, 93, "Ui.Refresh", "jmp")


def _event(s, t):
    init = "CampaignEventUI.Init"
    selection = "CampaignEventUI+<>c__DisplayClass9_1"
    parent = "CampaignEventUI+<>c__DisplayClass9_0"
    callback = selection+".<Init>b__0"
    t.signature(init, "e onSelect")
    t.signature(CC+"AnswerEvent", "ev answer")
    s.call("Ui.RefreshEvents", 141, "GameManager.get_IsWorld")
    s.call("Ui.RefreshEvents", 201, "BasePopupWindow.get_IsAnyPopupActive")
    s.call("Ui.RefreshEvents", 424, "Player.get_events")
    t.delegate("Ui.RefreshEvents", 470, "Ui.<RefreshEvents>b__728_0")
    s.call("Ui.RefreshEvents", 511, init)
    _op(s, init, 1137, "xor", "edx", "edx")
    s.call(init, 1139, "EventX.Text")
    outer, question = t.field(selection, "CS$<>8__locals1"), t.field(parent, "e")
    choice = t.field(selection, "answer")
    _move(s, init, 1843, "rcx", ("rax", outer, 8))
    _move(s, init, 1856, "rcx", ("rcx", question, 8))
    _move(s, init, 1872, "rdx", ("rax", choice, 8))
    s.call(init, 1876, "EventX.Text")
    t.delegate(init, 1992, callback)
    _move(s, init, 2022, "rdx", "rdi")
    check(s.destination(init, 2028, "call") == s.destination("Ui.NewGameUI", 1036, "call"),
          "Different listener registration")
    _move(s, callback, 84, "rdx", ("rbx", outer, 8))
    _move(s, callback, 102, "r8", ("rbx", choice, 8))
    _move(s, callback, 109, "rdx", ("rdx", question, 8))
    s.call(callback, 113, CC+"AnswerEvent")
    s.call(callback, 175, "CampaignEventUI.ClearAnswers")


def _alias(j):
    return "Ui.<PopupUI>b__429_"+str(j)


def _flag_body(s, t):
    # Check the entire short shared body and both paths through the lazy guard.
    name = _alias(5)
    labels = {_alias(j) for j in (*ONE, 11, *DECLINE)}
    others = {BLOCKADE, "Ui.ShipListSelect", "Ui.SubmarineListSelect"}
    entry = s.address(name)
    check(s.targets[entry] == labels | others and all(s.address(n) == entry for n in labels | others),
          "Changed shared callback group")
    _op(s, name, 0, "push", "rbx")
    _op(s, name, 2, "sub", "rsp", 32)
    read = _op(s, name, 6, "cmp", ("rip", None, 1), 0)
    _move(s, name, 13, "rbx", "rcx")
    _move(s, "Ui.Refresh", 536, ("rbx", t.field("Ui", "refreshPending"), 1), 1)
    s.branch(name, 16, "jne", 50)
    _op(s, name, 18, "lea", "rcx", ("rip", None, 8))
    check(s.destination(name, 25, "call") == s.destination("Ui.ReportDiscovery", 603, "call"),
          "Unexpected initialization call")
    write = _op(s, name, 30, "mov", ("rip", None, 1), 1)
    check(read.address+read.size+read.operands[0].mem.disp ==
          write.address+write.size+write.operands[0].mem.disp, "Different initialization guard")
    for start, receiver in ((37, "rbx"), (50, "rcx")):
        _move(s, name, start, (receiver, t.field("Ui", "refreshPending"), 1), 1)
        _op(s, name, start+7, "add", "rsp", 32)
        _op(s, name, start+11, "pop", "rbx")
        _op(s, name, start+12, "ret")
    k = 0
    for expected in (0, 2, 6, 13, 16, 18, 25, 30, 37, 44, 48, 49, 50, 57, 61, 62):
        check(k == expected, "Unreviewed callback instruction")
        k += s.at(name, k).size
    check(k == 63, "Unexpected callback extent")


def _popups(s, t):
    _flag_body(s, t)
    s.call("Ui.Refresh", 323, POP)
    _move(s, POP, 51, "r14", "rcx")
    _op(s, POP, 2905, "xor", "esi", "esi")
    # Shared state at issuer and presentation. Only the first seven are confirm callbacks.
    routes = (
        (5, "SalvagedCrew", 291, "r15", "salvagedCrew", 4599, 4923, 5015, "rdi", 5050),
        (6, "TrLoses", 349, "r13", "trLosesInfo", 5914, 6208, 6338, "rdi", 6364),
        (7, "MinesfieldDamage", 76, "rbx", "minesFieldDamageInfo", 5125, 5719, 5832, "rdi", 5863),
        (8, "UnrestrictedTrLoses", 1413, "r15", "unrestrictedTrLoses", 6439, 6781, 6873, "rbx", 6900),
        (9, "LowCrewShips", 119, "rdi", "lowCrewShipsInfo", 6951, 7319, 7587, "r12", 7627),
        (11, "CanalOpened", 76, "rbx", "openedCanals", 7702, 8066, 8158, "rbx", 8190),
        (12, "MinorAlliance", 76, "rbx", "minorAlliances", 8361, 9033, 9125, "rbx", 9152),
        (15, "WarshipTrade", 217, "r14", "warshipTrade", 9201, 11560, 11647, "rdi", 11695),
        (22, "ColonialConquest", 189, "r14", "colonialConquestMessages", 12706, 13804, 13891, "r15", 13939),
    )
    for j, report, put, base, field, read, k, arg, register, show in routes:
        disp = t.field("Ui", field)
        s.memory("Ui.Report"+report, put, base, disp)
        s.memory(POP, read, "r14", disp)
        _move(s, POP, k-6, register, "rax")
        t.delegate(POP, k, _alias(j))
        _move(s, POP, k+7, "rdx", "r14")
        s.destination(POP, k+13, "call")
        s.call(POP, show, SHOW)
        if j in DECLINE:
            _stack(s, POP, arg, 56, register)
            _stack(s, POP, arg+18, 40, "rax")
        else:
            _stack(s, POP, arg, 48, register)
            _stack(s, POP, arg+5, 40, "rsi")
            _stack(s, POP, arg-5, 56, "rsi")
            _stack(s, POP, arg-10, 64, "rdi" if j == 9 else "rsi")
            _stack(s, POP, arg-15, 72, "rsi")
    _move(s, POP, 7440, "rdi", "rax")
    t.delegate(POP, 7450, "Ui+<>c.<PopupUI>b__429_10")
    s.call(CC+"OpenCanal", 318, "Ui.ReportCanalOpened")
    s.call(CC+"CheckMinorAlliances", 1640, "Ui.ReportMinorAlliance")
    t.signature("Ui.ReportCanalOpened", "message canalPosition")


def _active(s, t):
    trade = CC+"CheckForWarshipTrade"
    build = "CampaignController+<>c__DisplayClass126_2.<CheckForWarshipTrade>b__3"
    wrap = "CampaignController+<>c__DisplayClass126_4"
    trigger = wrap+".<CheckForWarshipTrade>b__4"
    t.delegate(trade, 2271, build)
    _move(s, trade, 2261, "rbx", "rax")
    _move(s, trade, 2298, ("r13", t.field(wrap, "build"), 8), "rbx")
    t.delegate(trade, 2759, trigger)
    _move(s, trade, 2749, "rdi", "rax")
    _move(s, trade, 2766, "rdx", "r13")
    _stack(s, trade, 2795, 40, "rdi")
    s.call(trade, 2817, "Ui.ReportWarshipTrade")
    t.signature("Ui.ReportWarshipTrade", "major minor design amount onConfirm")
    _move(s, trigger, 52, "rcx", ("rbx", t.field(wrap, "build"), 8))
    _move(s, trigger, 79, "dl", 1)
    s.destination(trigger, 81, "call")
    s.call(build, 244, "PlayerController.BuildShipsFromDesign")
    s.call(build, 1012, "Ui.ReportMessage")
    offer = "Ui+<>c__DisplayClass429_0"
    accept = offer+".<PopupUI>b__14"
    t.delegate(POP, 11524, accept)
    _move(s, POP, 11518, "rbx", "rax")
    _stack(s, POP, 11652, 48, "rbx")
    commit = t.field("Ui+WarshipTradeMessage", "OnConfirm")
    s.memory("Ui.ReportWarshipTrade", 194, "rbx", commit)
    _move(s, accept, 37, "rax", ("rbx", t.field(offer, "trade"), 8))
    _move(s, accept, 46, "rcx", ("rax", commit, 8))
    s.memory(accept, 62, "rbx", t.field(offer, "design"))
    s.memory(accept, 66, "rbx", t.field(offer, "profit"))
    s.destination(accept, 76, "jmp")

    threat = CC+"CheckMinorNationThreat"
    for k, arg, call, owner, suffix, create in ((4728, 4770, 4802, 3, 10, 78), (7063, 7104, 7126, 5, 18, 79)):
        issue = f"CampaignController+<>c__DisplayClass138_{owner}.<CheckMinorNationThreat>b__{suffix}"
        t.delegate(threat, k, issue)
        _move(s, threat, k-6, "r14", "rax")
        _stack(s, threat, arg, 40, "r14")
        s.call(threat, call, "Ui.ReportColonialConquest")
        s.call(issue, create, CC+"CreateConquestEvent")
    t.signature("Ui.ReportColonialConquest", "minor major province taskForceTonnage onConfirm special")
    group = "Ui+<>c__DisplayClass429_2"
    accept = group+".<PopupUI>b__21"
    t.delegate(POP, 13768, accept)
    _move(s, POP, 13762, "rdi", "rax")
    _stack(s, POP, 13896, 48, "rdi")
    commit = t.field("Ui+ColonialConquest", "OnConfirm")
    s.memory("Ui.ReportColonialConquest", 162, "rbx", commit)
    _move(s, accept, 4, "rcx", ("rcx", t.field(group, "conquest"), 8))
    _move(s, accept, 13, "rcx", ("rcx", commit, 8))
    invoke = s.destination(START, 348, "call")
    check(s.destination(accept, 28, "jmp") == invoke, "Unexpected conquest action")

    t.signature("Ui.ReportMessage", "header data ok cancel onConfirm onCancel")
    queue = t.field("Ui", "simpleMessage")
    s.memory("Ui.ReportMessage", 213, "rbp", queue)
    s.memory(POP, 11757, "r14", queue)
    group = "Ui+<>c__DisplayClass429_1"
    check(t.field(group, "msg") == 16, "Unexpected message layout")
    s.branch(POP, 12269, "jge", 12448)
    s.branch(POP, 12443, "jmp", 12602)
    for j, k in ((17, 12483), (18, 12519), (19, 12322), (20, 12358)):
        wrapper = group+".<PopupUI>b__"+str(j)
        t.delegate(POP, k, wrapper)
        _move(s, POP, k-6, "rbx" if j % 2 else "r15", "rax")
        _move(s, POP, k+7, "rdx", "rdi")
        field = "OnConfirm" if j % 2 else "OnCancel"
        _move(s, wrapper, 9, "rcx", ("rcx", t.field("Ui+ReportMessageStruct", field), 8))
        _op(s, wrapper, 13, "test", "rcx", "rcx")
        s.branch(wrapper, 16, "je", 25)
        check(s.destination(wrapper, 20, "call") == invoke, "Unexpected message action")
        _move(s, wrapper, 25, "rcx", ("rbx", t.field(group, "<>4__this"), 8))
        s.call(wrapper, 44, "Ui.Refresh", "jmp")
    _stack(s, POP, 12612, 56, "r15")
    _stack(s, POP, 12617, 48, "rbx")
    s.call(POP, 12657, SHOW)


def verify(game):
    """All checks must pass before any aggregate is returned. No campaign admission."""
    s = _Sites(game)
    t = _Layout(s)
    for verify_part in (_menu, _message, _bulletins, _event, _popups, _active):
        verify_part(s, t)
    return dict(schema=1, build=evidence.BUILD, split="static-ui-routing",
                admitted_trials=0, eligible_for_timing=False, observed_choices=None,
                checked=dict(instructions=len(s.observed), named_fields=len(t.checked),
                             direct_calls=s.calls, branch_targets=s.branches, delegates=s.callbacks),
                menu=dict(campaign_selector=True, empty_route=True, occupied_prompt_separate=True),
                reports=dict(types=list(REPORTS), presentation_order=[*REPORTS[1:], REPORTS[0]],
                             tech_and_war_issuers=True, confirmed_queue_action_and_refresh=6,
                             tension_updates_area_text=True, blockade_shares_refresh_flag_body=True),
                popups=dict(shared_flag_aliases=9, shared_field="refreshPending",
                            single_button_candidates=list(ONE), additional_on_show=[9],
                            separate_canal_confirm=[11], trade_and_conquest_cancel=list(DECLINE),
                            active_alternatives=["ship_build", "conquest_event"],
                            simple_wrapper_pairs=[[17, 18], [19, 20]], simple_null_action_skip=True),
                event=dict(text_sites=2, captured_answer=True, answer_before_clear=True),
                runtime_admission=None, equivalence=None)


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--game", required=True)
    args = parser.parse_args()
    try:
        report = verify(args.game)
    except (ImportError, OSError, ValueError, KeyError, IndexError, struct.error):
        parser.exit(2, "No sites accepted. Check prerequisites and pinned build.\n")
    print(json.dumps(report, sort_keys=True, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
