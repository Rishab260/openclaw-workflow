# Agent routing and cost policy

Files: `roster.yaml` (roster), `router.py` (routing), `handoff.schema.json` (envelope), `ci_gates.sh`, `worktree.sh`, `metrics.py` (observability), `lanes.py` (batch/background lanes), `plugin/` (`orchestration-guard` live OpenClaw hook plugin).

## Pipeline
spec_and_contract -> architecture_and_spec_review (conditional) -> implementation (parallel; every writer
in its own git worktree) -> integrate branches into ticket worktree -> deterministic_ci_gates ->
build_and_ci (2 retries, reuses ticket worktree) -> diff_and_specialist_review (parallel) ->
acceptance_and_regression -> staging_and_infra (conditional, own git worktree) -> circuit_breaker (event-driven).

## Git worktrees
- Every writer (`software-engineer`, `software-engineer-2`, `data-engineer`, and `cloud-devops-engineer` when editing files) works in its own isolated `git worktree` and branch; never in the primary checkout or another agent's worktree.
- Assign disjoint write scopes when implementers run in parallel, then merge their branches into one ticket integration worktree before final `ci_gates.sh`, Stage 6 reviews, and Stage 7 QA.
- `build-engineer` runs sequentially in the ticket's integration worktree (never concurrently with an implementer).
- Use `orchestration/worktree.sh` (`create`, `integrate`, `list`, `cleanup`, `prune`) to manage ticket worktrees cleanly and remove them after merge or ticket closure.

## Where each rule is enforced
| Rule | OpenClaw (live path) | By manager / router.py |
|---|---|---|
| Model, thinking, narrow tools, read-only reviewers | openclaw.json per agent | |
| Isolated worktrees, CI gates before review/QA, build retry cap (2), roster model check | `orchestration-guard` plugin (`before_tool_call`) | yes, using `router.py` & `worktree.sh` |
| Retry escalation, pipeline order, triggers, 250K OpenAI cap | | yes, using `router.py` |
| Per-ticket telemetry & worktree leak audit | `orchestration-guard` (`telemetry.jsonl`) | `metrics.py [--repo ...]` |

OpenClaw calls GitHub Copilot directly.

## Caching
- Keep system prompts static. Put ticket ids, timestamps and other changing data at the END of the user turn.
- Send all reviewers the same snapshot together; run sequential re-reviews within 5 minutes.
- From 2027-01-12 Gemini 4 bills cache writes at 1.25x with a 5-minute minimum TTL: cache only what will be re-read.
- Do not request long OpenAI cache retention (12-hour writes bill at 2.5x).

## Tiers, lanes, search
- Standard tier, global endpoints. No Fast, Ultrafast, persistent reasoning or regional residency.
- Batch/Flex (50% off): data-quality reports, regression sweeps, golden XBRL runs.
- Background mode (30-40% off): non-urgent CI fixes, async refactors.
- Both lanes need direct provider API keys (`OPENAI_API_KEY` / `GEMINI_API_KEY`). Use `orchestration/lanes.py prepare <ticket.json>` or `lanes.py submit <ticket.json> [--dry-run]` to generate/submit JSONL batch or background jobs.
- Internet grounding (`group:web`: `web_search` via self-hosted SearXNG at `http://127.0.0.1:8888` + `web_fetch`) is enabled for `main`, `manager`, and all 10 engineering subagents (`team-coach` remains advisory/tool-less). Cache repeated documentation lookups under `orchestration/doc-cache/`.

## Local triage & local assistant
- `router.py ticket.json --triage` asks local Ollama (`gemma4:latest`). It can add specialists, never remove them.
- `local-assistant` (`ollama/gemma4:e4b`, `num_ctx: 32768`, `keep_alive: "10m"`, strictly read-only + SearXNG + vision, zero cloud fallback) handles Telegram channel prompts and optional offline/local log or doc pre-digestion, delegating engineering tasks to `manager`. Kept out of Stages 2–9.
