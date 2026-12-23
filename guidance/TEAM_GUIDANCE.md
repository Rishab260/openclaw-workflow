# Shared OpenClaw Engineering Team Guidance

This file is operator-managed via `agent-guidance` and injected across the engineering roster.

## Non-Negotiables
- **Isolated worktrees:** Every writer (`software-engineer`, `software-engineer-2`, `data-engineer`, `cloud-devops-engineer`) works strictly in its own `git worktree` created via `~/.openclaw/workspace/orchestration/worktree.sh`. Never edit directly in the primary checkout or another agent's worktree.
- **Compact handoffs:** Pass only the `handoff.schema.json` envelope (`ticket_id, summary, contract_hash, changed_files, diff_path, test_output_path, retry_count, triggered_specialists`) plus one line for role, write scope, and worktree path. Never dump raw transcripts or raw SEC/XBRL filings into prompts.
- **Deterministic gates first:** Always run `~/.openclaw/workspace/orchestration/ci_gates.sh <worktree>` before spawning review or QA agents.
- **Prompt cache hygiene:** Keep fixed instructions at the top and changing ticket IDs, diffs, and timestamps at the end.
- **Grounding & caching:** Use `web_search` (SearXNG) and `web_fetch` when up-to-date external facts are needed, and cache reused documentation under `~/.openclaw/workspace/orchestration/doc-cache/`.
- **Release & safety gates:** Never deploy to production, publish packages, or merge with unresolved Critical or High security findings without explicit owner approval.
