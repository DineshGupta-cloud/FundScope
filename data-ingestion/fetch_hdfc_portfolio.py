#!/usr/bin/env python3
"""Ingest HDFC Mutual Fund monthly scheme portfolio workbooks from its official site."""
import json
import re
import sys
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import date, datetime, timezone
from io import BytesIO
from pathlib import Path
from urllib.parse import unquote, urljoin, urlparse

import pandas as pd
import requests
from bs4 import BeautifulSoup

PAGE = "https://www.hdfcfund.com/statutory-disclosure/portfolio/monthly-portfolio"
OUT = Path("frontend/public/data/hdfc-holdings.json")
MONTHS = {name.lower(): number for number, name in enumerate(
    ["January", "February", "March", "April", "May", "June", "July",
     "August", "September", "October", "November", "December"], 1)}
HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/131.0.0.0 Safari/537.36"
    ),
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,*/*;q=0.8",
    "Accept-Language": "en-IN,en;q=0.9",
    "Accept-Encoding": "gzip, deflate",
    "Connection": "keep-alive",
    "Upgrade-Insecure-Requests": "1",
    "Referer": "https://www.hdfcfund.com/",
}
MAX_WORKERS = 6


def filename_details(url, label):
    text = unquote(Path(urlparse(url).path).name or label)
    match = re.search(
        r"Monthly\s+HDFC\s+(.+?)\s*-\s*(\d{1,2})\s+"
        r"(January|February|March|April|May|June|July|August|September|October|November|December)"
        r"\s+(\d{4})\.xlsx$", text, re.I)
    if not match:
        return None
    scheme = re.sub(r"\s+", " ", match.group(1)).strip(" -")
    day, month, year = int(match.group(2)), MONTHS[match.group(3).lower()], int(match.group(4))
    return (year, month, day), scheme


def discover(session):
    # Establish a normal first-party session before requesting the disclosure
    # page. Some edge/CDN configurations reject a cold request without cookies.
    try:
        session.get("https://www.hdfcfund.com/", timeout=30)
    except requests.RequestException:
        pass

    response = None
    last_error = None
    for page_url in (PAGE, PAGE + "/"):
        try:
            candidate = session.get(page_url, timeout=45)
            candidate.raise_for_status()
            response = candidate
            break
        except requests.HTTPError as exc:
            last_error = exc
            status = exc.response.status_code if exc.response is not None else None
            if status != 403:
                raise
            print(f"HDFC returned HTTP 403 for {page_url}; trying the canonical slash variant.")
        except requests.RequestException as exc:
            last_error = exc

    if response is None:
        raise RuntimeError(
            "HDFC blocked the automated disclosure-page request (HTTP 403). "
            "No holdings file was changed. The source must be accessed through "
            "an approved public download route or a permitted browser session."
        ) from last_error

    soup = BeautifulSoup(response.text, "html.parser")
    found = []
    for anchor in soup.find_all("a", href=True):
        url = urljoin(PAGE, anchor["href"])
        if not urlparse(url).path.lower().endswith(".xlsx"):
            continue
        details = filename_details(url, anchor.get_text(" ", strip=True))
        if details:
            key, scheme = details
            found.append((key, scheme, url))
    if not found:
        raise RuntimeError("No dated HDFC Excel portfolio files found on the official disclosure page.")
    newest = max(item[0] for item in found)
    latest = [item for item in found if item[0] == newest]
    latest.sort(key=lambda item: item[1].lower())
    if newest[0] < 2025:
        raise RuntimeError(f"Refusing stale HDFC portfolio disclosure dated {newest}.")
    print(f"Found {len(latest)} HDFC scheme workbooks for {newest[2]}-{newest[1]:02d}-{newest[0]}.")
    return latest, date(newest[0], newest[1], newest[2]).isoformat()


def normalize(value):
    return re.sub(r"[^a-z0-9%]+", " ", str(value).lower()).strip()


def find_column(columns, candidates):
    for column in columns:
        label = normalize(column)
        if any(candidate in label for candidate in candidates):
            return column
    return None


def numeric(value):
    if value is None or pd.isna(value):
        return None
    text = str(value).replace(",", "").replace("%", "").strip()
    parsed = pd.to_numeric(text, errors="coerce")
    return None if pd.isna(parsed) else float(parsed)


def parse_workbook(item):
    key, scheme_name, url = item
    response = requests.get(url, headers=HEADERS, timeout=90)
    response.raise_for_status()
    workbook = pd.ExcelFile(BytesIO(response.content))
    scheme_code = "HDFC-" + re.sub(r"[^A-Z0-9]+", "-", scheme_name.upper()).strip("-")
    as_of = date(key[0], key[1], key[2]).isoformat()
    records = []

    for sheet in workbook.sheet_names:
        raw = pd.read_excel(workbook, sheet_name=sheet, header=None)
        header_row = None
        for row_number in range(min(len(raw), 80)):
            values = " ".join(normalize(value) for value in raw.iloc[row_number].tolist())
            if "isin" in values and ("instrument" in values or "security" in values or "company" in values):
                header_row = row_number
                break
        if header_row is None:
            continue

        columns = [
            str(value).strip() if pd.notna(value) else f"column_{index}"
            for index, value in enumerate(raw.iloc[header_row].tolist())
        ]
        frame = raw.iloc[header_row + 1:].copy()
        frame.columns = columns
        isin_col = find_column(columns, ("isin",))
        name_col = find_column(columns, ("name of the instrument", "instrument name", "security name", "company name"))
        quantity_col = find_column(columns, ("quantity", "qty"))
        market_col = find_column(columns, ("market fair value", "market value", "fair value"))
        weight_col = find_column(columns, ("% to nav", "% of nav", "percentage to nav", "nav %"))
        if not isin_col or not name_col:
            continue

        for _, row in frame.iterrows():
            isin = str(row.get(isin_col, "")).strip().upper()
            security = str(row.get(name_col, "")).strip()
            if not re.fullmatch(r"INE[A-Z0-9]{9}", isin) or not security or security.lower() == "nan":
                continue
            market_value_lakh = numeric(row.get(market_col)) if market_col else None
            records.append({
                "amc": "HDFC Mutual Fund",
                "schemeCode": scheme_code,
                "schemeName": scheme_name,
                "securityName": security,
                "isin": isin,
                "quantity": numeric(row.get(quantity_col)) if quantity_col else None,
                # HDFC reports market value in Rs. lakhs; normalize to rupees.
                "marketValue": market_value_lakh * 100000 if market_value_lakh is not None else None,
                "weightPercent": numeric(row.get(weight_col)) if weight_col else None,
                "asOf": as_of,
                "sourceUrl": url,
                "sourcePage": PAGE,
                "marketValueUnit": "INR",
            })

    deduplicated = {(row["schemeCode"], row["isin"]): row for row in records}
    # Debt-only, gold and overseas schemes may legitimately have no Indian
    # listed-equity ISINs. They are skipped; the overall job fails if all files
    # produce no usable equity holdings.
    return list(deduplicated.values())


def main():
    session = requests.Session()
    session.headers.update(HEADERS)
    try:
        files, as_of = discover(session)
        results = []
        failures = []
        with ThreadPoolExecutor(max_workers=MAX_WORKERS) as executor:
            futures = {executor.submit(parse_workbook, item): item for item in files}
            for future in as_completed(futures):
                item = futures[future]
                try:
                    parsed = future.result()
                    results.extend(parsed)
                    print(f"Parsed {len(parsed)} equity holdings: {item[1]}")
                except Exception as exc:
                    failures.append((item[1], str(exc)))
                    print(f"Workbook skipped: {item[1]}: {exc}", file=sys.stderr)

        # Fail closed if too many scheme workbooks change format or fail to download.
        if not results:
            raise RuntimeError("No HDFC equity holdings were parsed; existing published data preserved.")
        if len(failures) > max(3, int(len(files) * 0.20)):
            raise RuntimeError(f"{len(failures)} of {len(files)} HDFC workbooks failed; refusing partial publication.")

        payload = {
            "schemaVersion": 1,
            "amc": "HDFC Mutual Fund",
            "asOf": as_of,
            "sourcePage": PAGE,
            "fetchedAt": datetime.now(timezone.utc).replace(microsecond=0).isoformat(),
            "recordCount": len(results),
            "schemeCount": len({row["schemeCode"] for row in results}),
            "failedWorkbookCount": len(failures),
            "holdings": results,
        }
        OUT.parent.mkdir(parents=True, exist_ok=True)
        temporary = OUT.with_suffix(".tmp")
        temporary.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        temporary.replace(OUT)
        print(f"Published {len(results)} HDFC equity holdings across {payload['schemeCount']} schemes.")
        print(f"Portfolio date: {as_of}; failed workbooks: {len(failures)}.")
        return 0
    except Exception as exc:
        print(f"HDFC ingestion failed: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
