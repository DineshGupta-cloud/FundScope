#!/usr/bin/env python3
"""Discover AMFI member AMCs and merge them with FundScope adapter configuration.

The AMFI member catalogue is the source of truth for AMC names, SEBI registration
IDs and official websites. This script does not crawl AMC portfolio pages.
"""
import json
import re
import sys
from datetime import datetime, timezone
from io import StringIO
from pathlib import Path
from urllib.parse import urlparse

import pandas as pd
import requests

SOURCE_URL = "https://www.amfiindia.com/list-of-mobile-application"
OVERRIDES = Path("data-ingestion/amc-adapter-overrides.json")
OUTPUT = Path("frontend/public/data/amc-registry.json")
USER_AGENT = "FundScopeIndia/0.1 (public mutual-fund disclosure research)"


def clean(value):
    if pd.isna(value):
        return ""
    text = re.sub(r"\\s+", " ", str(value)).strip()
    return "" if text.lower() in {"na", "n.a.", "n/a", "none", "nan", "-"} else text


def normalize_key(value):
    return re.sub(r"[^a-z0-9]+", "", clean(value).lower())


def slug(value):
    result = re.sub(r"[^a-z0-9]+", "-", clean(value).lower()).strip("-")
    if not result:
        raise ValueError("AMC name cannot be converted to a stable slug.")
    return result


def normalize_website(value):
    value = clean(value)
    if not value:
        return None
    if not re.match(r"^https?://", value, re.I):
        value = "https://" + value
    parsed = urlparse(value)
    if not parsed.hostname:
        raise ValueError("Invalid AMC website URL: " + value)
    return value


def find_amc_table(html):
    for frame in pd.read_html(StringIO(html)):
        columns = {normalize_key(column): column for column in frame.columns}
        name_col = columns.get("mfname")
        registration_col = columns.get("sebiregid")
        website_col = columns.get("websiteurl")
        if name_col and registration_col and website_col:
            records = []
            for _, row in frame.iterrows():
                name = clean(row.get(name_col))
                registration_id = clean(row.get(registration_col))
                website = normalize_website(row.get(website_col))
                if not name or not registration_id:
                    continue
                records.append({
                    "name": name,
                    "sebiRegistrationId": registration_id,
                    "website": website,
                    "slug": slug(name),
                })
            return records
    raise RuntimeError("AMFI AMC table not found (expected MF Name, SEBI Reg ID and Website URL).")


def validate_catalog(records):
    if len(records) < 30:
        raise RuntimeError(
            f"AMFI catalogue unexpectedly small ({len(records)} AMCs); refusing to publish."
        )
    ids = [normalize_key(row["sebiRegistrationId"]) for row in records]
    names = [normalize_key(row["name"]) for row in records]
    if len(ids) != len(set(ids)):
        raise RuntimeError("AMFI catalogue contains duplicate SEBI registration IDs.")
    if len(names) != len(set(names)):
        raise RuntimeError("AMFI catalogue contains duplicate AMC names.")
    return records


def load_overrides(path=OVERRIDES):
    if not path.exists():
        return {}
    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise RuntimeError("Adapter overrides must be a JSON object keyed by AMC name.")
    return {normalize_key(name): config for name, config in payload.items()}


def merge_registry(records, overrides):
    registry = []
    for amc in records:
        config = overrides.get(normalize_key(amc["name"]), {})
        registry.append({
            **amc,
            "adapter": {
                "status": config.get("status", "discovered"),
                "type": config.get("type", "not-configured"),
                "handler": config.get("handler"),
                "sourcePage": config.get("sourcePage"),
                "note": config.get("note"),
            },
        })
    return {
        "schemaVersion": 1,
        "source": SOURCE_URL,
        "generatedAt": datetime.now(timezone.utc).replace(microsecond=0).isoformat(),
        "amcCount": len(registry),
        "adapterStatusCounts": {
            status: sum(1 for item in registry if item["adapter"]["status"] == status)
            for status in sorted({item["adapter"]["status"] for item in registry})
        },
        "amcs": sorted(registry, key=lambda item: item["name"].casefold()),
    }


def main():
    session = requests.Session()
    session.headers.update({"User-Agent": USER_AGENT, "Accept": "text/html"})
    response = session.get(SOURCE_URL, timeout=45)
    response.raise_for_status()
    records = validate_catalog(find_amc_table(response.text))
    registry = merge_registry(records, load_overrides())
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    temporary = OUTPUT.with_suffix(".tmp")
    temporary.write_text(json.dumps(registry, ensure_ascii=False, indent=2), encoding="utf-8")
    temporary.replace(OUTPUT)
    print(f"Published {registry['amcCount']} AMFIs-listed AMCs to {OUTPUT}")
    print("Adapter statuses:", registry["adapterStatusCounts"])
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as error:
        print("AMFI AMC registry build failed:", error, file=sys.stderr)
        raise SystemExit(1)
