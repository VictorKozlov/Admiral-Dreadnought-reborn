# Campaign experiments from the installed game

**The runner can now calculate national income from the installation.** It reads the historical tables, prices the opening and then advances the monthly financial model for ten major powers. It runs without Unity. A starting table cannot recover random state, a generated fleet or a particular saved game. All forecasts remain provisional.

## Run the experiment

The scenarios on this page use fixed spending. [AI budgets and shipyards](decision-rules.md) covers four monthly spending choices for nine computer nations. [Opening copies](opening-copies.md) explains how to use recorded starting stocks.

On this computer, extract the kit and double-click **Historical campaign.cmd**. It runs the four-year blockade experiment below, using the installed Steam build and two shipping implementations. It writes a fresh folder in `reports`. `Campaign.cmd` still runs the two-nation synthetic control without the game. Both require Python 3.10 or later. No external Python packages are required.

From a PowerShell terminal in the repository or extracted folder, use any of these commands. Set `ADMIRAL_GAME` if the Steam installation is elsewhere. Each report needs a new directory.

```powershell
$env:ADMIRAL_GAME = 'D:\SteamLibrary\steamapps\common\Ultimate Admiral Dreadnoughts'
python -B -m campaign scenarios/installed.json --game "$env:ADMIRAL_GAME" --variant scenarios/transport.json --out reports/nations
python -B -m campaign scenarios/installed-stress.json --game "$env:ADMIRAL_GAME" --variant scenarios/shipping-code.json --out reports/war
python -B -m campaign.batch scenarios/installed-stress.json scenarios/shipping-code.json --game "$env:ADMIRAL_GAME" --seeds 30
python -B -m campaign.benchmark --game "$env:ADMIRAL_GAME"
python -B -m unittest discover -s tests -p test_opening.py
```

- `installed.json` is a 20-year financial control, with no generated fleet, quoted commitments, training ceiling, wars or oil growth index. Do not interpret positive cash as evidence of a playable economy.
- `installed-stress.json` adds invented British commitments, a shipping investment, war, a blockade and a possible loss. These test whether changing a rule alters a decision. They were chosen without reference to a save.
- Inspect `manifest.json` for the actual settings under `arms.reference.config.opening` and each nation's `basis`. The reference and variant share the same opening and event draws. Compare `reference.csv` and `variant.csv` by nation and month. The `first_difference` entry separates the first changed amount from the first changed decision.
- The reader checks the executable and metadata fingerprints for Steam build 20510515 plus SHA-256 fingerprints for six tables, including AI personalities. Modified source tables are rejected. Make trial changes in the overlay or register trusted local code as described in the [runner guide](runner.md). No game code or assets ship in the kit. The reader never scans the save directory.

## What changed in the test

In the seeded four-year case, the experimental implementation removes the idle part of shipping cost and keeps the full-investment price unchanged. Britain spends at half of the maximum transport setting. Other nations with the default zero setting lose their entire shipping bill in the trial. That global effect requires scrutiny before any recommendation.

| Britain, seed 314 | Reference | Experimental shipping |
| --- | ---: | ---: |
| Month 24 replacement order | Rejected for cash | Started |
| Orders delivered by month 48 | 1 | 2 |
| Months closing below zero | 13 | 0 |
| Final cash | $605.81M | $869.23M |

Across **30 matched seeds, 314–343**, the trial allowed one additional delivery in 20 pairs. Both runs delivered two orders in the remaining 10. The trial averaged 8.67 fewer negative months and $340.27M more closing cash. No pair failed. The uncertainty here comes from local draws for development, opening cash and the scripted hit. The scenario cannot measure whether actual AI, the generation of fleets or research progression would change. It supports a test of the shipping formula, not a game patch.

## How income is built

```mermaid
flowchart LR
    P[Historical controller] --> D[Owned development]
    D --> R[Regional output × start factor]
    G[Government and party] --> R
    O[Eligible opening oil] --> I[Income subtotal]
    R --> I
    B[Current decade national base] --> I
    A[Accumulated base growth] --> I
    L[Eligible allied income × 15%] --> I
    I --> Y[Start factor × difficulty]
    Y --> N[Annual national income]
    N --> S[State budget]
    S --> M[Army and naval allocation]
    S --> W[New growth target]
    W --> A
    M --> C[Monthly expenses and cash]
```

**Installed inputs.** `players` provides the base and dated modifiers. `provinces` gives the default and historical owners, home status, population, development and oil fields. `ports` links each port to a province. `governmentMod` gives the political factors. `params` supplies numeric coefficients. The AI profile table is verified even for the fixed control. All 332 provinces and 365 ports are assigned exactly once, including territories outside the ten simulated powers. Counts for those other powers remain visible. Their economies are not advanced.

**Working equations.** The names below identify the observed method boundaries in this build. The implementation uses Python double precision. Timing and rounding have not been validated against live turns.

