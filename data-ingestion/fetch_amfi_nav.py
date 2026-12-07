#!/usr/bin/env python3
"""Download and normalize the latest AMFI mutual-fund NAV snapshot.

Source page: https://www.amfiindia.com/net-asset-value/nav-download
Data endpoint: https://portal.amfiindia.com/spages/NAVAll.txt
Supports the current 8-column AMFI format and the legacy 6-column format.
"""
from __future__ import annotations

import json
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
            "User-Agent": "Mozilla/5.0 (compatible; FundScopeIndia/0.1; +https://github.com/DineshGupta-cloud/FundScope)",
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
    for line_number, line in enumerate(text.splitlines(), start=1):
        line = line.strip()
        if not line:
            continue

        fields = [part.strip() for part in line.split(";")]
        if not fields or not fields[0].isdigit():
            # AMFI includes section headings, AMC names and a column header.
            continue

        try:
            if len(fields) >= 8:
                # Current AMFI format:
                # code; ISIN1; ISIN2; scheme; plan; option; NAV; date
                nav_index, date_index = 6, 7
                plan, option = fields[4] or None, fields[5] or None
            elif len(fields) >= 6:
                # Legacy format:
                # code; ISIN1; ISIN2; scheme; NAV; date
                nav_index, date_index = 4, 5
                plan, option = None, None
            else:
                continue

            nav = float(fields[nav_index].replace(",", ""))
            if nav < 0 or not fields[3] or not fields[date_index]:
                continue
        except (ValueError, IndexError):
            continue

        records.append({
            "schemeCode": fields[0],
            "isinGrowth": fields[1] or None,
            "isinDividendReinvestment": fields[2] or None,
            "schemeName": fields[3],
            "plan": plan,
            "option": option,
            "nav": nav,
            "navDate": fields[date_index],
        })

    if not records:
        preview = next((line.strip() for line in text.splitlines() if line.strip()), "")
        raise RuntimeError(
            "No NAV records parsed; refusing to overwrite published data. "
            f"Response preview: {preview[:180]!r}"
        )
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
    temp_path.write_text(
        json.dumps(payload, ensure_ascii=False, separators=(",", ":")),
        encoding="utf-8",
    )
    temp_path.replace(OUTPUT)
    print(f"Saved {len(records):,} NAV records to {OUTPUT}")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        print(f"AMFI NAV ingestion failed: {exc}", file=sys.stderr)
        raise SystemExit(1)
