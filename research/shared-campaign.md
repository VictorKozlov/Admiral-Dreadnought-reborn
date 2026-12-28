# One treasury for shipping and shipbuilding

[SIM-11](http://127.0.0.1:8774/#SIM-11) · [Monthly simulator](../campaign/shared_campaign.py) · [Eight scenarios](shared-campaign.json) · [Tests](../tests/test_shared_campaign.py)

**An early shipping purchase restored full service and left too little cash for a new ship.** Both outcomes came from the same synthetic national account. The example shows why a balance review needs fleet progress and service alongside cash.

These are seven monthly postings from January through July 1890, ending at the August boundary. The study pairs a conditional Italian economy with an invented small fleet. Names label generated hulls. The resulting balances cannot be used as evidence of what an unmodified game paid.

## What the shipping decision changed

The first comparison uses a generated opening balance of $6 million, an ongoing 13,000 t build called Oak, three ships in service and one potential order called Elm. A merchant loss of 13,500 in the supplied damage units occurs after January’s loss update, before investment. The only decision changed between the first two rows is January’s signed shipping instruction.

| January control | February opening cash | February service | Elm request | Elm progress by August | August cash |
| --- | ---: | ---: | --- | ---: | ---: |
| Neutral | $28,809,492 | 99.003% | Started | 75% | $40,202,268 |
| +0.20 | $26,980,692 | 100.186% | Insufficient cash | 0% | $168,802,144 |
| Neutral with $5 million opening | $27,809,492 | 99.003% | Insufficient cash | 0% | $159,202,272 |

January’s ordinary shipping fee rises from $9,143,996 to $10,972,796. The $1,828,800 difference crosses the February admission threshold. Ongoing ship quotes are $8,507,000 and Elm needs a first installment of $20 million. The neutral order leaves a $302,492 cushion. Early investment leaves a $1,526,308 shortfall. No second payment is collected on admission.

The higher August cash in the early-investment case includes **$120 million of installments never paid** for Elm. Its total advantage is $128,599,876. In both cases Oak continues working and reaches 46.67% completion. A refusal to admit one new order does not suspend prior work. Unfunded proposals stay planned until explicitly resubmitted.

## Repair versus yard pressure

The main experiment keeps the supplied $56,529,352 opening, the January hit and a +0.18 shipping order in March. All other orders are neutral. The repair plan puts Ash, a 6,000 t ship, into repair at 20% progress in February. The port limit changes independently of the shipping shock. With both jobs running, the yard is just under capacity in February, exactly at capacity in March and above it in April.

| Actions | August cash | Oak build | Ash repair | Ships in normal status |
| --- | ---: | ---: | ---: | ---: |
| No repair ordered | $210,731,648 | 46.67% | No job | 3 |
| Continuous repair | $157,749,728 | 33.45% | 96.36% | 2 |
| Pause in May, resume in June | $168,188,416 | 36.78% | 87.27% | 2 |

The pause releases 6,000 t of work for one month. Ash stays at 69.09% during May and still incurs a $2,083,333.375 modeled repair payment. Relative to continuous work, the pause reduces Oak installments by $8,080,000, repair charges by $2,104,166.625 and upkeep by $254,520. Net and posting rounding add $1.375. The $10,438,688 higher balance comes with 9.09 percentage points less repair progress and 3.33 points more construction progress. Neither outstanding job finishes in these seven periods.

Two additional controls hold this same interruption fixed.

* Removing the March investment leaves service below full through the last arrival. Restoring service in March raises August cash by $32,454,592. Loss is billed in February and March before the restoration takes effect.
* Removing the merchant hit raises August cash by $10,279,424. The port schedule, outstanding work and percentage completions are identical on that pair.

This design treats the first comparison as a funding test. In the repair comparison, the smaller cash balance also reflects additional service work. A recommendation would require equal end obligations, ship utility and a longer supported horizon.

## What posts and when

1. Carry forward one balance, one reserve pool, province and loss stocks, event cursor and complete ordered job register. An explicit development reset uses the existing [province rules](province-events.md). It differs from resuming a checkpoint.
2. Apply valid non-build commands, then consider the requested builds in supplied order. The existing [fleet rule](../campaign/fleet.py) tests slots, maximum size, current port capacity, crew reservations and funding in that order. A quote at or below available funds passes the funding test. The allowance is opening cash floored at zero. It covers ongoing vessel quotes and earlier admitted installments. National income, operations, training and future bills never fund this admission test. The test does not guarantee positive closing cash.
3. Freeze the roster after commands and before progress. Use the existing [yard continuity rule](yard-continuity.md) for loads, overload penalties, transitions and eligible groups. The training count includes Normal, Repairing, Refit and Commissioning hulls. Building reserves future crew for admission only. Planned, mothballed and retired hulls have no assigned crew in this model. Partial crews and movement are unsupported.
4. Retain the [province and event chronology](../campaign/province_events.py). This includes hits before payment, regional repricing, local damage, the national budget, loss updates, later hits, signed investment and blockade checks. The national calculation has zero placeholder ship bills. Its intermediate balance is discarded. The quote uses opening national terms and the same frozen ship selectors. Only the payment uses the repriced annual basis.
5. Replace all fixed fleet and assigned-crew inputs. The [invoice calculator](invoice-rollup.md) adds direct loss, research, training, yard expansion, upkeep, construction, repairs, commissioning, refit, ordinary shipping, ammunition and fuel in that order. Expansion is off. Operations are supplied once per month, $1,200 for ammunition and $65,000 for fuel in the main example. The army affects allocation upstream. It is never charged a second time. Quotation, admission, the province subtotal and alternative yard timings never add a separate cash movement.
6. Apply the one binary32 operating credit to opening cash. Carry the progressed work forward. A new commissioning assignment draws from reserves once, in roster order. A build lacking crew at completion becomes mothballed. Recruits only enter after that test. Removal, loss or mothballing of an assigned ship returns no personnel under the declared fleet convention. The model records these removals explicitly. Training uses the opening reserve and assigned count at charge, plus the existing single unit in the national formula.

The payable record is `rows[i].payment`. Its `observed` object is the **generated arithmetic witness** required by the original invoice schema. Actual evidence counts stay at zero. The same payment appears as a breakdown under `posting`, and vessel charges under `yard.jobs` explain its components. Sum the settlement once. Group selectors can overlap intentionally, for example upkeep plus active refit on one ship.

## Run and change the inputs

From the checkout, the following commands print JSON. The base CLI run uses the interrupted-repair example. Export a config before editing monthly controls.

```powershell
python -B -m campaign.shared_campaign --study --workers 2
python -B -m campaign.shared_campaign --inputs-only | Set-Content -Encoding utf8 simulator.json
python -B -m campaign.shared_campaign simulator.json --until 5 --checkpoint-only | Set-Content -Encoding utf8 prefix.json
python -B -m campaign.shared_campaign simulator.json --resume prefix.json
python -B -m unittest tests.test_shared_campaign
```

Use `province.campaign.orders` for signed shipping controls from −1 through +1, `province.events` for ordered events, `yard.actions` for ship commands and `yard.ports` for port factors. Edit the single starting cash and reserve under `province.campaign.opening`. The API also accepts 1920 Normal or Hard. A custom horizon must contain one to eleven January-based departures and matching orders, port readings and events. Eleven departures end in December of that year. No December departure or year change is modeled.

```python
from campaign import shared_campaign as sim

control = sim.proposal()
changed = sim.proposal(order=.2)
pair = sim.compare(control, changed)
print(pair["differences"]["first"]["admission"])
print(pair["differences"]["cash_terms"])
sim.audit(changed, pair["changed"])

retry = sim.proposal(cash=5_000_000)
retry["yard"]["actions"].append(dict(month=3, vessel="elm", kind="build"))
print(sim.report(retry)["rows"][2]["admission"])
```

The comparison permits changes only to opening cash, signed orders, event sequences and ship instructions. The first divergence names the month, with a phase for the shipping measures. Cash contributions use changed minus control for the opening, budget and rounding, and control minus changed for each cost. All six published pairs reconcile to zero residual. Input digests bind the entire schedule including future commands. Resumption replays and verifies the prefix before accepting its state and returns a cumulative ledger. A checkpoint cannot be edited to branch into a new policy.

## Verification and limits

* The neutral control declares $507,000 recurring upkeep, $8 million construction, 660 assigned crew and zero operations in the separate province model. All seven postings and national balances agree. The separate yard calculator agrees on seven ordered job and selector sequences and the complete first invoice. It holds national inputs fixed afterward, so later cash is outside that comparison.
* The independent payment check reconstructs load, identity order, eligibility, installments, operating sums, crew movement and balances. Maintenance and the fiscal and work equations still rely on the earlier shared primitives. The full audit also replays all inputs. A forged transfer, an extra job or equal and opposite changes to two returns fail even if the grand total still matches.
* The published study contains eight scenarios and 56 scenario-month postings. Matched controls deliberately share some histories. Each scenario was replayed across the fifth boundary. All scenarios agree in serial and with two workers. `batch` accepts up to 32 independent starts and one to four workers. It uses isolated interpreters when available, otherwise a bounded thread pool. Months of a single start always remain sequential. No runtime improvement is claimed.
* The cases supply generated hull prices, tonnage, crew, port changes, operations, damage, recovery and timing assumptions. They do not reproduce the actual national fleet, AI, prices, war finance, hidden transfers or player decisions. No run qualifies as a verified stock payment, calibration pass or holdout.
