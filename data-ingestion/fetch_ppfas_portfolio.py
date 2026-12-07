#!/usr/bin/env python3
"""PPFAS monthly portfolio ingestion from the official AMC disclosure page."""
import json
import re
import sys
from datetime import date, datetime
from pathlib import Path
from urllib.parse import urljoin, urlparse, unquote

import pandas as pd
import requests
from bs4 import BeautifulSoup

PAGE = "https://amc.ppfas.com/downloads/portfolio-disclosure/"
OUT = Path("frontend/public/data/ppfas-holdings.json")
MONTHS = {m.lower(): i for i, m in enumerate(
    ["January", "February", "March", "April", "May", "June", "July",
     "August", "September", "October", "November", "December"], 1)}
SCHEME_NAMES = {
    "PPFCF": "Parag Parikh Flexi Cap Fund",
    "PPLF": "Parag Parikh Liquid Fund",
    "PPTSF": "Parag Parikh ELSS Tax Saver Fund",
    "PPCHF": "Parag Parikh Conservative Hybrid Fund",
    "PPAF": "Parag Parikh Arbitrage Fund",
    "PPDAAF": "Parag Parikh Dynamic Asset Allocation Fund",
    "PPLCF": "Parag Parikh Large Cap Fund",
}

def month_key(text):
    text = unquote(text)
    # Current naming: ..._October_31_2026.xls; legacy: ...august-2021.xls
    m = re.search(
        r"(January|February|March|April|May|June|July|August|September|October|November|December)"
        r"[_ -]+(?:(\d{1,2})[_ , -]+)?(\d{4})", text, re.I)
    if not m:
        return None
    month = MONTHS[m.group(1).lower()]
    day = int(m.group(2)) if m.group(2) else 0
    year = int(m.group(3))
    return (year, month, day)

def discover(session):
    response = session.get(PAGE, timeout=45)
    response.raise_for_status()
    soup = BeautifulSoup(response.text, "html.parser")
    links = []
    for a in soup.find_all("a", href=True):
        url = urljoin(PAGE, a["href"])
        path = urlparse(url).path.lower()
        if not re.search(r"\.xlsx?$", path):
            continue
        key = month_key(" ".join([a.get_text(" ", strip=True), url]))
        if key:
            filename = Path(urlparse(url).path).name
            # Prefer the consolidated workbook over an individual scheme workbook
            # when both are published for the same month.
            consolidated = "ppfas_monthly_portfolio_report" in filename.lower() and not re.match(
                r"PP(?:FCF|LF|TSF|CHF|AF|DAAF|LCF)_", filename, re.I)
            links.append((key, 1 if consolidated else 0, url))
    if not links:
        raise RuntimeError("No dated Excel links found on official PPFAS disclosure page.")
    links.sort(reverse=True)
    selected = links[0]
    print("Newest disclosure:", selected[0], "consolidated:", bool(selected[1]))
    return selected[2], selected[0]

def norm(v):
    return re.sub(r"[^a-z0-9%]+", " ", str(v).lower()).strip()

def find_col(cols, keys):
    return next((c for c in cols if any(k in norm(c) for k in keys)), None)

def parse(path, source, asof):
    book = pd.ExcelFile(path)
    rows = []
    for sheet in book.sheet_names:
        raw = pd.read_excel(book, sheet_name=sheet, header=None)
        header = None
        for i in range(min(len(raw), 60)):
            vals = " ".join(norm(v) for v in raw.iloc[i].tolist())
            if "isin" in vals and any(k in vals for k in ("security", "instrument", "company", "name")):
                header = i
                break
        if header is None:
            continue
        frame = raw.iloc[header + 1:].copy()
        frame.columns = [
            str(v).strip() if pd.notna(v) else "col_" + str(i)
            for i, v in enumerate(raw.iloc[header].tolist())
        ]
        cols = list(frame.columns)
        isin = find_col(cols, ("isin",))
        name = find_col(cols, ("security name", "instrument name", "name of instrument", "company name", "name"))
        qty = find_col(cols, ("quantity", "qty"))
        value = find_col(cols, ("market value", "marketvalue", "market val"))
        weight = find_col(cols, ("% to nav", "% of nav", "percentage to nav", "nav %"))
        if not isin or not name:
            continue
        scheme_code = str(sheet).strip().upper()
        scheme_name = SCHEME_NAMES.get(scheme_code)
        if not scheme_name:
            raise RuntimeError(
                f"Unmapped PPFAS scheme worksheet {sheet!r}; update SCHEME_NAMES before publishing."
            )
        for _, r in frame.iterrows():
            code = str(r.get(isin, "")).strip().upper()
            security = str(r.get(name, "")).strip()
            if not re.fullmatch(r"[A-Z]{2}[A-Z0-9]{9}\d", code) or not security or security.lower() == "nan":
                continue
            def num(c):
                if not c or pd.isna(r.get(c)):
                    return None
                n = pd.to_numeric(str(r.get(c)).replace(",", "").replace("%", ""), errors="coerce")
                return None if pd.isna(n) else float(n)
            rows.append({
                "amc": "PPFAS Mutual Fund",
                "schemeCode": scheme_code,
                "schemeName": scheme_name,
                "securityName": security,
                "isin": code,
                "quantity": num(qty),
                "marketValue": num(value),
                "weightPercent": num(weight),
                "asOf": asof,
                "sourceUrl": source,
                "sourcePage": PAGE,
            })
    unique = {(x["schemeCode"], x["isin"]): x for x in rows}
    if not unique:
        raise RuntimeError("No holding rows parsed; workbook layout may have changed. Existing data preserved.")
    return list(unique.values())

def main():
    s = requests.Session()
    s.headers["User-Agent"] = "FundScopeIndia/0.1 public research ingestion"
    try:
        url, key = discover(s)
        asof = date(key[0], key[1], key[2] or 1).isoformat()
        r = s.get(url, timeout=90)
        r.raise_for_status()
        suffix = ".xlsx" if urlparse(url).path.lower().endswith(".xlsx") else ".xls"
        temp = Path("ppfas-source" + suffix)
        temp.write_bytes(r.content)
        rows = parse(temp, url, asof)
        if key[0] < 2025:
            raise RuntimeError(f"Refusing stale portfolio disclosure dated {asof}.")
        payload = {
            "schemaVersion": 2,
            "amc": "PPFAS Mutual Fund",
            "asOf": asof,
            "sourcePage": PAGE,
            "sourceFile": url,
            "fetchedAt": datetime.utcnow().replace(microsecond=0).isoformat() + "Z",
            "recordCount": len(rows),
            "schemeCount": len({x["schemeCode"] for x in rows}),
            "holdings": rows,
        }
        OUT.parent.mkdir(parents=True, exist_ok=True)
        tmp = OUT.with_suffix(".tmp")
        tmp.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        tmp.replace(OUT)
        print("Published", len(rows), "records across", payload["schemeCount"], "schemes to", OUT)
        print("As of:", asof)
        return 0
    except Exception as e:
        print("PPFAS ingestion failed:", e, file=sys.stderr)
        return 1

if __name__ == "__main__":
    raise SystemExit(main())
