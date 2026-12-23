import fs from "node:fs";
import os from "node:os";
import path from "node:path";

const DEFAULT_TELEMETRY = path.join(
  os.homedir(),
  ".openclaw",
  "workspace",
  "orchestration",
  "telemetry.jsonl",
);

const WRITER_AGENTS = new Set([
  "software-engineer",
  "software-engineer-2",
  "data-engineer",
  "cloud-devops-engineer",
]);

const REVIEW_AND_QA_AGENTS = new Set([
  "code-reviewer",
  "security-auditor",
  "quant-validator",
  "qa-engineer",
]);

// Allowed model refs per agent (primary + escalation + oversize route), synced with roster.yaml
const ALLOWED_MODELS = {
  manager: new Set(["github-copilot/gemini-helium", "github-copilot/gemini-4-neon"]),
  "solutions-architect": new Set([
    "github-copilot/gemini-4-carbon",
    "github-copilot/gpt-6.3-astra",
    "github-copilot/gemini-helium",
  ]),
  "software-engineer": new Set([
    "github-copilot/gpt-6.2-sol",
    "github-copilot/gpt-6.3-astra",
    "github-copilot/gemini-4-carbon",
    "github-copilot/gemini-helium",
  ]),
  "software-engineer-2": new Set([
    "github-copilot/gpt-6.1-terra",
    "github-copilot/gpt-6.2-sol",
    "github-copilot/gemini-4-carbon",
    "github-copilot/gemini-helium",
  ]),
  "data-engineer": new Set([
    "github-copilot/gpt-6.2-sol",
    "github-copilot/gpt-6.3-astra",
    "github-copilot/gemini-4-carbon",
    "github-copilot/gemini-helium",
  ]),
  "build-engineer": new Set([
    "github-copilot/gpt-6-luna",
    "github-copilot/gemini-4-carbon",
    "github-copilot/gemini-helium",
  ]),
  "qa-engineer": new Set([
    "github-copilot/gemini-helium",
    "github-copilot/gemini-4-carbon",
  ]),
  "code-reviewer": new Set([
    "github-copilot/gemini-4-carbon",
    "github-copilot/gemini-helium",
  ]),
  "security-auditor": new Set([
    "github-copilot/gpt-6.2-sol",
    "github-copilot/gemini-4-carbon",
    "github-copilot/gemini-helium",
  ]),
  "quant-validator": new Set([
    "github-copilot/gemini-4-carbon",
    "github-copilot/gpt-6.3-astra",
    "github-copilot/gemini-helium",
  ]),
  "cloud-devops-engineer": new Set([
    "github-copilot/gpt-6.2-sol",
    "github-copilot/gemini-4-carbon",
    "github-copilot/gemini-helium",
  ]),
  "team-coach": new Set(["github-copilot/gemini-helium"]),
  "local-assistant": new Set(["ollama/gemma4:e4b"]),
};

export function extractTicketId(text) {
  if (typeof text !== "string") return null;
  const jsonMatch = text.match(/"ticket_id"\s*:\s*"([A-Za-z0-9._-]{1,64})"/);
  if (jsonMatch) return jsonMatch[1];
  const tagMatch = text.match(/\b([A-Z]{2,6}-\d{1,6})\b/);
  return tagMatch ? tagMatch[1] : null;
}

