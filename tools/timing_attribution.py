"""PERF-04. Replay the public clocks or reduce verified, detached C02 observer archives."""
from argparse import ArgumentParser
import csv
import json
from math import fsum, isclose
from pathlib import Path
from statistics import median

from campaign.config import check
from campaign.engine import digest
from . import capture_turns, turn_evidence as stock, turn_profile as profile, verify_study as verifier


PUBLIC = Path(__file__).resolve().parents[1]/"research"
STOCK = PUBLIC/"turn-evidence.json"
PILOT = PUBLIC/"turn-attribution.json"
OBSERVATION = PUBLIC/"turn-observation.json"
OBSERVATION_DIGEST = "59bdd5f25b6e856b2f427c63a0f34d2bc551a5db601c60b05748a2c856c4c15d"
STOCK_DIGEST = "d87e32794a89de022ab8c68e1d0d1cc6f5c43b4b1da734152bb741e0269431d7"
PILOT_DIGEST = "108e7d92ff1229a6f1fa258fb1b87de7c73cd15d9f25237e2c7011701d889f92"
REJECTIONS = {"P002":"interrupted_load_save_error", "P003":"ambiguous_popup",
              "P004":"notice_order_unverified", "P005":"runtime_error"}
INTERRUPTED = {4,8,11}


def _equal(a, b):
    return isclose(a, b, rel_tol=1e-12, abs_tol=1e-6)


def _stats(values):
    return dict(n=len(values), minimum=min(values), median=median(values), maximum=max(values))


def _rank(passes):
    return sorted(passes, key=lambda k:-passes[k])


def target(ms, credited=0.):
    """Coverage against the displayed timer. Never turn this arithmetic into a release gate."""
    return dict(timer_ms=ms, operation_ms=credited, unassigned_ms=max(0., ms-credited),
                fraction=min(1., credited/ms) if ms else None,
                gap_to_90_ms=max(0., .9*ms-credited) if ms else None,
                nominal_90=bool(ms and credited >= .9*ms),
                covers_next_ms=bool(ms and credited >= .9*(ms+1)))


def stock_clocks():
    doc = stock.replay(STOCK, 12)
    check(digest(doc) == STOCK_DIGEST, "Different stock series")
    rows = doc["attempts"]
    def compact(r):
        phases = r["passes_ms"]
        label = _rank(phases)[0]
        return dict(attempt=r["attempt"], case=r["case"], cold=r["cold"],
                    interrupted=r["attempt"] in INTERRUPTED, exit_refits=r["exit_refits"],
                    timer_ms=r["timer_ms"], residual_ms=r["timer_residual_ms"],
                    longest_pass=label, target=target(phases[label]),
                    refit_ms=phases["RefitShips"], other_timer_ms=r["timer_ms"]-phases["RefitShips"],
                    map_observed_by_ms=r["free_map_by_ms"], known_prompts_min_ms=r["prompt_min_ms"],
                    remainder_upper_ms=r["remaining_upper_ms"],
                    remainder_minus_timer_ms=r["remaining_minus_timer_ms"],
                    external_wait_ms=None)
    attempts = [compact(r) for r in rows]
    groups = []
    for case in (1,2):
        warm = [r for r in attempts if r["case"] == case and not r["cold"]]
        groups.append(dict(case=case, **{k:_stats([r[k] for r in warm])
                          for k in ("timer_ms","refit_ms","other_timer_ms","map_observed_by_ms")}))
    current = max(attempts, key=lambda r:r["timer_ms"])
    uninterrupted = max((r for r in attempts if not r["interrupted"]), key=lambda r:r["timer_ms"])
    totals = {k:sum(r["passes_ms"][k] for r in rows) for k in stock.PASSES}
    return dict(attempts=attempts, warm=groups, slowest=current,
                slowest_without_interruption=uninterrupted, phase_totals_ms=totals,
                timer_total_ms=sum(r["timer_ms"] for r in rows),
                residual_ms=sum(r["timer_residual_ms"] for r in rows),
                wall_observed_ms=sum(r["free_map_by_ms"] for r in rows),
                prompt_min_ms=sum(r["prompt_min_ms"] for r in rows),
                unassigned_upper_ms=sum(r["remaining_upper_ms"] for r in rows),
                slowest_passes_ms=rows[current["attempt"]-1]["passes_ms"])


