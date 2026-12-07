#!/usr/bin/env python3
"""Discover AMC portfolio disclosure destinations from AMFI's central directory.

Important: AMFI's page is a central directory of AMC disclosure URLs, not a
centralized holdings-file API. This script records the directory and leaves
actual holdings retrieval to source-specific adapters.
"""
from __future__ import annotations

import json
import re
from datetime import datetime, timezone
from pathlib import Path

import requests
from bs4 import BeautifulSoup

AMFI_PORTFOLIO_PAGE = "https://www.amfiindia.com/online-center/portfolio-disclosure"
USER_AGENT = "FundScopeIndia/0.3 (public mutual-fund disclosure directory research)"
REQUIRED_FIELDS = (
    "mf_id",
    "mf_name",
    "amc_monthly_portfolio_disclosure",
)


def extract_flight_payloads(html: str):
    """Decode Next.js Flight script strings and yield parsed segment values."""
    soup = BeautifulSoup(html, "html.parser")
    pattern = re.compile(
        r'self\.__next_f\.push\(\[1,("(?:\\\\.|[^"\\\\])*")\]\)',
        re.DOTALL,
    )
    for script in soup.find_all("script"):
        script_text = script.string or script.get_text()
        for match in pattern.finditer(script_text):
            try:
                decoded = json.loads(match.group(1))
                # Flight chunks are prefixed with an identifier such as "5:".
                _, separator, payload = decoded.partition(":")
                if not separator:
                    continue
                try:
                    yield json.loads(payload)
                except json.JSONDecodeError:
                    continue
            except (json.JSONDecodeError, TypeError):
                continue


def extract_members(html: str):
    for payload in extract_flight_payloads(html):
        if not isinstance(payload, list):
            continue
        # The page's server component is ["$", "$L19", null, {"members": [...]}].
        for node in payload:
            if isinstance(node, dict) and isinstance(node.get("members"), list):
                members = node["members"]
                if members and all(isinstance(item, dict) for item in members):
                    return members
    raise RuntimeError(
        "Could not find AMC members in AMFI's server-rendered page data; "
        "the site may have changed its page format."
    )


def main():
    session = requests.Session()
    session.headers.update({
        "User-Agent": USER_AGENT,
        "Accept": "text/html,application/xhtml+xml",
    })
    response = session.get(AMFI_PORTFOLIO_PAGE, timeout=45)
    response.raise_for_status()
    members = extract_members(response.text)

    catalog = []
    seen = set()
    for member in members:
        if not all(member.get(field) for field in REQUIRED_FIELDS):
            continue
        mf_id = str(member["mf_id"])
        if mf_id in seen:
            continue
        seen.add(mf_id)
        catalog.append({
            "amfiFundId": mf_id,
            "amcName": member["mf_name"],
            "legalEntityName": member.get("amc_name"),
            "monthlyPortfolioDisclosureUrl": member["amc_monthly_portfolio_disclosure"],
            "fortnightlyPortfolioDisclosureUrl": member.get("amc_fortnightly_portfolio_disclosure") or None,
            "amfiNavFeedUrl": member.get("rss_latest_nav") or None,
            "amfiSchemewiseUrl": member.get("scheme_wise") or None,
        })

    if len(catalog) < 10:
        raise RuntimeError(
            f"AMFI catalog unexpectedly small ({len(catalog)} AMC entries); refusing to publish."
        )

    names = {item["amcName"].casefold() for item in catalog}
    for expected in ("abakkus mutual fund", "parag parikh mutual fund"):
        if expected not in names:
            raise RuntimeError(f"AMFI catalog is missing expected AMC: {expected}")

    output = Path("data-ingestion/staging/amfi/amc-catalog.json")
    output.parent.mkdir(parents=True, exist_ok=True)
    document = {
        "schemaVersion": 1,
        "source": AMFI_PORTFOLIO_PAGE,
        "sourceType": "central-amfi-amc-directory",
        "generatedAt": datetime.now(timezone.utc).replace(microsecond=0).isoformat(),
        "amcCount": len(catalog),
        "amcs": sorted(catalog, key=lambda item: item["amcName"].casefold()),
    }
    output.write_text(json.dumps(document, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"AMFI catalog staged: {len(catalog)} AMC disclosure destinations -> {output}")
    print("NOTE: AMFI supplies AMC disclosure links here, not the underlying holdings workbooks.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
