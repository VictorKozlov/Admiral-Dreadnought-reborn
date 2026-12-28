# Transport shortage payment across the capacity threshold

[ECO-05](http://127.0.0.1:8774/#ECO-05) · [Verified totals](transport-payment.json) · [Programmatic pilot](transport-pilot.md)

In the isolated February 1940 payment, the direct shortage charge was **$442,478,368 at 99% capacity**. It was zero at 100% and 101%. The transport service fee was positive in all three cases. The receipt reconciled all ten operating payments.

| Power | Capacity at payment | Stored income loss at payment | Direct shortage charge | Transport service fee | Stored loss after settlement |
| --- | ---: | ---: | ---: | ---: | ---: |
| Germany | 99% | 12.5% | $442,478,368 | $853,918,208 | 10% |
| Britain | 100% | 12.5% | $0 | $5,183,195,136 | 0% |
| France | 101% | 12.5% | $0 | $3,124,764,416 | 0% |

The [registered opening](../tools/transport_payment_input.py) changes only the capacity and stored loss fields of the three powers. The receipt ties the sampled values to the same invoices that supply the actual expense lines. The closing stored losses agree with the existing update rule in all three cases. Germany stayed at 99% service. Britain and France arrived at approximately 100.176% and 101.214%. The stored income loss is a separate input to operating income. This comparison does not isolate the dollars of income foregone because the controls are three countries with different income and budgets.

Q006 stopped before dispatch because the live opening check still required 100%. Q007 was closed at the menu so that the user could use the desktop. Q008 completed one turn through the stock UI callbacks and stopped at the first pending decision. Its 12 archived files and saved outcome passed receipt verification. The four test profile files were restored. A second restore made no changes. All 86 stock files and all five original saves passed verification.

The controlled scenario confirms the positive shortage charge and the threshold at the sampled values. The [combat damage and blockade removal chronology](transport-damage.md) and the unmodified historical ledgers remain evidence requirements.
