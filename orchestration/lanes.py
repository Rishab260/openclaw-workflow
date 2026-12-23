#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.11"
# dependencies = ["pyyaml", "jsonschema"]
# ///
"""Direct Batch / Background lane preparer & submitter for non-urgent OpenClaw tickets.

Uses OPENAI_API_KEY (or GEMINI_API_KEY) only when explicitly invoked without --dry-run.
Usage:
  lanes.py prepare <ticket.json>
  lanes.py submit  <ticket.json> [--dry-run]
  lanes.py status  <batch_id> [--provider openai|gemini]
"""
import argparse
import json
import os
import sys
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
import router

HERE = Path(__file__).parent
BATCH_DIR = HERE / "batches"
TELEMETRY = HERE / "telemetry.jsonl"


def build_batch_requests(ticket: dict, routed: dict) -> tuple[str, list[dict]]:
    lane = routed["lane"]
    env = ticket["envelope"]
    tid = env["ticket_id"]
    prompt = (
        f"Ticket: {tid}\n"
        f"Summary: {env['summary']}\n"
        f"Changed files: {', '.join(env['changed_files'])}\n"
        f"Diff: {env['diff_path']}\n"
        f"Test output: {env['test_output_path']}\n"
    )
    impl_picks = routed["stages"].get("implementation", [])
    model = (impl_picks[0]["model"].split("/", 1)[1]) if impl_picks else "gpt-6.2-sol"
    provider = "gemini" if model.startswith("gemini-") else "openai"

    if provider == "openai":
        body = {"model": model, "input": prompt}
        if lane == "background":
            body["background"] = True
            return provider, [{"custom_id": f"{tid}-bg", "endpoint": "/v1/responses", "body": body}]
        return provider, [
            {
                "custom_id": f"{tid}-batch",
                "method": "POST",
                "url": "/v1/responses",
                "body": body,
            }
        ]

    # Gemini batch JSONL request shape
    return provider, [
        {
            "key": f"{tid}-{lane}",
            "request": {
                "model": f"models/{model}",
                "contents": [{"parts": [{"text": prompt}]}],
            },
        }
    ]


def write_batch_file(tid: str, records: list[dict]) -> Path:
    BATCH_DIR.mkdir(parents=True, exist_ok=True)
    out = BATCH_DIR / f"{tid}.jsonl"
    out.write_text("\n".join(json.dumps(r) for r in records) + "\n", encoding="utf-8")
    return out


def log_telemetry(record: dict) -> None:
    try:
        TELEMETRY.parent.mkdir(parents=True, exist_ok=True)
        with TELEMETRY.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps({"ts": datetime.now(timezone.utc).isoformat(), **record}) + "\n")
    except Exception:
        pass


