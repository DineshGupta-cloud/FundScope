# AMFI AMC discovery and adapter registry

## Central catalogue

`fetch_amfi_amc_catalog.py` reads AMFI's published AMC member table at:

- https://www.amfiindia.com/list-of-mobile-application

The page includes the mutual fund name, SEBI registration ID and official website. The title of the page refers to mobile applications, but its AMC table is the discovery source used here. The script validates the catalogue before replacing the generated file, and refuses to publish a suspiciously small or duplicate catalogue.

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
- `discovered`: AMC is in AMFI's catalogue; disclosure format still needs review.
- `blocked`: an official source refused automated access (for example HTTP 403). No bypass is attempted.
- `unsupported`: source is available but the published format cannot currently be parsed safely.

The current active adapters are PPFAS and Abakkus. HDFC remains marked blocked because automated access returned HTTP 403. Existing holdings JSON is not modified by this catalogue job.

## Next adapter rollout

1. Review discovered AMCs and their official portfolio-disclosure pages.
2. Add a source-page/format configuration only after verifying the source is official and publicly accessible.
3. Reuse common download, workbook inspection and normalized-row validation utilities.
4. Add a parser plugin only when the disclosure layout genuinely requires it.
5. Publish only after scheme coverage and normalized holdings validation pass.

This registry centralizes discovery and orchestration. It does not assume that every AMC publishes an identical workbook, and it does not create one GitHub Actions workflow per AMC.

## Normalized holding contract

Every adapter must emit the existing FundScope holding fields: AMC, scheme code/name, security name, ISIN, quantity, market value, weight percentage, reporting date and official source URL/page. A source or parser failure must leave the last validated dataset untouched.
