# Bank & Ledger Reconciliation — Buyer Discovery Guide

**Purpose:** test whether a narrow, conservative CSV-to-XLSX review pack solves a real recurring workflow. This is a research script, not a sales pitch or a request for financial data.

**Target participants:** independent bookkeepers, outsourced finance operators, small-business finance managers, and accounting-firm staff who personally reconcile bank exports against ledger/accounting exports.

**Target:** five qualified conversations, about 20–30 minutes each. Record only anonymized observations in \`docs/templates/bank_ledger_pilot_metrics.csv\`.

## Before the conversation

- Explain that this is early product research and that no customer file is needed.
- Do not ask for account statements, transaction rows, account numbers, names, emails, passwords, OTPs, or credentials.
- Ask only for verbal descriptions, redacted headers/field labels, and synthetic examples.
- Do not claim that the tool is proven, that it replaces a bookkeeper, or that it performs a full accounting reconciliation.

## Opening script

"I'm studying how small finance teams compare bank transaction exports with ledger exports. I have a small local tool that creates a review workbook from two structured CSV files. I am not asking for any live financial records. I want to understand your existing workflow and where it is or isn't useful. May I ask a few questions and take anonymized notes?"

## Questions

1. **Workflow:** Walk me through the last time you compared a bank export with a ledger export. What triggered it, what were the steps, and who reviewed the result?
2. **Frequency / volume:** How often does this happen (daily, weekly, monthly, period close)? Roughly how many rows and how many accounts/files are typical?
3. **Time:** About how many minutes or hours are spent preparing files, matching records, inspecting exceptions, and preparing the final report?
4. **Exception types:** Which cases cause the most work: duplicates, missing references, amount differences, date-window differences, fees, reversals, split payments, FX, or unmatched transactions?
5. **Current tools:** What do you use today—accounting software, bank feeds, spreadsheets, Power Query, scripts, or another reconciliation tool? What does it already do well?
6. **Failure / risk:** When the process goes wrong, what is the practical consequence? Can you describe a recent example without sharing real transaction details?
7. **Input compatibility:** Do both exports contain a stable shared reference, date, amount, currency, and debit/credit direction? Can you show only redacted column headers or a synthetic sample schema?
8. **Judgment boundary:** Which cases must always remain a human decision? Would it help or hinder you if amount/date-only similarities were always left for manual review rather than auto-matched?
9. **Buying behavior:** Have you paid for reconciliation software, spreadsheet automation, or bookkeeping help in the past? What was purchased, how often, and who approved it?
10. **Pilot fit:** Would one local run on a pair of normalized CSV exports, up to 1,000 rows each and one currency, produce a useful result? What is missing before it would be worth testing?
11. **Price test:** After discussing the exact scope, would you consider a one-time paid pilot at US$29? What would need to be true for that to be an easy yes or no? Do not treat polite interest as a buying commitment.
12. **Next evidence:** What would you need to see in a synthetic workbook before deciding whether to try a paid pilot?

## Synthetic demonstration

Show the synthetic sample pack only. Explain:
- one unique-reference pair was accepted after amount/currency/direction/date checks;
- amount/date-only pairs remained as review candidates;
- duplicates/mismatches/unmatched entries stayed visible;
- control totals are arithmetic comparisons of supplied rows, not a certification of account balances;
- the workbook contains eight sheets and is pending human review.

Ask the participant to identify which sheet they'd use first, whether the matching policy is useful, and what expected report structure is missing. Do not imply that the sample is a previous customer result.

## Evidence quality

Record evidence as:
- **Observed fact:** participant describes a specific completed workflow, actual tool, measured time, recurring cadence, or past purchase.
- **Quantified estimate:** participant gives an approximate row count, time or error frequency, with uncertainty noted.
- **Opinion:** preference, hypothetical willingness to pay, or feature request.
- **Buying signal:** asks for a scoped proposal, confirms budget/authority, or agrees to a funded test. A compliment or "sounds useful" is not a buying signal.

## Continue / pivot / stop gates

Continue toward a paid pilot only if five qualified interviews are completed, at least three describe recurring measurable pain, at least two have compatible stable-reference exports, and at least one can approve/fund the exact pilot scope. Pivot if the problem is real but requires a paid schema-mapping stage. Stop if current free tools solve the workflow adequately or buyers need unsupported accounting functionality.

## Closing script

"Thank you. I won't ask you to send live data. I'll compare the workflow you described against the exact synthetic example and only follow up with a clearly scoped paid test if it fits. Any actual file processing would require an agreed contract, authorization, secure file transfer and retention terms first."
