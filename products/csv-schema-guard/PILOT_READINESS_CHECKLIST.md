# CSV Schema Guard — buyer readiness checklist

This checklist decides whether the fixed-scope local pilot is a fit. It is not a request to send a CSV, baseline, report, screenshot, credentials, or exact local path to the seller.

## A. Fit questions

A buyer can answer these using broad descriptions only.

| Question | Suitable first-pilot answer |
|---|---|
| What is the operating system? | Windows 10/11, macOS, or Linux |
| Can the machine run Python? | Python 3.11+ is installed or the buyer can install it under their own policy |
| How often does the export arrive? | A predictable daily or weekly schedule |
| Is this the same recurring export? | One source and one expected CSV layout |
| What is the file size? | Within 25 MiB |
| How many nonblank data rows? | No more than 250,000 |
| How many columns? | No more than 500 |
| Is the file encoding supported? | UTF-8 or UTF-8 with BOM |
| Can the buyer identify a good reference? | A data owner can approve one known-good export locally |
| Can the buyer schedule a local command? | Windows Task Scheduler or cron is permitted under local policy |

The buyer should keep the exact filename, full path, column names and real sample values private. The seller does not need them to decide whether the first pilot fits.

## B. Scope confirmation

The first pilot includes exactly:

- one recurring CSV export;
- one buyer-approved baseline;
- one buyer-operated local machine;
- one daily or weekly schedule-ready comparison command;
- one private, non-overwriting JSON report directory;
- one synthetic drift demonstration;
- one handoff guide and one clarification/revision round.

The buyer approves the reference baseline and decides whether a later detected change is expected. The seller provides installation instructions and clarifications; the buyer runs and owns the local workflow.

## C. Local-only setup facts (do not send exact paths)

The buyer records these on their own machine before setup:

- absolute path to the current CSV export;
- absolute path to the approved baseline JSON;
- absolute path to the private report directory;
- absolute path to the installed CLI executable inside the buyer's virtual environment;
- selected local account and approved daily/weekly schedule;
- local report retention policy.

The seller can provide commands with placeholders. The buyer substitutes local paths privately. Do not paste private paths into a public marketplace chat if they reveal usernames, customer names, project names or internal directory structure.

## D. Data safety gate

For the first pilot, use synthetic data or a buyer-controlled non-sensitive export only after the buyer confirms permission to process it locally.

Do not send to the seller:
- raw CSV rows or customer records;
- personal, payroll, financial, health, identity or credential information;
- confidential customer or regulated information;
- API keys, passwords, access tokens, OTPs or recovery codes;
- remote-desktop invitations or administrator access.

Column names and filenames may themselves reveal confidential information. Keep baseline manifests and reports private too. The tool omits source cell values from its schema manifest, but the report still contains source filenames and column names.

## E. Acceptance test

The buyer should be able to verify each item locally:

- [ ] Baseline is created from an export approved by the buyer's data owner.
- [ ] An unchanged synthetic export returns exit code 0.
- [ ] A synthetic changed export returns exit code 1 and reports the expected drift.
- [ ] Invalid input/configuration returns exit code 2.
- [ ] The scheduled command runs under the intended local account and virtual environment.
- [ ] Each scheduled run writes a new report and does not overwrite the baseline, source CSV or prior reports.
- [ ] The buyer can inspect the report and decide what action is appropriate.
- [ ] The original CSV remains unchanged.

Exit code 1 means drift was detected; it is a review finding, not a runtime crash. A scheduler may display it as a non-successful run. This pilot does not include notifications.

## F. Disqualifiers — do not quote this pilot as a solution

The current product is not a fit when the buyer requires:
- cleaning, rewriting, repairing or deduplicating rows;
- business-rule validation, financial/accounting reconciliation or semantic correctness;
- automatic alerts through email, Slack, webhook or SMS;
- hosted monitoring, dashboards or seller-operated processing;
- API/CRM/ERP/database integration or automatic export retrieval;
- monitoring multiple feeds, machines or changing filenames;
- guaranteed prevention of downstream import failures.

Those needs require a separate design and scope; do not imply they are included.

## G. Final purchase decision

Proceed only after the buyer confirms the scope, local prerequisites, safe data boundary and acceptance criteria in writing. Do not start unfunded work. The USD 39 first-pilot amount in the current draft listing is an unvalidated price hypothesis; recalculate the minimum quote from actual labor, direct costs and the platform's actual fee before accepting an order.
