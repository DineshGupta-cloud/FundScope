#!/usr/bin/env python3
"""Promote only fully validated staging portfolios into the public data directory.

The explicit allowlist prevents an incomplete adapter from replacing an existing
published AMC dataset. Each source is validated independently before any write.
"""
from __future__ import annotations

import json
import re
import sys
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any

from isin_utils import is_valid_isin

PUBLISH_ALLOWLIST = {
    "PPFAS Mutual Fund": {
        "slug": "ppfas-mutual-fund",
        "file": "ppfas-holdings.json",
        "schemes": {
            "PPAF": "Parag Parikh Arbitrage Fund",
            "PPCHF": "Parag Parikh Conservative Hybrid Fund",
            "PPDAAF": "Parag Parikh Dynamic Asset Allocation Fund",
            "PPTSF": "Parag Parikh ELSS Tax Saver Fund",
            "PPFCF": "Parag Parikh Flexi Cap Fund",
            "PPLCF": "Parag Parikh Large Cap Fund",
            "PPLF": "Parag Parikh Liquid Fund",
        },
    },
    "Nippon India Mutual Fund": {
        "slug": "nippon-india-mutual-fund",
        "file": "nippon-india-holdings.json",
        "schemes": None,
        "dynamic_scheme_catalogue": True,
        "non_isin_schemes": {"GB", "LB", "SI", "LD"},
        "minimum_disclosed_schemes": 100,
    },
}


def read_json(path: Path) -> dict[str, Any]:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except Exception as exc:
        raise RuntimeError(f"Cannot read valid JSON from {path}: {exc}") from exc
    if not isinstance(value, dict):
        raise RuntimeError(f"Expected JSON object in {path}")
    return value


def validate_portfolio(amc: str, staging: dict[str, Any], validation: dict[str, Any]) -> dict[str, Any]:
    if amc not in PUBLISH_ALLOWLIST:
        raise RuntimeError(f"{amc} is not approved for automated publication")
    config = PUBLISH_ALLOWLIST[amc]
    successful = {
        str(item.get("amc")): item
        for item in validation.get("sources", [])
        if isinstance(item, dict)
    }
    report = successful.get(amc)
    if not report:
        failures = {
            str(item.get("amc")): item.get("error", "staging failed")
            for item in validation.get("failures", [])
            if isinstance(item, dict)
        }
        raise RuntimeError(f"{amc} did not pass staging validation: {failures.get(amc, 'no success record')}")

    as_of = str(staging.get("asOf") or "")
    try:
        reporting_date = date.fromisoformat(as_of)
    except ValueError as exc:
        raise RuntimeError(f"{amc}: invalid reporting date {as_of!r}") from exc
    age_days = (date.today() - reporting_date).days
    if age_days < 0 or age_days > 120:
        raise RuntimeError(f"{amc}: refusing future-dated or stale portfolio ({as_of}, {age_days} days old)")

    rows = staging.get("holdings")
    if not isinstance(rows, list) or not rows:
        raise RuntimeError(f"{amc}: no holdings to publish")
    if staging.get("amc") != amc or report.get("asOf") != as_of:
        raise RuntimeError(f"{amc}: validation report and normalized dataset do not match")
    if int(staging.get("recordCount", -1)) != len(rows) or int(report.get("recordCount", -1)) != len(rows):
        raise RuntimeError(f"{amc}: record count mismatch")
    if config.get("dynamic_scheme_catalogue"):
        catalogue_rows = staging.get("schemeCatalogue")
        if not isinstance(catalogue_rows, list):
            raise RuntimeError(f"{amc}: dynamic scheme catalogue is missing")
        expected_schemes = {}
        for item in catalogue_rows:
            if not isinstance(item, dict):
                raise RuntimeError(f"{amc}: invalid scheme catalogue row")
            code = str(item.get("code") or "").strip()
            name = str(item.get("name") or "").strip()
            if not code or not name or code in expected_schemes:
                raise RuntimeError(f"{amc}: invalid or duplicate scheme catalogue entry {code!r}")
            expected_schemes[code] = name
        if len(expected_schemes) < config["minimum_disclosed_schemes"]:
            raise RuntimeError(f"{amc}: scheme catalogue unexpectedly small ({len(expected_schemes)})")
        non_isin_schemes = set(staging.get("nonIsinSchemeCodes") or [])
        if non_isin_schemes != set(config["non_isin_schemes"]):
            raise RuntimeError(f"{amc}: non-ISIN scheme allowlist mismatch")
        disclosed_scheme_count = len(expected_schemes)
    else:
        expected_schemes = config["schemes"]
        non_isin_schemes = set()
        disclosed_scheme_count = len(expected_schemes)
    actual_schemes = set()
    seen = set()
    for index, row in enumerate(rows, start=1):
        if not isinstance(row, dict):
            raise RuntimeError(f"{amc}: holding row {index} is not an object")
        code = str(row.get("schemeCode") or "").strip()
        if expected_schemes.get(code) != row.get("schemeName"):
            raise RuntimeError(f"{amc}: row {index} has an unknown or mismatched scheme {code!r}")
        actual_schemes.add(code)
        if row.get("amc") != amc or row.get("asOf") != as_of:
            raise RuntimeError(f"{amc}: row {index} has inconsistent AMC or reporting date")
        isin = str(row.get("isin") or "").strip().upper()
        if not is_valid_isin(isin):
            raise RuntimeError(f"{amc}: row {index} has invalid ISIN {isin!r}")
        if not str(row.get("securityName") or "").strip():
            raise RuntimeError(f"{amc}: row {index} has no security name")
        for field in ("quantity", "marketValue", "weightPercent"):
            value = row.get(field)
            if isinstance(value, bool) or not isinstance(value, (int, float)) or value < 0:
                raise RuntimeError(f"{amc}: row {index} has invalid {field}: {value!r}")
        if row["weightPercent"] > 100:
            raise RuntimeError(f"{amc}: row {index} has weight above 100%")
        if row.get("marketValueUnit") != "INR":
            raise RuntimeError(f"{amc}: row {index} market value is not normalized to INR")
        if not str(row.get("sourceMarketValueUnit") or "").startswith("INR_"):
            raise RuntimeError(f"{amc}: row {index} source market-value unit is not recorded")
        if not str(row.get("sourceUrl") or "").startswith("https://"):
            raise RuntimeError(f"{amc}: row {index} has no HTTPS source URL")
        key = (code, isin)
        if key in seen:
            raise RuntimeError(f"{amc}: duplicate scheme/ISIN row {key}")
        seen.add(key)

    expected_with_holdings = set(expected_schemes) - non_isin_schemes
    if actual_schemes != expected_with_holdings:
        raise RuntimeError(
            f"{amc}: incomplete scheme coverage; expected {sorted(expected_with_holdings)}, "
            f"found {sorted(actual_schemes)}"
        )
    if int(staging.get("schemeCount", -1)) != len(actual_schemes):
        raise RuntimeError(f"{amc}: declared scheme count does not match actual ISIN holdings")
    if int(staging.get("disclosedSchemeCount", disclosed_scheme_count)) != disclosed_scheme_count:
        raise RuntimeError(f"{amc}: disclosed scheme count does not match the approved scheme catalogue")
    if int(report.get("schemeCount", -1)) != len(actual_schemes):
        raise RuntimeError(f"{amc}: validation report scheme count does not match actual ISIN holdings")
    if int(report.get("disclosedSchemeCount", disclosed_scheme_count)) != disclosed_scheme_count:
        raise RuntimeError(f"{amc}: validation report disclosed scheme count does not match the catalogue")

    source_files = staging.get("sourceFiles")
    if not isinstance(source_files, list) or not source_files:
        raise RuntimeError(f"{amc}: source workbook evidence is missing")
    if any(not str(item.get("url") or "").startswith("https://") for item in source_files):
        raise RuntimeError(f"{amc}: source workbook evidence contains a non-HTTPS URL")

    return {
        "schemaVersion": 1,
        "amc": amc,
        "asOf": as_of,
        "sourcePage": staging.get("sourcePage"),
        "sourceFiles": source_files,
        "sourceFile": source_files[0]["url"],
        "fetchedAt": staging.get("fetchedAt"),
        "recordCount": len(rows),
        "schemeCount": len(actual_schemes),
        "disclosedSchemeCount": disclosed_scheme_count,
        "schemeCatalogue": staging.get("schemeCatalogue", [
            {"code": code, "name": name} for code, name in sorted(expected_schemes.items())
        ]),
        "nonIsinSchemeCodes": sorted(non_isin_schemes),
        "holdings": rows,
        "publication": {
            "pipeline": "validated-amfi-discovered-amc-adapter",
            "validatedAt": datetime.now(timezone.utc).replace(microsecond=0).isoformat(),
            "sourceMarketValueUnit": sorted({row["sourceMarketValueUnit"] for row in rows}),
        },
    }


