# What the surviving answers can tell us about Italy’s cash

[ECO-03](http://127.0.0.1:8774/#ECO-03) · [Reader](../tools/notice_terms.py) · [Released comparisons](notice-terms.json) · [Tests](../tests/test_notice_terms.py)

**Five visible answers have a nonzero money term. Only one includes a counterparty money marker. Spain’s answer names Germany as a possible money counterparty.** The ship sale announcement is for a future US delivery to Bulgaria. The retained notices give no positive evidence of a payment to Italy. Seven [truncated histories](report-windows.md) leave earlier activity unresolved.

## What survived

The study examined every retained message in the same registered unmodified Italian openings as the [1920 payment analysis](settlement-1920.md). Both used Mixed designs. The Hard position reached May and Normal reached February. The five original personal campaigns did not enter this calculation.

| Notice class | Across the seven windows | Tagged Italy |
| --- | ---: | ---: |
| Ship laid down | 147 | 0 |
| Construction finished | 44 | 6 |
| Commissioning finished | 3 | 2 |
| Design discarded or created | 12 | 0 |
| Technology | 4 | 0 |
| Diplomacy including provocations | 3 | 0 |
| Recorded event answer | 10 | 0 |
| Foreign order with estimated delivery | 1 | 0 |
| **Total** | **224** | **8** |

The [reader](../tools/notice_terms.py) checks the registered study, protected files, prior reconstruction and the pins for the English text, player names and event rules. It strips validated color formatting, matches the entire message against ten supported notification formats, and checks the rendered nation against the stored tag. Only unique names from the country's base or government-dependent labels qualify. The two diplomatic formats name the actor in their second field.

Each event must match both a question and an answer belonging to that question. The catalog contains 98 questions and 265 answers. For example, the answer displayed for 12_c shares its text with three others. Matching it alone could assign the wrong event. Effect tokens that the renderer removes stay in the rule metadata. A repeated reference must resolve to the same party. Unknown messages, ambiguous answers, unrecognized roles, names, tags and layouts stop this scoped check. Matching a template does not establish which runtime flags were set.

## Five visible money terms

Positive and negative percentages belong to the responding country. Each applies to its event-time allocation, which the message does not give. The month labels identify the save holding the notice. They need not be exact timestamps of payment.

| Arrival | Actor | Answer | Term | Money counterparty in template |
| --- | --- | --- | ---: | --- |
| Hard February | Russia | 9_a | −50% | None |
| Hard March | Spain | 96_a | −10% | Germany |
| Hard May | Russia | 43_c | +25% | None |
| Hard May | Russia | 50_b | −50% | None |
| Normal February | Japan | 14_b | −75% | None |

Spain’s question supplies a single friend name. Its answer carries friend money and wealth markers. The person answering an event can also have an enemy mentioned in the question without any transfer marker in the response. The two Russian percentages in May cannot be netted without knowing both payment bases and times. The remaining five responses have no listed money term.

The one order notice names the United States and Bulgaria, one ship and an estimate of 20 months. In that same Hard transition the world register adds one US surface build for Bulgaria. The match uses the two nations and quantity. It proves neither a common hull identity nor deposit, delivery or handover. A future-delivery announcement is insufficient evidence for the [possible used-ship credit](transfer-sites.md).

## The history leaves financial decisions out

For each of the five transitions, compare the ten major powers' saved budget modifier and prestige changes with the sum of the visible actor terms. This check uses the table values directly. It does not assume the visible notices are the only possible source of either change.

| Any surviving response by that actor | Both deltas equal listed points | At least one differs |
| --- | ---: | ---: |
| Yes | 5 | 2 |
| No | 25 | 18 |

The 20 differences across 50 country-months cannot be interpreted as 20 hidden payments. Other operations can move these fields. The 30 equalities also allow canceling changes. There are just two campaign families.

In March the pending list includes Italy's 13 and 5 and Russia's 83. April contains no surviving answers. Russia's saved budget modifier nevertheless rises 1.25 points and prestige falls 25. Those are exactly the terms of the [emergency response](deficit-study.md). The pre-answer allocation and gross payment remain unknown. Italy's two decisions were separately witnessed. They have no listed cash term.

**Keep the gross ledger open.** Preserve the [conditional receipt and debit limits](transfer-sites.md) and the exact closing balances. No transaction is entered based solely on this screen. The next discriminating evidence is an independently recorded posting and the intervening signed terms. More copies of the same bounded history cannot recover the missing writes.

## Reproduce

~~~powershell
python -B -m unittest tests.test_notice_terms tests.test_report_windows tests.test_transfer_sites tests.test_posting_sites
python -B -m tools.notice_terms --root $RegisteredItalianRoot --witness $IndependentReceipt --game $Game
~~~

The first command checks invented statements, adverse inputs and the public records. Set ADMIRAL_GAME to enable the optional installed checks. The second reads only the independently registered calibration archive and pinned game data. No saved text, player names or vessel identifiers leave the reader.
