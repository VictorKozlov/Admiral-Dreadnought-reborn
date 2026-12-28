"""ECO-04. Opening income attribution across historical starts, seats and difficulty.

    python -B -m campaign.income_study
    python -B -m campaign.income_study --details

Pricing is table-only. Stock movements in the one clean calibration enter the
separate retrospective comparison. No private data or installation is needed.
"""
from argparse import ArgumentParser
from itertools import product
import json
from math import fsum, isclose
from pathlib import Path

from economy.model import effective
from . import engine, installed, ledger_settlement, national, transport_timing
from .config import check, keys, number, read
from .evidence import BUILD


REFERENCE = Path(__file__).resolve().parents[1] / "examples" / "income-study.json"
DIGEST = "9b28c3ca93c7e1663c81bddbafc84281e7946a2c7bec8a17bd3252bc1024a95d"
NATIONS = transport_timing.NAMES
YEARS = national.STARTS
RATES = {"easy": 1., "normal": 1., "hard": 1.15, "legendary": 1.30}
ROLES = ("human", "ai")
RUSSIA = {1930: "malformed", 1940: "missing"}
ALLY_PROBE = 1_000_000_000


def _modifier(nation, year, text):
    """Keep the damaged 1930 field distinct from the absent sixth field."""
    if not text:
        check(nation == "britain", "Unrecognized blank income series")
        return 1., "default"
    values = [v.strip() for v in text.split(",")]
    if nation == "russia":
        check(len(values) == 5 and values[4] == "1.25 1.5", "Changed Russian input")
        if year in RUSSIA:
            return None, RUSSIA[year]
    else:
        check(len(values) == len(YEARS), "Invalid income series")
    factor = installed.amount(values[YEARS.index(year)])
    check(factor > 0, "Nonpositive income factor")
    return factor, "dated"


def _government(player, year, mods):
    """Independent dated selection. Use the largest party weight unless a party is named."""
    starts = list(map(int, player["yearForGovernmentType"].split(",")))
    regimes = [v.strip() for v in player["governmentTypeOnYear"].split(",")]
    check(len(starts) == len(regimes) and sorted(set(starts)) == starts, "Invalid political timeline")
    regime = max((y, s) for y, s in zip(starts, regimes) if y <= year)[1]
    shares = [installed.amount(v) for v in player["percentParty"].split(",")]
    check(len(shares) == len(installed.PARTIES) and min(shares) >= 0, "Invalid party weights")
    party = regime if regime in installed.PARTIES else installed.PARTIES[shares.index(max(shares))]
    if regime == "AbsoluteMonarchy":
        regional = mods[regime][2]
    elif regime == "ConstitutionalMonarchy":
        regional = (mods[regime][2]+mods[party][2])/2
    else:
        regional = mods[party][2]
    return regime, party, regional


def table_starts(tables):
    """Aggregate by controller directly, without calling installed.prepare or reading a save."""
    check(tables.captured is None and sorted(tables.powers) == list(NATIONS),
          "Expected uncaptured reference tables")
    result = []
    for year in YEARS:
        held = {k: [] for k in NATIONS}
        for key, row in tables.provinces.items():
            owner = row[f"controller_{year}"] or row["controller"]
            if owner in held:
                held[owner].append(key)
        for nation, area in held.items():
            player = tables.powers[nation]
            system, party, region = _government(player, year, tables.mods)
            modifier, source = _modifier(nation, year, player["startingyear_income_mod"])
            certain = possible = 0.
            for key in area:
                row = tables.provinces[key]
                if (not row["oilDiscoveryYear"] or int(row["oilDiscoveryYear"]) > year
                        or installed.amount(row["oilReservesInTurns"] or "0") <= 0):
                    continue
                chance = installed.amount(row["oilDiscoveryBaseChance"] or "0")
                quantity = installed.amount(row["oilCapacity"] or "0")
                if chance == 100:
                    certain += quantity
                elif 0 < chance < 100:
                    possible += quantity
            result.append(dict(year=year, nation=nation, provinces=len(area),
                ports=sum(tables.ports[k] for k in area), government=system, party=party,
                regional_factor=region, base=installed.amount(player["nation_base_income"]),
                modifier=modifier, source=source, oil=certain, potential_oil=possible,
                development=round(fsum(installed.amount(tables.provinces[k]["development"])
                                       for k in area), 6)))
    return result


