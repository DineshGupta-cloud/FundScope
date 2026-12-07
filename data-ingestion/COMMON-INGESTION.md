# Common public portfolio ingestion (staging)

This is a parallel validation pipeline. It does **not** replace the current AMC
fetchers and does not write to `frontend/public/data/`.

## Run locally

From the repository root:

```bash
pip install -r data-ingestion/requirements-portfolio.txt
python data-ingestion/common_portfolio_ingestion.py
```

Outputs are isolated under `data-ingestion/staging/`:

- `raw/<amc-slug>/YYYY-MM.xls[x]`: original public workbook bytes
- `normalized/<amc-slug>-holdings.json`: common normalized schema
- `validation-report.json`: per-source success/failure and coverage summary

The pipeline currently attempts the official Abakkus and PPFAS monthly
disclosure pages. HDFC is intentionally not enabled until its public workbook
download can be fetched reliably; a previous direct request returned HTTP 403.
A parser cannot solve an access denial.

## Common schema and unit policy

Every normalized holding includes AMC, scheme code/name, security name, ISIN,
quantity, market value in INR, weight percentage, as-of date and source URL.
Market value conversion is configured per source because workbook layouts and
units differ. Abakkus is configured as INR lakhs (x 100,000); PPFAS is
configured as INR (x 1). Verify these assumptions against each workbook's
printed unit label during validation before production use.

Unknown worksheet/scheme mappings fail that AMC's staging run instead of
publishing ambiguous scheme names. The parser supports legacy XLS and XLSX
through xlrd/openpyxl. A failed AMC does not prevent successful AMC staging,
and no failure can overwrite current production data.

## Validation gate before production adoption

Do not replace the current fetchers until all of these pass for at least two
AMCs over the same disclosure month:

1. Downloaded files are linked from the official AMC disclosure pages.
2. As-of dates match the workbook's stated portfolio date.
3. Scheme names and scheme counts reconcile with official AMC/AMFI scheme lists.
4. ISIN, quantity, market value and weight columns are correctly identified.
5. Market values are normalized to INR and spot-checked against source rows.
6. Duplicate (schemeCode, ISIN) rows are resolved intentionally.
7. Staging output is compared with current published output and differences
   are explained.
8. A failed or partial run leaves every existing `frontend/public/data/`
   file unchanged.

The manual GitHub Actions workflow uploads staging output as an artifact for
inspection. It has read-only repository permissions and never commits data.
