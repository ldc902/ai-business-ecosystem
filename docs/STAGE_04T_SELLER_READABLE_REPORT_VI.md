# Stage 04T — Seller-readable settlement report output

**Date:** 28 November 2026  
**Status:** merged via PR #45, commit `8966b481f0171d158b3f4ada966369c04be6167e`. PR CI run `46080097754` passed on Python 3.11 and 3.12, including the Cloudflare Pages check. Post-merge main CI run `46080204135` is the final repository check. No real seller export has been used for validation.

## Purpose

The analyzer previously emitted JSON only. JSON is useful for automation and auditing but is not a clear handoff document for a seller. Stage 04T adds a deterministic Vietnamese Markdown report format to the installed `ai-ecosystem-reconcile` CLI while keeping JSON as the default for backwards compatibility.

## Usage

Install the project as before:

```bash
python -m pip install -e ".[dev]"
```

JSON remains the default:

```bash
ai-ecosystem-reconcile finance-settled.csv --currency VND --output report.json
```

Generate an operator-review draft:

```bash
ai-ecosystem-reconcile finance-settled.csv --currency VND --format markdown --output review-draft.md
```

Use `--force` only when intentionally replacing an existing output file. The command does not create missing parent directories and refuses to overwrite the input file.

## Report contents

The Markdown output contains:
- source-sheet name, row count, number of different settlement dates, and currency source;
- aggregate actual settlement, reported revenue, signed fees, conditional expected settlement and arithmetic variance;
- missing amount, missing order/adjustment reference and duplicate-reference counts;
- the inferred formula description and a plain-language status;
- explicit items not performed: transaction-level fee-rate validation, transaction-level fee recalculation, fee-discount eligibility, and underpayment determination;
- analyzer warnings and fixed limitations;
- a manual operator checklist for source comparison, fee explanations, duplicate/adjustment review, privacy and sign-off.

## Mandatory review state

The generated document always states:
- **CHỜ NGƯỜI VẬN HÀNH RÀ SOÁT**;
- **Kết luận của con người: CHƯA ĐƯỢC GHI NHẬN**.

The software cannot sign off its own output. A human must check the Seller Center export, review the available fee explanations and invoice detail, explain unresolved warnings, and record reviewer/date/findings separately before a report is delivered as reviewed. Do not simply delete the pending-review text to make the report look approved.

## Safety and trust properties

- Raw order/adjustment IDs are never rendered.
- The renderer rejects analyzer results that do not meet the declared aggregate-only scope or local privacy contract.
- Worksheet names, warnings and limitations are normalized to one line and Markdown-escaped; untrusted text cannot create new headings, list items, or raw HTML.
- Amounts must be finite Decimal strings; row/quality counts must be non-negative integers.
- The report performs no provider calls, source fetches, database writes, or network requests.
- The report does not claim a fee audit, proof of underpayment, profit, tax result or money recovery.

The output is a draft for a trained operator, not a ready-to-send financial opinion. Never send an unreviewed generated draft to a seller.

## Validation

Regression tests cover:
- Markdown report content and explicit human-review-pending state;
- omission of raw synthetic order IDs;
- HTML, heading, list, worksheet-name and warning-text escaping;
- rejection if fee-audit scope or privacy assertions drift;
- rejection of non-finite amounts;
- installed package CLI behavior, including JSON default, Markdown mode, and explicit output path.

## Not enabled

- No file upload service or hosted seller portal.
- No automatic report sign-off, seller delivery, email, messaging, public publishing or payment collection.
- No live provider calls or external AI processing.
- No real seller file, customer, paid commitment or revenue is claimed.
