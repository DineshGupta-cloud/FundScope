#!/usr/bin/env python3
"""Fetch and validate Nippon India Mutual Fund's official monthly portfolio workbook."""
from __future__ import annotations

import json
import re
import sys
from datetime import date, datetime, timezone
from pathlib import Path
from urllib.parse import urljoin, urlparse

import requests
from bs4 import BeautifulSoup
from openpyxl import load_workbook

from isin_utils import is_valid_isin

AMC = "Nippon India Mutual Fund"
PAGE = "https://mf.nipponindiaim.com/investor-service/downloads/factsheet-portfolio-and-other-disclosures"
OUTPUT = Path("data-ingestion/staging/normalized/nippon-india-mutual-fund-holdings.json")
REPORT = Path("data-ingestion/staging/validation-report.json")
RAW_ROOT = Path("data-ingestion/staging/raw/nippon-india-mutual-fund")
NON_ISIN_SCHEMES = {"GB", "LB", "SI", "LD"}
USER_AGENT = "FundScopeIndia/0.4 (public mutual-fund portfolio disclosure research)"
MONTHS = {name[:3].lower(): index for index, name in enumerate(
    ("January", "February", "March", "April", "May", "June",
     "July", "August", "September", "October", "November", "December"), 1)}


def parse_filename_date(filename: str) -> date | None:
    match = re.search(
        r"NIMF-MONTHLY-PORTFOLIO-(\d{1,2})-([A-Za-z]{3})-(\d{2,4})\.xls$",
        filename, re.I
    )
    if not match:
        return None
    year = int(match.group(3))
    if year < 100:
        year += 2000
    return date(year, MONTHS[match.group(2).lower()], int(match.group(1)))


def discover_workbook(session: requests.Session) -> tuple[str, date]:
    response = session.get(PAGE, timeout=60)
    response.raise_for_status()
    soup = BeautifulSoup(response.text, "html.parser")
    candidates = []
    for anchor in soup.find_all("a", href=True):
        url = urljoin(PAGE, anchor["href"])
        filename = Path(urlparse(url).path).name
        if not filename.lower().startswith("nimf-monthly-portfolio-") or not filename.lower().endswith(".xls"):
            continue
        reporting_date = parse_filename_date(filename)
        if reporting_date:
            candidates.append((reporting_date, url))
    if not candidates:
        raise RuntimeError("No dated Nippon monthly portfolio workbook found on the official disclosure page.")
    reporting_date, url = max(candidates, key=lambda item: item[0])
    age_days = (date.today() - reporting_date).days
    if age_days < 0 or age_days > 120:
        raise RuntimeError(f"Latest Nippon portfolio workbook is stale or future-dated: {reporting_date}")
    print(f"Official Nippon monthly workbook: {reporting_date.isoformat()} {url}")
    return url, reporting_date


def parse_number(value):
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return float(value)
    text = str(value).strip().replace(",", "").replace("%", "").replace("₹", "").replace("$", "")
    text = text.replace("Rs.", "").strip()
    if text in ("", "-", "--", "NA", "N/A"):
        return None
    try:
        return float(text)
    except ValueError:
        return None


def normalize_label(value) -> str:
    return re.sub(r"[^a-z0-9%]+", " ", str(value or "").lower()).strip()


def find_column(headers, aliases):
    normalized = [(index, normalize_label(value)) for index, value in enumerate(headers)]
    for alias in aliases:
        for index, label in normalized:
            if alias in label:
                return index
    return None


def extract_reporting_date(workbook) -> date:
    found = set()
    pattern = re.compile(
        r"monthly\s+portfolio\s+statement\s+as\s+on\s+"
        r"([A-Za-z]+\s+\d{1,2},?\s*\d{4})", re.I
    )
    for sheet in workbook.worksheets:
        for row in sheet.iter_rows(min_row=1, max_row=min(sheet.max_row, 6), values_only=True):
            for value in row:
                if not isinstance(value, str):
                    continue
                match = pattern.search(value.strip())
                if match:
                    date_text = re.sub(r",\s*", ",", match.group(1))
                    parsed = None
                    for fmt in ("%B %d,%Y", "%B %d, %Y", "%B %d %Y"):
                        try:
                            parsed = datetime.strptime(date_text, fmt).date()
                            break
                        except ValueError:
                            continue
                    if parsed is None:
                        raise RuntimeError(f"Cannot parse Nippon workbook reporting date: {value!r}")
                    found.add(parsed)
    if len(found) != 1:
        raise RuntimeError(f"Nippon workbook must contain one consistent reporting date; found {sorted(found)}")
    return next(iter(found))


