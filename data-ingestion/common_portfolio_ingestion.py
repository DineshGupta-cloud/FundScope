#!/usr/bin/env python3
"""Shared public AMC portfolio workbook discovery, download and normalization.

This is a staging pipeline: it never writes frontend/public/data or changes
existing production ingestion outputs.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any
from urllib.parse import unquote, urljoin, urlparse

import pandas as pd
import requests
from bs4 import BeautifulSoup

MONTHS = {name.lower(): index for index, name in enumerate(
    ("January", "February", "March", "April", "May", "June",
     "July", "August", "September", "October", "November", "December"), 1)}
ISIN_RE = re.compile(r"^[A-Z]{2}[A-Z0-9]{9}\d$")
USER_AGENT = "FundScopeIndia/0.2 (public portfolio disclosure research)"


@dataclass(frozen=True)
class Source:
    slug: str
    amc: str
    page: str
    # Official worksheet/scheme-code to verified display-name mapping.
    scheme_names: dict[str, str]
    # Explicit source-specific unit conversion. INR lakh -> INR = 100000.
    market_value_multiplier: float = 1.0
    # Optional filename hint to distinguish consolidated monthly workbooks.
    filename_prefix: str = ""


def normalize_label(value: Any) -> str:
    return re.sub(r"[^a-z0-9%]+", " ", str(value).lower()).strip()


def parse_month_key(value: str):
    value = unquote(value)
    match = re.search(
        r"(January|February|March|April|May|June|July|August|September|October|November|December)"
        r"[_ -]+(?:(\d{1,2})[_ , -]+)?(20\d{2})", value, re.I)
    if not match:
        return None
    return (int(match.group(3)), MONTHS[match.group(1).lower()],
            int(match.group(2) or 1))


def discover_latest_workbook(session: requests.Session, source: Source):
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
        key = parse_month_key(" ".join((anchor.get_text(" ", strip=True), filename)))
        if key:
            candidates.append((key, url))
    if not candidates:
        raise RuntimeError(f"{source.amc}: no dated Excel portfolio workbook found on official page")
    candidates.sort(reverse=True)
    key, url = candidates[0]
    as_of = date(*key).isoformat()
    if date.today().toordinal() - date.fromisoformat(as_of).toordinal() > 120:
        raise RuntimeError(f"{source.amc}: latest discovered workbook is stale ({as_of})")
    return url, as_of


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
    text = str(value).strip().replace(",", "").replace("%", "")
    if text in ("", "-", "--", "NA", "N/A"):
        return None
    parsed = pd.to_numeric(text, errors="coerce")
    return None if pd.isna(parsed) else float(parsed)


def resolve_scheme(source: Source, sheet_name: str):
    key = str(sheet_name).strip().upper()
    if key in source.scheme_names:
        return key, source.scheme_names[key]
    # Also allow a workbook tab named exactly as a verified display name.
    for code, name in source.scheme_names.items():
        if key == name.strip().upper():
            return code, name
    raise RuntimeError(
        f"{source.amc}: unmapped worksheet {sheet_name!r}; add a verified scheme mapping before staging"
    )


def parse_workbook(path: Path, source: Source, source_url: str, as_of: str):
    book = pd.ExcelFile(path)
    records = []
    for sheet in book.sheet_names:
        raw = pd.read_excel(book, sheet_name=sheet, header=None)
        header_row = None
        for index in range(min(len(raw), 100)):
            cells = " ".join(normalize_label(v) for v in raw.iloc[index].tolist())
            has_isin = "isin" in cells
            has_security = any(term in cells for term in
                               ("instrument", "security", "company name", "issuer"))
            if has_isin and has_security:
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
        if not isin_col or not name_col:
            continue

        scheme_code, scheme_name = resolve_scheme(source, sheet)
        for _, row in frame.iterrows():
            isin = str(row.get(isin_col, "")).strip().upper()
            security = str(row.get(name_col, "")).strip()
            if not ISIN_RE.fullmatch(isin) or not security or security.lower() == "nan":
                continue
            raw_value = parse_number(row.get(value_col)) if value_col else None
            records.append({
                "amc": source.amc,
                "schemeCode": scheme_code,
                "schemeName": scheme_name,
                "securityName": security,
                "isin": isin,
                "quantity": parse_number(row.get(quantity_col)) if quantity_col else None,
                "marketValue": raw_value * source.market_value_multiplier if raw_value is not None else None,
                "weightPercent": parse_number(row.get(weight_col)) if weight_col else None,
                "asOf": as_of,
                "sourceUrl": source_url,
                "sourcePage": source.page,
                "marketValueUnit": "INR",
            })

    unique = {}
    for record in records:
        unique[(record["schemeCode"], record["isin"])] = record
    if not unique:
        raise RuntimeError(f"{source.amc}: workbook parsed but yielded no valid ISIN holdings")
    return list(unique.values())


def stage_source(source: Source, root: Path):
    session = requests.Session()
    session.headers.update({
        "User-Agent": USER_AGENT,
        "Accept": "text/html,application/xhtml+xml,application/vnd.ms-excel,"
                  "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet,*/*",
    })
    url, as_of = discover_latest_workbook(session, source)
    response = session.get(url, timeout=120)
    response.raise_for_status()
    suffix = ".xlsx" if urlparse(url).path.lower().endswith(".xlsx") else ".xls"

    archive = root / "raw" / source.slug / f"{as_of[:7]}{suffix}"
    archive.parent.mkdir(parents=True, exist_ok=True)
    archive.write_bytes(response.content)

    rows = parse_workbook(archive, source, url, as_of)
    payload = {
        "schemaVersion": 1,
        "pipeline": "common-public-portfolio-staging",
        "amc": source.amc,
        "asOf": as_of,
        "sourcePage": source.page,
        "sourceFile": url,
        "fetchedAt": datetime.now(timezone.utc).replace(microsecond=0).isoformat(),
        "recordCount": len(rows),
        "schemeCount": len({row["schemeCode"] for row in rows}),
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
            market_value_multiplier=1,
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
    # Staging is useful even when one AMC is unavailable; do not touch production.
    print(f"Staging summary: {len(successes)} succeeded, {len(failures)} failed.")
    return 0 if successes else 1


if __name__ == "__main__":
    raise SystemExit(main())
