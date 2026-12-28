# Can the same closing cash come from different payments?

[ECO-03](http://127.0.0.1:8774/#ECO-03) · [Offline checker](../campaign/posting_trace.py) · [Generated example](../examples/posting-trace.json)

**Yes.** Two generated cases begin with $8 million and reach the map with
$8.7 million. In both, a later response costs $500,000 and leaves $8.2 million.
The ordinary payment differs by $100,000.

| Generated case | Upkeep at pricing | Total expenses | Allocation | Operating credit | Other transfer |
|---|---:|---:|---:|---:|---:|
| Surcharge ends after turn zero | $500,000 | $1,300,000 | $2,000,000 | $700,000 | $0 |
| Surcharge continues through turn one | $600,000 | $1,400,000 | $2,000,000 | $600,000 | +$100,000 |

The [tests](../tests/test_posting_trace.py) reproduce both paths. An independent
register of writes distinguishes an explicit zero from an unobserved transfer
and catches omissions even when two omitted entries would cancel. If someone
changes both the register and the detailed trace consistently, this check
cannot establish what happened.

## What the public records establish

Run from the checkout without a game, private files or network connection.

```powershell
python -B -m campaign.posting_trace
python -B -m campaign.posting_trace examples/posting-trace.json
python -B -m unittest discover -s tests -p test_posting_trace.py -v
```

The first command reports the five [published Italian intervals](ledger-settlement.md).
All remain **incomplete**. The second checks a fictional single-month trace.
The checker never assigns clean-game, forecast or held-out validation credit.

| Pricing month, 1890 | Selected opening upkeep quote | First arrival upkeep quote | Saved cash change before answers | Observed maintenance payment | Separate transfer total |
|---|---:|---:|---:|---|---|
| January | 1,017,046 | 847,539 | +18,314,000 | Unknown | Unknown |
| February | 846,894 | 846,894 | +17,652,328 | Unknown | Unknown |
| March | 846,894 | 846,894 | +17,423,216 | Unknown | Unknown |
| April | 846,894 | 846,894 | +17,687,216 | Unknown | Unknown |
| May | 846,894 | 862,133 | +19,542,960 | Unknown | Unknown |

The five movements sum to **+$90,619,720**. The separate interval around
June's 15_b choice was **−$21,537,168**. Together they explain the observed
**+$69,082,552**. The direct operating write, its itemized charges and any
separate transfers inside each month are still missing. The pre-answer
allocation and exact signed decision write are also unknown.

In the JSON, `observations` keeps unwitnessed stages and amounts null.
`separate_diagnostics` gives opening-only projections from the [April and
May input method](../campaign/italy_posting.py), the retrospective settlement
model, the conditional expiry sensitivity and the [army quote check](army-quote.md).
None of these supply a missing observation. January's residual falls from
−$169,489.72 to +$17.97 under the expiry hypothesis. This does not prove that
a surcharge expired or that other cash movements were zero.

## Sanitized input contract

Use the example as the version 1 structure. Only Italy, 1890, Normal,
Mixed designs and build 20510515 are supported. Month 1 to 11 denotes the
opening month. `source` is `synthetic`, `instrumented` or `manual`. Supply
fractions for controls, transport capacity and stored loss. Use `null` when
a required reading is missing. Keep profile identifiers, vessel names, raw
logs, receipts and saves out of this document.

* `capture` records dropped rows, errors, the number of matched hulls, the
  number of decisions in scope and a second ordered register of cash writes.
  Record each independently of the detailed rows. The register contains
  successive local IDs starting at one, a kind and the immediately preceding
  named boundary as its phase. If an independent count or register is absent,
  use null. Building a register from the final timeline defeats the cross-check.
* `timeline` uses contiguous `seq` starting at one. Start with `opening`,
  then `advance`, `pricing`, `operating` and `arrival`. The opening turn
  index is month minus one. Advance increases it once before pricing. A
  single isolated decision adds `before_answer`, `answer` and `after_answer`.
  Each boundary carries its direct cash reading. Unobserved operating and
  answer slots still appear with null ID, before, amount and after.
* A `transfer` or `other` row adds its signed amount. A `set` row replaces
  cash with an absolute value. Insert these after any of the first five named
  boundaries, including between arrival and the start of a decision. End at
  arrival or after the decision. A write after arrival cannot enter the monthly
  totals. Interleaved decision writes or longer response queues need another
  protocol.
* `pricing` records annual state and army, monthly allocation, expenses
  and every additive category. Exclude subtotals. Record a positive cost once.
  Zero indicates observed absence. Use null for missing categories. Record the
  confirmed amount of any other expense under `other`. Never use a balancing
  difference there. State and army are observations for comparison. The
  checker does not derive allocation from them.
* `group` lists all matched maintenance contributors using stable local slots
  from one through the declared count. Each entry records the immediate
  multiplicand `base`, inclusive expiry turn `through`, immediate result
  `scaled` and final contribution `charge`. A later modifier can change
  the contribution. Compare opening and pricing only for the same membership.
  An absent group is null. Do not substitute an empty list or a fitted expiry.
  The opening `group_total` and pricing `charges.maintenance` are direct
  totals. Opening and arrival `quote` are rounded display amounts only.
  A missing quote leaves the payment arithmetic intact and marks the review
  incomplete. A displayed zero is a recorded observation.

## Checks and limits

Use exact binary32 values for monetary operands and raw balances. Export
enough decimals to preserve the exact value when read into a binary64 number.
The checker rounds each addition, operating subtraction, expiry multiplication
and [known answer price](cash-response.md) at the specified binary32 step.
It retains both the signed amount and observed cash movement. For example,
subtracting one from $33,554,432 rounds back to the opening balance at the
even midpoint. A zero observed change alone does not establish a zero debit.
Across a missing observation, the last witnessed balance remains in force
until a write occurs. A write without a witnessed ending balance breaks the
chain. With an intact register and all write endpoints, the checker also
compares the exact sum of changes against opening cash through first arrival.

For nonnegative components, find the largest common power-of-two unit dividing
every nonzero term. If the total is at most 2²⁴ units, every partial sum fits
exactly in binary32 in any order. The checker requires exact equality. Otherwise
it reports `exact_addition=false` and tests only a necessary bound. For n
additions the conservative relative allowance is n × u / (1 − n × u), where
u = 2⁻²⁴. This assumes binary32 addition of the supplied terms, normal finite
intermediates and no hidden category. Passing the bound cannot establish that
any particular addition order produced the reported value. The checker does
not infer a component from an aggregate.

Invalid order, duplicate or missing markers, a conflicting register, unrecognized
fields and invalid numeric encodings fail input validation with exit code 2.
Numeric contradictions remain in the JSON under `issues` with status
`inconsistent` and exit code 1. Exit code 0 means the review ran. Inspect
`status` and `missing` to distinguish `incomplete` from
`consistent_as_supplied`. The latter checks declared accounting only.

The next decisive evidence would link actual prices, operating writes and
other cash changes across one uninterrupted posting. A separate measured
player war or sustained transport loss month is still needed. Warning,
funding response and compulsory slider changes require their own observed
boundaries. This trace makes no forced-cut determination.
