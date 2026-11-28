# Draft listing — CSV Schema Guard

**Title:** CSV Schema Guard — Catch breaking changes in recurring CSV exports

**One-line promise:** Compare every new export with a known-good baseline before it breaks your reports or imports.

**For:** Freelancers, analysts, operations teams, and small businesses receiving recurring CSV exports from vendors, marketplaces, CRMs, or finance systems.

**Includes:** A local Python CLI, schema baseline creation, drift comparison, JSON reports, exit codes for automation, sample files, and setup documentation.

**Price experiment:** US$12 one-time (unvalidated hypothesis, not a market-established price).

**Required disclosure:** Python 3.11+; local command-line tool; UTF-8/UTF-8-BOM CSV only; size/row/column limits apply; schema inference is heuristic; no GUI or hosted dashboard; drift alerts require human review.

**Do not claim:** zero false positives, complete data correctness, accounting compliance, or automatic repair of upstream systems.
