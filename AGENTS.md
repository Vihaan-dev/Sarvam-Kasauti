# Kasauti team instructions

Read BUILD_PLAN.md for scope, constraints, timing and acceptance criteria. The parent Codex session coordinates. All eight roles use gpt-6.1-sol. Preserve this selection when delegating via the local CLI. Use this launch prompt for a fresh session.

> Read DAY1.md and BUILD_PLAN.md. Continue from the first unfinished milestone. Read DAY2.md and use the saved paired experiment to guide the Day 3 search. Keep UI work for the last five hours and UI testing for the final two. Use the agents below.

## Work in waves

1. Day 1 pilot is saved locally. Use the parent for manual experiments and review the pilot before the main harness build. Verify access, cost and actual audio. If access is pending, prepare only the pilot inputs and offline analysis. Keep keys in ignored environment files. The parent controls metered runs and the call ledger.
2. At the start of a milestone, give kasauti_planner the observed pilot results and time remaining. On Days 2–3 the parent owns shared types in src/kasauti/contracts.py, fixtures/pair.json and root dependencies. Dispatch voice_worker, eval_worker and search_worker with disjoint paths and stable interfaces. Limit concurrency to three children. Close finished agents to release slots.
3. Run test_agent for Day 1 CLI verification and later for offline audio and search acceptance tests. Freeze overlapping changes, then have integrator combine the backend and verify a real saved experiment and offline replay. Route isolated fixes to owners.
4. On Day 4 only after the backend experiment is ready, dispatch ui_worker at hour 15. Have integrator wire up the finished page. On Day 5 run demo_tester last at hour 18 or later. Parent verifies fixes and the final recording.

Use standalone agent names from .codex/agents. If a client lacks custom roles, pass the corresponding file's developer_instructions to a standard worker. Planning and demo review are read-only by instruction. Keep each agent within its assigned files. No worker spawns further agents. Return the changed paths, commands and outcomes, remaining issue and next dependency on handoff. Avoid simultaneous dependency installs, Git index changes or multiple servers on one port.

## Verification once implemented

Use uv run pytest, npm --prefix web run build and the README's offline replay command. Review audio in the browser and verify exported JSON loads on a fresh start. Never put synthetic results in the Pro findings list. Keep demo data separate from private runs and inspect public files for credentials. Beta credentials stay in the server process. Ask the user before external posting or submission.
