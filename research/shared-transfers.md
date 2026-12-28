# How payment order changes a ship order

[SIM-12](http://127.0.0.1:8774/#SIM-12) · [Simulator](../campaign/shared_transfers.py) · [Eight comparisons](shared-transfers.json) · [Tests](../tests/test_shared_transfers.py)

**A $2 difference in January decided whether a $160 million ship entered construction in February.** This is a deliberately constructed boundary case. It illustrates a risk in simulating only net transfers. It does not estimate how often players encounter that boundary.

## The same three transfers

North begins with $5,697,508. Its January operating credit of $22,809,492 brings cash to $28,507,000, exactly the minimum for the February order. Both schedules pay South $2 and receive two payments of $1 each. All three entries follow the operating payment.

| North | First balance after a transfer | Second | End of January | February order | August progress | August cash |
|---|---:|---:|---:|---|---:|---:|
| Pay $2, receive $1 twice | $28,506,998 | $28,507,000 | $28,507,000 | Accepted | 75% | $39,899,776 |
| Receive $1 twice, pay $2 | $28,507,000 | $28,507,000 | $28,506,998 | Rejected | 0% | $159,899,808 |

At this balance, adjacent single-precision cash values are $2 apart. Each $1 receipt falls exactly halfway between two values. Rounding to the nearest even value selects $28,507,000 on both paths. Moving all three entries ahead of the operating credit also restores the order. The resulting $120,000,032 gap in August consists of $120,000,020 in operating credits, $14 in rounding those payments into cash and −$2 in transfer rounding. Six missed installments account for $120 million of the difference. The larger balance belongs to the treasury that never started the ship.

## Two linked ledgers

```mermaid
flowchart TD
    A[Opening cash and fleet in each treasury] --> B[Freeze all orders and calculate local costs]
    B --> C[Apply prior transfers in supplied order]
    C --> D[Post each operating credit once]
    D --> E[Apply later transfers in supplied order]
    E --> F[Match every debit and credit and reconcile rounding]
    F --> G[Carry cash, crews and work into the next month]
    G --> A
```

Each transfer has one ID, one source, one recipient and a positive amount. The two sides must agree on the payment. They can experience different changes in recorded cash. In the asymmetric case the payer loses $2 while the larger receiving account stays unchanged. In the tiny case neither account moves. In the offset case $2 million changes hands without changing either final balance. An account's closing cash alone cannot identify the transactions.

The independent check expresses each single-precision value in exact integer multiples of the smallest single-precision step. It reconstructs expenses, credits and both sides of each transfer, checking the running balance after every write. A separate replay checks orders, complete state and the evidence classification. The empty schedule preserves the [standalone ledger](shared-campaign.md) for each account.

## Run the model

From the checkout, run the study or save a checkpoint in a scratch directory.

```powershell
python -B -m campaign.shared_transfers --study
python -B -m campaign.shared_transfers --case singles_first --until 1 --checkpoint-only | Set-Content -Encoding utf8 january.json
python -B -m campaign.shared_transfers --case singles_first --resume january.json --workers 2
python -B -m campaign.shared_transfers --case funding --inputs-only | Set-Content -Encoding utf8 accounts.json
python -B -m campaign.shared_transfers accounts.json
```

The model accepts two to eight synthetic accounts sharing a January opening and one to eleven advances. Each uses the same Italian rules with its own controls, crew and fleet. The eight examples cover seven operating payments each, ending at the August opening. Obligations are supplied, unconditional and may cause debt. The model does not generate diplomacy, defaults or historical national accounts. Restarting verifies the entire preceding path. Parallel execution here tests order independence. No speedup follows from that test.

The examples contain zero observed payments. Keep the independent stock finance and campaign acceptance checks open. For real postings, see [the limits of a net balance](posting-trace.md).
