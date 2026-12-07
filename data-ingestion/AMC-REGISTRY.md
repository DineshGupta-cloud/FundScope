# AMFI AMC discovery and adapter registry

## Central catalogue

The registry reads AMFI's official Portfolio Disclosure directory:

- https://www.amfiindia.com/online-center/portfolio-disclosure

This is the same central directory used by the portfolio coverage report. It supplies AMFI fund IDs, AMC names, legal entity names, official websites and monthly portfolio-disclosure destinations. The registry deliberately does not use a separate AMC list page, so its AMC universe remains aligned with holdings coverage.

Run:

```bash
pip install -r data-ingestion/requirements-portfolio.txt
python data-ingestion/fetch_amfi_amc_catalog.py
python -m unittest discover -s data-ingestion -p "test_amfi_amc_registry.py"
```

Generated output:

- `frontend/public/data/amc-registry.json`

## Adapter registry

`amc-adapter-overrides.json` is the small, reviewed configuration layer. It does not duplicate the full AMC catalogue. Unknown AMCs automatically receive `status=discovered` and `type=not-configured`; they are not treated as failed or silently skipped.

Statuses:

- `active`: a verified adapter is available.
- `discovered`: AMC is in AMFI's directory; disclosure format still needs review.
- `blocked`: an official source refused automated access (for example HTTP 403). No bypass is attempted.
- `unsupported`: source is available but the published format cannot currently be parsed safely.

The current configured active adapters are PPFAS and Abakkus. HDFC remains marked blocked because automated access returned HTTP 403. Existing holdings JSON is not modified by this catalogue job.

## Next adapter rollout

1. Review discovered AMCs and their official portfolio-disclosure pages.
2. Add a source-page/format configuration only after verifying the source is official and publicly accessible.
3. Reuse common download, workbook inspection and normalized-row validation utilities.
4. Add a parser plugin only when the disclosure layout genuinely requires it.
5. Publish only after scheme coverage and normalized holdings validation pass.

This registry centralizes discovery and orchestration. It does not assume that every AMC publishes an identical workbook, and it does not create one GitHub Actions workflow per AMC.

## Normalized holding contract

Every adapter must emit the existing FundScope holding fields: AMC, scheme code/name, security name, ISIN, quantity, market value, weight percentage, reporting date and official source URL/page. A source or parser failure must leave the last validated dataset untouched.
