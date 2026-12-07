# HDFC monthly portfolio ingestion

Official source: https://www.hdfcfund.com/statutory-disclosure/portfolio/monthly-portfolio

Run locally:

```bash
pip install -r data-ingestion/requirements-portfolio.txt
python data-ingestion/fetch_hdfc_portfolio.py
python data-ingestion/build_reverse_index.py
```

Output: `frontend/public/data/hdfc-holdings.json`.

The ingestion discovers all Excel scheme workbooks for the latest reporting date from HDFC's official monthly portfolio page. It reads the ISIN, instrument name, quantity, market/fair value and percentage-to-NAV columns. HDFC reports market value in Rs. lakhs; the parser converts it to rupees before publishing. Each record keeps its scheme name, reporting date and official workbook URL.

Debt-only, gold and overseas schemes can legitimately have no Indian listed-equity ISINs and are skipped by the equity index. The reverse-index builder applies the shared Indian listed-equity filter. The job refuses to replace published data if it cannot parse any usable equity holdings or if too many workbook downloads/parses fail.

The GitHub Actions workflow runs monthly and can also be started manually from Actions. It rebuilds the combined stock-to-fund index alongside PPFAS holdings.
