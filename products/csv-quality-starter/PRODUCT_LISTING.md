# Listing copy — CSV Quality Starter

**Working title:** CSV Quality Starter — Offline CSV Audit & Safe Cleaner

**One-line promise:** Understand the quality of a CSV export before it enters your spreadsheet, CRM, or reporting workflow.

**Buyer:** Freelancers, analysts, solo operators, and small teams who repeatedly receive CSV exports.

**Included:** Python CLI, aggregate JSON quality report, configurable required-value/duplicate-key/numeric-range/allowed-value validation, row-numbered JSON exception report, optional cleaned-copy workflow, synthetic examples, setup guide, and transparent limits.

**Suggested software price experiment:** US$9 one-time for the standalone CLI, if a permitted digital-download channel is later approved. This is an unvalidated hypothesis. The service-pilot price hypothesis is US$15, but the current service scope has direct competitors with richer row-level validation; do not publish until feature gaps are addressed. See `docs/STAGE_10E_CSV_QUALITY_FIRST_OFFER.md`.

**Required disclosure:** Python 3.11+ required. Runs locally; no upload or network calls. Supports UTF-8/UTF-8-BOM CSV up to 25 MiB. Validation rules must be configured explicitly; row-level issues never include cell values and are capped at 10,000. It does not infer business meaning, perform accounting checks, fuzzy record linkage, or guarantee regulatory compliance.

**Do not claim:** perfect cleaning, zero errors, complete data protection, or compatibility with every spreadsheet/import system.
