# Half the turn is inside one part placement loop

[PERF-04](http://127.0.0.1:8774/#PERF-04) · [Six controlled replays](matched-turns.md) · [Operation counts](parts-loop.json) · [Installed checks](../tools/parts_loop.py)

**The best next measurement is inside the part selection loop.** In all six replays there were 182 calls to the part placement iterator. Of these, 146 entered state 2 and returned to state 2. They took 22.2–23.7 seconds, or 50.95–52.29% of the whole interval from dispatch to capture. Removing delays between frames cannot recover time spent inside these calls.

| Replay | All placement | Repeated step | Main-thread CPU in repeated step | Share of dispatch to capture |
|---|---:|---:|---:|---:|
| C006 | 26.249 s | 22.407 s | 21.375 s | 50.95% |
| C010 | 26.250 s | 22.341 s | Unmeasured | 52.29% |
| C011 | 27.536 s | 23.696 s | Unmeasured | 52.18% |
| C007 | 26.413 s | 22.577 s | 21.500 s | 51.31% |
| C008 | 26.393 s | 22.628 s | 21.609 s | 51.78% |
| C009 | 25.979 s | 22.214 s | Unmeasured | 51.20% |

In the three detailed replays, thread CPU represented 95.2–95.5% of the repeated step's time. These clocks overlap. Each interval runs from entry to return, and every observed direct child is subtracted once. C008's disputed fleet phase was excluded. The table uses the independently measured parts and dispatch boundaries. The six rows come from one modified position. All three pairs agree within each pair on the observed call path. The full sequence differs across interventions.

## What repeats

Five complete placement sequences were visible in each run, one French followed by four American. The longest uninterrupted strings of 2 → 2 calls were 22, 25, 42, 25 and 26, in that order. The third sequence alone spent 8.60–8.84 seconds on its 44 repeated steps. These are consecutive observed states and owners. The steps ran as separate roots. There is no verified one-to-one link to a particular generator attempt.

The [installed check](../tools/parts_loop.py) binds the iterator fields, 14 branches and 15 calls on build 20510515. Offsets below are decimal within `Ship.AddRandomPartsNew`'s iterator.

1. The outer wait counter at +4387 compares against 125. On the checked wait path it resets, tests the wait flag and writes state 1 at +4476.
2. At +6433 a local counter and the saved iteration counter start at zero. The saved counter is compared with 125 at +6447. The local counter is incremented and compared with 125 at +6466. Reaching that second limit leads to a yield of state 2 at +21426.
3. State 2 resumes at +2379. It resets the local counter and jumps to the body at +6483. The normal increment at +21325 returns to the saved limit check. Closing a group at +21449 can return to the outer loop at +4282.
4. Candidate work includes placement checks, creating a part, adding it, loading a model, resizing colliders, searching mounts, locating a deck and possibly removing a part. Each call site is a possibility. No per-site counts or durations were recorded.

The [small counter simulation](../tests/test_parts_loop.py) shows why repeated states cannot be counted as duplicate work. Consider two consecutive groups that take the increment path through all 125 passes. The first yields after 124 body visits. The resumption finishes that group and reaches the next group's yield after 125 more visits. One last visit finishes it. The middle call both enters and leaves state 2 while spanning **two different groups**. Early exits, alternate branches, outer waits, nested loops and random calls can change the live path. Multiplying 146 by 125 would give an unsupported attempt count.

## Engineering decision

The [follow-up trial](placement-cost.md) measured 119,869 calls. The most expensive measured child was a placement check. The original plan was to measure the number and exclusive cost of model loads, collider changes, mount searches and placement checks within each group. Check whether inputs to an expensive call actually repeat before caching its result. A cache must account for the current hull, installed parts, attachment geometry and changed candidate state. Preserve each draw and acceptance decision. Parallel execution remains unproven for Unity scene operations. These timings establish neither a safe skip nor a speedup.

Run `python -B -m unittest tests.test_parts_loop`. To reproduce from the private records run `python -B -m tools.parts_loop --lab $Lab --pins $Series --original $FinalPrefix --game $Game`. The command checks the installed build and each archive before aggregating the steps.
