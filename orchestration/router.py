#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.11"
# dependencies = ["pyyaml", "jsonschema"]
# ///
"""Deterministic routing for manager handoffs. Usage: router.py ticket.json [--triage]"""
import argparse, json, re, sys, urllib.request
from pathlib import Path
import jsonschema, yaml

HERE = Path(__file__).parent
CFG = yaml.safe_load((HERE / "roster.yaml").read_text())
SCHEMA = json.loads((HERE / "handoff.schema.json").read_text())
AGENTS = CFG["agents"]

# Matched against changed paths + summary. Scoped to avoid common code/doc false positives.
RULES = {
    "solutions-architect": (
        r"\bmigrations?\b|alembic|openapi|schema|api[ _-]contract"
        r"|new[ _-](service|module)|third[ _-]party|scaling[ _-]redesign"
    ),
    "security-auditor": (
        r"\b(auth|login|oauth|rbac|permission)\b|(auth|access|refresh|jwt|bearer|api)[_-]?token"
        r"|billing|payment|razorpay|subscri|webhook|api[_-]?key|secret"
        r"|(^|/)\.env(\b|\.)|\bsql\b|\bdb\b|_db\b|database|quer(y|ies)"
        r"|\bmigrations?\b|alembic|requirements.*\.txt|pyproject\.toml|uv\.lock"
        r"|package(-lock)?\.json|dependenc|Dockerfile"
    ),
    "quant-validator": (
        r"xbrl|formula|stock[_-]?screen|screener|simulat"
        r"|stock[_-]?split|reverse[_-]?split|split[_-]?adjust|corporate[_-]?action"
        r"|fiscal|valuation|(financial|fundamental|risk|return)[_-]?metric"
        r"|\b(ttm|cagr|sharpe|sortino|ratio)\b"
    ),
    "cloud-devops-engineer": (
        r"Dockerfile|docker-compose|\.github/workflows|terraform|\.tf\b"
        r"|helm|k8s|kubernetes|systemd|nginx|caddy"
        r"|\b(deploy|deployment|staging|rollback|monitoring|observability|alerting)\b"
    ),
}

TRIAGE_SCHEMA = {
    "type": "object",
    "properties": {
        "specialists": {
            "type": "array",
            "items": {"type": "string", "enum": sorted(RULES)},
        }
    },
    "required": ["specialists"],
}


def is_openai(model: str) -> bool:
    return model.startswith("gpt-")


def effective_cap(model: str) -> int:
    win = CFG["context"]["input_windows"]
    if model in win:
        cap = win[model]
    elif is_openai(model) and "default_openai" in win:
        cap = win["default_openai"]
    else:
        raise KeyError(f"Model {model!r} missing from context.input_windows")
    return min(CFG["context"]["openai_soft_input_cap"], cap) if is_openai(model) else cap


def classify(env: dict) -> set[str]:
    text = " ".join(env["changed_files"] + [env["summary"]])
    return {a for a, rx in RULES.items() if re.search(rx, text, re.I)}


def ollama_triage(env: dict) -> set[str]:
    """Local second opinion. Can only ADD specialists; errors leave rule results unchanged."""
    t = CFG["triage"]
    prompt = (
        "Select reviewers for a code change. Most changes need NONE; return an empty list unless a rule clearly applies.\n"
        "solutions-architect: new service/module, changed API or DB schema, new third-party integration, or scaling redesign.\n"
        "security-auditor: login, permissions, billing, API keys, DB queries, or dependency/container changes.\n"
        "quant-validator: financial formulas, XBRL mappings, simulation, or stock-screener logic.\n"
        "cloud-devops-engineer: Docker/containers, CI/CD pipelines, Terraform/infra, staging/deployment/rollback plans, or monitoring/alerting.\n"
        "Ordinary CRUD edits in an existing module need no architect.\n"
        f'Summary: {env["summary"]}\nFiles: {", ".join(env["changed_files"])}'
    )
    payload = {
        "model": t["model"],
        "prompt": prompt,
        "stream": False,
        "format": TRIAGE_SCHEMA,
        "think": False,
        "options": {"temperature": 0, "num_predict": 200},
    }
    url = t["ollama_url"].rstrip("/") + "/api/generate"
    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode(),
        headers={"Content-Type": "application/json"},
    )
    try:
        with urllib.request.urlopen(req, timeout=120) as r:
            outer = json.loads(r.read())
            inner = json.loads(outer["response"])
            specs = inner.get("specialists", [])
            return (set(specs) & set(RULES)) if isinstance(specs, list) else set()
    except Exception as exc:
        print(f"triage unavailable: {exc}", file=sys.stderr)
        return set()


