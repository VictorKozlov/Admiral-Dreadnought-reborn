# How the simulated admiral handles interruptions

[PERF-03](http://127.0.0.1:8774/#PERF-03) · [Study assignment](mode-plan.json) · [Routing evidence](mode-ui-sites.md) · [Question policy](mode-choice.md) · [Run verification](mode-integrity.md)

## Rules before comparison

**The simulation avoids discretionary new commitments during this timing study.** It holds the German budgets fixed. Given a recognized peacetime foreign construction offer or colonial conquest, decline by invoking the visible **No** button once. Every refusal is a strategic decision. Each one enters the time to first decision, the interruption interval, the action record and its own count. This tests one fixed behavior, without making a claim about the best way to play.

| Visible choice | Confirm source | Decline source | Additional requirement |
| --- | --- | --- | --- |
| Warship Trade | PopupUI closure 14 | Current UI, 15 | Captured trade for Germany with a distinct minor, positive quantity of at most 100, matching design identity, finite profit and bound confirm action |
| Colonial conquest | PopupUI closure 21 | Current UI, 22 | Captured conquest for the current German player, distinct minor, province and bound confirm action |

Require the original presentation instance, header, body, Yes / No labels, both ready and distinct buttons, correct callbacks and owners, no concurrent alternative popup, custom on-show handler, ship tooltip or slider. Recheck the choice, control, owner and serial before acting. A report and an offer use the same monotone presentation sequence. A campaign event uses its own sequence and requires the observed controller call for the chosen answer. A decline receipt means a verified negative button dispatch. It cannot establish what accepting would have caused.

Information-only windows have separate [source checks](../debug/ModeLab/ModeNotices.cs). These include the verified refresh-only message pairs with no inner decisions. Neither the title nor a shared callback address can authorize a button press on its own. Stop on an unrecognized prompt, an inactive button, a changed campaign, a battle or missing authority. Retain every incomplete attempt. The controller has no fallback answer.

## Compulsory AI messages

K008 stopped on a single answer for an AI government. The event appeared in Germany's queue. Treat it as an acknowledgement with consequences. Starting with K009, the only eligible foreign cases are **83, emergency funding**, and **84, leadership replacement**. Both need an active event explicitly shown to the player, exactly one matching enabled answer, an identified active AI major other than Germany, the precise question and answer keys, parameter lists, numeric terms and flags. A German deficit, dismissal, unidentified message, wartime interaction or alternative response remains outside this policy.

The human-controlled treasury must be unchanged during the call. Record the other actor's cash immediately before and after the normal button invokes the controller. Record negative relief arrivals as `ai-relief` and zero or positive arrivals as `ai-relief-nonnegative`. K013 stopped after eight advances because France had $68,528,848 on arrival with a pending 83. An [unmodified Austrian observation](ai-spending.md) also shows a positive balance at arrival. The shortfall test applies when the game creates the notice. The later response cannot establish the earlier balance. Eligibility still requires the complete single-answer event described above. The listed rate of ten monthly allocations is a term. A before-and-after change measures the net effect of that dispatch. It cannot independently establish the allocation used, the gross payment, the frequency of aid or a human preference. Neither single-button event counts as a strategic decision. It still takes a prompt interval and an action record. The verifier shares the event serial sequence between these cases and ordinary decisions.

## Does a question still need an answer?

On this build, `Ui.RefreshEvents` scans the list, skips an inactive item at offset +365 and opens the first active item at +511. `CampaignController.AnswerEvent` clears the active flag at +510 and records the selected answer at +519. An entry can remain on the list. Treating a nonempty list as a pending question can stall the controller on an otherwise free map. Require each observed response to finish inactive, with the exact selected answer and a single matching controller receipt. Before dispatch and on return, wait for all active entries and presented questions. Reject null entries. The controller never clears the game's list.

### Several questions in one refresh

K011 stalled on the whole list. K012 passed the active-item check and reached a batch of four AI funding messages in month five. Its exit retained the final three. The normal selection handler invokes `AnswerEvent` at +113, clears the controls at +175 and calls its completion delegate at +205. That delegate reaches `Ui.RefreshCampaignUI`, which invokes `RefreshEvents` at +303. The game can open the next question before the first click returns.

Starting with K013, keep confirmation tied to the original recipient, presentation number, event, answer and button. A new unanswered presentation is admissible only if its serial is exactly one higher, the event differs and the prior delivery finished exactly once. Do not spend the next answer on the same click. The [offline exercise](../debug/ModeLab/ModeEventTests.cs) reproduces a four-recipient queue with the same data, window and answer. It rejects early or incomplete presentations, an inactive successor, duplicate deliveries, a stale click and a replacement button.

## Isolated rehearsals

The [registered study](mode-plan.json) reserves K001–K099 for engineering and excludes all of them. The normal cap is one or two advances. K001 is a one-advance Mixed setup check without counters. K002–K006 tested subsequent setup, reporting and counter boundaries. K006 stopped at an optional colonial decision. Its additional [news capture](live-report-view.md) is a separate diagnostic.

Before K007, reserve K007–K009 with counters and start 1 or 2 for a **twelve-advance** input and instrumentation rehearsal. The longer cap exercises multiple arrival types in one process. Use another rehearsal only if unresolved technical evidence warrants it. After a term mismatch stopped K009 before any answer, K010–K012 extend the same excluded limit for addressing this issue. The extra menu check compares the two previously pending questions and the two AI cases before creating a campaign. No additional news capture runs in this configuration. These attempts cannot replace, pair with or count toward an official campaign. Keep their stops even if a later controller understands the same kind of prompt.

K013–K016 reserve the same rehearsal limit for exercising consecutive presentations after the K012 stop. Stop rehearsing once the corrected build covers the twelve advances with valid receipts and at least one strategic choice. Use the additional labels only to resolve outstanding technical problems.

Freeze the observer binary, plan, common settings, loader, order and decision protocol before V001. Require the exact same lock through V006. Retain each issued, process and recovery digest independently before the next launch. The [assignment](mode-plan.json) keeps three starts per setting, 30 advances, three adjacent pairs, and separate setup and fifteen-month windows. Do not replace a failed start. Publish only aggregates. Automatic choices supply behavior, never a measurement of enjoyment.
