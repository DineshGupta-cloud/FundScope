#!/usr/bin/env python3
"""Build stock-to-mutual-fund reverse lookup from normalized AMC holdings files."""
import json
import re
import sys
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path

from isin_utils import is_valid_isin

DATA_DIR = Path("frontend/public/data")
OUTPUT = DATA_DIR / "stock-fund-index.json"
INPUT_PATTERN = "*-holdings.json"
NON_EQUITY_TERMS = (
    "bond", "debenture", "ncd", "commercial paper", "certificate of deposit",
    "fixed deposit", "treasury", "t-bill", "tbill", "government security",
    "government of india", "g-sec", "state development loan", "sdl ",
    "mutual fund", "fund units", " etf units", "cash", "repo", "reverse repo",
    "term deposit", "bank balance", "margin money",
)

def is_listed_equity(isin, name, row=None):
    """Keep Indian listed equity securities; exclude debt, cash and fund units."""
    if not isin.startswith("INE") or not is_valid_isin(isin):
        return False
    row = row or {}
    asset_class = str(row.get("assetClass") or "").strip().upper()
    listing_status = str(row.get("listedStatus") or "").strip().upper()
    if asset_class and asset_class != "EQUITY":
        return False
    if listing_status and listing_status != "LISTED":
        return False
    normalized = re.sub(r"\\s+", " ", name.lower()).strip()
    return not any(term in normalized for term in NON_EQUITY_TERMS)

def main():
    files = sorted(DATA_DIR.glob(INPUT_PATTERN))
    if not files:
        raise RuntimeError("No AMC holdings JSON files found.")

    stock_map = defaultdict(lambda: {
        "isin": None, "securityName": None, "funds": []
    })
    source_files = []
    for path in files:
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
        except Exception as exc:
            raise RuntimeError(f"Invalid JSON in {path}: {exc}") from exc
        holdings = payload.get("holdings")
        if not isinstance(holdings, list) or not holdings:
            raise RuntimeError(f"{path} has no valid non-empty holdings array.")
        source_files.append({
            "file": path.name,
            "amc": payload.get("amc"),
            "asOf": payload.get("asOf"),
            "recordCount": len(holdings),
        })
        for row in holdings:
            isin = str(row.get("isin") or "").strip().upper()
            name = str(row.get("securityName") or "").strip()
            scheme = str(row.get("schemeName") or "").strip()
            if not isin or not name or not scheme or not is_listed_equity(isin, name, row):
                continue
            stock = stock_map[isin]
            stock["isin"] = isin
            if not stock["securityName"]:
                stock["securityName"] = name
            stock["funds"].append({
                "amc": row.get("amc") or payload.get("amc"),
                "schemeCode": row.get("schemeCode"),
                "schemeName": scheme,
                "quantity": row.get("quantity"),
                "marketValue": row.get("marketValue"),
                "weightPercent": row.get("weightPercent"),
                "asOf": row.get("asOf") or payload.get("asOf"),
                "sourceUrl": row.get("sourceUrl") or payload.get("sourceFile"),
            })

    if not stock_map:
        raise RuntimeError("No listed-equity holdings found; refusing to publish empty index.")

    stocks = []
    for stock in stock_map.values():
        dedup = {}
        for fund in stock["funds"]:
            key = (fund.get("amc"), fund.get("schemeCode"), fund.get("schemeName"))
            dedup[key] = fund
        stock["funds"] = sorted(dedup.values(), key=lambda x: (
            str(x.get("amc") or ""), str(x.get("schemeName") or "")
        ))
        stock["fundCount"] = len(stock["funds"])
        stocks.append(stock)

    stocks.sort(key=lambda x: (-x["fundCount"], x["securityName"].lower()))
    result = {
        "schemaVersion": 1,
        "generatedAt": datetime.now(timezone.utc).replace(microsecond=0).isoformat(),
        "stockCount": len(stocks),
        "fundHoldingCount": sum(s["fundCount"] for s in stocks),
        "sources": source_files,
        "stocks": stocks,
    }
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    temp = OUTPUT.with_suffix(".tmp")
    temp.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    temp.replace(OUTPUT)
    print(f"Built reverse index: {len(stocks)} listed-equity stocks, {result['fundHoldingCount']} fund-stock links.")
    for stock in stocks[:10]:
        print(f"{stock['securityName']} ({stock['isin']}): {stock['fundCount']} funds")
    return 0

if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        print(f"Reverse index build failed: {exc}", file=sys.stderr)
        raise SystemExit(1)