def load_scheme_catalog(workbook, minimum_schemes: int = 100) -> dict[str, str]:
    if "Index" not in workbook.sheetnames:
        raise RuntimeError("Nippon workbook is missing its Index worksheet.")
    index = workbook["Index"]
    catalogue = {}
    for row in index.iter_rows(min_row=2, values_only=True):
        if not row or not row[0] or not row[1]:
            continue
        code = str(row[0]).strip().upper()
        raw_name = str(row[1]).strip()
        name = raw_name.splitlines()[0].split(" (", 1)[0].strip()
        if not code or not name or code in catalogue:
            raise RuntimeError(f"Invalid or duplicate Nippon scheme catalogue entry: {code!r}/{name!r}")
        catalogue[code] = name
    sheet_codes = set(workbook.sheetnames) - {"Index"}
    if len(catalogue) < minimum_schemes or set(catalogue) != sheet_codes:
        missing = sorted(sheet_codes - set(catalogue))
        extra = sorted(set(catalogue) - sheet_codes)
        raise RuntimeError(
            f"Nippon scheme catalogue mismatch: {len(catalogue)} entries, "
            f"{len(sheet_codes)} worksheets; missing={missing}, extra={extra}"
        )
    if not NON_ISIN_SCHEMES.issubset(catalogue):
        raise RuntimeError("Known non-ISIN Nippon ETF scheme codes are missing from the Index catalogue.")
    return catalogue


def is_portfolio_header(sheet, row_index: int) -> bool:
    labels = {normalize_label(value) for value in next(
        sheet.iter_rows(min_row=row_index, max_row=row_index, values_only=True)
    ) if value is not None}
    return (
        "isin" in labels
        and "name of the instrument" in labels
        and any("market fair value" in label or "market value" in label for label in labels)
        and any("% to nav" in label for label in labels)
    )


def segregated_scheme_name(sheet, header_row: int) -> str | None:
    for row_index in range(header_row - 1, max(0, header_row - 7), -1):
        for row in sheet.iter_rows(min_row=row_index, max_row=row_index, values_only=True):
            for value in row:
                if isinstance(value, str) and "segregated portfolio" in value.lower():
                    return value.strip()
    return None


