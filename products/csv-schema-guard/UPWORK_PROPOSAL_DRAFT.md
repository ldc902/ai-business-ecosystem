# Proposal draft — local CSV export change guard setup

**Status:** unsent draft. Do not submit until the real seller edits the profile/experience statements and personally approves the proposal.

Hello,

I can set up a lightweight local check for one recurring CSV export so your team can see when its structure or basic quality changes before the file reaches a downstream import or report.

The tool compares a new export with a known-good baseline and can flag added or removed columns, reordering, likely type changes, increased missing-value rates, unusual row-count changes, delimiter changes, and malformed rows. It writes a JSON report locally and returns a distinct exit code when drift is detected.

For a small first milestone, I propose:
1. Confirm the operating system, Python availability, export frequency, and stable file path.
2. Agree which representative export is known-good; you create or approve the baseline locally.
3. Provide the buyer-run daily or weekly schedule command for Windows Task Scheduler or cron, using the buyer's local Python virtual environment and private report directory.
4. Walk through the included synthetic drift acceptance check in writing and provide a concise handoff guide. The buyer runs the commands on their own machine.

The workflow does not upload your CSV or send its contents to an AI provider. You keep the source CSV, baseline and reports on your own machine; you do not need to send raw customer data to me. The workflow does not modify the source file or automatically repair a changed export. A drift result is a review signal that your system owner should investigate.

The current pilot is limited to one CSV, one local machine, and one scheduled check. Email/Slack alerts, external API ingestion, multiple feeds, data repair, and sensitive financial or personal data are outside this scope.

I would confirm the exact environment and acceptance test before starting. I do not need remote-desktop access, local admin credentials, CRM logins, account passwords, bank logins, or OTPs. Your team creates the approved baseline and operates the scheduled task locally.

For a quick fit check, please confirm only the operating system, whether the same export arrives on a predictable schedule, and whether a data owner can approve one known-good baseline. Approximate size is enough (the pilot limit is 25 MiB / 250,000 rows / 500 columns). Please do not send the CSV, exact local paths, raw column names, customer records, or credentials. I can show a synthetic before/after example; it is fictional demonstration data, not a customer case study.

Best regards,
[Real seller name]

## Seller review before submission

- Replace the signature with the real account holder's name.
- Remove or edit any experience claims that the seller cannot substantiate.
- Re-read the current client's requirements and confirm the job is still open.
- Do not imply that the tool is hosted, AI-powered, or capable of automatic repair.
- Do not begin until the marketplace contract or milestone is actually funded.
