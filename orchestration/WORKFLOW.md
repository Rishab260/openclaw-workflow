# OpenClaw Orchestration Workflow

Visual map of the live OpenClaw multi-agent pipeline defined in `roster.yaml`, `router.py`, `ci_gates.sh`, `POLICY.md`, and `openclaw.json`.
Raw Mermaid source is also available in [`workflow.mmd`](./workflow.mmd).

```mermaid
flowchart TD
    %% Entry Points
    TG["Telegram"] --> LOCAL["local-assistant (ollama/gemma4:e4b, local read-only + vision)"]
    LOCAL -.->|"engineering tasks"| S1
    TALK["Desktop / Talk"] --> MAIN["main (gpt-6.3-astra, allowAgents: manager, local-assistant)"]
    MAIN -.->|"engineering tasks"| S1
    REQ["Engineering Request"] --> S1

    %% Stage 1 & Triage
    S1["1. spec_and_contract: manager (gemini-helium / medium)"]
    S1 --> ROUTER["router.py --triage (handoff.schema.json + regex RULES + Ollama gemma4:latest + 250K OpenAI cap)"]

    %% Stage 2
    ROUTER -.->|"new module / schema / API contract / scaling"| S2["2. architecture_and_spec_review: solutions-architect (gemini-4-carbon, read-only)"]
    ROUTER -->|"standard change"| S3
    S2 --> S3

    %% Stage 3
    S3["3. implementation (parallel, each writer in its own isolated git worktree)"]
    S3 --> SE1["software-engineer (gpt-6.2-sol / medium, own git worktree)"]
    S3 --> SE2["software-engineer-2 (gpt-6.1-terra / low, own git worktree)"]
    S3 --> DE["data-engineer (gpt-6.2-sol / medium, own git worktree)"]

    %% Integration Merge + Stage 4
    SE1 --> MERGE
    SE2 --> MERGE
    DE --> MERGE
    MERGE["Integrate worktree branches into ticket integration worktree"] --> S4
    S4["4. deterministic_ci_gates: ci_gates.sh on ticket worktree (ruff, mypy, pytest, pip-audit, jstest)"]

    %% Stage 5
    S4 -->|"gates_failed or build_changed"| S5["5. build_and_ci: build-engineer (gpt-6-luna / low, max 2 retries, reuses ticket worktree)"]
    S5 -->|"retry fix"| S4
    S5 -->|"build_retry >= 2"| S9

    %% Stage 6
    S4 -->|"gates passed"| S6["6. diff_and_specialist_review (parallel, read-only, <=5m re-review)"]
    S6 --> CR["code-reviewer (gemini-4-carbon / medium)"]
    S6 -.->|"auth / billing / DB / deps"| SEC["security-auditor (gpt-6.2-sol / medium, blocks Critical/High)"]
    S6 -.->|"XBRL / formulas / screener"| QV["quant-validator (gemini-4-carbon / medium)"]

    %% Stage 7
    CR --> S7
    SEC --> S7
    QV --> S7
    S7["7. acceptance_and_regression: qa-engineer (gemini-helium / medium + browser)"]

    %% Stage 8
    S7 -.->|"Docker / CI-CD / Terraform / staging / rollback"| S8["8. staging_and_infra: cloud-devops-engineer (gpt-6.2-sol / medium, own git worktree)"]
    S7 -->|"no infra changes"| DONE["Manager Consolidated Report, Approval Gate & Worktree Cleanup"]
    S8 --> DONE

    %% Stage 9
    CB["Event Trigger: retry > 2 | build_retry >= 2 | stalled | PR bounces >= 3 | token spike"] -.-> S9
    S9["9. circuit_breaker: team-coach (gemini-helium / medium, advisory only, tools deny=*)"]
    S9 --> S1

    %% Styling
    classDef entry fill:#1e293b,stroke:#64748b,color:#f8fafc
    classDef manager fill:#1d4ed8,stroke:#60a5fa,color:#eff6ff
    classDef router fill:#4338ca,stroke:#818cf8,color:#eef2ff
    classDef impl fill:#0f766e,stroke:#2dd4bf,color:#f0fdfa
    classDef gate fill:#334155,stroke:#94a3b8,color:#f8fafc
    classDef review fill:#7c2d12,stroke:#fb923c,color:#fff7ed
    classDef qa fill:#15803d,stroke:#4ade80,color:#f0fdf4
    classDef coach fill:#991b1b,stroke:#f87171,color:#fef2f2

    class TG,TALK,REQ,MAIN,LOCAL,DONE entry
    class S1 manager
    class ROUTER router
    class S3,SE1,SE2,DE,S5,S8 impl
    class S4,MERGE gate
    class S2,S6,CR,SEC,QV review
    class S7 qa
    class CB,S9 coach
```

## Git Worktrees, Context Caps & Escalation Rules

- **Git worktrees:** Every writer (`software-engineer`, `software-engineer-2`, `data-engineer`, `cloud-devops-engineer`) uses its own isolated `git worktree` + branch via `orchestration/worktree.sh`; parallel branches merge into one ticket integration worktree before final `ci_gates.sh`, review, and QA; `build-engineer` reuses that worktree sequentially; temporary worktrees are cleaned up via `worktree.sh cleanup`.
- **Internet grounding:** `group:web` (`web_search` via self-hosted `searxng` at `http://127.0.0.1:8888` + `web_fetch`) is enabled for `main`, `manager`, and all 10 engineering subagents (`team-coach` remains tool-less). Cache repeated docs under `orchestration/doc-cache/`.
- **Mechanical enforcement & observability:** Native OpenClaw plugin `orchestration-guard` (`orchestration/plugin/`) mechanically enforces isolated worktrees on writers, CI gate evidence before review/QA, the build-engineer 2-retry cap, and roster model allowlists via `before_tool_call`, while logging metadata to `orchestration/telemetry.jsonl`. Inspect with `uv run --script orchestration/metrics.py [--repo <path>]`.
- **Batch & background lanes:** Prepare or submit non-urgent tickets with `uv run --script orchestration/lanes.py submit <ticket.json> [--dry-run]` (uses `OPENAI_API_KEY` / `GEMINI_API_KEY` only on live submit).
- **Local assistant (`local-assistant`):** Runs `ollama/gemma4:e4b` (`num_ctx: 32768`, `keep_alive: "10m"`, zero cloud fallback, hard read-only + SearXNG + vision). Handles Telegram prompts directly and delegates engineering tasks to `manager`; also callable opt-in by `main` and `manager` for offline Q&A or pre-digesting logs/screenshots.
- **OpenAI input cap:** `250,000` tokens (`default_openai` window `272,000`); oversize payloads reroute via `[gemini-4-carbon (200K), gemini-helium (983K)]`.
- **Escalations:**
  - `manager`: `gemini-helium` -> `gemini-4-neon` (failed multi-ticket decomposition)
  - `software-engineer`: `gpt-6.2-sol (medium)` -> retry 2 `high` -> retry 3 `gpt-6.3-astra (medium)`
  - `software-engineer-2`: `gpt-6.1-terra (low)` -> retry 1 `medium` -> retry 2 `gpt-6.2-sol (medium)`
  - `data-engineer`: `gpt-6.2-sol (medium)` -> retry 2 `gpt-6.3-astra (medium)`
  - `qa-engineer`: `gemini-helium (medium)` -> retry 2 `gemini-4-carbon (medium)`
  - `solutions-architect` / `quant-validator`: `gemini-4-carbon` -> `gpt-6.3-astra`
  - `security-auditor`: `gpt-6.2-sol` -> `gemini-4-carbon`