def price(point, difficulty, role, *, partner=0, fallback=False):
    """A conditional midpoint. Missing Russian inputs produce no strict total."""
    keys(point, "year nation provinces ports government party regional_factor base modifier source oil "
         "potential_oil development")
    year, nation = point["year"], point["nation"]
    check(type(year) is int and year in YEARS and nation in NATIONS and difficulty in tuple(RATES)
          and role in ROLES and type(fallback) is bool, "Unknown start, role or difficulty")
    number(point["provinces"], "province count", 1, 332, True)
    number(point["ports"], "port count", 0, 365, True)
    for field in ("development", "base", "regional_factor", "oil", "potential_oil"):
        number(point[field], field, 0 if field in ("oil", "potential_oil") else .01, 1e12)
    number(partner, "eligible pre-multiplier partner income", 0, 1e12)
    missing = nation == "russia" and year in RUSSIA
    check((point["modifier"] is None) == missing and
          (not missing or point["source"] == RUSSIA[year]), "Ambiguous income factor")
    if not missing:
        number(point["modifier"], "decade factor", .01, 10)
        check(point["source"] == ("default" if nation == "britain" else "dated"),
              "Invalid decade factor source")
    scale = 1 + (year-1890)/5
    difficulty_factor = RATES[difficulty] if role == "ai" else 1.
    outer = scale*difficulty_factor
    # The simulator scales provincial production once locally and the whole
    # country again at the end. See tools.era_study for the 1920 checks.
    raw_regions = point["development"]*100_000_000
    regional = raw_regions*point["regional_factor"]*scale*outer
    oil = point["oil"]*13_000*outer
    allied = partner*.15*outer
    modifier = 1. if missing and fallback else point["modifier"]
    national_base = None if modifier is None else point["base"]*modifier*outer
    total = None if national_base is None else fsum((national_base, regional, oil, allied))
    return dict(year=year, nation=nation, role=role, difficulty=difficulty,
                year_factor=scale, ai_factor=difficulty_factor, source=point["source"],
                uses_fallback=missing and fallback, verified_opening=False,
                national_base=national_base, accumulated_income=0., provincial_income=regional,
                oil_income=oil, allied_income=allied, annual=total,
                regional_government_effect=regional-raw_regions*scale*outer,
                extra_regional_scale_effect=regional-regional/scale,
                possible_extra_oil=point["potential_oil"]*13_000*outer,
                development_half_width=.10*regional, conditional_ally_credit=ALLY_PROBE*.15*outer)


def validate_engine(tables, starts):
    """Check every seat assignment against both no ally and a controlled eligible partner."""
    expected = {(p["year"], p["nation"]): p for p in starts}
    checks = 0
    for year, difficulty, human in product(YEARS, RATES, NATIONS):
        basis, report = installed.prepare(tables, year, dict(human=human, difficulty=difficulty), 0)
        check(report["counts"]["provinces"] == 332 and report["counts"]["ports"] == 365,
              "Incomplete ownership assignment")
        for nation, opening in basis.items():
            point = expected[year, nation]
            fields = ("provinces", "ports", "party", "oil_capacity", "system", "region_gov")
            check(tuple(opening[k] for k in fields) == tuple(point[k] for k in
                  ("provinces", "ports", "party", "oil", "government", "regional_factor")),
                  "Changed political or territorial inputs")
            for gross in (0, ALLY_PROBE):
                role = "human" if human == nation else "ai"
                case = price(point, difficulty, role, fallback=True, partner=gross)
                total, terms = national.income(dict(opening, allied=gross), year, 0)
                for field, value in dict(annual=total, **terms).items():
                    check(isclose(case[field], value, abs_tol=.01, rel_tol=0),
                          f"Income differs for {year} {nation} {difficulty} {role} {field}")
                checks += 1
    return checks


