"""PERF-04. Wall and timer breakdown from verified PERF-03 completed advances."""
from statistics import median
from campaign import design_modes as dm
from campaign.config import check
from tools import mode_integrity as mi
from tools import mode_series as ms


def partition(ui, block):
    """Split by timer containment. Prompt time is a separate overlapping observation."""
    elapsed, timer = ui["elapsed_ms"], block["total_ms"]
    check(ui["timer_ms"]==timer and dm.integer(timer,1) and dm.integer(elapsed,1),
          "Unmatched timer")
    pairs = block["phases_ms"]
    check(tuple(p[0] for p in pairs)==dm.SEQUENCE and
          all(dm.integer(v) for _,v in pairs), "Wrong pass sequence")
    phases = dict(zip(dm.PASSES,(v for _,v in pairs),strict=True))
    named = sum(phases.values())
    check(named <= timer, "Overlapping phases")
    return dict(wall_ms=elapsed, timer_ms=timer, unassigned_in_timer_ms=timer-named,
                wall_minus_timer_ms=elapsed-timer,
                prompt_min_ms=ui["prompt_min_ms"], prompts=ui["prompts"],
                **{k+"_ms":v for k,v in phases.items()})


def turns(tools, evidence, pins, report):
    """Only call with an in-memory result from mi.verify. Recheck file pins on read."""
    result = []
    for pin,run in zip(pins["attempts"],report["runs"],strict=True):
        check(pin["key"] == "V%03d"%run["start"], "Out-of-order start")
        if not run["admitted"] or not run["loader"]["covered"] or not run["stop_seen"]:
            continue
        meta,_,folder,files,_,_ = mi._archive(tools,evidence,pin)
        def take(name):
            return mi._data(folder/name,files[name])
        blocks,_ = ms._timers(take("Player.log"),before_launch=not run["dispatched"])
        for month in range(1,run["completed_maps"]):
            block = blocks[month-1]
            ui = mi._json(take(f"m{month:02d}.json"))
            ms._ui(ui,run["start"],month,run["mode"],block)
            row = dict(start=run["start"],mode=run["mode"],month=month,
                       full_start=int(run["complete_evidence"]),**partition(ui,block))
            measured = mi.counters(mi._json(take(f"c{month:02d}.json")),month)
            counters = measured["ai"]
            design = counters["design"]
            row.update(ai_design_starts=design["visits"]["starts"],
                       ai_design_increases=design["increases"],ai_design_resets=design["resets"],
                       ai_prewarming=counters["prewarming_starts"],
                       ai_create_starts=counters["create"]["visits"]["starts"],
                       ai_simple_refit=counters["generator"]["simple_refit_flag"],
                       ai_waiting=counters["generator"]["need_wait_flag"],
                       other_generator_starts=sum(measured[k]["generator"]["visits"]["starts"]
                                                  for k in ("non_ai","unknown")))
            g = counters["generator"]
            # These are observed calls. No calls recorded cannot establish zero work.
            row.update(ai_generator_starts=g["visits"]["starts"],ai_at_limit=g["at_limit"],
                       ai_unknown_limit=g["unknown_limit"],ai_retry_min=g["retries_lower_bound"],
                       ai_retries_est=g["inferred"]["retries"],ai_refit_visits=counters["refit"]["starts"],
                       ai_booking_calls=counters["booking"]["calls"])
            result.append(row)
    return result


def peaks(rows):
    """Select the longest wall interval per start. Ties go to the earlier month."""
    result = []
    for start in sorted({r["start"] for r in rows}):
        sample = [r for r in rows if r["start"]==start]
        check([r["month"] for r in sample]==list(range(1,len(sample)+1)), "Missing or repeated advance")
        top = max(sample,key=lambda r:r["wall_ms"])
        wall = top["wall_ms"]
        positive = wall >= top["timer_ms"]
        result.append(dict(top,completed_advances=len(sample),
            median_wall_ms=median(r["wall_ms"] for r in sample),
            named_percent=100*(top["timer_ms"]-top["unassigned_in_timer_ms"])/wall if positive else None,
            fleet_percent=100*(top["ManageFleet_ms"]+top["RefitShips_ms"])/wall if positive else None))
    return result


def main():
    import argparse
    import sys
    from pathlib import Path
    from tools.mode_comparison import write

    parser = argparse.ArgumentParser(description=__doc__)
    for arg in ("tools","evidence","pins","game"):
        parser.add_argument("--"+arg,type=Path,required=True)
    parser.add_argument("--peaks",action="store_true")
    args = parser.parse_args()
    private = mi._json(mi.study.checked_file(args.pins).read_bytes())
    mi._fields(private,"hardware protocol pins")
    report = mi.verify(args.tools,args.evidence,private["pins"],hardware=private["hardware"],
                       protocol=private["protocol"],game=args.game,expected=6)
    rows = turns(args.tools,args.evidence,private["pins"],report)
    check(rows,"No completed turn to export")
    write(peaks(rows) if args.peaks else rows,sys.stdout)


if __name__=="__main__":
    main()
