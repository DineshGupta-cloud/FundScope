# Abakkus monthly portfolio ingestion

Official disclosure page: https://www.abakkusmf.com/statutory-disclosures.html

The official page publishes a consolidated monthly Excel workbook in its **Monthly Portfolio Disclosure** section. The verified October 31, 2026 workbook is:

https://www.abakkusmf.com/uploads/Abakkus_MF_October_31_2026_fa2542a31f.xls

Run locally:

\`\`\`powershell
pip install -r data-ingestion/requirements-portfolio.txt
python data-ingestion/fetch_abakkus_portfolio.py
python data-ingestion/build_reverse_index.py
\`\`\`

Output: \`frontend/public/data/abakkus-holdings.json\`

The parser reads scheme worksheets ABAFC, ABALI, ABALM and ABASC. It extracts listed equity rows with ISIN, quantity, market/fair value and % to net assets. The workbook expresses market value in INR lakhs; the JSON stores INR rupees. Each row retains the source workbook URL and reporting date.

## Automation note

The first GitHub Actions request received an older version of the disclosure page that did not expose the monthly workbook link, although the official page does expose the workbook in browser-rendered content. To avoid inventing a URL, the parser currently uses the verified official October 31, 2026 workbook URL as a temporary fallback when the page link is missing. The fallback is allowed only while it is no more than 60 days old. If it becomes stale, ingestion fails safely and does not replace the published data.

The next improvement is to make GitHub Actions discover the newly published workbook link reliably. Until then, check the workflow after each monthly disclosure and update the verified fallback URL if necessary.

The workflow is scheduled monthly and can also be run manually. Verify each refresh and compare a sample of holdings against the original workbook before relying on the data in analytics. This is an official-source ingestion, not a guarantee that every AMC or every asset class is covered.
