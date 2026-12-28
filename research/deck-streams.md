# Why a rejected deck placement can change another decision

[PERF-19](http://127.0.0.1:8774/#PERF-19) · [Installed call sites](deck-sites.md) · [Executable experiment](../debug/DeckStreams/Streams.cs) · [Results](deck-streams.json)

**Skipping the fifth attempt left every position unchanged and altered both next draws.** This was the first rejected placement in a small, deliberately damaged simulation. The later draw by an unrelated consumer changed, as did the next draw for the vessel. A screenshot or even a full list of positions would miss both changes.

The safe place to experiment offline is the search for the first blocker. The [earlier search benchmark](deck-search.md) used one synthetic draw sequence. This test keeps the search implementations intact but changes how candidates reach them. An independent list-based selector and the ordinary scan are the reference. A compact lazy shuffle feeds the flat array, sparse grid and adaptive grid. Every accepted pair is appended in order. Each query must preserve the first blocking ordinal, including the absence of a blocker.

## What the comparison preserves

The generated deck contains three usable axis-aligned boxes and one zero-width row. The usable weights are in a 2 to 1 to 1 ratio. A synthetic shared stream draws a score, then draws a slot among the remaining entries on demand. The zero row can consume a slot without contributing weight. The selector replaces that slot with the last entry before advancing, and stops at the first positive weight that brings the remaining score to zero or below. Exact powers of two avoid an exhausted sequence. Separate threshold tests cover zero, an exact edge, its successor, the upper endpoint and an unsupported overshoot. [Real nonexact weights](deck-sites.md) can exhaust the list. An unexpected exhaustion stops this experiment.

Given a box, two vessel draws place the candidate. Rejection ends this attempt. A successful pair also draws one of five generated children and a common child scale in 0.05 steps. The second position is mirrored in this simplified geometry. Each refresh starts a fresh vessel stream. The shared stream continues over 40 refreshes with an unrelated consumer before attempts 1, 258, 515 and so on. Both streams use separate seeded .NET generators. The numbers stand for requests with known ownership. Neither generator reproduces Unity state. The two singleton variants either advance or retain that state when a shuffle has one remaining element. The slot selection request exists in both.

The comparison checks draw type, bounds, order, count and result, a combined bit sequence of ownership across both streams, the visited box order, score, selected box, candidate bits, first blocker, child, scale bits, append order and total count at every proposal. It then checks every retained position, the next vessel draw at each boundary and the next outside draw at the end of the 40 refreshes. Drawing an extra global value to verify each boundary would itself change the experiment.

## Six synthetic panels

Every row uses the same 40 modeled limits and 2,011,896 attempts. The limits are conditioned on the [pressure run](section-measure.md). Only the workload distribution came from that calculation. Deck dimensions, placements, heights, random contents, interleaving and the number of children are generated.

| Deck | Singleton advances | Accepted pairs | Attempts after last pair | Scalar distance checks | Adaptive checks |
| --- | --- | ---: | ---: | ---: | ---: |
| Narrow | No | 1,304 | 1,338,307 | 45,087,932 | 4,239,416 |
| Stacked | No | 4,800 | 726,372 | 138,698,550 | 10,988,847 |
| Wide | No | 7,635 | 362,967 | 227,216,823 | 5,277,347 |
| Narrow | Yes | 1,316 | 1,187,158 | 45,360,168 | 4,214,278 |
| Stacked | Yes | 4,770 | 700,965 | 139,515,244 | 11,014,313 |
| Wide | Yes | 7,672 | 459,693 | 229,003,858 | 5,312,699 |

All four implementations agreed on 12,071,376 decisions, including 27,497 accepted pairs. There were 24,197,746 vessel requests and 42,310,815 shared requests including 47,076 unrelated calls before final verification. Per panel, the global output stayed invariant to geometry within each singleton assumption. The local output depended on pair acceptance. Across all panels the scalar scans tested 824,882,575 distances, the sparse grid 39,188,953 and the adaptive grid 41,046,900. These are operation counts. There is no campaign speed estimate.

## Deliberate failures

All seven mutations were detected under each singleton assumption. Eager shuffle, transferring box choice to the vessel, reversing append order, missing the outside call and omitting the scale draw were each detected on attempt one. Moving the first X draw ahead of box selection preserved both individual transcripts and the resulting candidate. The combined order check caught that change on the first attempt. Omitting the first rejected placement was detected on attempt five even though the visible positions still agreed.

In a separate interruption test a move and swap preserve the list length but change its version before attempt 1,024. Each optimized implementation returns to the scan for exactly 13 attempts. An explicit rebuild precedes attempt 1,037. We interrupt after attempt 1,228, advance a separate consumer once and continue with a new vessel for 2,048 attempts. No stale positions or pending charges to either draw sequence survive the boundary. This checks a synthetic owner-mediated edit and termination between calls. Unity callbacks, destruction, aliases, re-entrancy and interrupted mid-call recovery remain outside the test.

**Keep the game path unchanged.** A local list still holds live objects. A valid position cache needs proof of every mutation and read effect. Neither a broad hook shared by other campaign operations nor a callback for every distance test satisfies that condition. See the [measurement decision](deck-sites.md) for alternatives.

## Reproduce

Use Roslyn and a .NET 6 reference/runtime directory with a fresh output path. No game data or mod loader is used.

~~~powershell
.\debug\DeckStreams\Run.ps1 -Compiler $Compiler -Runtime $Runtime -Output $FreshDirectory
python -B -m unittest tests.test_deck_streams tests.test_deck_search tests.test_deck_sites
~~~

The first command runs the comparisons, checks all control failures and writes the JSON. The Python tests reduce the released rows and cross-check limits against the earlier benchmark. The installed instruction check is optional and runs only if ADMIRAL_GAME is set.
