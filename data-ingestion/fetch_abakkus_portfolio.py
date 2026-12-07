#!/usr/bin/env python3
"""Ingest Abakkus monthly portfolio workbook from the official AMC disclosure page."""
import json
import re
import sys
from datetime import date, datetime, timezone
from pathlib import Path
from urllib.parse import unquote, urljoin, urlparse

import pandas as pd
import requests
from bs4 import BeautifulSoup

from isin_utils import is_valid_isin

PARSER_VERSION = "1.0.4"
FALLBACK_URL = "https://www.abakkusmf.com/uploads/Abakkus_MF_October_31_2026_fa2542a31f.xls"
PAGE = "https://www.abakkusmf.com/statutory-disclosures.html"
OUT = Path("frontend/public/data/abakkus-holdings.json")
MONTHS = {m.lower(): i for i, m in enumerate(
    ["January", "February", "March", "April", "May", "June",
     "July", "August", "September", "October", "November", "December"], 1)}
SCHEME_NAMES = {
    "ABAFC": "Abakkus Flexi Cap Fund",
    "ABALI": "Abakkus Liquid Fund",
    "ABALM": "Abakkus Large & Mid Cap Fund",
    "ABASC": "Abakkus Small Cap Fund",
}

def month_key(text):
    text = unquote(text)
    match = re.search(
        r"(January|February|March|April|May|June|July|August|September|October|November|December)"
        r"[_ -]+(?:(\d{1,2})[_ , -]+)?(\d{4})", text, re.I)
    if not match:
        return None
    return (int(match.group(3)), MONTHS[match.group(1).lower()],
            int(match.group(2)) if match.group(2) else 0)

def discover(session):
    response = session.get(PAGE, timeout=45)
    response.raise_for_status()
    soup = BeautifulSoup(response.text, "html.parser")
    candidates = []
    spreadsheet_links = [urljoin(PAGE, a["href"]) for a in soup.find_all("a", href=True)
                        if ".xls" in a["href"].lower()]
    print("Disclosure page bytes:", len(response.content), "spreadsheet links:", len(spreadsheet_links))
    print("Spreadsheet link sample:", spreadsheet_links[:20])
    for anchor in soup.find_all("a", href=True):
        url = urljoin(PAGE, anchor["href"])
        filename = Path(urlparse(url).path).name
        if not filename.lower().endswith((".xls", ".xlsx")):
            continue
        # The consolidated monthly portfolio workbook is named Abakkus_MF_<month>_<day>_<year>.
        if not filename.lower().startswith("abakkus_mf_"):
            continue
        if "scheme_dashboard" in filename.lower() or "overlap" in filename.lower():
            continue
        key = month_key(filename)
        if key:
            candidates.append((key, url))
    if not candidates:
        fallback_key = month_key(FALLBACK_URL)
        fallback_date = date(fallback_key[0], fallback_key[1], fallback_key[2])
        age_days = (date.today() - fallback_date).days
        if age_days < 0 or age_days > 60:
            raise RuntimeError(
                "No dated monthly workbook link was exposed by the AMC page and the verified fallback is stale."
            )
        print("WARNING: AMC page did not expose the current workbook link to GitHub Actions.")
        print("Using the verified official workbook URL as a temporary fallback; age:", age_days, "days.")
        return FALLBACK_URL, fallback_key
    candidates.sort(reverse=True)
    key, url = candidates[0]
    print("Abakkus parser version:", PARSER_VERSION)
    print("Newest Abakkus monthly workbook:", key, url)
    return url, key

def norm(value):
    return re.sub(r"[^a-z0-9%]+", " ", str(value).lower()).strip()

def find_col(columns, keys):
    return next((column for column in columns
                 if any(key in norm(column) for key in keys)), None)

