# What the refit generator actually reported

[PERF-11](http://127.0.0.1:8774/#PERF-11) · Build 20510515 · [Frozen comparison](refit-comparison.json) · [Design audit](refit-targets.md)

**The AI refit caller supplies no completion subscriber.** On the checked path,
an exhausted generator can still lead to orders. The archived observer measured
the final counter, the booking and linked hull transitions. It did not measure a
callback, its arguments or the particular validation that rejected an attempt.

| Arm | Terminations entering state 20 | Limit reached | Orders after exhaustion | Linked starts on exhausted designs | Within budget, no order |
| --- | ---: | ---: | ---: | ---: | ---: |
| control-light | 1 | 0 | 0 | 0 | 0 |
| nine-trace | 8 | 1 | 1 | 7 | 1 |
| nine-light | 8 | 1 | 1 | 11 | 1 |
| control-trace | 0 | 0 | 0 | 0 | 0 |

Both pressure arms failed strict admission. The 7 light cruisers and 11
destroyers were assigned to designs saved as Erased. This retrospective count
does not establish the cause of erasure or a completed upgrade. Of 17 linked
generators, 15 ended within budget. Two of those had no order. A count of orders
alone would therefore identify the wrong two cases as exhausted.

## Recheck offline

```powershell
python -B -m unittest discover -s tests -p test_refit_callbacks.py
python -B -m tools.refit_callbacks --game $Game --comparison research/refit-comparison.json
```

The [verifier](../tools/refit_callbacks.py) checks the pinned local binary and
metadata without loading the game. Omit `--comparison` for static checks alone.
The optional reduction checks the canonical JSON digest of the four published
arms. It cannot certify a new sample or replace the private seal checks.

## Two independent questions

* **Which result path?** At byte +3258 of the generator's MoveNext, state 20
  tests weight offset, required parts, cost/weight/barbette and technology
  tonnage in order. The fourth rejection also requires a model state other
  than Constructor. Each rejection reaches the counter increment at +6415
  through +6424 on normal return. With a one-try limit the comparison at
  +6431 then leads to the false-result path. Passing reaches the true-result
  path. The regular iterator returns false in both cases because iteration
  has ended. The checker follows the 21 dispatch entries, distinguishes
  yields from normal exits and keeps exception paths out of these deductions.
* **Was anything delivered?** At +2854 in the AI refit MoveNext the first
  explicit argument to `Ship.GenerateRandomShip` at +2947 is cleared. The
  factory captures that argument as `onDone`. Both result paths read the same
  field, at +3968 and +15344. A null reference bypasses the shared call at
  +4004. Only a subscriber would receive `(true, tryN, 0)` or
  `(false, 0, 0)`. The failure argument would be zero even when the final
  counter is one. The generated interop signature is
  `Action<Boolean, Int32, Single>`.

This is conditional control flow on the installed build. It assumes unchanged
iterator fields, ordinary returns, the Win64 calling convention and no outside
writes. Direct field checks cannot rule out an alias write or prove a delegate
invocation. Expected calls on this unchanged path are zero. Observed subscribers,
explicit failure callbacks and per-design reasons remain unknown.

## If a future diagnostic needs a reason

Keep the four arms frozen. In a separately approved observer, bind the yielded
cursor and design once, sample subscriber presence at existing boundaries and
retain the actual counter and limit. Within the same state-20 step, record only
the four naturally executed Boolean returns in order and the direct model state
for the exemption. Stop at the first rejection. Reject missing, nested or
misidentified calls. Two validators have by-reference outputs, so compatibility
requires independent checks before any hook. Never rerun validators, inject a
subscriber or request another draw to fill a gap. A non-null subscriber would
require separate proof of invocation and arguments.
