#!/usr/bin/env -S uv run --script
# /// script
# dependencies = ["pyyaml", "jsonschema"]
# ///
import sys
import jsonschema
import router

def env(tid, summary, files, **kw):
    return {"ticket_id": tid, "summary": summary, "contract_hash": "sha256:" + "0" * 64, "changed_files": files,
            "diff_path": f"/tmp/{tid}.diff", "test_output_path": f"/tmp/{tid}.log", "retry_count": 0,
            "triggered_specialists": [], **kw}

CASES = {
    "a_crud": ({"envelope": env("MT-A", "Add rename and delete for saved watchlists", ["app/watchlists.py", "tests/test_watchlists.py"]),
                "implementers": ["software-engineer-2"], "input_tokens": 18000}, []),
    "b_auth_db": ({"envelope": env("MT-B", "Add login lockout with a DB migration", ["portal/auth.py", "portal/migrations/versions/0009_lockout.py"]),
                   "input_tokens": 60000}, ["security-auditor", "solutions-architect"]),
    "c_xbrl": ({"envelope": env("MT-C", "Change XBRL free cash flow formula", ["app/sec/xbrl_formulas.py"]),
                "implementers": ["data-engineer"], "input_tokens": 265000}, ["quant-validator"]),
    "d_devops": ({"envelope": env("MT-D", "Add staging deployment pipeline and rollback check", [".github/workflows/deploy.yml", "infra/staging.tf"]),
                  "input_tokens": 30000}, ["cloud-devops-engineer"]),
}

for name, (ticket, expected) in CASES.items():
    out = router.route(ticket, "--triage" in sys.argv)
    if "--triage" not in sys.argv:
        assert out["specialists"] == expected, (name, out["specialists"])
    print(f"\n== {name}: tokens={ticket['input_tokens']} specialists={out['specialists']}")
    for stage, picks in out["stages"].items():
        print(f"  {stage:30}", ", ".join(p if isinstance(p, str) else
              f"{p['agent']}={p['model'].split('/')[1]}/{p['thinking']}"
              + (" [worktree]" if p.get("isolated_git_worktree") else "")
              + (" [rerouted]" if "rerouted" in p else "") for p in picks) or "-")
    impl = out["stages"]["implementation"]
    assert all(p.get("isolated_git_worktree") is True for p in impl), (name, impl)
    if name == "a_crud": assert [p["agent"] for p in impl] == ["software-engineer-2"]
    if name == "c_xbrl":
        everyone = [p for s in out["stages"].values() for p in s if isinstance(p, dict)]
        assert all(p["model"].split("/")[1] in ("gemini-helium",) for p in everyone)
    if name == "d_devops":
        assert "cloud-devops-engineer" in out["specialists"]
        assert [p["agent"] for p in out["stages"]["staging_and_infra"]] == ["cloud-devops-engineer"]
        assert out["stages"]["staging_and_infra"][0].get("isolated_git_worktree") is True

# worktree flags check for build-engineer
assert router.pick("build-engineer", 0, 0).get("reuses_ticket_worktree") is True

# escalation ladder and envelope validation
ladder = lambda a: [(p["model"].split("/")[1], p["thinking"]) for p in (router.pick(a, r, 0) for r in range(4))]
assert ladder("software-engineer")[1:] == [("gpt-6.2-sol", "medium"), ("gpt-6.2-sol", "high"), ("gpt-6.3-astra", "medium")]
assert ladder("software-engineer-2")[:3] == [("gpt-6.1-terra", "low"), ("gpt-6.1-terra", "medium"), ("gpt-6.2-sol", "medium")]
jsonschema.Draft202012Validator.check_schema(router.SCHEMA)
good = env("OK", "sample", [])
jsonschema.validate(good, router.SCHEMA)
for bad in ({**good, "transcript": "..."}, {k: v for k, v in good.items() if k != "diff_path"}, {**good, "retry_count": -1}):
    try: jsonschema.validate(bad, router.SCHEMA)
    except jsonschema.ValidationError: continue
    raise SystemExit("invalid envelope accepted")
print("\nPASS: 4 tickets, 2 escalation ladders, 1 valid + 3 invalid envelopes")