export function extractRetryCount(text) {
  if (typeof text !== "string") return 0;
  const m = text.match(/"(?:build_)?retry_count"\s*:\s*(\d+)/);
  if (m) return Number.parseInt(m[1], 10);
  const prose = text.match(/\b(?:build_retry_count|retry_count|retry)\s*[:=#]\s*(\d+)/i);
  return prose ? Number.parseInt(prose[1], 10) : 0;
}

export function isStandupOrStatusOnly(task) {
  if (typeof task !== "string") return false;
  return /\b(standup|status[- ]only|status check|status update)\b/i.test(task) &&
    !/\b(implement|edit|modify|refactor|fix|patch|write code|create file)\b/i.test(task);
}

export function evaluateManagerSpawn(params, cfg = {}) {
  const enforceWorktrees = cfg.enforceWorktrees !== false;
  const enforceReviewGates = cfg.enforceReviewGates !== false;
  const enforceBuildRetryCap = cfg.enforceBuildRetryCap !== false;
  const enforceRosterModels = cfg.enforceRosterModels !== false;

  const target = typeof params?.agentId === "string" ? params.agentId.trim() : "";
  const task = typeof params?.task === "string" ? params.task : "";
  const model = typeof params?.model === "string" ? params.model.trim() : "";
  const ticketId = extractTicketId(task);
  const retryCount = extractRetryCount(task);

  if (!target) {
    return { allowed: true, target, ticketId, retryCount };
  }

  // 1. Model compliance check against roster.yaml
  if (enforceRosterModels && model && ALLOWED_MODELS[target]) {
    const allowed = ALLOWED_MODELS[target];
    if (!allowed.has(model)) {
      return {
        allowed: false,
        rule: "roster_model",
        target,
        ticketId,
        retryCount,
        reason: `Orchestration guard: model '${model}' is not in the allowed roster/escalation/oversize list for '${target}' (${[...allowed].join(", ")}). Run orchestration/router.py first.`,
      };
    }
  }

  if (isStandupOrStatusOnly(task)) {
    return { allowed: true, target, ticketId, retryCount, standup: true };
  }

  // 2. Mandatory isolated git worktree on writers
  if (enforceWorktrees && WRITER_AGENTS.has(target)) {
    const hasWorktree = /\b(worktree|wt\/[A-Za-z0-9._-]+|worktrees\/)\b/i.test(task);
    // Allow read-only planning/advisory queries to cloud-devops-engineer if explicitly read-only
    const isReadOnlyPlan =
      target === "cloud-devops-engineer" &&
      /\b(plan only|no file edits|read-only|rollback plan only)\b/i.test(task);
    if (!hasWorktree && !isReadOnlyPlan) {
      return {
        allowed: false,
        rule: "isolated_worktree",
        target,
        ticketId,
        retryCount,
        reason: `Orchestration guard: writer '${target}' must run in an isolated git worktree. Create one with ~/.openclaw/workspace/orchestration/worktree.sh create <repo> <ticket_id> ${target} and include the worktree path in the handoff brief.`,
      };
    }
  }

  // 3. Deterministic CI gates precondition before review / QA
  if (enforceReviewGates && REVIEW_AND_QA_AGENTS.has(target)) {
    const hasEvidence =
      /\b(ci_gates|test_output_path|diff_path|gates?\s+pass|exit\s+0)\b/i.test(task) ||
      /\.diff\b/i.test(task);
    if (!hasEvidence) {
      return {
        allowed: false,
        rule: "ci_gates_before_review",
        target,
        ticketId,
        retryCount,
        reason: `Orchestration guard: run ~/.openclaw/workspace/orchestration/ci_gates.sh <worktree> and include diff_path / test_output_path evidence in the handoff before spawning '${target}'.`,
      };
    }
  }

  // 4. Build retry cap -> circuit breaker
  if (enforceBuildRetryCap && target === "build-engineer" && retryCount >= 2) {
    return {
      allowed: false,
      rule: "build_retry_cap",
      target,
      ticketId,
      retryCount,
      reason: `Orchestration guard: build-engineer retry limit (2) reached (retry_count=${retryCount}). Trigger 'team-coach' circuit breaker instead of retrying build-engineer.`,
    };
  }

  return { allowed: true, target, ticketId, retryCount };
}

function appendTelemetry(filePath, record) {
  try {
    fs.mkdirSync(path.dirname(filePath), { recursive: true });
    fs.appendFileSync(
      filePath,
      JSON.stringify({ ts: new Date().toISOString(), ...record }) + "\n",
      "utf8",
    );
  } catch {
    // Never fail agent execution due to telemetry I/O
  }
}

function detectOrchestrationCommand(params) {
  const cmd = typeof params?.command === "string" ? params.command : "";
  if (!cmd) return null;
  if (cmd.includes("router.py")) return "router.py";
  if (cmd.includes("ci_gates.sh")) return "ci_gates.sh";
  if (cmd.includes("worktree.sh")) return "worktree.sh";
  if (cmd.includes("lanes.py")) return "lanes.py";
  return null;
}

export default {
  id: "orchestration-guard",
  name: "Orchestration Guard & Telemetry",
  description:
    "Enforces OpenClaw multi-agent pipeline guardrails on manager spawns and logs structured telemetry.",
  register(api) {
    const cfg = api.pluginConfig ?? {};
    const telemetryPath =
      typeof cfg.telemetryPath === "string" && cfg.telemetryPath.trim()
        ? cfg.telemetryPath.trim()
        : DEFAULT_TELEMETRY;

    api.on(
      "before_tool_call",
      (event, ctx) => {
        if (ctx?.agentId !== "manager") return;
        const result = evaluateManagerSpawn(event?.params, cfg);
        appendTelemetry(telemetryPath, {
          event: "spawn_guard",
          agentId: ctx.agentId,
          targetAgent: result.target || null,
          ticketId: result.ticketId,
          retryCount: result.retryCount,
          model: event?.params?.model ?? null,
          allowed: result.allowed,
          rule: result.rule ?? null,
        });
        if (!result.allowed) {
          return { block: true, blockReason: result.reason };
        }
      },
      { matcher: ["sessions_spawn"], priority: 50 },
    );

    api.on(
      "after_tool_call",
      (event, ctx) => {
        const toolName = event?.toolName ?? null;
        const cmdTag = toolName === "exec" ? detectOrchestrationCommand(event?.params) : null;
        if (toolName !== "sessions_spawn" && !cmdTag) return;
        appendTelemetry(telemetryPath, {
          event: "tool_call",
          agentId: ctx?.agentId ?? null,
          toolName,
          cmdTag,
          targetAgent:
            toolName === "sessions_spawn" ? (event?.params?.agentId ?? null) : null,
          ticketId:
            toolName === "sessions_spawn" ? extractTicketId(event?.params?.task) : null,
          durationMs: typeof event?.durationMs === "number" ? event.durationMs : null,
          ok: !event?.error,
        });
      },
      { matcher: ["sessions_spawn", "exec"], priority: 10 },
    );

    api.on("model_call_ended", (event, ctx) => {
      appendTelemetry(telemetryPath, {
        event: "model_call",
        agentId: ctx?.agentId ?? null,
        provider: event?.provider ?? null,
        model: event?.model ?? null,
        durationMs: typeof event?.durationMs === "number" ? event.durationMs : null,
        outcome: event?.outcome ?? null,
        contextTokenBudget: event?.contextTokenBudget ?? null,
        errorCategory: event?.errorCategory ?? null,
      });
    });

    api.on("subagent_spawned", (event, ctx) => {
      appendTelemetry(telemetryPath, {
        event: "subagent_spawned",
        parentAgentId: ctx?.agentId ?? null,
        childSessionKey: event?.childSessionKey ?? null,
        runId: event?.runId ?? null,
      });
    });

    api.on("subagent_ended", (event, ctx) => {
      appendTelemetry(telemetryPath, {
        event: "subagent_ended",
        parentAgentId: ctx?.agentId ?? null,
        childSessionKey: event?.childSessionKey ?? null,
        runId: event?.runId ?? null,
        outcome: event?.outcome ?? null,
      });
    });
  },
};
