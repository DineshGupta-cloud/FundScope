# Central AMFI portfolio-source discovery

## Decision

Use AMFI's official Portfolio Disclosure page as FundScope's central AMC
registry and discovery entry point:

https://www.amfiindia.com/online-center/portfolio-disclosure

AMFI's page exposes the AMC directory and each AMC's monthly disclosure URL.
It does **not** expose one consolidated holdings workbook or a public bulk
holdings API. Selecting an AMC on AMFI opens that AMC's own disclosure page.
SEBI requires monthly scheme portfolios with ISINs to be hosted on both AMC
and AMFI websites, but the current AMFI page is a directory of AMC links.

Therefore FundScope will have one central discovery source (AMFI), followed by
source-specific workbook adapters. It is not technically or factually correct
to treat AMFI NAV feeds or AMFI monthly industry statistics as stock holdings.

## Current implementation

- `amfi_portfolio_catalog.py` reads AMFI's server-rendered central directory
  and stages the AMC name, AMFI fund ID, monthly disclosure URL and NAV feed
  URL for every listed AMC.
- `common_portfolio_ingestion.py` remains a diagnostic adapter test for
  Abakkus and PPFAS only. It is not yet a full all-AMC ingestion engine.
- The workflow validates the AMFI catalog first and runs the two existing
  adapters as non-blocking diagnostics.
- All outputs remain under `data-ingestion/staging/`; production data is
  untouched.

## Why we are not using a third-party consolidated dataset as the source of truth

The public `aerie-data` repository currently documents only SBI (119 schemes)
and PPFAS (7 schemes), with its latest repository updates dated 2026-11-09.
Its README also says several AMCs are excluded because of terms, 403/429
responses, robots rules or unstable JavaScript forms. It is a useful research
reference, but it is not a complete or guaranteed-current all-AMC source.
Its code is MIT licensed; its README says extracted data remains subject to
the AMCs' own terms. FundScope will not blindly mirror that dataset.

## Next implementation stages

1. Validate that the AMFI catalog workflow returns a complete, current AMC
   directory and correct disclosure URLs.
2. Build an adapter registry keyed by AMFI fund ID. Add a scheme only when
   official workbook discovery, parser columns, ISINs, units and terms are
   validated.
3. Download only from stable official AMC file links; respect robots/terms and
   stop on 403/429. Do not work around access controls.
4. Use AMFI NAV feeds and scheme master data to reconcile scheme identities;
   do not use NAV as a substitute for holdings.
5. Keep an explicit coverage report showing AMCs/schemes supported, missing,
   stale or blocked. Never label partial coverage as all Indian mutual funds.

## Local run

From the repository root:

```bash
pip install -r data-ingestion/requirements-portfolio.txt
python data-ingestion/amfi_portfolio_catalog.py
python data-ingestion/common_portfolio_ingestion.py
```

## Production adoption gate

Do not replace the current production fetchers until each newly supported AMC
has official source evidence, correct disclosure month, scheme mapping, valid
ISINs, verified units, source-row spot checks, and historical coverage tests.
A failed or partial run must leave every existing
`frontend/public/data/` file unchanged.


## Staging validation hardening

The common staging parser takes the reporting date from the statement text
inside each workbook and cross-checks the date encoded in the download filename.
It does not substitute day 01 when a filename contains only a month and year.

Market value is converted only when the workbook header explicitly identifies
the configured unit (currently INR lakhs for the PPFAS sample). Percentage cells
are normalized using their Excel number format, so an underlying value such as
0.0749 stored with a percentage format becomes 7.49 percent. Missing quantity,
market value or weight for an ISIN row fails the adapter rather than silently
creating a partial record.

A staging-only coverage report lists each AMFI directory AMC as supported,
missing, stale or blocked. It does not publish partial holdings to the frontend.
HDFC remains blocked after HTTP 403; Abakkus is missing when no dated workbook
is discovered.