def submit_openai_background(record: dict, api_key: str) -> dict:
    req = urllib.request.Request(
        "https://api.openai.com/v1/responses",
        data=json.dumps(record["body"]).encode("utf-8"),
        headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.loads(r.read())


def submit_openai_batch(jsonl_path: Path, api_key: str) -> dict:
    boundary = "----OpenClawBatchBoundary7MA4YWxkTrZu0gW"
    file_bytes = jsonl_path.read_bytes()
    body = (
        f"--{boundary}\r\n"
        f'Content-Disposition: form-data; name="purpose"\r\n\r\nbatch\r\n'
        f"--{boundary}\r\n"
        f'Content-Disposition: form-data; name="file"; filename="{jsonl_path.name}"\r\n'
        f"Content-Type: application/jsonl\r\n\r\n"
    ).encode("utf-8") + file_bytes + f"\r\n--{boundary}--\r\n".encode("utf-8")

    upload_req = urllib.request.Request(
        "https://api.openai.com/v1/files",
        data=body,
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": f"multipart/form-data; boundary={boundary}",
        },
        method="POST",
    )
    with urllib.request.urlopen(upload_req, timeout=60) as r:
        file_obj = json.loads(r.read())

    batch_req = urllib.request.Request(
        "https://api.openai.com/v1/batches",
        data=json.dumps(
            {"input_file_id": file_obj["id"], "endpoint": "/v1/responses", "completion_window": "24h"}
        ).encode("utf-8"),
        headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(batch_req, timeout=60) as r:
        return json.loads(r.read())


def cmd_prepare(ticket_path: Path) -> dict:
    ticket = json.loads(ticket_path.read_text(encoding="utf-8"))
    routed = router.route(ticket, triage=False)
    provider, records = build_batch_requests(ticket, routed)
    jsonl_path = write_batch_file(routed["ticket_id"], records)
    return {
        "ticket_id": routed["ticket_id"],
        "lane": routed["lane"],
        "provider": provider,
        "jsonl_path": str(jsonl_path),
        "request_count": len(records),
    }


def cmd_submit(ticket_path: Path, dry_run: bool) -> dict:
    prep = cmd_prepare(ticket_path)
    lane = prep["lane"]
    if lane == "standard":
        return {**prep, "status": "skipped", "reason": "ticket is on standard lane (run interactively via OpenClaw)"}

    records = [json.loads(l) for l in Path(prep["jsonl_path"]).read_text(encoding="utf-8").splitlines() if l.strip()]
    if dry_run:
        return {**prep, "status": "dry_run", "records": records}

    if prep["provider"] == "openai":
        api_key = os.environ.get("OPENAI_API_KEY", "").strip()
        if not api_key:
            raise SystemExit("OPENAI_API_KEY is not set; export OPENAI_API_KEY or run with --dry-run.")
        resp = (
            submit_openai_background(records[0], api_key)
            if lane == "background"
            else submit_openai_batch(Path(prep["jsonl_path"]), api_key)
        )
    else:
        api_key = os.environ.get("GEMINI_API_KEY", "").strip()
        if not api_key:
            raise SystemExit("GEMINI_API_KEY is not set; export GEMINI_API_KEY or run with --dry-run.")
        raise SystemExit(
            f"Prepared Gemini batch payload at {prep['jsonl_path']}; upload via Google AI Batch API with GEMINI_API_KEY."
        )

    log_telemetry({"event": "lane_submit", "ticketId": prep["ticket_id"], "lane": lane, "provider": prep["provider"], "jobId": resp.get("id")})
    return {**prep, "status": "submitted", "response": {"id": resp.get("id"), "status": resp.get("status")}}


def cmd_status(batch_id: str, provider: str) -> dict:
    if provider == "openai":
        api_key = os.environ.get("OPENAI_API_KEY", "").strip()
        if not api_key:
            raise SystemExit("OPENAI_API_KEY is not set.")
        endpoint = (
            f"https://api.openai.com/v1/batches/{batch_id}"
            if batch_id.startswith("batch_")
            else f"https://api.openai.com/v1/responses/{batch_id}"
        )
        req = urllib.request.Request(endpoint, headers={"Authorization": f"Bearer {api_key}"})
        with urllib.request.urlopen(req, timeout=30) as r:
            d = json.loads(r.read())
        return {"id": d.get("id"), "status": d.get("status"), "output_file_id": d.get("output_file_id")}
    raise SystemExit("Use OpenAI batch/response IDs or Google AI Studio console for Gemini batch jobs.")


def main() -> None:
    p = argparse.ArgumentParser(description="Batch & background lane helper for OpenClaw orchestration")
    sub = p.add_subparsers(dest="cmd", required=True)

    p_prep = sub.add_parser("prepare")
    p_prep.add_argument("ticket", type=Path)

    p_sub = sub.add_parser("submit")
    p_sub.add_argument("ticket", type=Path)
    p_sub.add_argument("--dry-run", action="store_true")

    p_st = sub.add_parser("status")
    p_st.add_argument("batch_id")
    p_st.add_argument("--provider", choices=["openai", "gemini"], default="openai")

    args = p.parse_args()
    if args.cmd == "prepare":
        out = cmd_prepare(args.ticket)
    elif args.cmd == "submit":
        out = cmd_submit(args.ticket, dry_run=args.dry_run)
    else:
        out = cmd_status(args.batch_id, args.provider)
    print(json.dumps(out, indent=2))


if __name__ == "__main__":
    main()
