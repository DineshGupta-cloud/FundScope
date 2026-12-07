#!/usr/bin/env python3
"""Shared public AMC portfolio workbook discovery, download and normalization.

Parallel staging only: never writes frontend/public/data or changes production data.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass
from datetime import date, datetime, timezone
from pathlib import Path

from openpyxl import load_workbook
from typing import Any
from urllib.parse import unquote, urljoin, urlparse

import pandas as pd
import requests
from bs4 import BeautifulSoup

MONTHS = {name.lower(): index for index, name in enumerate(
    ("January", "February", "March", "April", "May", "June",
     "July", "August", "September", "October", "November", "December"), 1)}
ISIN_RE = re.compile(r"^[A-Z]{2}[A-Z0-9]{9}\d$")
def is_valid_isin(value: str) -> bool:
    """Validate the ISO 6166 ISIN check digit using the Luhn algorithm."""
    if not ISIN_RE.fullmatch(value or ""):
        return False
    expanded = "".join(str(ord(char) - 55) if char.isalpha() else char for char in value.upper())
    total = 0
    parity = len(expanded) % 2
    for index, character in enumerate(expanded):
        digit = int(character)
        if index % 2 == parity:
            digit *= 2
        total += digit // 10 + digit % 10
    return total % 10 == 0


USER_AGENT = "FundScopeIndia/0.3 (public portfolio disclosure research)"


@dataclass(frozen=True)
class Source:
    slug: str
    amc: str
    page: str
    scheme_names: dict[str, str]
    market_value_multiplier: float = 1.0
    market_value_header_token: str = "lakhs"
    filename_prefix: str = ""
    per_scheme_files: bool = False


def normalize_label(value: Any) -> str:
    return re.sub(r"[^a-z0-9%]+", " ", str(value).lower()).strip()


def parse_month_key(value: str):
    """Return (year, month, optional day); never invent day 01 for month-only names."""
    value = unquote(value)
    match = re.search(
        r"(January|February|March|April|May|June|July|August|September|October|November|December)"
        r"[_ -]+(?:(\d{1,2})[_ ,.-]+)?(20\d{2})", value, re.I)
    if not match:
        return None
    day = int(match.group(2)) if match.group(2) else None
    return (int(match.group(3)), MONTHS[match.group(1).lower()], day)

def discover_latest_workbooks(session: requests.Session, source: Source):
    response = session.get(source.page, timeout=45)
    response.raise_for_status()
    soup = BeautifulSoup(response.text, "html.parser")
    candidates = []
    for anchor in soup.find_all("a", href=True):
        url = urljoin(source.page, anchor["href"])
        path = urlparse(url).path
        if not path.lower().endswith((".xls", ".xlsx")):
            continue
        filename = Path(path).name
        if source.filename_prefix and not filename.lower().startswith(source.filename_prefix.lower()):
            continue
        if source.per_scheme_files:
            if not path.lower().endswith(".xlsx"):
                continue
            code_match = re.match(r"([A-Z0-9]+)_PPFAS_Monthly_Portfolio_Report_", filename, re.I)
            if not code_match:
                continue
            scheme_code = code_match.group(1).upper()
            if scheme_code not in source.scheme_names:
                continue
        else:
            scheme_code = None
        key = parse_month_key(" ".join((anchor.get_text(" ", strip=True), filename)))
        if key:
            candidates.append((key, url, scheme_code, filename))
    if not candidates:
        raise RuntimeError(f"{source.amc}: no dated Excel portfolio workbook found on official page")
    latest_month = max((item[0][0], item[0][1]) for item in candidates)
    latest = [item for item in candidates if item[0][:2] == latest_month]
    if source.per_scheme_files:
        by_scheme = {item[2]: item for item in latest}
        missing = sorted(set(source.scheme_names) - set(by_scheme))
        if missing:
            raise RuntimeError(
                f"{source.amc}: latest month has {len(by_scheme)}/{len(source.scheme_names)} "
                f"scheme workbooks; missing: {', '.join(missing)}")
        selected = [by_scheme[code] for code in sorted(by_scheme)]
    else:
        selected = [sorted(latest, key=lambda item: item[3])[0]]
    year, month = latest_month
    month_key = f"{year:04d}-{month:02d}"
    return [(item[1], month_key, item[0][2], item[2], item[3]) for item in selected]

def find_column(columns, aliases):
    normalized = [(column, normalize_label(column)) for column in columns]
    for alias in aliases:
        for original, label in normalized:
            if alias in label:
                return original
    return None


def parse_number(value):
    if value is None or pd.isna(value):
        return None
    text = str(value).strip().replace(",", "").replace("%", "").replace("₹", "").replace("$", "").replace("Rs.", "").strip()
    if text in ("", "-", "--", "NA", "N/A"):
        return None
    parsed = pd.to_numeric(text, errors="coerce")
    return None if pd.isna(parsed) else float(parsed)


def resolve_scheme(source: Source, sheet_name: str):
    key = str(sheet_name).strip().upper()
    if key in source.scheme_names:
        return key, source.scheme_names[key]
    for code, name in source.scheme_names.items():
        if key == name.strip().upper():
            return code, name
    raise RuntimeError(
        f"{source.amc}: unmapped worksheet {sheet_name!r}; add a verified scheme mapping"
    )


def extract_reporting_date(book: pd.ExcelFile) -> date:
    """Read the reporting date printed inside the workbook; filename dates are only cross-checks."""
    found = set()
    pattern = re.compile(
        r"(?:monthly\s+)?portfolio\s+statement\s+as\s+on\s+"
        r"([A-Za-z]+\s+\d{1,2},?\s+20\d{2}|\d{1,2}\s+[A-Za-z]+\s+20\d{2})",
        re.I)
    formats = ("%B %d, %Y", "%B %d %Y", "%d %B %Y")
    for sheet in book.sheet_names:
        frame = pd.read_excel(book, sheet_name=sheet, header=None)
        for value in frame.to_numpy().flat:
            if not isinstance(value, str):
                continue
            match = pattern.search(value.strip())
            if not match:
                continue
            parsed = None
            for fmt in formats:
                try:
                    parsed = datetime.strptime(match.group(1).replace(",", ""), fmt.replace(",", "")).date()
                    break
                except ValueError:
                    continue
            if parsed is None:
                raise RuntimeError(f"Could not parse reporting date from workbook text: {value!r}")
            found.add(parsed)
    if len(found) != 1:
        raise RuntimeError(f"Workbook must contain exactly one consistent reporting date; found {sorted(found)}")
    return next(iter(found))


def parse_workbook(path: Path, source: Source, source_url: str,
                   expected_month: str, expected_day: int | None = None):
    book = pd.ExcelFile(path)
    reporting_date = extract_reporting_date(book)
    if reporting_date.strftime("%Y-%m") != expected_month:
        raise RuntimeError(
            f"{source.amc}: filename month {expected_month} does not match workbook reporting date {reporting_date}")
    if expected_day is not None and reporting_date.day != expected_day:
        raise RuntimeError(
            f"{source.amc}: filename day {expected_day} does not match workbook reporting date {reporting_date}")
    records = []
    for sheet in book.sheet_names:
        raw = pd.read_excel(book, sheet_name=sheet, header=None)
        header_row = None
        for index in range(min(len(raw), 100)):
            cells = " ".join(normalize_label(v) for v in raw.iloc[index].tolist())
            if "isin" in cells and any(term in cells for term in
                    ("instrument", "security", "company name", "issuer")):
                header_row = index
                break
        if header_row is None:
            continue
        columns = [
            str(value).strip() if pd.notna(value) else f"unnamed_{i}"
            for i, value in enumerate(raw.iloc[header_row].tolist())
        ]
        frame = raw.iloc[header_row + 1:].copy()
        frame.columns = columns
        isin_col = find_column(columns, ("isin",))
        name_col = find_column(columns, (
            "name of the instrument", "instrument name", "security name",
            "company name", "name of issuer", "issuer name"))
        quantity_col = find_column(columns, ("quantity", "qty", "no of units"))
        value_col = find_column(columns, (
            "market fair value", "market value", "fair value", "market val"))
        weight_col = find_column(columns, (
            "% to net assets", "% of net assets", "percentage to net assets",
            "% to nav", "% of nav", "percentage to nav", "nav %"))
        if not all((isin_col, name_col, quantity_col, value_col, weight_col)):
            raise RuntimeError(
                f"{source.amc}/{sheet}: required columns missing "
                f"(ISIN={bool(isin_col)}, name={bool(name_col)}, quantity={bool(quantity_col)}, "
                f"marketValue={bool(value_col)}, weight={bool(weight_col)})")
        if source.market_value_header_token.lower() not in str(value_col).lower():
            raise RuntimeError(
                f"{source.amc}/{sheet}: market-value unit not verified from header {value_col!r}; "
                f"expected {source.market_value_header_token!r}")
        scheme_code, scheme_name = resolve_scheme(source, sheet)
        weight_index = columns.index(weight_col) + 1
        excel_sheet = load_workbook(path, read_only=True, data_only=True)[sheet]
        weight_scale = None
        for row_index, row in frame.iterrows():
            isin = str(row.get(isin_col, "")).strip().upper()
            security = str(row.get(name_col, "")).strip()
            if not ISIN_RE.fullmatch(isin):
                continue
            if not is_valid_isin(isin):
                raise RuntimeError(f"{source.amc}/{sheet}: ISIN check digit failed for {isin}")
            if not security or security.lower() == "nan":
                raise RuntimeError(f"{source.amc}/{sheet}: valid ISIN {isin} has no security name")
            quantity = parse_number(row.get(quantity_col))
            raw_value = parse_number(row.get(value_col))
            raw_weight = parse_number(row.get(weight_col))
            if quantity is None or raw_value is None or raw_weight is None:
                raise RuntimeError(
                    f"{source.amc}/{sheet}: incomplete financial fields for {isin} "
                    f"(quantity={quantity}, marketValue={raw_value}, weight={raw_weight})")
            if quantity < 0 or raw_value < 0 or raw_weight < 0:
                raise RuntimeError(f"{source.amc}/{sheet}: negative financial field for {isin}")
            weight_cell = excel_sheet.cell(row=int(row_index) + 1, column=weight_index)
            cell_format = str(weight_cell.number_format)
            # Some PPFAS rows are literal text such as "$0.00%"; those are already percent values.
            is_text_percent = isinstance(weight_cell.value, str) and "%" in weight_cell.value
            current_scale = 1.0 if is_text_percent else (100.0 if "%" in cell_format else 1.0)
            if not is_text_percent:
                if weight_scale is None:
                    weight_scale = current_scale
                elif weight_scale != current_scale:
                    raise RuntimeError(f"{source.amc}/{sheet}: inconsistent percentage number formats")
            weight_percent = raw_weight * current_scale
            if weight_percent > 100:
                raise RuntimeError(
                    f"{source.amc}/{sheet}: normalized weight exceeds 100% for {isin}: {weight_percent}")
            records.append({
                "amc": source.amc,
                "schemeCode": scheme_code,
                "schemeName": scheme_name,
                "securityName": security,
                "isin": isin,
                "quantity": quantity,
                "marketValue": raw_value * source.market_value_multiplier,
                "weightPercent": weight_percent,
                "asOf": reporting_date.isoformat(),
                "sourceUrl": source_url,
                "sourcePage": source.page,
                "marketValueUnit": "INR",
                "sourceMarketValueUnit": f"INR_{source.market_value_header_token.upper()}",
            })
    if not records:
        raise RuntimeError(f"{source.amc}: workbook {path.name} yielded no valid ISIN holdings")
    return records, reporting_date.isoformat()

def stage_source(source: Source, root: Path):
    session = requests.Session()
    session.headers.update({
        "User-Agent": USER_AGENT,
        "Accept": "text/html,application/xhtml+xml,application/vnd.ms-excel,"
                  "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet,*/*",
    })
    workbooks = discover_latest_workbooks(session, source)
    all_rows, source_files, reporting_dates = [], [], set()
    month_dir = workbooks[0][1]
    for url, expected_month, expected_day, scheme_code, filename in workbooks:
        response = session.get(url, timeout=120)
        response.raise_for_status()
        archive = root / "raw" / source.slug / month_dir / filename
        archive.parent.mkdir(parents=True, exist_ok=True)
        archive.write_bytes(response.content)
        rows, as_of = parse_workbook(archive, source, url, expected_month, expected_day)
        reporting_dates.add(as_of)
        if scheme_code and {row["schemeCode"] for row in rows} != {scheme_code}:
            raise RuntimeError(f"{source.amc}: workbook {filename} produced unexpected scheme mapping")
        all_rows.extend(rows)
        source_files.append({
            "url": url, "file": str(archive), "schemeCode": scheme_code,
            "asOf": as_of, "sourceMarketValueUnit": rows[0]["sourceMarketValueUnit"],
        })
    if len(reporting_dates) != 1:
        raise RuntimeError(f"{source.amc}: source files have inconsistent reporting dates: {sorted(reporting_dates)}")
    as_of = next(iter(reporting_dates))
    age_days = (date.today() - date.fromisoformat(as_of)).days
    if age_days < 0 or age_days > 120:
        raise RuntimeError(f"{source.amc}: latest discovered workbook is stale or future-dated ({as_of})")
    actual_schemes = {row["schemeCode"] for row in all_rows}
    expected_schemes = set(source.scheme_names)
    if actual_schemes != expected_schemes:
        raise RuntimeError(
            f"{source.amc}: scheme coverage mismatch; expected {sorted(expected_schemes)}, "
            f"found {sorted(actual_schemes)}")
    unique = {}
    for row in all_rows:
        key = (row["schemeCode"], row["isin"])
        if key in unique:
            raise RuntimeError(f"{source.amc}: duplicate holding row for scheme/ISIN {key}")
        unique[key] = row
    rows = list(unique.values())
    if not rows:
        raise RuntimeError(f"{source.amc}: no normalized holdings after combining workbooks")
    payload = {
        "schemaVersion": 1,
        "pipeline": "common-public-portfolio-staging",
        "amc": source.amc,
        "asOf": as_of,
        "sourcePage": source.page,
        "sourceFiles": source_files,
        "fetchedAt": datetime.now(timezone.utc).replace(microsecond=0).isoformat(),
        "recordCount": len(rows),
        "schemeCount": len(actual_schemes),
        "holdings": rows,
    }
    output = root / "normalized" / f"{source.slug}-holdings.json"
    output.parent.mkdir(parents=True, exist_ok=True)
    temporary = output.with_suffix(".tmp")
    temporary.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    temporary.replace(output)
    return output, payload

def main():
    root = Path("data-ingestion/staging")
    sources = [
        Source(
            slug="abakkus-mutual-fund",
            amc="Abakkus Mutual Fund",
            page="https://www.abakkusmf.com/statutory-disclosures.html",
            filename_prefix="Abakkus_MF_",
            market_value_multiplier=100000,
            scheme_names={
                "ABAFC": "Abakkus Flexi Cap Fund",
                "ABALI": "Abakkus Liquid Fund",
                "ABALM": "Abakkus Large & Mid Cap Fund",
                "ABASC": "Abakkus Small Cap Fund",
            },
        ),
        Source(
            slug="ppfas-mutual-fund",
            amc="PPFAS Mutual Fund",
            page="https://amc.ppfas.com/downloads/portfolio-disclosure/",
            market_value_multiplier=100000,
            per_scheme_files=True,
            scheme_names={
                "PPFCF": "Parag Parikh Flexi Cap Fund",
                "PPLF": "Parag Parikh Liquid Fund",
                "PPTSF": "Parag Parikh ELSS Tax Saver Fund",
                "PPCHF": "Parag Parikh Conservative Hybrid Fund",
                "PPAF": "Parag Parikh Arbitrage Fund",
                "PPDAAF": "Parag Parikh Dynamic Asset Allocation Fund",
                "PPLCF": "Parag Parikh Large Cap Fund",
            },
        ),
    ]
    successes, failures = [], []
    for source in sources:
        try:
            output, payload = stage_source(source, root)
            successes.append((source.amc, output, payload))
            print(f"STAGED {source.amc}: {payload['schemeCount']} schemes, "
                  f"{payload['recordCount']} records, as of {payload['asOf']} -> {output}")
        except Exception as error:
            failures.append((source.amc, str(error)))
            print(f"UNAVAILABLE/FAILED {source.amc}: {error}")

    report = {
        "pipeline": "common-public-portfolio-staging",
        "generatedAt": datetime.now(timezone.utc).replace(microsecond=0).isoformat(),
        "successCount": len(successes),
        "failureCount": len(failures),
        "sources": [
            {"amc": amc, "file": str(path), "asOf": payload["asOf"],
             "schemeCount": payload["schemeCount"], "recordCount": payload["recordCount"]}
            for amc, path, payload in successes
        ],
        "failures": [{"amc": amc, "error": error} for amc, error in failures],
    }
    root.mkdir(parents=True, exist_ok=True)
    (root / "validation-report.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Staging summary: {len(successes)} succeeded, {len(failures)} failed.")
    # Exit nonzero unless every configured AMC succeeded.
    return 0 if not failures and successes else 1


if __name__ == "__main__":
    raise SystemExit(main())
