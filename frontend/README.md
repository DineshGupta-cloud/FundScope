# FundScope India — Phase 1

React + Vite + TypeScript prototype for Indian mutual fund and ETF portfolio intelligence.

## Run locally

```powershell
cd frontend
npm install
npm run dev
```

Open the Vite URL (normally http://localhost:5173).

## Build

```powershell
npm run build
```

## Current prototype
- Responsive research dashboard
- Stock search interaction
- Reverse-holdings sample table
- Mutual Fund / ETF filters
- Illustrative holding-weight trend chart
- Navigation shell for future research modules

**Data notice:** all holdings and figures are fabricated sample data for UI demonstration. They are not live market information and must not be used for investment decisions.

## Planned architecture
- `frontend/`: React + TypeScript
- `backend/`: Java 21 + Spring Boot 3 REST API
- `database/`: MySQL schema and migrations
- `data-ingestion/`: Python jobs for public AMC portfolio disclosures and AMFI reference data