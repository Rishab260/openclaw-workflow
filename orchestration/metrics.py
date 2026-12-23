#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.11"
# dependencies = []
# ///
"""Per-ticket observability & worktree leak report for OpenClaw orchestration.

Usage:
  metrics.py [--telemetry PATH] [--repo PATH ...] [--json]
"""
import argparse
import json
import subprocess
from collections import Counter, defaultdict
from pathlib import Path

HERE = Path(__file__).parent
DEFAULT_TELEMETRY = HERE / "telemetry.jsonl"


def load_events(path: Path) -> list[dict]:
    if not path.exists():
        return []
    out = []
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            out.append(json.loads(line))
        except json.JSONDecodeError:
            continue
    return out


def percentile(values: list[float], p: float) -> float | None:
    if not values:
        return None
    s = sorted(values)
    idx = min(len(s) - 1, max(0, int(round((p / 100.0) * (len(s) - 1)))))
    return round(s[idx], 1)


def check_worktree_leaks(repo: Path) -> dict:
    try:
        root = subprocess.check_output(
            ["git", "-C", str(repo), "rev-parse", "--show-toplevel"],
            text=True,
            stderr=subprocess.DEVNULL,
        ).strip()
        wt_out = subprocess.check_output(
            ["git", "-C", root, "worktree", "list", "--porcelain"],
            text=True,
            stderr=subprocess.DEVNULL,
        )
        wt_branches = subprocess.check_output(
            ["git", "-C", root, "for-each-ref", "--format=%(refname:short)", "refs/heads/wt/*"],
            text=True,
            stderr=subprocess.DEVNULL,
        ).splitlines()
    except Exception as exc:
        return {"repo": str(repo), "error": str(exc)}

    active_worktrees = []
    for line in wt_out.splitlines():
        if line.startswith("worktree "):
            p = line[len("worktree "):].strip()
            if p != root:
                active_worktrees.append(p)
    return {
        "repo": root,
        "extra_worktrees": active_worktrees,
        "wt_branches": [b for b in wt_branches if b],
    }


def summarize(events: list[dict], repos: list[Path]) -> dict:
    model_calls = [e for e in events if e.get("event") == "model_call"]
    guard_events = [e for e in events if e.get("event") == "spawn_guard"]
    route_events = [e for e in events if e.get("event") == "route"]
    tool_events = [e for e in events if e.get("event") == "tool_call"]

    by_agent: dict[str, dict] = defaultdict(lambda: {"calls": 0, "errors": 0, "durations": [], "models": Counter()})
    for e in model_calls:
        aid = e.get("agentId") or "unknown"
        by_agent[aid]["calls"] += 1
        if e.get("outcome") not in (None, "ok", "success", "completed"):
            by_agent[aid]["errors"] += 1
        if isinstance(e.get("durationMs"), (int, float)):
            by_agent[aid]["durations"].append(float(e["durationMs"]))
        if e.get("model"):
            by_agent[aid]["models"][e["model"]] += 1

    agent_summary = {}
    for aid, st in sorted(by_agent.items()):
        durs = st["durations"]
        agent_summary[aid] = {
            "calls": st["calls"],
            "errors": st["errors"],
            "avg_ms": round(sum(durs) / len(durs), 1) if durs else None,
            "p95_ms": percentile(durs, 95),
            "models": dict(st["models"]),
        }

    tickets: dict[str, dict] = defaultdict(
        lambda: {"spawns": Counter(), "blocks": Counter(), "max_retry": 0, "routes": 0, "lanes": Counter()}
    )
    block_rules = Counter()
    for e in guard_events:
        tid = e.get("ticketId") or "_untagged"
        if e.get("allowed"):
            if e.get("targetAgent"):
                tickets[tid]["spawns"][e["targetAgent"]] += 1
        else:
            rule = e.get("rule") or "unknown"
            tickets[tid]["blocks"][rule] += 1
            block_rules[rule] += 1
        if isinstance(e.get("retryCount"), int):
            tickets[tid]["max_retry"] = max(tickets[tid]["max_retry"], e["retryCount"])

    for e in route_events:
        tid = e.get("ticketId") or "_untagged"
        tickets[tid]["routes"] += 1
        if e.get("lane"):
            tickets[tid]["lanes"][e["lane"]] += 1

    ticket_summary = {
        tid: {
            "routes": st["routes"],
            "spawns": dict(st["spawns"]),
            "blocks": dict(st["blocks"]),
            "max_retry": st["max_retry"],
            "lanes": dict(st["lanes"]),
        }
        for tid, st in sorted(tickets.items())
    }

    cmd_counts = Counter(e.get("cmdTag") for e in tool_events if e.get("cmdTag"))

    return {
        "total_events": len(events),
        "model_calls": len(model_calls),
        "spawn_guard": {
            "total": len(guard_events),
            "allowed": sum(1 for e in guard_events if e.get("allowed")),
            "blocked": sum(1 for e in guard_events if not e.get("allowed")),
            "blocks_by_rule": dict(block_rules),
        },
        "orchestration_commands": dict(cmd_counts),
        "agents": agent_summary,
        "tickets": ticket_summary,
        "worktree_leaks": [check_worktree_leaks(r) for r in repos],
    }


def print_report(rep: dict) -> None:
    print(f"Events: {rep['total_events']} | Model calls: {rep['model_calls']} | "
          f"Spawn guard: {rep['spawn_guard']['allowed']} allowed, {rep['spawn_guard']['blocked']} blocked")
    if rep["spawn_guard"]["blocks_by_rule"]:
        print("  Blocks by rule:", rep["spawn_guard"]["blocks_by_rule"])
    if rep["orchestration_commands"]:
        print("  Orchestration CLI calls:", rep["orchestration_commands"])
    if rep["agents"]:
        print("\nAgents:")
        for aid, st in rep["agents"].items():
            print(f"  {aid:24} calls={st['calls']} err={st['errors']} avg={st['avg_ms']}ms p95={st['p95_ms']}ms")
    if rep["tickets"]:
        print("\nTickets:")
        for tid, st in rep["tickets"].items():
            print(f"  {tid:16} routes={st['routes']} max_retry={st['max_retry']} spawns={st['spawns']} blocks={st['blocks']}")
    if rep["worktree_leaks"]:
        print("\nWorktree check:")
        for w in rep["worktree_leaks"]:
            if "error" in w:
                print(f"  {w['repo']}: ERROR {w['error']}")
            else:
                print(f"  {w['repo']}: extra_worktrees={len(w['extra_worktrees'])} wt_branches={len(w['wt_branches'])}")


def main() -> None:
    p = argparse.ArgumentParser(description="OpenClaw orchestration observability report")
    p.add_argument("--telemetry", type=Path, default=DEFAULT_TELEMETRY)
    p.add_argument("--repo", type=Path, action="append", default=[], help="Git repo(s) to check for worktree leaks")
    p.add_argument("--json", action="store_true", dest="as_json")
    args = p.parse_args()

    rep = summarize(load_events(args.telemetry), args.repo)
    if args.as_json:
        print(json.dumps(rep, indent=2))
    else:
        print_report(rep)


if __name__ == "__main__":
    main()
