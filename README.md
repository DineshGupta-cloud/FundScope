# FundScope India

Indian mutual fund and ETF portfolio intelligence platform.

## Phase 1 — Frontend prototype

The Phase 1 React + Vite + TypeScript source archive is available at [`releases/phase1/fundscope-india-phase1.zip`](releases/phase1/fundscope-india-phase1.zip). Extract it, run `npm install`, then `npm run dev`.

**Data notice:** all holdings and financial figures in the prototype are fabricated demonstration data, not live market information or investment advice.

## Planned stack
- React, Vite, TypeScript, Tailwind CSS, Recharts
- Java 21, Spring Boot 3, Spring Data JPA
- MySQL 8
- Python for public AMC disclosure ingestion and validation

## Roadmap
1. Frontend prototype
2. Spring Boot REST API
3. MySQL schema and migrations
4. AMC / AMFI data ingestion
5. Reverse stock holdings
6. Fund overlap, comparison and historical analytics
7. AI research explanations
8. Testing and deployment

This is an original implementation inspired by the reverse-holdings research workflow. It does not copy WhoHolds source code, branding or proprietary data.