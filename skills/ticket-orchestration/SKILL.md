---
name: ticket-orchestration
description: Standard operating runbook for the Manager agent to route tickets, isolate writers in git worktrees, run deterministic CI gates, coordinate reviews/QA, and record telemetry without tripping orchestration-guard blocks.
---

# Ticket Orchestration Runbook

Use this exact sequence whenever executing an engineering ticket under `manager`.

## 1. Write Ticket & Route Deterministically
Write a JSON ticket matching `~/.openclaw/workspace/orchestration/handoff.schema.json` and run:

```bash
uv run --script ~/.openclaw/workspace/orchestration/router.py <ticket.json> --triage
```

Spawn **only** the agents listed in the router output, using its `model` and `thinking` values (enforced mechanically by `orchestration-guard`).

## 2. Pre-Code Architecture Review (Conditional)
If `architecture_and_spec_review` lists `solutions-architect`, spawn it first with the ticket envelope and wait for its ADR / contract before implementation.

## 3. Isolated Worktree Implementation (Parallel)
For each implementer (`software-engineer`, `software-engineer-2`, `data-engineer`), create an isolated worktree:

```bash
~/.openclaw/workspace/orchestration/worktree.sh create <repo> <ticket_id> <agent> <base_ref>
```

Include the returned worktree path, write scope, and compact envelope in each brief (`orchestration-guard` blocks writer spawns that omit a worktree path). Assign disjoint write scopes when running writers in parallel.

## 4. Integrate & Run Deterministic CI Gates
Merge all worker branches into one ticket integration worktree before any review or QA:

```bash
INT=$(~/.openclaw/workspace/orchestration/worktree.sh integrate <repo> <ticket_id> <base_ref> wt/<ticket_id>/<agent1> ...)
~/.openclaw/workspace/orchestration/ci_gates.sh "$INT" /tmp/<ticket_id>.log
git -C "$INT" diff <base_ref>...HEAD > /tmp/<ticket_id>.diff
```

- If `ci_gates.sh` exits non-zero: spawn `build-engineer` against `"$INT"` (max 2 retries; `orchestration-guard` blocks retry `>= 2` and requires `team-coach`).
- If `ci_gates.sh` exits 0 and diff is non-empty: proceed to Step 5.

## 5. Parallel Review & Independent QA
Spawn `code-reviewer` plus any triggered `security-auditor` and `quant-validator` **in parallel** on the same snapshot, passing `diff_path` and `test_output_path` in the envelope (`orchestration-guard` requires CI/diff evidence before spawning reviewers or QA). Re-reviews must go out within 5 minutes to preserve prompt cache hits.

- Never recommend merge with any unresolved Critical or High security finding.
- After reviews pass, spawn `qa-engineer` on `"$INT"`.
- If `staging_and_infra` lists `cloud-devops-engineer`, spawn it in its own worktree (`worktree.sh create <repo> <ticket_id> cloud-devops-engineer <base_ref>`).

## 6. Cleanup & Observability
After merge or ticket closure, remove temporary worktrees and inspect telemetry:

```bash
~/.openclaw/workspace/orchestration/worktree.sh cleanup <repo> <ticket_id>
uv run --script ~/.openclaw/workspace/orchestration/metrics.py --repo <repo>
```

For non-urgent `batch` or `background` jobs (`golden_xbrl_tests`, `regression_sweep`, `async_refactor`), use `uv run --script ~/.openclaw/workspace/orchestration/lanes.py submit <ticket.json> --dry-run` before any live submission.
