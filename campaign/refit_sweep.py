"""SIM-09 / PERF-11. Refit experiments from anonymous class counts, no Unity.

Replay confirmed starts, compute exact simultaneous workloads by convolution,
then run seeded paired decision trials across independent worker processes.
Only the parent writes a new report. No model count is a game-time forecast.
"""
from argparse import ArgumentParser
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass, replace
from hashlib import sha256
import json
from math import prod
from pathlib import Path
from random import Random
from statistics import median

from . import refit_ai as ai
from .config import check, number, read
from .refit_inputs import CASES, OPPONENTS, POWERS, validate


@dataclass(frozen=True)
class Scenario:
    name: str
    # Ratio of projected funds to naval budget. This is a scenario input.
    coverage: float = 2.0
    capacity: int | None = None
    force: bool = False
    stress: bool = False
    empty_oldest: bool = False
    peak: bool = False
    local_funds: bool = False


SCENARIOS = (
    Scenario("rotation_funded"),
    Scenario("rotation_thin", coverage=.5),
    Scenario("rotation_shared", coverage=.65),
    Scenario("rotation_independent", coverage=.65, local_funds=True),
    Scenario("force_chance", force=True),
    Scenario("all_unpriced", stress=True),
    Scenario("all_reject", stress=True, capacity=0),
    Scenario("all_one", stress=True, capacity=1),
    Scenario("all_four", stress=True, capacity=4),
    Scenario("all_funded", stress=True, capacity=500),
    Scenario("all_largest", stress=True, capacity=500, peak=True),
    Scenario("obsolete_only", stress=True, empty_oldest=True),
)
CHANNELS = ("nations_eligible", "design_trials", "empty_pools", "generator_calls", "requested",
            "modeled_starts", "starts_lower", "starts_upper", "price_checks", "unknown_starts",
            "early_budget_stops", "shared_funds_passes")
DEFAULT_SEED = 20510515


def nation(case, key, scenario):
    """Reconstruct only the facts needed by the decision emulator.

    Table order minus the default row is a scheduling hypothesis. It differs
    from both the raw CSV IDs and the saved list that places Germany first.
    """
    value = case["nations"][key]
    year = case["year"] - 4
    names = [f"Class-{i:03d}!" for i in range(len(value["groups"]))]
    designs = tuple(ai.Design(name, group[0], year)
                    for name, group in zip(names, value["groups"], strict=True))
    priced = scenario.capacity is not None
    # Exclude non-normal opening hulls after the adapter has verified their status.
    # The empty-oldest counterfactual removes all eligible vessels but keeps designs.
    hulls = tuple(ai.Hull(d.name, d.ship_type, year, "Normal", delayed_for_battle=False,
                         monthly_cost=1.0 if priced else None)
                  for d, (_, size) in zip(designs, value["groups"], strict=True)
                  for _ in range(0 if scenario.empty_oldest else size))
    # Half a unit above the limit makes a strict positive remainder allow exactly k fees.
    funds = scenario.capacity+.5 if priced else scenario.coverage
    return ai.Nation(1, len(POWERS), POWERS.index(key), funds, funds/scenario.coverage,
                     value["ai_refit"], designs, hulls)


def selection(d, n, scenario):
    result = ai.evaluate(n, d, stress=scenario.stress, force=scenario.force)
    check(None not in (result.eligible, result.generator_calls, result.requested, result.ai_refit_ship_after),
          "This panel does not resolve a required decision")
    check(not (set(result.missing) - {"hull.monthly_cost"}), "New unsupported inputs in this panel")
    return result


def inputs(case):
    return tuple((s, tuple(nation(case, k, s) for k in OPPONENTS)) for s in SCENARIOS)


def peak_ranks(case):
    return tuple((max(range(len(g)), key=lambda i: g[i][1])+.5)/len(g)
                 for k in OPPONENTS for g in [case["nations"][k]["groups"]])


def trial(scenario, countries, draws, peaks):
    """Use the nation order seen in pilot P001 as a hypothesis. Keep the phase serial."""
    totals = [0]*len(CHANNELS)
    outcomes = Counter()
    active = False
    for n, d, peak in zip(countries, draws, peaks, strict=True):
        if scenario.local_funds:
            active = False
        if scenario.peak:
            d = replace(d, ranks=(peak,)*5)
        r = selection(d, replace(n, ai_refit_ship=active) if active else n, scenario)
        carry = active and r.funds_passed is False and r.eligible and not r.stress
        active = r.ai_refit_ship_after
        outcomes[r.exit] += 1
        for i, v in enumerate((r.eligible, r.trials, r.empty_pools, r.generator_calls, r.requested,
                               r.modeled_starts or 0, r.starts_lower_bound, r.starts_upper_bound,
                               r.price_checks, r.modeled_starts is None, r.affordability_stop is True, carry)):
            totals[i] += int(v)
    if totals[9]:
        totals[5] = None  # Never count unresolved nations as zero.
    return tuple(totals), outcomes


