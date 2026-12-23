#!/usr/bin/env bash
# Secret-safe sync from live ~/.openclaw setup into this repository.
set -euo pipefail

REPO_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
OC="${HOME}/.openclaw"

for f in POLICY.md WORKFLOW.md workflow.mmd roster.yaml router.py dry_run.py ci_gates.sh worktree.sh metrics.py lanes.py handoff.schema.json openclaw.patch.json .gitignore; do
  cp -a "$OC/workspace/orchestration/$f" "$REPO_DIR/orchestration/$f"
done
for f in index.js openclaw.plugin.json package.json test_guard.mjs; do
  cp -a "$OC/workspace/orchestration/plugin/$f" "$REPO_DIR/orchestration/plugin/$f"
done

cp -a "$OC/guidance/TEAM_GUIDANCE.md" "$REPO_DIR/guidance/TEAM_GUIDANCE.md"

for sk in ticket-orchestration sec-xbrl-validation security-audit-checklist; do
  mkdir -p "$REPO_DIR/skills/$sk"
  cp -a "$OC/skills/$sk/SKILL.md" "$REPO_DIR/skills/$sk/SKILL.md"
done

for f in AGENTS.md SOUL.md USER.md; do
  [[ -f "$OC/workspace/$f" ]] && cp -a "$OC/workspace/$f" "$REPO_DIR/agents/main/$f"
done
for agent in manager solutions-architect software-engineer software-engineer-2 data-engineer build-engineer qa-engineer code-reviewer security-auditor quant-validator cloud-devops-engineer team-coach local-assistant; do
  mkdir -p "$REPO_DIR/agents/$agent"
  for f in AGENTS.md SOUL.md USER.md; do
    [[ -f "$OC/workspace/$agent/$f" ]] && cp -a "$OC/workspace/$agent/$f" "$REPO_DIR/agents/$agent/$f"
  done
done

uv run python - "$OC/openclaw.json" "$REPO_DIR/config/openclaw.sanitized.json" <<'PY'
import json, sys
from pathlib import Path
cfg = json.loads(Path(sys.argv[1]).read_text())
if "gateway" in cfg and "auth" in cfg["gateway"]:
    cfg["gateway"]["auth"]["token"] = "<REDACTED_GATEWAY_TOKEN>"
if "channels" in cfg and "telegram" in cfg["channels"]:
    cfg["channels"]["telegram"]["botToken"] = "<REDACTED_TELEGRAM_BOT_TOKEN>"
if "commands" in cfg and "ownerAllowFrom" in cfg["commands"]:
    cfg["commands"]["ownerAllowFrom"] = ["<REDACTED_OWNER_ALLOW_FROM>"]
main_id = cfg.get("agents", {}).get("entries", {}).get("main", {}).get("identity", {})
if "avatar" in main_id:
    main_id["avatar"] = "<REDACTED_AVATAR_DATA_URI>"
Path(sys.argv[2]).write_text(json.dumps(cfg, indent=2) + "\n", encoding="utf-8")
PY

echo "Synced live ~/.openclaw workflow into $REPO_DIR"
git -C "$REPO_DIR" status --short
