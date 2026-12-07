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


## Automation status

**Paused:** GitHub-hosted Actions runners currently receive HTTP 403 from the HDFC monthly portfolio listing page, including when the request uses a normal browser user-agent, a first-party homepage session, and the canonical trailing-slash URL. The downloader therefore cannot reliably discover current workbook links from this runner.

The ingestion workflow has been removed so it does not keep failing on a schedule. The parser is retained, and the published holdings file is not overwritten when source access fails. Do not treat HDFC holdings as integrated into FundScope until an approved, stable public download route is verified. HDFC also lists AMFI as a portfolio-disclosure host; AMFI's disclosure page is an alternative official source to investigate before re-enabling automation.
