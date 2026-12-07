#!/usr/bin/env python3
"""Download and normalize the latest AMFI mutual-fund NAV snapshot.

Source page: https://www.amfiindia.com/net-asset-value/nav-download
Data endpoint: https://portal.amfiindia.com/spages/NAVAll.txt
"""
from __future__ import annotations

import json
import os
import sys
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

SOURCE_URL = "https://portal.amfiindia.com/spages/NAVAll.txt"
OUTPUT = Path(__file__).resolve().parents[1] / "frontend" / "public" / "data" / "amfi-nav.json"


def fetch_text() -> str:
    request = urllib.request.Request(
        SOURCE_URL,
        headers={
            "User-Agent": "FundScopeIndia/0.1 (open-source research prototype)",
            "Accept": "text/plain,*/*",
        },
    )
    with urllib.request.urlopen(request, timeout=60) as response:
        if response.status != 200:
            raise RuntimeError(f"AMFI returned HTTP {response.status}")
        raw = response.read()
    return raw.decode("utf-8-sig", errors="replace")


def parse_nav(text: str) -> list[dict]:
    records: list[dict] = []
    for line in text.splitlines():
        line = line.strip()
        if not line:
            continue
        fields = [part.strip() for part in line.split(";")]
        if len(fields) < 6 or not fields[0].isdigit():
            continue
        try:
            nav = float(fields[4].replace(",", ""))
        except ValueError:
            continue
        if nav < 0:
            continue
        records.append({
            "schemeCode": fields[0],
            "isinGrowth": fields[1] or None,
            "isinDividendReinvestment": fields[2] or None,
            "schemeName": fields[3],
            "nav": nav,
            "navDate": fields[5],
        })
    if not records:
        raise RuntimeError("No NAV records parsed; refusing to overwrite published data.")
    return records


def main() -> int:
    text = fetch_text()
    records = parse_nav(text)
    payload = {
        "source": "AMFI",
        "sourceUrl": "https://www.amfiindia.com/net-asset-value/nav-download",
        "dataEndpoint": SOURCE_URL,
        "retrievedAt": datetime.now(timezone.utc).isoformat(),
        "recordCount": len(records),
        "records": records,
    }
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    temp_path = OUTPUT.with_suffix(".json.tmp")
    temp_path.write_text(json.dumps(payload, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    temp_path.replace(OUTPUT)
    print(f"Saved {len(records):,} NAV records to {OUTPUT}")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        print(f"AMFI NAV ingestion failed: {exc}", file=sys.stderr)
        raise SystemExit(1)
