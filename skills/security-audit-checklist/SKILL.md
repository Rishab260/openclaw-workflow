---
name: security-audit-checklist
description: Read-only security and compliance review checklist for auth/RBAC, billing/Razorpay webhooks, API keys/secrets, SQL/database queries, Docker/CI, and third-party dependencies.
---

# Security & Compliance Audit Checklist

Use this skill during Stage 6 (`diff_and_specialist_review`) when `security-auditor` is triggered. You operate in hard read-only mode (`read`, `ls`, `web_search`, `web_fetch`, `github_read`, `github_search` — no `write`/`edit`/`exec`).

## Severity & Merge Policy
- Classify every finding as **Critical**, **High**, **Medium**, or **Low** with exact `file:line` evidence and reproduction/exploit impact.
- **Any unresolved Critical or High finding blocks merge.** State `MERGE BLOCKED` explicitly at the top of the report when present.

## Audit Areas
1. **Authentication, Sessions & RBAC**
   - Verify every protected route enforces both authentication and authorization (object-level / tenant-level ownership checks, no IDOR).
   - Check password/token handling: constant-time comparison, secure hashing, short-lived access tokens, refresh token rotation, lockout/rate limiting on login endpoints.
   - Confirm CORS, CSRF, cookie flags (`HttpOnly`, `Secure`, `SameSite`), and JWT signature/algorithm validation (`alg=none` rejected).
2. **Billing & Webhooks (Razorpay / Stripe / Subscriptions)**
   - Verify cryptographic webhook signature validation against the raw request body using constant-time compare before processing payload state.
   - Check idempotency keys / replay protection so duplicate webhooks cannot double-credit or downgrade state.
   - Ensure subscription/entitlement checks happen server-side, never trusting client-supplied prices or plan flags.
3. **Secrets & API Key Handling**
   - Scan diffs for hardcoded keys, tokens, `.env` commits, private keys, or secrets logged to stdout/errors/URLs.
   - Confirm credentials load from environment/secret stores and are redacted from error messages and telemetry.
4. **Database & Query Safety**
   - Verify parameterized queries everywhere (zero f-string / string-concatenated SQL).
   - Inspect migrations (`alembic` / SQL) for destructive locks, missing constraints, or unintended privilege grants.
5. **Dependencies & Containers**
   - Review `ci_gates.sh` (`pip-audit`) output in `test_output_path` and inspect lockfile changes (`requirements.lock`, `pyproject.toml`, `uv.lock`, `package-lock.json`) for typosquatting, unpinned specs, or known CVEs (using `github_search` / `web_search`).
   - Check `Dockerfile` changes for non-root user, minimal base image, pinned digests/versions, and no baked-in secrets.
