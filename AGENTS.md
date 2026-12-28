# Admiral Dreadnoughts work tracking

For **every project change or investigation**, create a task in Ridgeline on the existing Admiral Dreadnoughts board before starting the work. This includes code, documentation, bug fixes, experiments, data collection, statistical analysis, reporting and verification. When continuing a task already created for the same work, update that card. Split distinct deliverables into linked tasks so progress can be followed.

- Use `python scripts/ridgeline_board.py` in the connected checkout to read and validate Ridgeline tasks. Use `--out <new-file.json>` to export a Ridgeline backup or `--task EXP-01 --status "In progress" --revision <current>` to change a card. Replace the example ID with the actual task. The adapter uses the existing Admiral SQL API, keeping a single board and history.
- Read `GET http://127.0.0.1:8774/api/board` and check the project schema. If offline, start the existing local server from the checkout with `python scripts/kanban.py serve`. See `docs/board/README.md` in the checkout.
- Create cards with `POST /api/tasks` and update them with `PATCH /api/tasks/{id}`. Use the current revision in `If-Match`. Refresh on conflicts. Preserve other work and assignments. Never edit the running SQLite database directly.
- Record the intended result, prerequisites and testable acceptance criteria. Mark current work In progress. Keep blockers and missing evidence visible. Add results, relevant file names and verification to the note before checking criteria and marking Done. Mention the task IDs at handoff.
- If the board is unavailable, record pending cards locally and sync through the API when it returns. Keep game files, private saves and raw logs out of tickets and Git. Preserve existing clean-play gates.
- At build and QA checkpoints, review [the campaign map](research/campaign.md) and update it when evidence changes. Keep stock, modified and simulated results separate.
- Build, test and run offline simulators as needed. Run independent cases in parallel with isolated outputs. Launch the game only for evidence that simulations and existing captures cannot provide.
- Use simulated decisions for all player tests. Keep enjoyment unmeasured.
- Keep technical QA, integration, regression and release checks. Do not schedule independent board reviews or require them for sign-off.
- Each agent reviews its own work before handoff. When it needs a second opinion, it asks a QA sub-agent by default or a specialist sub-agent if the question calls for different expertise. Keep this rule off the board.
