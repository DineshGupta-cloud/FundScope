# Nippon India Mutual Fund portfolio adapter

## Official source

- AMFI AMC directory entry: Nippon India Mutual Fund (AMFI fund ID 21)
- AMC disclosure page: https://mf.nipponindiaim.com/investor-service/downloads/factsheet-portfolio-and-other-disclosures
- Monthly workbook naming pattern: `NIMF-MONTHLY-PORTFOLIO-DD-Mon-YY.xls`
- The inspected October 31, 2026 workbook is an OOXML workbook served with an `.xls` suffix. The adapter checks the ZIP/OOXML signature before saving it with an `.xlsx` extension for parsing.

## Workbook structure and coverage

The workbook has an `Index` worksheet and one worksheet for each of 108 base schemes. Five of those sheets also contain a separate segregated-portfolio table. The adapter represents those as distinct `<scheme-code>-SEG2` schemes.

For the inspected October 31, 2026 workbook:

- 113 disclosed scheme portfolios (108 base schemes plus five segregated portfolios).
- 109 schemes with ISIN-bearing holdings (104 base schemes plus five segregated portfolios).
- Four base schemes contain only non-ISIN gold, silver or liquid/market instruments and are not treated as stock-lookup portfolios.
- 6,010 normalized ISIN holding rows.
- Source market values are in INR lakhs and are normalized to INR.
- Excel percentage-formatted weights are converted to percentage points.
- ISIN check digits, reporting dates, required financial fields, units, duplicate scheme/ISIN keys and scheme coverage are validated.

The parser also recognizes the auxiliary Yield-to-Call disclosure tables so those rows are not mistaken for holdings. Segregated portfolio tables are retained as separate schemes.

## Equity index classification

Nippon workbooks include equity, debt, money-market, ETF-unit and other positions in the same scheme worksheet. The normalized records retain `assetClass`, `listedStatus` and `industryOrRating`. The stock reverse index and historical stock comparisons include only Indian ISINs classified as listed equity; debt, fund units, commodities and other assets are excluded.

## Safety

- The adapter downloads only the official AMC workbook linked from its disclosure page.
- The staging JSON and raw workbook are separate from published data.
- Publication is allowed only after the central publisher revalidates every row and the full scheme catalogue.
- Pull requests run the full data-ingestion test suite and fetch the latest official Nippon workbook into staging only.
- A failed download, parser change or validation failure leaves the previous published Nippon dataset untouched.