def history():
    doc = capture_turns.history()
    with capture_turns.HISTORY.open(encoding="utf-8-sig", newline="") as src:
        row = max(csv.DictReader(src, strict=True), key=lambda r:int(r["Total"]))
    phases = {k:int(row[k]) for k in capture_turns.PHASES}
    name = _rank(phases)[0]
    check(int(row["Total"]) == doc["max_game_total_ms"] == sum(phases.values())+int(row["Residual"]),
          "Changed historical timer")
    return dict(**doc, longest_pass_on_slowest=name, duration_ms=phases[name],
                prior_failure_lines_on_slowest=int(row["PriorFailureLines"]))


def _manage(calls):
    """Credit only the directly observed simple Manage -> GenerateDesigns -> Manage pattern."""
    roots = [c for c in calls if not c["parent"]]
    shape = [(c["kind"],c["state"],c["next"],c["result"]) for c in roots]
    if shape != [("Manage",0,1,1),("GenerateDesigns",0,-1,0),("Manage",1,-1,0)]:
        return None
    nation = roots[0]["nation"]
    if not nation or any(c["nation"] != nation for c in roots):
        return None
    for c in calls:
        if not c["parent"]:
            continue
        if c["kind"] == "Build" and c["parent"] == roots[-1]["id"] and c["nation"] == nation:
            continue
        # Clone has no nation of its own in the pilot. Use only its direct
        # owner-bearing Build parent. Never inherit across a yield or a gap.
        if (c["kind"] == "Clone" and c["nation"] in (None, nation) and
                any(b["kind"]=="Build" and b["id"]==c["parent"] for b in calls)):
            continue
        return None
    return nation


def _interval(nodes, turns, timer, passes, name, rate, unnamed):
    """Only count whole calls between two marker-bearing outer steps."""
    manage = name == "ManageFleet"
    lo, hi = (19,22) if manage else (16,19)
    duration = passes[name]
    empty = dict(target=target(duration), available=False)
    starts = [i for i,r in enumerate(turns) if r["next"] == lo]
    ends = [i for i,r in enumerate(turns) if r["next"] == hi]
    if len(starts) != 1 or len(ends) != 1 or starts[0] >= ends[0]:
        return dict(empty, reason="missing_or_duplicate_marker")
    group = turns[starts[0]:ends[0]+1]
    if (len(group) < 3 or group[1]["next"] != lo+1
            or any(r["next"] != hi-1 for r in group[2:-1])):
        return dict(empty, reason="unknown_outer_sequence")
    a, b = group[0], group[-1]
    expected = sum(passes[k] for k in stock.PASSES[:stock.PASSES.index(name)])
    before = a["reported"] - expected
    after = b["reported"] - (expected+duration)
    low = (b["start"]-a["stop"])*1000/rate
    high = (b["stop"]-a["start"])*1000/rate
    if not (0 <= before <= after <= timer["residual_ms"] and low < duration+1 and high >= duration):
        return dict(empty, reason="inconsistent_phase_markers")
    inner = [r for r in nodes if a["root"] < r["root"] < b["root"]]
    gaps = profile.gaps([a,*inner,b], rate)
    owners, selected, unsupported = {}, [], 0
    for prev, nxt in zip(group,group[1:]):
        if prev["next"] != hi-1 or nxt["state"] != hi-1:
            continue
        calls = [r for r in inner if prev["root"] < r["root"] < nxt["root"]]
        if manage:
            owner, counted = _manage(calls), calls
        else:
            player, counted = profile.player_span(prev, nxt, calls, rate)
            owner = player["nation"] if counted else None
            if any(c["kind"] == "Refit" and c["nation"] != owner for c in calls):
                owner = None
        if owner is None or any(c["id"] in unnamed for c in calls):
            unsupported += 1
            continue
        owners.setdefault(owner, []).extend(counted)
        selected.extend(counted)
    measured = profile.costs(inner, rate)
    used = measured["exclusive_ms"]
    attributed = profile.costs(selected, rate)["exclusive_ms"]
    check(len(set(c["id"] for c in selected)) == len(selected) and
          attributed <= used and _equal(used + gaps["total"]["ms"],low),
          "Exclusive interval does not reconcile")
    return dict(available=True, target=target(duration, attributed),
                lower_ms=low, upper_ms=high, timer_minus_inner_ms=duration-low,
                measured=measured, unattributed_recorded_ms=used-attributed,
                unsupported_segments=unsupported, gap=gaps["total"], by_frame=gaps["by_frame"],
                by_kind=profile.breakdown(selected, rate),
                by_nation={k:profile.breakdown(v, rate) for k,v in sorted(owners.items())},
                generation=profile.generators(inner, rate))


