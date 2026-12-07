# FundScope data ingestion

## Current source: AMFI latest NAV

The first automated data source is AMFI's public latest-NAV download.

- Reference page: https://www.amfiindia.com/net-asset-value/nav-download
- Download endpoint currently used: https://portal.amfiindia.com/spages/NAVAll.txt
- Output: `frontend/public/data/amfi-nav.json`

Run locally from the repository root:

```bash
python data-ingestion/fetch_amfi_nav.py
```

The script validates that at least one NAV record was parsed before replacing the published JSON file. It uses only Python's standard library.

## GitHub Actions

The `Refresh AMFI NAV data` workflow runs on demand and on a daily schedule (Monday–Saturday). To run it manually:

1. Open the repository's **Actions** tab.
2. Select **Refresh AMFI NAV data**.
3. Select **Run workflow**.
4. Open the workflow run and check the logs.

The workflow commits the refreshed JSON dataset to the `main` branch. GitHub Pages will then publish the updated static data when the frontend deployment workflow runs.

## Data limitations

- NAV is the per-unit value of a mutual-fund scheme; it is not the scheme's stock-level portfolio.
- NAV records do not establish which stocks a scheme owns.
- Reverse holdings, portfolio weights and monthly additions/exits require portfolio disclosure files from AMFI/individual AMCs. These will be ingested in a separate phase.
- Every displayed record should retain its source and NAV date. Do not describe NAV as real-time market data.
