# Abakkus monthly portfolio ingestion

Official disclosure page: https://www.abakkusmf.com/statutory-disclosures.html

Direct source files are linked from the AMC's **Monthly Portfolio Disclosure** section. The current consolidated workbook uses the \`Abakkus_MF_<Month>_<Day>_<Year>\` naming pattern.

Run locally:

\`\`\`powershell
pip install -r data-ingestion/requirements-portfolio.txt
python data-ingestion/fetch_abakkus_portfolio.py
python data-ingestion/build_reverse_index.py
\`\`\`

Output: \`frontend/public/data/abakkus-holdings.json\`

The parser reads scheme worksheets ABAFC, ABALI, ABALM and ABASC. It extracts listed equity rows with ISIN, quantity, market/fair value and % to net assets. The workbook expresses market value in INR lakhs; the JSON stores INR rupees. Each row retains the source workbook URL and reporting date.

The parser fails without replacing the previous output if the page is inaccessible, no dated workbook is found, the file cannot be parsed, or no recognized holdings are extracted. Unknown worksheet names are skipped rather than published with ambiguous scheme labels.

The workflow is scheduled monthly and can also be run manually. Verify the first GitHub Actions run and compare a sample of holdings against the original workbook before relying on the data in analytics. This is an official-source ingestion, not a guarantee that every AMC or every asset class is covered.