def _compare(point, observed, record, movement):
    nation = point["nation"]
    check(point["year"] == 1890 and record["turn"] == 1 and record["nation"] == nation
          and not record["minor_regions"] and not record["minor_oil"], "Wrong initial calibration")
    actor = "human" if nation == "italy" else "ai"
    estimate = price(point, "normal", actor)
    check(record["base"] == estimate["national_base"] and observed["changed_ownership"] == 0
          and observed["oil_mismatch"] == 0 and point["oil"] == observed["oil_on"]
          and all(point[k] == observed[k] for k in
                  ("provinces", "ports", "government", "party", "regional_factor", "development")),
          "Unresolved ownership, oil or government difference")
    origin, end = record["opening"], record["closing"]
    check(origin["capacity"] == 1 and origin["national"] == 0 and not origin["loss"],
          "Unexpected opening stock")
    base_check = end["national"] / effective(end["raw"], origin["capacity"], 0)
    flow = record["delta"] / effective(origin["raw"], origin["capacity"], 0)
    inferred = record["base"] + flow
    gap = estimate["annual"] - inferred
    shift = -gap/estimate["provincial_income"]
    check(observed["low"]-1e-8 <= 1+shift <= observed["high"]+1e-8,
          "Aggregate regional change outside component range")
    envelope = None
    if movement["inversion"] is not None:
        # First step has no land adjustment or inherited allies. Remove
        # the new national and provincial stocks before comparison.
        check(movement["repriced"] and (not movement["land"] or not movement["land"]["adjustment"]),
              "Initial transport movement requires another input")
        interval = movement["inversion"]
        lower, upper = [interval[k]-record["delta"]-end["national"] for k in ("low", "high")]
        envelope = dict(groups=interval["groups"], low=lower, high=upper,
                        low_error_percent=100*(estimate["annual"]/upper-1),
                        high_error_percent=100*(estimate["annual"]/lower-1))
    return dict(nation=nation, role=actor, midpoint=estimate["annual"], inferred=inferred,
                model_minus_inferred=gap, error_percent=100*gap/inferred,
                implied_regional_shift=shift, national_base_check=base_check-record["base"],
                capacity_extrema=envelope, outside_band=observed["outside"])


def calibration(starts, observed):
    ledger = read(ledger_settlement.REFERENCE)
    ledger_settlement.verify(ledger)
    trace = transport_timing.verified(read(transport_timing.REFERENCE))
    points = {p["nation"]: p for p in starts if p["year"] == 1890}
    comparisons, moving = [], []
    for row in trace["records"]:
        nation = row["nation"]
        m = transport_timing.movement(row)
        if row["turn"] == 1:
            comparisons.append(_compare(points[nation], observed[nation], row, m))
        if m["inversion"] is not None:
            moving.append(m)
    check(len(comparisons) == 10 and len(moving) == 45, "Missing calibration evidence")
    first = ledger["turns"][0]["quote"]
    from_shipping = ledger_settlement.shipping_gdp(first["shipping"], ledger["wealth"])/(1+ledger["wealth"])
    italy = next(c for c in comparisons if c["nation"] == "italy")
    return dict(first_turn=comparisons,
                over_one_percent=[c["nation"] for c in comparisons if abs(c["error_percent"]) > 1],
                italy_shipping_check=from_shipping-italy["inferred"],
                outside={k: sum(v[k] for v in observed.values())
                         for k in ("outside", "outside_no_oil", "outside_neutral")},
                alliance_controls=dict(movements=len(moving), inherited=sum(m["repriced"] for m in moving),
                    arriving=sum(m["final_alliance"] for m in moving),
                    with_partner=sum(m["minor"] > 0 for m in moving),
                    compatible_with_spread=sum(m["minor_deviation"] is not None for m in moving)))


def analyze(doc, *, details=False):
    check(engine.digest(doc) == DIGEST and doc["build"] == BUILD,
          "Expected the verified income aggregate")
    points = doc["starts"]
    check(len(points) == 60 and {(p["year"], p["nation"]) for p in points} == set(product(YEARS, NATIONS)),
          "Incomplete opening grid")
    rows = [price(p, difficulty, role) for p, difficulty, role in product(points, RATES, ROLES)]
    fallbacks = [price(p, difficulty, role, fallback=True)
                 for p, difficulty, role in product(points, RATES, ROLES) if p["modifier"] is None]
    result = dict(schema=1, build=BUILD, scope="Conditional table reconstructions and one calibration family",
                  configurations=len(rows), conditional_totals=sum(r["annual"] is not None for r in rows),
                  matched_engine_checks=doc["engine_checks"], unverified_russian_cases=len(fallbacks),
                  direct_annual_readings=0, calibration_families=1,
                  calibration=calibration(points, doc["calibration"]))
    if details:
        result.update(starts=points, rows=rows, fallback_sensitivity=fallbacks)
    return result


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--details", action="store_true", help="Include all terms and separate fallback cases")
    args = parser.parse_args()
    try:
        print(json.dumps(analyze(read(REFERENCE), details=args.details), indent=2, allow_nan=False))
    except (ValueError, OSError, ArithmeticError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
