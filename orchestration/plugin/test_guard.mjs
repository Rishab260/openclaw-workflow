import assert from "node:assert/strict";
import test from "node:test";
import { evaluateManagerSpawn, extractRetryCount, extractTicketId } from "./index.js";

test("blocks writer spawn without isolated worktree", () => {
  const res = evaluateManagerSpawn({
    agentId: "software-engineer",
    task: '{"ticket_id":"MT-1","summary":"Add feature"}',
  });
  assert.equal(res.allowed, false);
  assert.equal(res.rule, "isolated_worktree");
});

test("allows writer spawn with isolated worktree", () => {
  const res = evaluateManagerSpawn({
    agentId: "software-engineer",
    model: "github-copilot/gpt-6.2-sol",
    task: 'Worktree: /tmp/repo-worktrees/MT-1-software-engineer\n{"ticket_id":"MT-1","summary":"Add feature"}',
  });
  assert.equal(res.allowed, true);
  assert.equal(res.ticketId, "MT-1");
});

test("blocks reviewer spawn without CI gate / diff evidence", () => {
  const res = evaluateManagerSpawn({
    agentId: "code-reviewer",
    task: "Please review MT-2 changes",
  });
  assert.equal(res.allowed, false);
  assert.equal(res.rule, "ci_gates_before_review");
});

test("allows reviewer spawn with diff_path and ci_gates evidence", () => {
  const res = evaluateManagerSpawn({
    agentId: "code-reviewer",
    model: "github-copilot/gemini-4-carbon",
    task: '{"ticket_id":"MT-2","diff_path":"/tmp/MT-2.diff","test_output_path":"/tmp/MT-2.log"}',
  });
  assert.equal(res.allowed, true);
});

test("blocks build-engineer when retry_count >= 2", () => {
  const res = evaluateManagerSpawn({
    agentId: "build-engineer",
    task: '{"ticket_id":"MT-3","retry_count":2,"test_output_path":"/tmp/MT-3.log"}',
  });
  assert.equal(res.allowed, false);
  assert.equal(res.rule, "build_retry_cap");
});

test("blocks disallowed model override", () => {
  const res = evaluateManagerSpawn({
    agentId: "build-engineer",
    model: "anthropic/claude-opus-5.6",
    task: '{"ticket_id":"MT-4","retry_count":0}',
  });
  assert.equal(res.allowed, false);
  assert.equal(res.rule, "roster_model");
});

test("allows standup query without worktree or CI gate", () => {
  const res = evaluateManagerSpawn({
    agentId: "software-engineer",
    task: "Standup status check: share verified work, next action, and blockers.",
  });
  assert.equal(res.allowed, true);
  assert.equal(res.standup, true);
});

test("extracts ticket IDs and retry counts", () => {
  assert.equal(extractTicketId('{"ticket_id":"KAN-42"}'), "KAN-42");
  assert.equal(extractTicketId("Reviewing MT-108"), "MT-108");
  assert.equal(extractRetryCount('{"build_retry_count": 3}'), 3);
});

test("allows manager spawning local-assistant with ollama/gemma4:e4b", () => {
  const res = evaluateManagerSpawn({
    agentId: "local-assistant",
    model: "ollama/gemma4:e4b",
    task: "Summarize the CI failure log in /tmp/MT-5.log",
  });
  assert.equal(res.allowed, true);
  assert.equal(res.ticketId, "MT-5");
});
