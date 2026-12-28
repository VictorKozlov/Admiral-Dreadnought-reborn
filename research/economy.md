# Campaign economy | first reconstruction

The navy's monthly balance, the state's annual budget and cash in the treasury answer three different questions. A navy can have a growing income base and still lose cash. Research takes a fraction of the naval allocation, while shipping and much of the fleet continue to cost money through a blockade.

**The goal is progress without cheats.** Test whether a player can keep an operational fleet, finish a useful ship and unlock technology while still having to choose what to fund. A large cash balance alone cannot establish playability.

**Evidence correction.** The player confirmed cheats were used in the historical campaign. Exclude the entire campaign, including AI nations, from balance calibration, comparisons and validation. Discard the earlier wealth anomaly as a reason to change the game. The simulator uses constructed inputs. The two stress samples draw no values from a save.

Start `Board.cmd` and open the [interactive ledger](http://127.0.0.1:8774/economy). Its default campaign is a constructed example. [The original study](campaign.md) covers the call paths and timing evidence.

## Follow a dollar

```mermaid
flowchart LR
  Base[National base + accumulated growth] --> N
  Province[Provinces and oil] --> N
  Allies[Eligible allied contributions] --> N
  N[Annual national income] --> S[State budget]
  Political[Wealth, politics, blockade] --> S
  Trade[Transport capacity and losses] --> S
  Trade --> G[Monthly growth]
  G --> Project[12-month projection]
  S --> Project
  Project --> Army[Deduct annual army costs]
  Army --> B[Naval share divided by 12]
  War[Government and war] --> B
  B --> Net[Monthly net]
  B --> Research[Research]
  Research --> Costs[Total expenses]
  N --> Ship[Transport upkeep and direct losses]
  Ship --> Costs
  Fleet[Training, yards, fleet and orders] --> Costs
  Costs --> Net
  Net --> Cash[Closing cash]
  Events[Events and qualifying AI transfers] --> Cash
  Cash -. affordability .-> Orders[Future AI orders]
  Orders -. commitments .-> Fleet
  Ship -. investment .-> Trade
  G -. compound eligible base .-> Base
```

**Timing matters.** Money in the treasury is a stock. The operating balance is a flow. A change of government, a cash event or a one-off transfer can make their month-to-month changes differ. The simulated stock is allowed to cross zero so that a shortfall remains visible. A crossing flags a funding gap. Whether the game would trigger bankruptcy requires a live test.

### A worked first month

All sums below use the game's dollar units. The example uses an illustrative $12B annual income, $1.2B army, zero wealth bonus, 110% capacity, 0.30% raw monthly growth, government multiplier 1.07 and $200M cash. The policies are 50% research, 60% transport and 75% training. It is a quiet month.

| Stage | Calculation | Result |
| --- | --- | ---: |
| State budget | $12B × 1.025 for excess transport | $12.300B/year |
| Effective growth | 0.30% + 0.17 percentage points | 0.47%/month |
| Projection | $12.3B × 1.0047¹² | $13.012B/year |
| Navy | ($13.012B − $1.2B) × 4.28% ÷ 12 | $42.129M/month |
| Research | 50% × 99.22% of allocation | $20.900M |
| Shipping | Capacity, economy size and policy | $10.537M |
| Training | 75% of an assumed $4M maximum, rescaled | $2.281M |
| Existing fleet and orders | $8M + $3M | $11.000M |
| Net | Allocation − all monthly expenses | −$2.590M |
| Treasury | $200M + net | $197.410M |

At these inputs the break-even research setting is about **43.8%**. Moving the slider to 100% leaves only 0.78% of the allocation for everything else. The same slider has a different cost share in a larger economy.

## What was observed

| Source | Finding | What it establishes |
| --- | --- | --- |
| Installed Steam build 20510515 | Unity IL2CPP. The read-only dependency check confirms 93 selected links, nine settlement sites, six new-turn sites, minesweeping instructions and two constant-zero returns. | Which code paths exist in these files. Runtime frequency and precise balances still need measurement. |
| Historical schema 53 save | The campaign was cheat-affected. Its format can still be inspected. | Exclude all numeric outcomes from normal-play conclusions, including AI wealth, growth, capacity, queues and cash. |
| Older schema 46 saves | Separate campaigns with unverified settings. | Excluded. A clean run on the current build is still needed. |
| Historical timing log | Its session cannot be linked conclusively to the save. | Useful for choosing what to profile. Run a new matched test with cheats off before estimating ordinary performance. |

The local audit reads the schema 53 player record under top-level index 6. The serialized record reserves slot 0. Key slots are main flag 2, major flag 4, budget modifier 6, cash 7, government and party 10–11, wealth 14, raw growth 15, inflation 17, previous effective growth 18, research 24, training 26, loss counters 27–28, government penalty 29, transport policy 30, capacity 31 and revolution flag 49. The observed serializer and player storage path put the wealth float at offset 0x44. The state calculation adds that float times the adjusted base to the base itself.

The field mapping is a structural observation. It does not establish a normal value or suggest a cap. The lab's optional 5% wealth example is synthetic. The regular reference starts at zero wealth bonus. No synthetic setting is an estimate of the typical campaign.

## Rules inferred from the installed build

The formulas below describe a working interpretation of compiled methods plus the numeric parameters shipped with this build. The model uses double precision. Unity float operations and the exact order of events can differ. In the formulas `L(a,b,t)` linearly interpolates after clamping t to [0,1]. `C` is transport capacity as a ratio, `N` is annual national income and `S` is the annual state budget. All percentages in products use fractions unless indicated otherwise.

### 1. National production and growth

- `NationBaseIncome` combines starting-year national income and accumulated growth. `NationYearIncome` also draws on provinces and eligible allied income. The medium-nation parameter is 15%. Year and difficulty adjustments apply upstream. The AI factors are 1.00 on Easy and Normal, 1.15 on Hard and 1.30 on Legendary.
- Province terms include development, government and historical modifiers, stored growth and oil. Parameter scales include 100,000,000 per development base and 13,000 per unit of oil capacity. Ownership, alliance eligibility and the final province multiplier still need a measured reconciliation. The synthetic lab takes total `N` as input. The [historical runner](historical-openings.md) computes it from the installed data.
- Raw growth is distinct from stored wealth. `DesiredWealthGrowth` depends on government, economy size, oil, war, political disruption, year and a cycle. In the synthetic lab, 60% of initial income is growable. The rest is held fixed. A specified raw rate replaces the uncalibrated target. War subtracts 0.0015 from the following month's raw rate. The synthetic lab omits oil, the cycle and province growth. The historical runner adds opening oil income and an estimated cycle.
- `Player.Inflation` and `DesiredInflation` return zero on this reference build. `ExpensesInflation` multiplies cash by zero. Other price and maintenance rules still apply. Changing an inflation parameter alone has little evidential support.

### 2. Transport touches several accounts

```text
capacity factor F = 1 + 0.25 × (C − 1)             when C >= 1
                  = clamp(1 − incomeLoss, 0.5, 1)   when C < 1

S = N × F × (1 + wealth) × (1 − 0.05 × governmentPenalty)
      × (0.55 if blockaded else 1) × (0.995 if revolution else 1)

g = rawGrowth × (1 − 0.10 × growthLoss if C < 1 else 1)
    + L(−0.002, 0.0017, C)
```

At 99% capacity with a carried 20% income loss, the state factor is 0.8. At exactly 100% it is 1.0 and the extra loss bill switches off. At 101% it is 1.0025. The growth bonus stops rising at 100% even though the state factor keeps rising. For zero losses the jump is much smaller. **Test both sides with the same stored loss counters.**

Shipping damage can reduce receipts, reduce growth and generate a separate charge in a single month. The direct charge is already inside expenses. Counting it again when reconciling the finance screen overstates the damage.

### 3. Army and navy

```text
projected = S × (1 + g)^12
army      = clamp(annualArmyInput, 0.01, 0.55 × S)
share     = clamp(4 × government × (1 + 0.01 × budgetMod)
                    × (1.5 if at war else 1), 0.1, 100) / 100
budget B  = (projected − army) × share / 12
```

The uncapped army term depends on force and population. The model accepts the annual cost directly. Government is a naval modifier, distinct from a party's growth modifier. The observed naval values include 2 for absolute monarchy and party values from 0.75 to 1.5 for democracy. Constitutional monarchy blends 1.75 with the party value.

War by itself can improve the naval allocation. War plus blockade gives a simple combined factor of 1.5 × 0.55 = 0.825 before army and growth effects. With a fixed army bill, the navy can lose even more. That is why a wartime budget boost can coexist with a cash crisis.

### 4. Payments and the next order

```text
research    = B × researchSetting × L(1, 0.35, N / 10^12)
transport   = N × 0.0015 × L(1.25, 0.75, C/2) × L(1, 0.75, N / 10^12)
                × L(0.75, 1.875, S / (5 × 10^12)) × (1 + transportSetting)/2
directLoss  = 0.5 × N/12 × share × incomeLoss if C < 1 else 0
training    = trainingSetting × trainingMaximum × L(0.75, 5, S / (5 × 10^12))
expenses    = research + transport + directLoss + training + fleet + orders + yard
net         = B − expenses
closingCash = openingCash + net + externalTransfers
```

- Transport at a zero policy still incurs half the full-setting amount at the same state. Its investment benefit is zero in the modeled advancement rule.
- The actual crew maximum depends on available crews and training. The yard development path uses expansion tonnage, duration, a cost parameter of 30,000 and scaling with yard size. These costs are aggregate inputs. Fleet costs stand in for maintenance, repairs, refits, commissioning, ammunition and replenishment. Active orders are separate.
- `CashAndIncome` supplies `cash + min(0, net)` to construction decisions. The AI can reject an order even when projected growth is strong. Capacity, design availability and tonnage impose further constraints.
- A qualifying AI replacement can add `max(0, 4 × net)` on top of ordinary settlement under the observed parameter 5. Events also move cash. Baseline simulations set external transfers to zero. Do not fit a recurring tax to a one-time transfer.

### 5. From one modeled month to the next

The model applies scripted shocks, settles the ledger, updates losses, grows the eligible income base and applies transport investment. The approximate income loss target is `L(0.5, 0, C)`. If at or above target, subtract 0.15 down to zero. If now below target, add 0.10 up to 0.5. Growth loss decays by an assumed 0.02 per month. The provisional capacity gain is `15 × transportSetting × L(3, 0.7, C/2) × L(1, 500, N / (5 × 10^11)) / (N × 5 × 10^−7)`, with resulting capacity clamped to [0,2]. The order and recovery rates require paired saves. The model does not infer combat losses from ships or simulate diplomacy, AI strategy or default interventions.

## Policy experiments

The same input and shock schedule are used in each arm. **Reference** holds settings fixed. **Reserve** first pays monthly non-research costs, then protects three or five more months of those costs. Research is the smaller of the requested spending and the positive remainder. Spending cuts reduce the research setting. No extra cash or free research credit is generated. **Ceiling** caps the setting at 40%. **Single** removes only the direct shipping loss charge. **Neutral** removes the wealth bonus in an isolated comparison.

| Scenario | Fixed conditions |
| --- | --- |
| Peace | No scripted shock |
| War | Months 13–30 inclusive, with $6M/month in additional repairs |
| War and blockade | Same war, blockade in months 13–24, shipping hits in months 13 and 19. Each subtracts 38 capacity points and adds 0.20 income loss and 0.12 growth loss |
| Refits | Months 13–24 add $8M/month fleet costs and $4M/month yard costs |

The default 60-month blockade crosses zero once, in month 24. The reference ends at $147.61M. A three-month reserve ends at $236.08M with a low of $80.99M. The entire $88.47M improvement comes from lower research spending. The default peace example is unchanged. Across the wider range of inputs, peaceful countries can also face research cuts.

### Stress tests

The [81-case grid](stress.csv) crosses annual income of $6B, $12B or $48B, capacity of 80%, 110% or 160%, research of 35%, 50% or 80%, and opening cash of $80M, $200M or $600M scaled by income relative to $12B. Army, training maximum, fleet and orders scale too. The scripted $6M repair shock is fixed, making it relatively tougher on small economies.

The [alternate sample](holdout.csv) uses 120 independently drawn synthetic input sets with seed 20510515. It also varies fleet and army burden, growth, government, transport and starting cash. These are sensitivity tests. Neither set is a sample of real campaigns.

| Policy under blockade | Grid cases below zero / 81 | Negative months across grid | Change in grid research spend | Alternate cases below zero / 120 |
| --- | ---: | ---: | ---: | ---: |
| Fixed policy | 45 | 1,669 | baseline | 66 |
| Remove loss bill | 41 | 1,555 | 0% | 63 |
| 40% research ceiling | 19 | 373 | −30.3% | 17 |
| Three-month reserve | 8 | 42 | −15.7% | 9 |
| Five-month reserve | 4 | 13 | −17.8% | 5 |

Each count is the number of scenarios with at least one negative closing balance. A monthly deficit is a different metric. Research percentages compare total spending in dollar terms across runs and therefore give larger economies greater weight. The model does not measure actual technology completion or fleet competitiveness.

All [eight residual cases](failures.csv) begin at 80% capacity. At the first negative close, research is already zero in every one. Removing orders from the start still leaves three failures. Cutting the same amount from fixed fleet cost gives the same result because both are modeled as flat bills. Zero research from day one avoids all eight but is a poor design target. A next experiment should account for order timing and the value of keeping ships at sea.

### Can the player keep progressing?

A policy can protect cash by turning research off. In the default blockade, the three-month reserve spends zero on research in months 19–24. That preserves cash by sacrificing six months of funding. Whether technology itself stalls is a separate in-game question.

| Policy | Negative cash at least once / 81 | Solvent with a research gap / 81 | Solvent with continuous funding / 81 | Solvent with continuous funding / 120 alternate |
| --- | ---: | ---: | ---: | ---: |
| Fixed settings | 45 | 0 | 36 | 54 |
| Remove loss bill | 41 | 0 | 40 | 57 |
| 40% research ceiling | 19 | 0 | 62 | 103 |
| Three-month reserve | 8 | 35 | 38 | 65 |
| Five-month reserve | 4 | 46 | 31 | 48 |

The first three counts partition each set of 81 runs. Continuous funding means more than one cent every month. Even negligible funding qualifies, so this screen cannot measure technology pace. Orders also remain fixed in the model. The ceiling did better at maintaining both positive funding and nonnegative cash, yet it cuts aggregate research spending by 30.3%. A blanket cap and automatic cuts could both frustrate the player.

**Revised recommendation.** Keep the reserve policy as a comparison. Establish ordinary campaign progress before selecting a rule. Compare technology-first, shipbuilding-first and balanced openings from equivalent clean starts. Record the first affordable order, first ship commissioned, first technology unlocked, months with forced spending cuts, readiness and recovery after conflict. Track how many turns offer a meaningful choice. Ask whether at least two strategies remain viable and what each gives up. A useful fix should allow progress while keeping naval investment decisions consequential.

## Validation before a live change

1. Start a fresh campaign with cheats, trainers, save edits and balance mods disabled. Save an untouched opening snapshot privately. Use disposable copies from that campaign with the same build, start year, mode and difficulty. Record cash, allocation, projected state revenue, army, obligations, shipping, events and all sliders immediately before settlement and immediately after.
2. Reconcile `unexplained = close − open − (budget − expenses) − known transfers`. A UI refresh or changed order timing can move costs between months. Reconstruct those before tuning constants.
3. Compare actual next growth and capacity with the one-step prediction. Test calm, wartime, blockade, recovery and the 100% cutoff. Vary one slider at a time.
4. Hold back at least 12 turns across two nations. The proposed initial target is within 1% on recurring budget and expenses separately, plus an explained cash residual. Track absolute dollar errors near zero. This is a proposed acceptance test, still open.
5. Only then test adjustable orders and long-run AI behavior. Compare performance-only, economy-only, combined and unchanged runs. Track treasury, months in deficit, research progress, fleet readiness and p95 turn time.

## Turn time and simulation throughput

Including the research continuity checks, the five-policy, four-scenario grid ran 97,200 nation-months in 2.38 seconds. The alternate input set ran 144,000 in 3.55 seconds. These measurements include only the finance experiments and their summaries. They omit the cost of real AI, battles, ship design, rendering and save operations.

In the 29 historical game turns, fleet management accounts for 74.0% of elapsed time. If **all** fleet work took one quarter as long at no overhead, the aggregate speedup would be 2.25× and the slowest turn would fall from 54.76 to 16.80 seconds. If only half that work sped up fourfold with 100 ms overhead per turn, aggregate speedup would be 1.36× and the median would rise from 2.305 to 2.315 seconds. These are arithmetic bounds on the old trace. No 600–900 second turn was captured.

Profile failed design attempts and refit work first. Compare Fast and Mixed modes on matched inputs. Reuse repeated queries inside a stable phase. Only parallelize independent, read-only scoring work if traces justify it. Preserve the order of random draws, commit decisions on the game thread and compare outputs, including financial consequences, against a serial control.