1. `CampaignController.GetBaseYearMultiplier` and the two year-income methods imply a start factor `Y = 1 + 14 × clamp((start − 1890) / 70, 0, 1)`. The formulas use 1960 as their upper endpoint. Starts from 1890 through 1940 in ten-year steps therefore use 1, 3, 5, 7, 9 and 11. Ownership and this factor stay anchored to the selected opening.
2. `Player.GetGovernmentModifiers` uses the monarchy row for absolute monarchies, the unweighted mean of the constitutional monarchy and party rows for a constitutional monarchy, and the party row otherwise. The dated system is fixed at opening. The model uses the highest table weight where the government does not specify a party.
3. `Province.Income` contributes development × 100,000,000 × regional government factor × Y, plus eligible oil capacity × 13,000. Opening provincial growth and advance damage are zero. Initially active oil is approximated by a discovery year at or before the opening, 100% base chance and positive initial reserves. Only the direct production component uses these fields. Discoveries and reserve exhaustion after the opening are absent.
4. `Player.NationBaseIncome` combines the base × **current decade** income modifier with the accumulated growth stock. `Player.NationYearIncome` adds regional output, oil and 15% of supplied eligible medium-ally income. The subtotal is multiplied by Y and the AI factor. Easy and Normal use 1, Hard uses 1.15 and Legendary uses 1.30. The human nation uses 1. The double appearance of Y strongly affects later openings. This needs a clean cross-year check.
5. `CampaignController.InitPlayerCash` has two branches. The model follows the ordinary fleet-start branch before any fleet purchases. It uses 0.35% of the neutral state budget as opening cash. The special cash allowance for designing a fleet manually is outside this mode. `midpoint` draws use base development and cash. `seeded` uses stable, independent simulator draws within ±10% for development and ±5% for cash. Neither reproduces Unity random state.
6. `Player.DesiredWealthGrowth` is modeled with a 0.0055 trend, political and size factors, a 60-month cycle with amplitude 0.001, the current decade adjustment and oil, war and revolution terms. The cycle phase, growth multiplier and oil index remain uncertain. `NextTurn` compounds only the national base and prior accumulated growth at the new effective rate. The next decade changes the base modifier once. It does not reset the stock or reassign provinces. The model holds provincial income and population fixed.
7. `Province.GetPopulation` scales the population from 1 to 1.75 over the same year range. `ArmyForce` uses home population plus 5% of other population and a 35% eligibility factor. The estimate uses an income factor between 0.35 and 1, a peacetime rate of 1.5%, and a wartime ramp toward 11.5% scaled by the military modifier. A peacetime adjustment applies above 200M home population. `YearlyArmyBudget` applies 10,000 per service member and a population factor between 0.75 and 1.35. The shared settlement caps the bill at 55% of state revenue. Mobilization branch selection and the conscription setting need confirmation.

**Worked example.** At the 1890 midpoint, Britain controls 65 provinces. Their development totals 340.7. The modeled regional factor is 1.025 and Y is 1. This gives $34.92175B of regional production. The 2,750 units of qualifying oil add $35.75M. Adding the $6.25B national base gives **$41.2075B annual income** and **$144.22625M opening cash**. These are calculated values, independent of the player's prior campaigns.

**Data exception.** Russia's last two national income modifiers appear in a single malformed token. `PlayerData.PostProcess` appears to remove spaces, split by comma, parse and substitute 1 for a failed or zero income value. `GetStartingyearMod` reuses the last index. The runner uses the inferred value 1 for 1930 and 1940 and emits a warning. Confirm this with clean play before trusting either date.

## Scenario controls and limits

Use a copy of a scenario. The `opening` object replaces the synthetic `nations` list. Choose a January start, a human power and a difficulty. An optional `opening.nations` mapping accepts per-nation `policy`, `slots`, `inputs` and `assumptions`. The inputs allow `fleet`, `orders`, `yard`, `training_max` as monthly dollar amounts, plus `tech`, `transport` and `training` as fractions. An installed scenario permits signed transport settings from −1 to 1. The AI and optional crew inputs are described in the [decision rules](decision-rules.md). The assumptions allow `allied` in annual pre-multiplier dollars, `oil_index` in model units, `growth_multiplier` from 0.7 to 1.3, and `peace_rate` from 0.015 to 0.03. Defaults are zero, zero, 1 and 0.015 respectively. These assumptions stay fixed across a matched pair.

The ledger splits `annual` into `national_base`, `accumulated_income`, `provincial_income`, `oil_income` and `allied_income`. These five columns already include all multipliers. Compare `income_added` plus `decade_adjustment` against the difference between `annual` and `next_annual`. The provisional growth target is distinct from the effective rate used to settle the current month. War duration is carried across checkpoints.

## Verification

All six start dates and four difficulties completed a 240-month sweep, covering 57,600 nation-months. Tests also check synthetic arithmetic, government transitions between starts, broken references, the input exception, war counters, checkpoint continuation, paired seeds, and human versus AI scaling. A clean control is required to establish whether the rule interpretations match game behavior.

| 1890 control, ten powers | Fresh Python process | Warm in memory | Median month | p95 month |
| --- | ---: | ---: | ---: | ---: |
| 120 months | 0.541 s | 0.172 s | 1.022 ms | 1.142 ms |
| 1,200 months | 2.305 s | 1.580 s | 0.998 ms | 1.109 ms |

Medians of three repetitions on the study PC. The fresh process includes installation checks and CSV, checkpoint and manifest output. The warm measurement includes scenario assembly with previously verified tables. Both modes agreed on state and ledger digests. The 100-year workload is an extrapolation test. [Machine-readable measurements](installed-benchmark.json) and [clean comparison procedure](holdout.md) explain the scope. No comparable full-game timing or accuracy claim is available.
