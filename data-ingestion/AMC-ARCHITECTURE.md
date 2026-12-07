# AMC-wide portfolio ingestion

FundScope ingests monthly portfolio workbooks at the AMC level, then derives scheme-level and stock-level views.

## Published data files

- `frontend/public/data/<amc>-holdings.json`: latest normalized holdings from one AMC.
- `frontend/public/data/portfolio-manifest.json`: generated inventory of every current AMC dataset, discovered scheme, record count, source and reporting date.
- `frontend/public/data/stock-fund-index.json`: reverse lookup from listed Indian equity ISIN to the schemes holding it.
- `frontend/public/data/historical-stock-changes.json`: consecutive-month additions, exits and position changes for listed Indian equities.
- `frontend/public/data/history/<amc-slug>/YYYY-MM.json`: month-specific source snapshot used for historical comparisons.

## Workflow order

Each AMC workflow must run these steps in order:

1. Fetch and normalize the AMC's latest official monthly workbook.
2. Run `python data-ingestion/build_portfolio_manifest.py` to validate current datasets, write the manifest and archive the reporting month.
3. Run `python data-ingestion/build_reverse_index.py`.
4. Commit the complete `frontend/public/data/` tree so current files, manifest, reverse index and history remain in sync.

The manifest builder fails if an AMC dataset has no AMC/date/holdings, contains unresolved scheme labels, has duplicate current files for an AMC, or declares an incorrect scheme count. A corrected disclosure for the same AMC and month replaces that month's snapshot; other months remain untouched.

## Scheme coverage policy

A worksheet that looks like a scheme portfolio but has no verified scheme-code-to-name mapping must stop ingestion. Do not silently skip it and do not publish the raw worksheet code as a user-facing scheme name. Update the relevant parser's official scheme mapping only after confirming the name from the AMC or AMFI source.

A successful run means the discovered workbook was parsed and validated; it does not independently prove that the AMC's published workbook includes every scheme expected in its product catalogue. Compare discovered scheme names against official scheme listings before claiming complete AMC coverage.

## Historical comparison safety

A missing AMC file or failed ingestion is not evidence that a scheme exited a stock. Additions and exits may be reported only when both comparison months have valid, successfully published holdings snapshots for the same scheme. Keep the original as-of date and source URL with each snapshot.