def distribution(freq):
    count = sum(freq.values())
    if not count:
        return None
    pairs = sorted(freq.items())

    def quantile(percent):
        threshold = (percent*count + 99)//100
        base = 0
        for value, copies in pairs:
            base += copies
            if base >= threshold:
                return value
        raise ValueError("Missing distribution mass")

    return dict(n=count, min=pairs[0][0], p50=quantile(50), p95=quantile(95),
                p99=quantile(99), max=pairs[-1][0],
                mean=round(sum(x*y for x, y in pairs)/count, 6))


def exact(case):
    """One uniformly sampled opening design per opponent with the first three gates open.

    A miss visits future years with no matching templates. Nothing further is drawn.
    Multiplicities count every combination without saving or expanding the Cartesian product.
    """
    spectrum = Counter({(0, 0): 1})
    check_count = 0
    per_country = []
    policy = Scenario("enumerated", stress=True)
    for k in OPPONENTS:
        n = nation(case, k, policy)
        local = Counter()
        for i, (_, size) in enumerate(case["nations"][k]["groups"]):
            r = selection(ai.Draws(choices=(i,)), n, policy)
            check(r.generator_calls == int(size > 0) and r.requested == size
                  and r.trials == (1 if size else 5) and r.starts_upper_bound == size
                  and r.starts_lower_bound == 0, "Class compression changed the reference rule")
            local[r.generator_calls, r.requested] += 1
            check_count += 1
        merged = Counter()
        for (g0, h0), mass in spectrum.items():
            for (g1, h1), weight in local.items():
                merged[g0+g1, h0+h1] += mass*weight
        spectrum = merged
        per_country.append(dict(nation=k, choices=len(n.designs), normal=len(n.fleet),
                                no_hulls=local[0, 0], max_requested=max(h for g, h in local)))
    m = sum(spectrum.values())
    check(m == prod(x["choices"] for x in per_country), "Missing design combinations")
    jobs, sizes, attempts = Counter(), Counter(), Counter()
    for (g, h), multiplicity in spectrum.items():
        jobs[g] += multiplicity
        sizes[h] += multiplicity
        attempts[g + (len(OPPONENTS)-g)*5] += multiplicity
    return dict(combinations=m, reference_evaluations=check_count, generator_calls=distribution(jobs),
                requested=distribution(sizes), design_trials=distribution(attempts),
                generator_histogram=[[n, jobs[n]] for n in sorted(jobs)],
                all_nine_share=round(jobs[9]/m, 8), countries=per_country,
                starts_lower=0, starts_upper=max(sizes), seconds=None)


def observed(case):
    obs = case["observations"]
    groups = {}
    for key, predicate in (
            ("no_start", lambda r: not r["starts"]),
            ("one_start", lambda r: r["starts"] == 1),
            ("several_starts", lambda r: r["starts"] > 1)):
        group = [r["phase_ms"] for r in obs if predicate(r)]
        groups[key] = dict(n=len(group), min=min(group), median=median(group), max=max(group)) if group else None
    fits = []
    for r in obs:
        if not r["starts"]:
            continue
        # This is deliberately a feasibility check conditional on the selected class.
        # No price or AI choice is estimated from the resulting number of hulls.
        k = r["nation"]
        n = nation(case, k, SCENARIOS[0])
        matching = [i for i, g in enumerate(case["nations"][k]["groups"])
                    if g == [r["ship_type"], r["active_in_class"]]]
        possibilities = [selection(ai.Draws(0, 1, choices=(i,)), n, SCENARIOS[0]) for i in matching]
        fits.append(dict(attempt=r["attempt"], observed=r["starts"], nation=k,
                         scheduled=POWERS.index(k) == 1,
                         class_consistent=any(x.starts_lower_bound <= r["starts"] <= x.starts_upper_bound
                                              and x.requested == r["active_in_class"] for x in possibilities)))
    return dict(attempts=obs, phase_by_outcome_ms=groups, conditional_replay=fits,
                starts=sum(r["starts"] for r in obs), independent_openings=1,
                cold_attempt=obs[0]["attempt"], measured_generator_calls=None, forecast_accuracy=None)


def stream(seed, year, draw):
    # One common stream per (seed, era, trial), split into fixed-length country blocks.
    rng = Random((seed << 40) + (year << 24) + draw)
    return tuple(ai.Draws(rng.random()*100, .6+.4*rng.random(),
                          ranks=tuple(rng.random() for _ in range(5))) for _ in OPPONENTS)


def _job(args):
    case, seed, lo, hi = args
    arms = inputs(case)
    peaks = peak_ranks(case)
    acc = {s.name: {k: Counter() for k in (*CHANNELS, "additional_calls", "additional_requested",
                                            "outcomes")} for s, _ in arms}
    dig = sha256()
    for i in range(lo, hi):
        draws = stream(seed, case["year"], i)
        baseline = None
        for s, countries in arms:
            measures, outcomes = trial(s, countries, draws, peaks)
            if baseline is None:
                baseline = measures
            stats = acc[s.name]
            stats["outcomes"].update(outcomes)
            for name, value in zip(CHANNELS, measures, strict=True):
                if value is not None:
                    stats[name][value] += 1
            stats["additional_calls"][measures[3]-baseline[3]] += 1
            stats["additional_requested"][measures[4]-baseline[4]] += 1
            dig.update(str((i, s.name, measures, sorted(outcomes.items()))).encode("ascii"))
    return case["year"], lo, acc, dig.hexdigest()