def summarize_trace(meta, rows, block):
    """Numerical reduction. Admission, opening identity and session checks belong to detached()."""
    report = profile.analyze(meta, rows, block)
    issues = set(report["quality_issues"])
    idle = meta["mode"] == "idle"
    if idle:
        issues -= {"incomplete_turn", "refit_boundaries_unavailable", "tracing_off"}
    check(not issues-{"zero_refit_timer"} and not report["outside_turn_calls"] and
          idle == (not rows), "Invalid trace")
    if meta["mode"] == "edges":
        check(all(r["kind"] == "Turn" for r in rows), "Extra operations on edges-only run")
    phases = dict(zip(stock.PASSES, (p[1] for p in block["phases_ms"])))
    result = dict(mode=meta["mode"], phases_ms=phases, timer=report["timer"],
                  longest_pass=_rank(phases)[0], trace=None, intervals={},
                  process_io_bytes={k:report["telemetry"][k] for k in ("read_bytes","write_bytes")},
                  external_wait_ms=None, io_elapsed_ms=None, tracing_overhead_ms=None)
    if idle:
        return result
    rate = meta["frequency"]
    nodes = profile.tree(rows, set())
    turns = [r for r in nodes if r["kind"] == "Turn" and not r["parent"]]
    outer = max(turns, key=lambda r:r["stop"]-r["start"])
    nested = [r for r in nodes if r["root"] == outer["root"]]
    # Preserve the inclusive duration only as a reconciliation subtotal.
    inside = profile.breakdown(nested, rate)
    length = (outer["stop"]-outer["start"])*1000/rate
    wall = report["turn"]
    check(_equal(fsum(x["exclusive_ms"] for x in inside.values()), length)
          and _equal(fsum(p["exclusive_ms"] for p in report["profiles"].values())+wall["untraced_ms"],
                     wall["span_ms"]), "Trace does not reconcile")
    result["trace"] = dict(steps=wall["steps"], span_ms=wall["span_ms"],
        recorded=wall["recorded"], by_kind=report["profiles"], generation=report["generation"],
        largest_step=dict(state=outer["state"], next_state=outer["next"],
                          inclusive_ms=length, by_kind=inside),
        span_thread_cpu_ms=wall["span_thread_cpu_ms"], span_dotnet_bytes=wall["span_dotnet_bytes"],
        span_minus_timer_ms=wall["span_minus_timer_ms"], arm_to_turn_ms=wall["arm_to_turn_ms"],
        return_to_finish_ms=wall["return_to_finish_ms"], gaps=wall["gaps"]["total"],
        largest_gap=wall["gaps"]["largest"][0] if wall["gaps"]["largest"] else None,
        frame_gaps=wall["gaps"]["by_frame"], by_return=wall["gaps"]["by_exit"])
    if meta["mode"] != "edges":
        unknown = {r["id"] for r in rows if r["nation"] != "-" and r["nation"] not in profile.NATIONS}
        for key in ("RefitShips", "ManageFleet"):
            result["intervals"][key] = _interval(nodes, turns, result["timer"], phases, key, rate, unknown)
    return result


def _admit(root, opening, probe, loader):
    """A completed observer record can still have failed at runtime. Fail closed on missing checks."""
    verified = verifier.verify(root, opening, probe, loader)
    count = verified.get("usable_turns")
    check(verified["build"] == stock.BUILD and verified["split"] == verifier.SPLIT
          and type(count) is int and type(verified.get("committed")) is int
          and type(verified.get("measurements")) is list
          and count == verified["committed"] == len(verified["measurements"]) > 0
          and verified.get("same_on_close") is True and verified.get("partial") is False
          and verified.get("save_error") is False and verified.get("runtime_error") is False,
          "No complete error-free observation")
    return verified


