# OpenClaw AI Software Engineering Workflow

Secret-free export of the 13-agent OpenClaw software engineering workflow, deterministic orchestration router, live `orchestration-guard` Gateway plugin, isolated git worktree tooling, self-hosted SearXNG grounding config, shared operator guidance, and custom skills.

## Pipeline Overview

```mermaid
flowchart TD
    TG["Telegram / Talk"] --> MAIN["main (gpt-6.3-astra, allowAgents: manager)"]
    MAIN -.->|"engineering tasks"| S1
    REQ["Engineering Request"] --> S1

    S1["1. spec_and_contract: manager (gemini-helium / medium)"]
    S1 --> ROUTER["router.py --triage (handoff.schema.json + regex RULES + Ollama gemma4:latest + 250K OpenAI cap)"]

    ROUTER -.->|"new module / schema / API contract / scaling"| S2["2. architecture_and_spec_review: solutions-architect (gemini-4-carbon, read-only)"]
    ROUTER -->|"standard change"| S3
    S2 --> S3

    S3["3. implementation (parallel, each writer in its own isolated git worktree)"]
    S3 --> SE1["software-engineer (gpt-6.2-sol / medium, own git worktree)"]
    S3 --> SE2["software-engineer-2 (gpt-6.1-terra / low, own git worktree)"]
    S3 --> DE["data-engineer (gpt-6.2-sol / medium, own git worktree)"]

    SE1 --> MERGE
    SE2 --> MERGE
    DE --> MERGE
    MERGE["Integrate worktree branches into ticket integration worktree"] --> S4
    S4["4. deterministic_ci_gates: ci_gates.sh on ticket worktree (ruff, mypy, pytest, pip-audit, jstest)"]

    S4 -->|"gates_failed or build_changed"| S5["5. build_and_ci: build-engineer (gpt-6-luna / low, max 2 retries, reuses ticket worktree)"]
    S5 -->|"retry fix"| S4
    S5 -->|"build_retry >= 2"| S9

    S4 -->|"gates passed"| S6["6. diff_and_specialist_review (parallel, read-only, <=5m re-review)"]
    S6 --> CR["code-reviewer (gemini-4-carbon / medium)"]
    S6 -.->|"auth / billing / DB / deps"| SEC["security-auditor (gpt-6.2-sol / medium, blocks Critical/High)"]
    S6 -.->|"XBRL / formulas / screener"| QV["quant-validator (gemini-4-carbon / medium)"]

    CR --> S7
    SEC --> S7
    QV --> S7
    S7["7. acceptance_and_regression: qa-engineer (gemini-helium / medium + browser)"]

    S7 -.->|"Docker / CI-CD / Terraform / staging / rollback"| S8["8. staging_and_infra: cloud-devops-engineer (gpt-6.2-sol / medium, own git worktree)"]
    S7 -->|"no infra changes"| DONE["Manager Consolidated Report, Approval Gate & Worktree Cleanup"]
    S8 --> DONE

    CB["Event Trigger: retry > 2 | build_retry >= 2 | stalled | PR bounces >= 3 | token spike"] -.-> S9
    S9["9. circuit_breaker: team-coach (gemini-helium / medium, advisory only, tools deny=*)"]
    S9 --> S1
```

## Repository Layout

- `orchestration/` — Core deterministic router (`router.py`), roster (`roster.yaml`), compact handoff schema (`handoff.schema.json`), portable CI gates (`ci_gates.sh`), git worktree manager (`worktree.sh`), observability (`metrics.py`), batch/background lane helper (`lanes.py`), dry-run tests (`dry_run.py`), policy & diagrams (`POLICY.md`, `WORKFLOW.md`, `workflow.mmd`), OpenClaw config patch (`openclaw.patch.json`), and native Gateway plugin (`plugin/`).
- `agents/` — Per-agent `AGENTS.md`, `SOUL.md`, and `USER.md` across `main`, `manager`, and all 11 subagents.
- `guidance/` — Operator-managed `TEAM_GUIDANCE.md` injected across agents via the `agent-guidance` plugin.
- `skills/` — Custom OpenClaw skills (`ticket-orchestration`, `sec-xbrl-validation`, `security-audit-checklist`).
- `config/openclaw.sanitized.json` — Sanitized snapshot of `openclaw.json` with all secrets/tokens redacted.
- `services/searxng/` — Loopback-only SearXNG Docker launcher and `settings.example.yml` template (JSON API enabled).
- `sync.sh` — Re-syncs live `~/.openclaw` workflow files into this repo safely without copying credentials, databases, or chat memories.

## Quick Verification & Restore

```bash
# 1. Run orchestration & plugin tests
uv run --script orchestration/dry_run.py
node --test orchestration/plugin/test_guard.mjs

# 2. Launch local SearXNG (127.0.0.1:8888, JSON API enabled)
./services/searxng/docker-run.sh

# 3. Install plugins in OpenClaw
openclaw plugins install @openclaw/searxng-plugin
openclaw plugins install --link ~/.openclaw/workspace/orchestration/plugin --force

# 4. Inspect live telemetry & check for worktree leaks
uv run --script orchestration/metrics.py --repo <path-to-project>
```

## Security Notice

This repository intentionally excludes all SQLite databases, credentials, API keys, Gateway auth tokens, Telegram bot tokens, SearXNG secret keys, chat logs, and daily memory files.