def parse_workbook(path: Path, source_url: str, expected_date: date, minimum_schemes: int = 100) -> dict:
    workbook = load_workbook(path, read_only=False, data_only=True)
    as_of = extract_reporting_date(workbook)
    if as_of != expected_date:
        raise RuntimeError(
            f"Nippon filename date {expected_date.isoformat()} does not match workbook date {as_of.isoformat()}"
        )
    catalogue = load_scheme_catalog(workbook, minimum_schemes)
    records = []
    actual_schemes = set()
    seen = set()
    segregated_count = 0

    for base_code, base_name in list(catalogue.items()):
        sheet = workbook[base_code]
        header_rows = [
            row_index for row_index in range(1, sheet.max_row + 1)
            if is_portfolio_header(sheet, row_index)
        ]
        if not header_rows:
            raise RuntimeError(f"Nippon/{base_code}: portfolio table header not found.")

        for table_index, header_row in enumerate(header_rows):
            if table_index == 0:
                scheme_code, scheme_name = base_code, base_name
            else:
                scheme_name = segregated_scheme_name(sheet, header_row)
                if not scheme_name:
                    raise RuntimeError(
                        f"Nippon/{base_code}: additional portfolio table has no segregated-scheme title."
                    )
                scheme_code = f"{base_code}-SEG2"
                if scheme_code in catalogue:
                    raise RuntimeError(f"Nippon/{base_code}: duplicate segregated scheme code {scheme_code}.")
                catalogue[scheme_code] = scheme_name
                segregated_count += 1

            headers = [sheet.cell(header_row, col).value for col in range(1, sheet.max_column + 1)]
            isin_col = find_column(headers, ("isin",))
            name_col = find_column(headers, ("name of the instrument", "instrument name", "security name"))
            industry_col = find_column(headers, ("industry rating", "industry"))
            quantity_col = find_column(headers, ("quantity", "qty"))
            value_col = find_column(headers, ("market fair value", "market value", "fair value"))
            weight_col = find_column(headers, ("% to nav", "% to net assets", "% of net assets"))
            if None in (isin_col, name_col, quantity_col, value_col, weight_col):
                raise RuntimeError(f"Nippon/{scheme_code}: required holdings columns are missing.")
            value_header = str(headers[value_col]).lower()
            if "lacs" not in value_header and "lakhs" not in value_header:
                raise RuntimeError(f"Nippon/{scheme_code}: market-value unit not verified in {headers[value_col]!r}")

            next_header = next((row for row in header_rows if row > header_row), sheet.max_row + 1)
            asset_class = "UNKNOWN"
            listing_status = "UNKNOWN"
            sheet_rows = 0
            for row_index in range(header_row + 1, next_header):
                values = [sheet.cell(row_index, col).value for col in range(1, sheet.max_column + 1)]
                labels = {normalize_label(value) for value in values if isinstance(value, str)}
                if {"isin code", "security name", "yield to call"}.issubset(labels):
                    break

                raw_isin = sheet.cell(row_index, isin_col + 1).value
                isin = raw_isin.strip().upper() if isinstance(raw_isin, str) else ""
                if re.fullmatch(r"[A-Z]{2}[A-Z0-9]{9}[0-9]", isin):
                    if not is_valid_isin(isin):
                        raise RuntimeError(f"Nippon/{scheme_code}: invalid ISIN check digit {isin} at row {row_index}")

                    security = sheet.cell(row_index, name_col + 1).value
                    if not isinstance(security, str) or not security.strip():
                        raise RuntimeError(f"Nippon/{scheme_code}: valid ISIN {isin} has no security name.")
                    quantity = parse_number(sheet.cell(row_index, quantity_col + 1).value)
                    market_value_lakhs = parse_number(sheet.cell(row_index, value_col + 1).value)
                    weight_cell = sheet.cell(row_index, weight_col + 1)
                    raw_weight = parse_number(weight_cell.value)
                    if quantity is None or market_value_lakhs is None or raw_weight is None:
                        raise RuntimeError(f"Nippon/{scheme_code}: incomplete financial fields for {isin}.")
                    if quantity < 0 or market_value_lakhs < 0 or raw_weight < 0:
                        raise RuntimeError(f"Nippon/{scheme_code}: negative financial field for {isin}.")
                    text_percent = isinstance(weight_cell.value, str) and "%" in weight_cell.value
                    scale = 1.0 if text_percent else (100.0 if "%" in str(weight_cell.number_format) else 1.0)
                    weight_percent = raw_weight * scale
                    if weight_percent > 100:
                        raise RuntimeError(f"Nippon/{scheme_code}: weight exceeds 100% for {isin}: {weight_percent}")
                    key = (scheme_code, isin)
                    if key in seen:
                        raise RuntimeError(f"Nippon/{scheme_code}: duplicate scheme/ISIN {key}.")
                    seen.add(key)

                    industry_rating = str(sheet.cell(row_index, industry_col + 1).value or "").strip() if industry_col is not None else ""
                    if asset_class == "UNKNOWN":
                        rating_prefixes = ("CRISIL", "ICRA", "CARE", "FITCH", "IND", "SOVEREIGN")
                        asset_class = "DEBT" if industry_rating.upper().startswith(rating_prefixes) else "EQUITY"
                    if asset_class == "EQUITY" and listing_status == "UNKNOWN":
                        listing_status = "LISTED"
                else:
                    joined = " ".join(labels)
                    if "equity equity related" in joined:
                        asset_class, listing_status = "EQUITY", "UNKNOWN"
                        continue
                    if "debt instruments" in joined:
                        asset_class, listing_status = "DEBT", "UNKNOWN"
                        continue
                    if "money market instruments" in joined or "triparty repo" in joined:
                        asset_class, listing_status = "MONEY_MARKET", "UNKNOWN"
                        continue
                    if "exchange traded funds" in joined:
                        asset_class, listing_status = "FUND_UNITS", "UNKNOWN"
                        continue
                    if "gold" in joined or "silver" in joined:
                        asset_class, listing_status = "COMMODITY", "UNKNOWN"
                        continue
                    if "others" in joined:
                        asset_class, listing_status = "OTHER", "UNKNOWN"
                        continue
                    if "privately placed unlisted" in joined:
                        listing_status = "UNLISTED"
                        continue
                    if "listed awaiting listing" in joined:
                        listing_status = "LISTED"
                        continue
                    if any(term in joined for term in ("subtotal", "grand total", "net current assets")):
                        continue
                    continue

                records.append({
                    "amc": AMC,
                    "schemeCode": scheme_code,
                    "schemeName": scheme_name,
                    "securityName": security.strip(),
                    "isin": isin,
                    "quantity": quantity,
                    "marketValue": market_value_lakhs * 100000,
                    "weightPercent": weight_percent,
                    "asOf": as_of.isoformat(),
                    "sourceUrl": source_url,
                    "sourcePage": PAGE,
                    "marketValueUnit": "INR",
                    "sourceMarketValueUnit": "INR_LAKHS",
                    "assetClass": asset_class,
                    "listedStatus": listing_status,
                    "industryOrRating": industry_rating,
                })
                sheet_rows += 1
                actual_schemes.add(scheme_code)

            if table_index == 0 and base_code in NON_ISIN_SCHEMES:
                if sheet_rows:
                    raise RuntimeError(
                        f"Nippon/{base_code}: expected a non-ISIN commodity/cash ETF, but ISIN holdings were found."
                    )
            elif sheet_rows == 0:
                raise RuntimeError(f"Nippon/{scheme_code}: no valid ISIN holdings found in this portfolio table.")

    expected_schemes = set(catalogue) - NON_ISIN_SCHEMES
    if actual_schemes != expected_schemes:
        raise RuntimeError(
            f"Nippon scheme-level ISIN coverage mismatch: expected {len(expected_schemes)}, "
            f"found {len(actual_schemes)}; missing={sorted(expected_schemes - actual_schemes)}, "
            f"extra={sorted(actual_schemes - expected_schemes)}"
        )
    if not records:
        raise RuntimeError("Nippon workbook yielded no valid ISIN holdings.")

    return {
        "schemaVersion": 1,
        "pipeline": "common-public-portfolio-staging",
        "amc": AMC,
        "asOf": as_of.isoformat(),
        "sourcePage": PAGE,
        "sourceFile": source_url,
        "sourceFiles": [{
            "url": source_url, "file": str(path), "schemeCode": None,
            "asOf": as_of.isoformat(), "sourceMarketValueUnit": "INR_LAKHS",
        }],
        "fetchedAt": datetime.now(timezone.utc).replace(microsecond=0).isoformat(),
        "recordCount": len(records),
        "schemeCount": len(actual_schemes),
        "disclosedSchemeCount": len(catalogue),
        "schemeCatalogue": [{"code": code, "name": name} for code, name in sorted(catalogue.items())],
        "nonIsinSchemeCodes": sorted(NON_ISIN_SCHEMES),
        "holdings": records,
    }