def parse_workbook(path, source_url, as_of):
    workbook = pd.ExcelFile(path)
    records = []
    for sheet_name in workbook.sheet_names:
        raw = pd.read_excel(workbook, sheet_name=sheet_name, header=None)
        header_row = None
        for row_index in range(min(len(raw), 60)):
            cells = " ".join(norm(value) for value in raw.iloc[row_index].tolist())
            if "isin" in cells and ("name of the instrument" in cells or "instrument name" in cells):
                header_row = row_index
                break
        if header_row is None:
            continue

        columns = [
            str(value).strip() if pd.notna(value) else f"col_{index}"
            for index, value in enumerate(raw.iloc[header_row].tolist())
        ]
        frame = raw.iloc[header_row + 1:].copy()
        frame.columns = columns
        isin_col = find_col(columns, ("isin",))
        name_col = find_col(columns, ("name of the instrument", "instrument name", "security name"))
        quantity_col = find_col(columns, ("quantity", "qty"))
        value_col = find_col(columns, ("market fair value", "market value"))
        weight_col = find_col(columns, ("% to net assets", "% of net assets", "percentage to net assets"))
        if not isin_col or not name_col:
            raise RuntimeError(f"Required ISIN/security columns missing in Abakkus worksheet {sheet_name!r}")
        if not quantity_col or not value_col or not weight_col:
            raise RuntimeError(f"Required financial columns missing in Abakkus worksheet {sheet_name!r}")
        if "lakhs" not in str(value_col).lower():
            raise RuntimeError(f"Market-value unit not verified from header {value_col!r}")

        scheme_code = str(sheet_name).strip().upper()
        scheme_name = SCHEME_NAMES.get(scheme_code)
        if not scheme_name:
            raise RuntimeError(
                f"Unmapped Abakkus scheme worksheet {sheet_name!r}; update SCHEME_NAMES before publishing."
            )

        for _, row in frame.iterrows():
            isin = str(row.get(isin_col, "")).strip().upper()
            security = str(row.get(name_col, "")).strip()
            if not re.fullmatch(r"[A-Z]{2}[A-Z0-9]{9}\d", isin):
                continue
            if not is_valid_isin(isin):
                raise RuntimeError(f"Invalid ISIN check digit in {sheet_name}: {isin}")
            if not security or security.lower() == "nan":
                raise RuntimeError(f"Missing security name for valid ISIN {isin} in {sheet_name}")

            def number(column):
                if not column or pd.isna(row.get(column)):
                    return None
                value = pd.to_numeric(
                    str(row.get(column)).replace(",", "").replace("%", "").strip(),
                    errors="coerce")
                return None if pd.isna(value) else float(value)

            quantity = number(quantity_col)
            value_lakhs = number(value_col)
            weight_percent = number(weight_col)
            if quantity is None or value_lakhs is None or weight_percent is None:
                raise RuntimeError(f"Incomplete financial fields for {isin} in {sheet_name}")
            if quantity < 0 or value_lakhs < 0 or weight_percent < 0 or weight_percent > 100:
                raise RuntimeError(f"Invalid financial values for {isin} in {sheet_name}")
            records.append({
                "amc": "Abakkus Mutual Fund",
                "schemeCode": scheme_code,
                "schemeName": scheme_name,
                "securityName": security,
                "isin": isin,
                "quantity": quantity,
                # Source workbook reports market/fair value in INR lakhs.
                "marketValue": value_lakhs * 100000,
                "weightPercent": weight_percent,
                "asOf": as_of,
                "sourceUrl": source_url,
                "sourcePage": PAGE,
                "marketValueUnit": "INR",
                "sourceMarketValueUnit": "INR_LAKHS",
            })

    if not records:
        raise RuntimeError("No usable holdings parsed; workbook layout may have changed. Existing data preserved.")
    unique = {}
    for row in records:
        key = (row["schemeCode"], row["isin"])
        if key in unique:
            raise RuntimeError(f"Duplicate Abakkus scheme/ISIN row: {key}")
        unique[key] = row
    actual_schemes = {row["schemeCode"] for row in unique.values()}
    if actual_schemes != set(SCHEME_NAMES):
        raise RuntimeError(
            f"Incomplete Abakkus scheme coverage; expected {sorted(SCHEME_NAMES)}, "
            f"found {sorted(actual_schemes)}"
        )
    return list(unique.values())

def main():
    session = requests.Session()
    session.headers.update({
        "User-Agent": "Mozilla/5.0 (compatible; FundScopeIndia/0.1; public research ingestion)",
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    })
    try:
        url, key = discover(session)
        as_of = date(key[0], key[1], key[2] or 1).isoformat()
        if key[0] < 2025:
            raise RuntimeError(f"Refusing stale portfolio disclosure dated {as_of}.")
        response = session.get(url, timeout=90)
        response.raise_for_status()
        suffix = ".xlsx" if urlparse(url).path.lower().endswith(".xlsx") else ".xls"
        source_path = Path("abakkus-source" + suffix)
        source_path.write_bytes(response.content)
        rows = parse_workbook(source_path, url, as_of)
        payload = {
            "schemaVersion": 2,
            "amc": "Abakkus Mutual Fund",
            "asOf": as_of,
            "sourcePage": PAGE,
            "sourceFile": url,
            "fetchedAt": datetime.now(timezone.utc).replace(microsecond=0).isoformat(),
            "recordCount": len(rows),
            "schemeCount": len({row["schemeCode"] for row in rows}),
            "holdings": rows,
        }
        OUT.parent.mkdir(parents=True, exist_ok=True)
        temporary = OUT.with_suffix(".tmp")
        temporary.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        temporary.replace(OUT)
        print(f"Published {len(rows)} records across {payload['schemeCount']} schemes to {OUT}")
        print("As of:", as_of)
        return 0
    except Exception as error:
        print("Abakkus ingestion failed:", error, file=sys.stderr)
        return 1

if __name__ == "__main__":
    raise SystemExit(main())