def detached(study, opening, probe, loader):
    """Reverify a complete, admitted study and bind every reported row to the seal."""
    root = verifier.folder(study)
    check(root.name not in REJECTIONS, "Excluded pilot")
    stamp = verifier.fingerprint(root/"close.json")
    verified = _admit(root, opening, probe, loader)
    count = verified["usable_turns"]
    blocks = verifier.game_blocks((root/"Player.log").read_text(encoding="utf-8-sig").splitlines())
    check(len(blocks) == count, "Unpaired block")
    months = []
    for i, (block, checked) in enumerate(zip(blocks, verified["measurements"]), 1):
        folder = root/f"m{i:03}"
        meta, rows = profile.read(folder)
        check(block["phases_ms"] == checked["phases_ms"] and meta["mode"] == verified["mode"]
              and meta["from_turn"] == i-1 and len(rows) == checked["slices"], "Changed month")
        month = summarize_trace(meta,rows,block)
        if checked.get("terminal") is not None:
            proof = checked["terminal"]
            month["notice"] = dict(steps=proof["steps"], same_frame=proof["same_frame"],
                                   inside_step_ms=proof["synchronous_notice_ms"], wait_to_input_ms=None)
        months.append(month)
    check(verifier.fingerprint(root/"close.json") == stamp and
          _admit(root, opening, probe, loader) == verified, "Changed study")
    return dict(build=stock.BUILD, split=verifier.SPLIT, mode=verified["mode"], schema=1,
                requested=verified["requested"], historical=verified["historical_format"],
                observer=verified["version"], months=months)


def pilot():
    result = stock.read(PILOT)
    check(digest(result) == PILOT_DIGEST, "Changed public pilot")
    return result


def observation():
    """Quiet P006 control. Do not pool observer versions or infer overhead."""
    result = stock.read(OBSERVATION)
    check(digest(result) == OBSERVATION_DIGEST, "Changed notice observation")
    return result


def _outcome(root):
    """Private comparison only. Preserve the event queue and all other non-timestamp fields."""
    path = root/"m001"/"exit.bin"
    seal = stock.read(verifier.regular(root/"close.json"))
    check(verifier.fingerprint(path) == seal["files"][r"m001\exit.bin"], "Unsealed outcome")
    saved = verifier.snapshot.unpack(path.read_bytes())
    check(type(saved) is list and len(saved) == 35 and verifier.fingerprint(path) ==
          seal["files"][r"m001\exit.bin"], "Changed outcome")
    # The private reader already requires msgpack. Compare canonical encodings
    # to distinguish an altered flag from an integer that compares equal to it.
    import msgpack
    return msgpack.packb(saved[:29]+saved[30:], use_bin_type=True)


def contrast(off, on, order, matched):
    """A signed contrast between verified, externally matched one-month controls."""
    check(order in ("off-first","on-first") and matched is True, "Unmatched controls")
    check(off["mode"] == "idle" and on["mode"] in ("trace","detail","edges")
          and off["observer"] == on["observer"], "Different comparison modes")
    for run in (off, on):
        check(run["build"] == stock.BUILD and run["split"] == verifier.SPLIT and
              run["requested"] == len(run["months"]) == 1 and not run["historical"],
              "Unmatched study")
    a, b = off["months"][0], on["months"][0]
    check(a["trace"] is None and b["trace"] is not None and
          a["mode"] == off["mode"] and b["mode"] == on["mode"], "Unmatched telemetry")
    def delta(u, v):
        return dict(off_ms=u, on_ms=v, delta_ms=v-u, percent=100*(v-u)/u if u else None)
    return dict(order=order, mode=on["mode"],
                total=delta(a["timer"]["total_ms"], b["timer"]["total_ms"]),
                passes={k:delta(a["phases_ms"][k], b["phases_ms"][k]) for k in stock.PASSES},
                residual_delta_ms=b["timer"]["residual_ms"]-a["timer"]["residual_ms"])


