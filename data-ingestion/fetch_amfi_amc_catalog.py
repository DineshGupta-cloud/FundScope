#!/usr/bin/env python3
"""Build the AMC adapter registry from AMFI's portfolio-disclosure directory."""
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlparse

import requests
from bs4 import BeautifulSoup

SOURCE_URL = "https://www.amfiindia.com/online-center/portfolio-disclosure"
OVERRIDES = Path("data-ingestion/amc-adapter-overrides.json")
OUTPUT = Path("frontend/public/data/amc-registry.json")
USER_AGENT = "FundScopeIndia/0.2 (public portfolio disclosure research)"
REQUIRED_FIELDS = ("mf_id", "mf_name", "amc_monthly_portfolio_disclosure")


def clean(value):
    if value is None:
        return ""
    return re.sub(r"\\s+", " ", str(value)).strip()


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
    if not urlparse(value).hostname:
        raise ValueError("Invalid AMC website URL: " + value)
    return value


def extract_flight_payloads(html):
    """Decode Next.js Flight script strings used by AMFI's server-rendered directory."""
    soup = BeautifulSoup(html, "html.parser")
    pattern = re.compile(r'self\\.__next_f\\.push\\(\\[1,("(?:\\\\.|[^"\\\\])*")\\]\\)', re.DOTALL)
    for script in soup.find_all("script"):
        script_text = script.string or script.get_text()
        for match in pattern.finditer(script_text):
            try:
                decoded = json.loads(match.group(1))
                _, separator, payload = decoded.partition(":")
                if not separator:
                    continue
                try:
                    yield json.loads(payload)
                except json.JSONDecodeError:
                    continue
            except (json.JSONDecodeError, TypeError):
                continue


def find_amc_members(html):
    for payload in extract_flight_payloads(html):
        if not isinstance(payload, list):
            continue
        for node in payload:
            if isinstance(node, dict) and isinstance(node.get("members"), list):
                members = node["members"]
                if members and all(isinstance(item, dict) for item in members):
                    return members
    raise RuntimeError(
        "Could not find AMC members in AMFI's portfolio-disclosure page data; "
        "the page structure may have changed."
    )


def normalize_member(member):
    name = clean(member.get("mf_name"))
    fund_id = clean(member.get("mf_id"))
    monthly_url = normalize_website(member.get("amc_monthly_portfolio_disclosure"))
    if not name or not fund_id or not monthly_url:
        return None
    return {
        "name": name,
        "slug": slug(name),
        "amfiFundId": fund_id,
        "legalEntityName": clean(member.get("amc_name")) or None,
        "website": normalize_website(member.get("amc_website")),
        "monthlyPortfolioDisclosureUrl": monthly_url,
    }


def validate_catalog(records):
    if len(records) < 10:
        raise RuntimeError(
            f"AMFI portfolio-disclosure directory unexpectedly small ({len(records)} AMCs); refusing to publish."
        )
    ids = [normalize_key(row["amfiFundId"]) for row in records]
    names = [normalize_key(row["name"]) for row in records]
    if len(ids) != len(set(ids)):
        raise RuntimeError("AMFI portfolio-disclosure directory contains duplicate AMFI fund IDs.")
    if len(names) != len(set(names)):
        raise RuntimeError("AMFI portfolio-disclosure directory contains duplicate AMC names.")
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
        "schemaVersion": 2,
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
    session.headers.update({"User-Agent": USER_AGENT, "Accept": "text/html,application/xhtml+xml"})
    response = session.get(SOURCE_URL, timeout=45)
    response.raise_for_status()
    members = find_amc_members(response.text)
    records = [row for row in (normalize_member(item) for item in members) if row]
    records = validate_catalog(records)
    registry = merge_registry(records, load_overrides())
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    temporary = OUTPUT.with_suffix(".tmp")
    temporary.write_text(json.dumps(registry, ensure_ascii=False, indent=2), encoding="utf-8")
    temporary.replace(OUTPUT)
    print(f"Published {registry['amcCount']} AMFI portfolio-disclosure AMCs to {OUTPUT}")
    print("Adapter statuses:", registry["adapterStatusCounts"])
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as error:
        print("AMFI AMC registry build failed:", error, file=sys.stderr)
        raise SystemExit(1)
