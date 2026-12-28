# Nine fewer acknowledgements in the 1940 opening

PERF-09 · PC build 20510515 · 27 December 2026 · isolated diagnostic copy only

**The switch removed nine clicks.** Both runs used a byte-identical copy of the [German January 1940 opening](opening-timings.md). In the control the observer spent at least 22.486 seconds responding to those nine notices. With the switch enabled none appeared. The game still stopped for two decisions with three answers each. The operator attributed a collision to weather and chose to respect international agreements. The final February menu responded in both runs.

| Observed metric | B01, observe | B02, skip opening |
|---|---:|---:|
| Passage reports received / skipped | 9 / 0 | 9 / 9 |
| All prompts / strategic choices | 24 / 0 | 13 / 2 |
| Minimum observed time answering passage prompts | 22.486 s | 0 s |
| Minimum observed time answering all prompts | 64.402 s | 29.777 s |
| Next Turn dispatch to first unobstructed map observation | 91.140 s | 49.266 s |
| Built-in processing timer, including refits | 8.660 s | 5.229 s |
| Refit phase alone | 3.655 s | 0.274 s |
| Routes open and permitted for Germany at all three readings | 9 / 9 | 9 / 9 |
| Saved route IDs retained in order | 9 / 9 | 9 / 9 |
| Germany active / building on the map | 94 / 25 | 94 / 25 |
| GDP before advancing, billions | 1,412.679 | 1,487.016 |
| Last displayed monthly balance before advancing, millions | +2,789.727 | +3,043.675 |
| February cash after decisions | 7,911,165,952 | 8,166,494,720 |
| Final prestige / unrest | 2 / 0 | 1 / 0 |

**Do not interpret the 41.874-second gap as a speedup.** Refit work alone accounts for 3.381 seconds of the 3.431-second internal difference. The GDP figures already differed before the first eligible notice. Events, trade and decisions differed too. The player saw losses, conflict and alliance reports in the modified run. The first two decision screens were observed by 12.615 and 16.016 seconds. Prompt times are lower bounds at this operator's pace. Both arms include instrumentation. Exclude both from stock timing, balance and holdouts.

## Scope and verification

A check of settings and the saved options found no specific sea passage preference. The compiled canal-opening path updates map state and separately reports to `Ui.ReportCanalOpened(string, Vector3)`. That method queues an introduction. The control presented Kiel, Panama, Suez, Bosporus, Dardanelles, Danish Straits, Oresund, Singapore and Gibraltar in order. The mod can omit this queue entry, including its associated camera move. It does not patch the general popup handler, the event answer method or route logic. Blocked-passage warnings are a separate category. No blocked route, transit voyage or wartime access change was tested.

[The policy](../debug/AdmiralLab/PassagePolicy.cs) checks the private installation, profile, build and method signature. [The trial](../debug/AdmiralLab/PassageTrial.cs) verifies a detached input fingerprint at launch. Use **one verified opening per process**. The in-session checks cover campaign, slot, start year, turn, position in the burst and a one-use set of message fingerprints. A missing switch, unexpected message or journal failure leaves the original notice visible. Only the 1940 case was exercised live. The 1890 seven-message bound has unit coverage only.

The private journal stores fingerprints, counts and state readings instead of player names and message text. On each arm the first read was at least 1.5 seconds after the burst, with two more reads at least eight seconds apart. The route list and player permissions agreed each time. Three samples cannot establish continuous access. The two February saves contained all nine route IDs, as did the separate stock A12 exit.

## Repeat locally

Start from a checked, independent installation copy and empty private profile as specified by the policy. Keep the Steam installation untouched. Confirm isolation with an empty launch, exit and a check of all live profile hashes before bringing in any disposable input. The local tools were [MelonLoader 0.7.5](https://github.com/LavaGang/MelonLoader/releases/tag/v0.7.5), [Unity 2020.3.11 reference assemblies](https://github.com/LavaGang/MelonLoader.UnityDependencies/releases/tag/2020.3.11) and [Cpp2IL preview 21](https://github.com/SamboyCoding/Cpp2IL/releases/tag/2022.1.0-pre-release.21). The reference ZIP lacked an independently published checksum. It was locally inventoried. None of these binaries is part of the repository.

1. Supply absolute local paths to the Roslyn `csc.dll`, the .NET 6 runtime directory and, for the library, the isolated lab with its generated interop references. Use a new output directory for each invocation. The script compiles offline and does not deploy.
2. Place only the trial library in the test copy's Mods directory. In its UserData directory, `AdmiralPassages.input` holds two lines, 1940 and the uppercase SHA-256 of the timing-only January file copied to the test profile's third slot. Set `AdmiralPassages.mode` to `observe`. Keep a monotonic operator trace of the turn and exit normally. Inspect the nine one-button notices first.
3. Archive the control and restore just the verified private input. `AdmiralPassages.approved` holds the opening digest followed by the nine distinct reviewed notice digests, one per line. Set the mode to `skip-opening` for the second process. Preserve decisions, exit, and archive separately. Never derive an approved list from unknown popups.
4. With the game closed, move the private loader entry point, trial library and three switch files to a separate backup. Verify their hashes, run the [stock preflight](playtest.md), recheck the full installation manifest and reload only an approved unmodified timing save. No modified save belongs in the live profile.

```powershell
& ./debug/AdmiralLab/Build.ps1 -Compiler $compiler -Runtime $runtime -Output $tests -Target Tests
& ./debug/AdmiralLab/Build.ps1 -Compiler $compiler -Runtime $runtime -Output $build -Target Passages -Lab $lab
python -B -m tools.passage_trial "$evidence" "$timing"
```

The [offline verifier](../tools/passage_trial.py) rechecks the recorded trials. It reads the B01, B02 and stock-reload subdirectories with their private receipts, the detached C02 opening and A12 exit. It validates the journal against the saved route IDs, observer timing and the game's complete log. Keep those files out of Git.

**Rollback observed.** After disabling the private experiment, all 86 installed files, five live saves and the preceding live log matched their original hashes. The stock A12 save reopened in February 1940 with 94 active, 25 building, 4.4 unrest, −1 prestige and $8,245,954,000 displayed. The menu responded. Quitting without advancing rewrote sections 12, 13, 22, 23 and 29 of this timing save. Its cash and all nine saved route IDs matched. The rewritten copy is archived. Slot 3 was restored byte-for-byte to A12. The protected positions, mission and options passed a second check. Elapsed playtime changed.
