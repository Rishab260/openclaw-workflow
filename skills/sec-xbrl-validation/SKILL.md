---
name: sec-xbrl-validation
description: Domain validation standards and release gates for SEC EDGAR companyfacts, US-GAAP/IFRS XBRL normalization, financial formulas, corporate actions, and money-tree fundamentals accuracy.
---

# SEC / XBRL & Financial Validation Standards

Use this skill whenever designing, modifying, or validating financial data pipelines, XBRL tag mappings, screener/simulation logic, or fundamentals screens.

## Release Accuracy Bar (Non-Negotiable)
- **Error bound:** `<= 1%` error rate at **95% confidence** — requires **at least 299 independent values verified against original SEC filings with 0 errors**, plus targeted difficult-case checks (recasts, mergers, banks, stock splits, negative/zero denominators).
- **Missing data beats wrong data:** Never approve guessed, interpolated, or unverified financial values as accurate. Withhold (`null`) any figure with unresolved ambiguity or filing conflict.
- **Freshness & transparency:** Front-end outputs must surface data freshness (warn after 48h without a successful refresh; hide stale figures after 7 days; cached copies expire after 24h) and label any calculated figure with its exact formula.

## Mandatory Guardrails on SEC / XBRL Data
1. **Never paste raw SEC/XBRL filings into prompt context.** Inspect them using CLI slice/summary scripts (`jq`, `head`, or a `uv run python` summary script).
2. **Revenue sanity:** Withhold reported `Revenues` that fall below gross profit or contract revenue; accept contract-revenue concepts only when same-filing evidence proves they represent total revenue.
3. **Debt sanity:** Withhold total debt that is lower than any current-borrowing concept or has a same-day/later component revision conflict.
4. **Recasts & stale lines:** Withhold stale prior-period lines superseded by a later restatement or recast filing.
5. **Same-day conflicts & EPS basis:** Null out conflicting same-day values; do not treat rejected periods as valid period boundaries; null out annual vs. quarterly EPS basis mismatches; preserve strict EPS definitions.
6. **Corporate actions & alignment:** Verify split/reverse-split adjustments and fiscal vs. calendar period alignment explicitly.

## Required Verification Evidence
- Cite exact SEC accession number / filing date, XBRL tag(s), period start/end dates, formula, and `file:line` references.
- For `quant-validator` (read-only): deliver golden-dataset test cases as structured text/JSON for an engineer to commit; never edit source files directly.
