# FundScope India

Indian mutual fund and ETF portfolio intelligence platform.

## Current status

- React + Vite + TypeScript frontend prototype.
- AMFI latest NAV ingestion using a public downloadable dataset.
- NAV explorer reads the generated JSON dataset from `frontend/public/data/amfi-nav.json`.
- Reverse-holdings table, portfolio trend chart and summary cards are still clearly labelled illustrative demo data.

## Run the frontend locally

```bash
cd frontend
npm install
npm run dev
```

## Refresh free AMFI NAV data

The Python ingestion script uses the public AMFI NAV download endpoint and writes a normalized JSON snapshot:

```bash
python data-ingestion/fetch_amfi_nav.py
```

Or open **Actions → Refresh AMFI NAV data → Run workflow** in GitHub.

Sources:
- [AMFI NAV download](https://www.amfiindia.com/net-asset-value/nav-download)
- [AMFI research and data](https://www.amfiindia.com/research-information/amfi-data)

## Planned stack

- Frontend: React, Vite, TypeScript, Tailwind CSS, Recharts
- Backend: Java 21, Spring Boot 3, Spring Data JPA
- Database: MySQL 8
- Data ingestion: Python scripts for public AMFI and AMC disclosures

## Roadmap

1. Frontend prototype and GitHub Pages deployment
2. Free AMFI NAV ingestion and online NAV explorer
3. AMC portfolio disclosure ingestion
4. Spring Boot REST API and database
5. Reverse stock holdings
6. Fund overlap, comparison and historical analytics
7. AI research explanations
8. Testing, deployment and monitoring

## Data and research disclaimer

NAV is not stock-level portfolio data. Portfolio holdings, weights and monthly changes will be added only after parsing and validating official AMFI/AMC portfolio disclosures. Every dataset should display its source and reporting date. This project is for research and education, not investment advice.

FundScope is an original implementation inspired by the reverse-holdings research workflow. It does not copy WhoHolds source code, branding or proprietary data.
