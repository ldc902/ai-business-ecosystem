# Stage 07C — First offline digital product candidate

**Status:** implementation candidate; not yet merged, published, sold, or validated with customers.

## Product

`ai_company.csv_quality` is a local-only CSV audit and safe-copy utility. Its first customer hypothesis is independent operators, freelancers, analysts, and small teams who receive CSV exports and need a quick, explainable quality check before importing them into another tool.

## Deliverables

- A packaged `csv-quality` command-line entry point.
- Aggregate-only quality report: missing values, distinct values, numeric counts, maximum lengths, duplicate rows, blank rows, malformed row widths, and formula-like cells.
- Separate cleaned-copy output with explicit opt-in switches; never modifies the source and refuses to overwrite files.
- Formula-like text escaping is opt-in and reported.
- Synthetic sample file and usage documentation.
- Unit tests for profiling, delimiter/BOM handling, row anomalies, safe output, formula escaping, CLI behavior, and row caps.

## Deliberate boundaries

- No file upload, network request, account connection, customer data collection, model-provider call, or payment integration.
- UTF-8/UTF-8-BOM only; 25 MiB, 250,000 data-row, 500-column limits.
- Reports do not contain cell values.
- The tool does not guess corrections or claim compliance with privacy, accounting, or data-protection law.

## Commercial hypothesis (unvalidated)

Try a low-price one-time download or a fixed-scope data-cleaning service after the product has been packaged and a distribution route is authorized. An initial US$5–15 price test is only a hypothesis. Competing free tools and low buyer trust may prevent conversion; a public listing and paying customer are still required to test this.

## Acceptance criteria

- Python 3.11 and 3.12 CI pass.
- `csv-quality --help` is installed from the project package.
- All cleaning behavior is opt-in and non-destructive.
- Synthetic sample runs produce the documented aggregate profile.
- No customer or market-demand claim is made until independently observed.

## Revenue status

No sales, customer commitments, publications, platform accounts, or funds are recorded by this stage.
