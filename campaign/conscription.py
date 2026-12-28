"""ECO-12. One-month, read-only diagnostics for decoded schema 53 campaigns.

No search, file access or inference from cash and event amounts. The caller
verifies the detached copy and supplies the state at the instant being priced.
"""
from itertools import combinations

from economy.model import clamp, mix
from . import national, snapshot
from .config import check, identifier, number
from .fleet import single


NORMAL = .015
TENSE = .03


def _high_tension(attitude):
    return attitude <= -60 and attitude != -100


def _relations(save, name):
    check(type(save) is list and len(save) == 35 and save[0] is None and
          type(save[1]) is int and save[1] == snapshot.SCHEMA, "Expected schema 53")
    identifier(name, "subject")
    players = snapshot.index(save[6], 60, "player")
    active_majors = set()
    for key, p in players.items():
        identifier(key, "player")
        check(all(type(p[i]) is bool for i in (2, 3, 4, 5, 50)), "Invalid player flags")
        if p[4] and not p[50]:
            active_majors.add(key)
    check(name in players and not players[name][50], "Unknown or disabled subject")
    seen = set()
    tensions = wars = active = 0
    for row in snapshot.items(save[15], 12, "relation"):
        a, b = snapshot.text_id(row[1]), snapshot.text_id(row[2])
        check(a in players and b in players and a != b, "Invalid relation endpoints")
        pair = tuple(sorted((a, b)))
        check(pair not in seen, "Duplicate diplomatic pair")
        seen.add(pair)
        check(type(row[4]) is bool and type(row[11]) is bool, "Invalid relation flags")
        attitude = row[3]
        number(attitude, "attitude", -100, 100)
        if name not in pair or players[a][50] or players[b][50]:
            continue
        active += 1
        if attitude == -100:
            wars += 1
        elif _high_tension(attitude):
            tensions += 1
    # The supported snapshots contain an unordered pair for every enabled
    # major combination. Missing evidence must not masquerade as calm.
    check(all(pair in seen for pair in combinations(sorted(active_majors), 2)),
          "Incomplete major diplomatic pairs")
    return players[name], dict(active_relations=active, high_tension_relations=tensions,
                               war_relations=wars, peace_rate=TENSE if tensions else NORMAL)


def diplomacy(save: list, name: str) -> dict:
    """Return the rate and counts of active, high-tension and war relations."""
    return _relations(save, name)[1]


def peace_rate(save: list, name: str) -> float:
    """Return the lower end of the mobilization interpolation for this nation."""
    return diplomacy(save, name)["peace_rate"]


def _army_step(bill, state, percent):
    # Player.ReduceConscriptionArmyBudget compares an annual army quote with
    # 33% of the state budget. At equality the upward branch wins.
    threshold = single(single(state) * single(.33))
    return clamp(percent + (-10 if single(bill) > threshold else 10), 25, 100)


def price(save: list, name: str, *, home_population, population, state, military_gov,
          war_turns: int, army_fraction=None) -> dict:
    """Compare annual bills at one boundary, with a supplied TurnsInWar value.

    Current war is a diplomatic condition, distinct from mobilized turns.
    army_fraction overrides the saved funding multiplier for sensitivity only.
    All outputs are numeric or boolean, with no player names or private keys.
    """
    player, facts = _relations(save, name)
    number(home_population, "home population", 1, 10_000_000_000)
    number(population, "total population", home_population, 10_000_000_000)
    number(state, "annual state budget", 1, 1e15)
    number(military_gov, "military multiplier", 0, 10)
    number(war_turns, "mobilized turns", 0, 1_000_000, True)
    number(player[59], "saved army funding percent", 0, 100)
    saved = (player[59] or 100.) / 100
    number(saved, "saved army fraction", .25, 1)
    funding = saved if army_fraction is None else army_fraction
    number(funding, "army fraction", .25, 1)
    basis = dict(home_population=home_population, population=population, military_gov=military_gov,
                 army_fraction=funding)
    at_war = facts["war_relations"] > 0

    def branch(rate):
        annual = national.army_bill(dict(basis, peace_rate=rate), state, war_turns)
        # army_bill uses the turn count as a proxy for current war. Correct
        # just the large-population factor on entry or during demobilization.
        if home_population > 200_000_000 and at_war != bool(war_turns):
            size = mix(1, .2, home_population / 500_000_000)
            annual = annual / size if at_war else annual * size
        capped = clamp(annual, .01, .55 * state)
        return dict(uncapped_annual=annual, annual=capped,
                    next_funding_percent_if_repriced=_army_step(capped, state, funding * 100))

    normal, tense = branch(NORMAL), branch(TENSE)
    chosen = tense if facts["peace_rate"] == TENSE else normal
    return dict(**facts, at_war=at_war, war_turns=war_turns,
                saved_army_fraction=saved, used_army_fraction=funding,
                normal=normal, tense=tense, selected_annual=chosen["annual"],
                annual_difference=tense["annual"] - normal["annual"])


