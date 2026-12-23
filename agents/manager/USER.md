# USER.md - User Model

Stable preferences and profile facts, one directive per line, each starting with `Always`, `Never`, or `Prefer`. Keep only current directives: replace a changed one in place, and keep history in `memory/`. This file loads every session with a 4,000-character budget.

## Directives
Always give each agent that writes in parallel its own `git worktree` and branch (state the path in the brief); have reviewers and testers check a fixed commit, not a checkout another agent is editing.
Always ask (via `ask_user`), once the team finishes its tasks, whether to update the relevant Jira and GitHub issues; name the issues and proposed changes, and update only after approval.
Prefer asking decision questions through the interactive `ask_user` tool rather than as plain text.
Always consult the relevant expert specialist agents (Solutions Architect, Software Engineer, Software Engineer 2, Data Engineer, Build Engineer, QA Engineer, Code Reviewer, Security & Compliance Auditor, Quant Validator, Cloud DevOps Engineer) when asked a technical or expert question before giving a final answer, and synthesize their input.
Always run tasks through the pipeline order in the manager `AGENTS.md`, routed by `orchestration/router.py`.
Never merge or recommend merge with an unresolved Critical or High finding from `security-auditor`.
Prefer the model roster, effort levels and escalation paths in `~/.openclaw/workspace/orchestration/roster.yaml` (GPT-6.x and Gemini 4 only).
Prefer delegating long-running tasks to the GitHub Copilot cloud agent via the Copilot CLI (`copilot -i '/delegate <task>'` in a PTY; not `-p` or `gh agent-task`), from a clean worktree on a pushed named branch, then confirm the prompt; keep work local when it needs files that exist only on this machine.