def contrasts(pairs):
    """Report observed dispersion, never a bound on a future turn or on unmodified play."""
    if not pairs:
        return dict(pairs=0, tracing_overhead_ms=None, observed_delta_ms=None, stock_overhead_ms=None)
    check(len({r["mode"] for r in pairs}) == 1, "Do not combine observer modes")
    orders = {o:sum(r["order"] == o for r in pairs) for o in ("off-first","on-first")}
    return dict(pairs=len(pairs), mode=pairs[0]["mode"], orders=orders,
                both_orders=all(orders.values()), signed=pairs,
                observed_delta_ms=_stats([r["total"]["delta_ms"] for r in pairs]),
                max_abs_observed_ms=max(abs(r["total"]["delta_ms"]) for r in pairs),
                phase_delta_ms={k:_stats([r["passes"][k]["delta_ms"] for r in pairs]) for k in stock.PASSES},
                tracing_overhead_ms=None, stock_overhead_ms=None)


def paired(paths, opening, probe, loader, matched):
    """Use one opening and identical binaries for the whole comparison. No heuristic pairing."""
    check(matched is True, "Missing independent controls")
    shared = [verifier.checked_file(p) for p in (opening, probe, loader)]
    digests = [verifier.fingerprint(p) for p in shared]
    seen, pairs = set(), []
    for order, left, right in paths:
        a, b = verifier.folder(Path(left)), verifier.folder(Path(right))
        check(a.name != b.name and not seen.intersection((a.name,b.name)), "Reused trial")
        seen.update((a.name,b.name))
        seals = [verifier.fingerprint(p/"close.json") for p in (a,b)]
        off, on = (detached(p, *shared) for p in (a,b))
        pair = contrast(off, on, order, matched)
        check(_outcome(a) == _outcome(b), "Different event or game outcomes")
        check(seals == [verifier.fingerprint(p/"close.json") for p in (a,b)]
              and digests == [verifier.fingerprint(p) for p in shared], "Changed comparison inputs")
        pairs.append(pair)
    return contrasts(pairs)


def report():
    baseline = stock_clocks()
    lab = pilot()
    return dict(build=stock.BUILD, stock=baseline, historical=history(), pilot=lab,
                observation=observation(),
                unusable=REJECTIONS, matched=contrasts([]), stock_slow_operation_profile=None,
                gate=dict(passed=False, needs=["repeated_slow_workload","exclusive_coverage_90_percent",
                          "matched_tracing_controls","separate_no_passage_hook_control",
                          "verified_external_wait_bound"]))


def main():
    parser = ArgumentParser(description=__doc__)
    action = parser.add_mutually_exclusive_group()
    action.add_argument("--study", type=Path, help="Reduce a verified C02 archive")
    action.add_argument("--pair", action="append", nargs=3, metavar=("ORDER","OFF_ROOT","ON_ROOT"),
                        help="Compare one manual idle control with one traced trial")
    parser.add_argument("--matched", action="store_true",
                        help="Attest matched workload, machine, cache class and no passage hook in either trial")
    for flag in ("opening","probe","loader"):
        parser.add_argument("--"+flag, type=Path)
    args = parser.parse_args()
    try:
        shared = (args.opening, args.probe, args.loader)
        if args.pair or args.study:
            check(all(shared), "Missing archive inputs")
        if args.pair:
            result = paired(args.pair, *shared, args.matched)
        elif args.study:
            check(not args.matched, "A single study cannot be matched")
            result = detached(args.study, *shared)
            if args.study.name == "P001":
                check(result == pilot(), "Pilot differs from public reduction")
            if args.study.name == "P006":
                check(result == observation(), "Notice observation differs from public reduction")
        else:
            check(not any(shared) and not args.matched, "Incomplete arguments")
            result = report()
        print(json.dumps(result, allow_nan=False))
    except (ValueError, TypeError, KeyError, ArithmeticError, IndexError, OSError, csv.Error, AttributeError, ImportError):
        parser.error("Attribution inputs incomplete, unmatched or invalid. No timings accepted.")


if __name__ == "__main__":
    main()