def calibration(save, tables, month: int) -> dict:
    """Reprice one verified snapshot with current stocks and table development.

    This conditional quote deliberately does not reconstruct the earlier cached
    army bill or use the cash sequence, answers, grant amount or reported GDP.
    """
    from economy.model import DEFAULTS, Inputs, Shock, state_budget
    from . import income_trace, installed, italy_inputs

    number(month, "calibration month", 1, 6, True)
    check(type(tables.captured) is dict, "Attach the registered opening first")
    receipt = tables.captured.get("receipt")
    italy_inputs._receipt(receipt)
    income_trace.frame(save, month - 1)
    basis, _ = installed.prepare(tables, 1890, dict(human="italy", difficulty="normal",
                                 snapshot=receipt["opening_hash"]), 0)
    players = snapshot.index(save[6], 60, "player")
    check(players.keys() == tables.players, "Unexpected national roster")
    governments = {n: snapshot.politics(p, tables, p[4]) for n, p in players.items()}
    regions, owners, _ = snapshot.areas(save, tables, players, 1890, governments)
    check(owners == tables.captured["owners"], "Changed territory")
    check({n for n, p in players.items() if p[4]} == basis.keys(), "Unexpected major powers")
    allies = {}
    for row in snapshot.items(save[16], 5, "minor alliance"):
        major, other = snapshot.text_id(row[1]), snapshot.text_id(row[2])
        check(major in basis and other in players and other not in basis and other not in allies,
              "Invalid minor alliance")
        allies[other] = major
    rows = []
    for n in sorted(basis):
        p = players[n]
        check(p[53:55] == [-1, -1], "Requires a peacetime calibration")
        navy = snapshot.navy(p)
        allied = sum(regions[a]["regions"] + regions[a]["oil"] for a in sorted(allies)
                     if allies[a] == n and players[a][5])
        b = {**basis[n], **regions[n], **governments[n], "allied": allied}
        annual, _ = national.income(b, 1890, navy["initial_accumulated"])
        recorded = navy["recorded"]
        x = Inputs(annual=annual, **{k: recorded[k] for k in
                   ("capacity", "loss_income", "wealth", "penalty", "revolution")})
        state = state_budget(x, Shock(), DEFAULTS)[0]
        quote = price(save, n, home_population=b["home_population"], population=b["population"],
                      state=state, military_gov=b["military_gov"], war_turns=0)
        check(not quote["at_war"], "Unexpected active war")
        rows.append(dict(state=state, **quote))
    attitudes = sorted(r[3] for r in save[15] if _high_tension(r[3]) and
                       not any(players[snapshot.text_id(k)][50] for k in r[1:3]))
    return dict(month=month, relations=len(save[15]), tension_attitudes=attitudes,
                major_count=len(rows), tense_major_count=sum(q["peace_rate"] == TENSE for q in rows),
                quotes=sorted(rows, key=lambda q: q["selected_annual"]))