def update_validation_report(payload=None, error=None):
    REPORT.parent.mkdir(parents=True, exist_ok=True)
    report = json.loads(REPORT.read_text(encoding="utf-8")) if REPORT.exists() else {
        "pipeline": "common-public-portfolio-staging", "sources": [], "failures": []
    }
    report.setdefault("sources", [])
    report.setdefault("failures", [])
    report["sources"] = [row for row in report["sources"] if row.get("amc") != AMC]
    report["failures"] = [row for row in report["failures"] if row.get("amc") != AMC]
    if payload is not None:
        report["sources"].append({
            "amc": AMC, "file": str(OUTPUT), "asOf": payload["asOf"],
            "schemeCount": payload["schemeCount"],
            "disclosedSchemeCount": payload["disclosedSchemeCount"],
            "recordCount": payload["recordCount"],
        })
    else:
        report["failures"].append({"amc": AMC, "error": str(error)})
    report["successCount"] = len(report["sources"])
    report["failureCount"] = len(report["failures"])
    report["generatedAt"] = datetime.now(timezone.utc).replace(microsecond=0).isoformat()
    REPORT.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")


def main() -> int:
    session = requests.Session()
    session.headers.update({
        "User-Agent": USER_AGENT,
        "Accept": "text/html,application/xhtml+xml,application/vnd.openxmlformats-officedocument.spreadsheetml.sheet,*/*",
    })
    try:
        url, expected_date = discover_workbook(session)
        response = session.get(url, timeout=120)
        response.raise_for_status()
        if not response.content.startswith(b"PK"):
            raise RuntimeError("Official Nippon .xls URL did not return the verified OOXML workbook format.")
        archive = RAW_ROOT / expected_date.strftime("%Y-%m") / (Path(urlparse(url).path).stem + ".xlsx")
        archive.parent.mkdir(parents=True, exist_ok=True)
        archive.write_bytes(response.content)
        payload = parse_workbook(archive, url, expected_date)
        OUTPUT.parent.mkdir(parents=True, exist_ok=True)
        temporary = OUTPUT.with_suffix(".tmp")
        temporary.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        temporary.replace(OUTPUT)
        update_validation_report(payload=payload)
        print(
            f"STAGED {AMC}: {payload['schemeCount']} schemes with ISIN holdings "
            f"({payload['disclosedSchemeCount']} disclosed), {payload['recordCount']} records, "
            f"as of {payload['asOf']} -> {OUTPUT}"
        )
        return 0
    except Exception as error:
        update_validation_report(error=error)
        print(f"Nippon portfolio ingestion failed: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