def promote(staging_root: Path, data_dir: Path, amcs: tuple[str, ...] = ("PPFAS Mutual Fund",)) -> list[Path]:
    validation = read_json(staging_root / "validation-report.json")
    staged = staging_root / "normalized"
    promoted = []
    prepared = []
    # Validate every requested source before writing any output.
    for amc in amcs:
        config = PUBLISH_ALLOWLIST.get(amc)
        if not config:
            raise RuntimeError(f"{amc} is not approved for automated publication")
        source_path = staged / f"{config['slug']}-holdings.json"
        payload = validate_portfolio(amc, read_json(source_path), validation)
        prepared.append((data_dir / config["file"], payload))
    for output, payload in prepared:
        output.parent.mkdir(parents=True, exist_ok=True)
        temporary = output.with_suffix(output.suffix + ".tmp")
        temporary.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
        temporary.replace(output)
        promoted.append(output)
        print(f"PUBLISHED {payload['amc']}: {payload['schemeCount']} schemes, "
              f"{payload['recordCount']} holdings, as of {payload['asOf']} -> {output}")
    return promoted


def main() -> int:
    staging_root = Path("data-ingestion/staging")
    data_dir = Path("frontend/public/data")
    failures = []
    for amc in PUBLISH_ALLOWLIST:
        try:
            promote(staging_root, data_dir, (amc,))
        except Exception as exc:
            failures.append((amc, str(exc)))
            print(f"PUBLICATION BLOCKED {amc}: {exc}", file=sys.stderr)
    if failures:
        print(f"Portfolio publication completed with {len(failures)} blocked AMC(s).", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        print(f"Portfolio publication blocked: {exc}", file=sys.stderr)
        raise SystemExit(1)