def _summary(acc, draws):
    out = {}
    for s in SCENARIOS:
        a = acc[s.name]
        check(sum(a["outcomes"].values()) == len(OPPONENTS)*draws, "Missing decisions")
        entry = {key: distribution(counts) for key, counts in a.items() if key != "outcomes"}
        entry["outcomes"] = dict(sorted(a["outcomes"].items()))
        entry["multi_generation_turns"] = sum(n for x, n in a["generator_calls"].items() if x >= 2)
        entry["fully_priced"] = s.capacity is not None
        entry["capacity_per_country"] = s.capacity
        entry["funds_to_budget_ratio"] = s.coverage
        entry["carry_funds_flag"] = not s.local_funds
        if s.capacity is None:
            entry["modeled_starts"] = None  # Publish only bounds even if a no-work subset has a known zero.
        else:
            check(entry["modeled_starts"]["n"] == draws, "Unresolved fees in priced scenario")
        out[s.name] = entry
    for name in ("all_reject", "all_one", "all_four", "all_funded"):
        for key in ("generator_calls", "requested"):
            check(out[name][key] == out["all_unpriced"][key], "Post-generation cost altered the design draws")
    check(out["force_chance"]["generator_calls"]["max"] <= 1, "Calendar bypassed by chance override")
    check(out["obsolete_only"]["generator_calls"]["max"] == 0, "Empty fleet generated a design")
    check(out["rotation_independent"]["nations_eligible"]["max"] == 0,
          "France reached the design step without shared eligibility at 0.65 coverage")
    return out


def run(doc, draws=512, workers=1, seed=DEFAULT_SEED):
    validate(doc)
    number(draws, "draws", 1, 1000000, True)
    number(seed, "seed", 0, 2**32-1, True)
    number(workers, "workers", 1, 16, True)
    jobs = [(case, seed, lo, min(lo+128, draws)) for case in doc["cases"] for lo in range(0, draws, 128)]
    totals = {}
    dig = sha256()

    def merge(results):
        for year, lo, groups, token in results:
            dig.update(f"{year}/{lo}/{token}\n".encode("ascii"))
            if year not in totals:
                totals[year] = groups
            else:
                for name, stats in groups.items():
                    for field, counts in stats.items():
                        totals[year][name][field].update(counts)

    if workers == 1:
        merge(map(_job, jobs))
    else:
        with ProcessPoolExecutor(max_workers=min(workers, len(jobs))) as pool:
            merge(pool.map(_job, jobs))
    results = []
    for case in doc["cases"]:
        year = case["year"]
        combos = exact(case)
        sim = _summary(totals[year], draws)
        check(sim["all_largest"]["requested"]["min"] == combos["requested"]["max"],
              "Largest-class stress does not attain the exact bound")
        results.append(dict(year=year, stock=observed(case), simultaneous=combos, simulations=sim))
    return dict(schema=1, build=doc["build"], split="offline-refit-workload", seed=seed, draws_per_year=draws,
                random_stream="Python Random, fixed seven variates per opponent, no cross-policy consumption",
                simulated_turns=draws*len(results)*len(SCENARIOS),
                decisions=draws*len(results)*len(SCENARIOS)*len(OPPONENTS), draw_digest=dig.hexdigest(),
                inputs_digest=sha256(json.dumps(doc, sort_keys=True).encode("ascii")).hexdigest(),
                measured_speedup=None, telemetry_overhead=None, predicted_game_time_ms=None,
                cases=results)


def main():
    p = ArgumentParser(description=__doc__)
    p.add_argument("--cases", type=Path, default=CASES)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--draws", type=int, default=512)
    p.add_argument("--workers", type=int, default=1)
    p.add_argument("--seed", type=int, default=DEFAULT_SEED)
    p.add_argument("--verify", action="store_true", help="Repeat serially before writing")
    args = p.parse_args()
    try:
        check(not args.out.exists(), "Choose a new report")
        doc = read(args.cases)
        report = run(doc, args.draws, args.workers, args.seed)
        if args.verify:
            check(report == run(doc, args.draws, 1, args.seed), "Worker and serial results differ")
        with args.out.open("x", encoding="utf-8", newline="\n") as f:
            json.dump(report, f, indent=2, allow_nan=False)
            f.write("\n")
        print(f"{report['simulated_turns']:,} one-turn cases, {report['decisions']:,} nation decisions")
        print("Serial replay verified" if args.verify else "No serial replay requested")
    except (OSError, TypeError, ValueError, KeyError, IndexError) as exc:
        p.error(str(exc))


if __name__ == "__main__":
    main()
