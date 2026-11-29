# Proposal draft — local CSV export change guard setup

**Status:** unsent draft. Do not submit until the real seller edits the profile/experience statements and personally approves the proposal.

Hello,

I can set up a lightweight local check for one recurring CSV export so your team can see when its structure or basic quality changes before the file reaches a downstream import or report.

The tool compares a new export with a known-good baseline and can flag added or removed columns, reordering, likely type changes, increased missing-value rates, unusual row-count changes, delimiter changes, and malformed rows. It writes a JSON report locally and returns a distinct exit code when drift is detected.

For a small first milestone, I propose:
1. Confirm the operating system, Python availability, export frequency, and stable file path.
2. Agree which representative export is known-good; you create or approve the baseline locally.
3. Configure one private report directory and the supported local invocation. On macOS/Linux, I can provide cron setup guidance using the included POSIX runner. On Windows, this release supports direct/manual CLI use only; Windows Task Scheduler automation is not included.
4. Run the included synthetic drift example and provide a short handoff guide.

The workflow does not upload your CSV or send its contents to an AI provider. It does not modify the source file or automatically repair a changed export. A drift result is a review signal that your system owner should investigate.

The current pilot is limited to one CSV and one local machine. macOS/Linux includes cron guidance and the POSIX runner; Windows includes manual CLI use from the activated virtual environment, not Task Scheduler automation. Email/Slack alerts, external API ingestion, multiple feeds, data repair, and sensitive financial or personal data are outside this scope.

I would confirm the exact environment and acceptance test before starting. I do not need your account passwords, bank logins, or OTPs.

Best regards,
[Real seller name]

## Seller review before submission

- Replace the signature with the real account holder's name.
- Remove or edit any experience claims that the seller cannot substantiate.
- Re-read the current client's requirements and confirm the job is still open.
- Do not imply that the tool is hosted, AI-powered, or capable of automatic repair.
- Do not begin until the marketplace contract or milestone is actually funded.