def pick(agent: str, retry: int, tokens: int) -> dict:
    spec = AGENTS[agent]
    model, effort = spec["model"], spec["effort"]
    escalations = sorted(
        (s for s in spec.get("escalation", []) if "at_retry" in s),
        key=lambda s: s["at_retry"],
    )
    for step in escalations:
        if retry >= step["at_retry"]:
            model = step.get("model", model)
            effort = step.get("effort", effort)

    note = None
    if tokens > effective_cap(model):
        fit = [
            m for m in CFG["context"]["oversize_route"]
            if m != model and tokens <= effective_cap(m)
        ]
        if not fit:
            raise ValueError(f"{tokens} input tokens exceed every safe window for {agent}; chunk/slice the input")
        note, model = f"oversize: {model} -> {fit[0]}", fit[0]

    out = {"agent": agent, "model": f"{CFG['provider']}/{model}", "thinking": effort}
    if spec.get("isolated_git_worktree"):
        out["isolated_git_worktree"] = True
    if spec.get("reuses_ticket_worktree"):
        out["reuses_ticket_worktree"] = True
    if note:
        out["rerouted"] = note
    return out


def route(ticket: dict, triage: bool = False) -> dict:
    env = ticket["envelope"]
    jsonschema.validate(env, SCHEMA)

    default_tokens = ticket.get("input_tokens", 0)
    stage_tokens = ticket.get("stage_tokens", {})
    retry = env["retry_count"]
    build_retry = ticket.get("build_retry_count", 0)
    build_exhausted = build_retry >= AGENTS["build-engineer"]["max_retries"]
    gates_failed = bool(ticket.get("gates_failed"))

    fired = classify(env) | set(env["triggered_specialists"])
    if triage:
        fired |= ollama_triage(env)

    def run(stage: str, names: list[str], retry_override: int | None = None) -> list[dict]:
        toks = stage_tokens.get(stage, default_tokens)
        r = retry if retry_override is None else retry_override
        return [pick(n, r, toks) for n in names]

    impl = ticket.get("implementers", ["software-engineer"])
    need_build = (gates_failed or ticket.get("build_changed")) and not build_exhausted
    reviewers = [] if gates_failed else (
        (["code-reviewer"] if env["diff_path"] else [])
        + [a for a in ("security-auditor", "quant-validator") if a in fired]
    )
    need_coach = (
        retry > CFG["limits"]["max_retries"]
        or build_exhausted
        or ticket.get("stalled")
        or ticket.get("pr_bounces", 0) >= CFG["limits"]["coach_pr_bounces"]
        or ticket.get("token_spike_without_passing_test")
    )

    stages = {
        "spec_and_contract": run("spec_and_contract", ["manager"]),
        "architecture_and_spec_review": run(
            "architecture_and_spec_review",
            ["solutions-architect"] if "solutions-architect" in fired else [],
        ),
        "implementation": run("implementation", impl),
        "deterministic_ci_gates": ["ci_gates.sh (shell, no model)"],
        "build_and_ci": run("build_and_ci", ["build-engineer"] if need_build else [], retry_override=build_retry),
        "diff_and_specialist_review": run("diff_and_specialist_review", reviewers),
        "acceptance_and_regression": run("acceptance_and_regression", [] if gates_failed else ["qa-engineer"]),
        "staging_and_infra": run("staging_and_infra", [] if gates_failed else (["cloud-devops-engineer"] if "cloud-devops-engineer" in fired else [])),
        "circuit_breaker": run("circuit_breaker", ["team-coach"] if need_coach else []),
    }

    job = ticket.get("job_type")
    lane = next((l for l, jobs in CFG.get("lanes", {}).items() if job in jobs), "standard")
    return {
        "ticket_id": env["ticket_id"],
        "lane": lane,
        "specialists": sorted(fired),
        "gates_failed": gates_failed,
        "build_retries_exhausted": build_exhausted,
        "stages": stages,
    }


def main() -> None:
    p = argparse.ArgumentParser(description="Deterministic router for OpenClaw manager handoffs")
    p.add_argument("ticket", type=Path, help="Path to ticket JSON")
    p.add_argument("--triage", action="store_true", help="Enable local Ollama second-opinion triage")
    args = p.parse_args()
    out = route(json.loads(args.ticket.read_text()), triage=args.triage)
    try:
        from datetime import datetime, timezone
        rec = {
            "ts": datetime.now(timezone.utc).isoformat(),
            "event": "route",
            "ticketId": out["ticket_id"],
            "lane": out["lane"],
            "specialists": out["specialists"],
            "gatesFailed": out["gates_failed"],
            "triage": args.triage,
        }
        with (HERE / "telemetry.jsonl").open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(rec) + "\n")
    except Exception:
        pass
    print(json.dumps(out, indent=2))


if __name__ == "__main__":
    main()
