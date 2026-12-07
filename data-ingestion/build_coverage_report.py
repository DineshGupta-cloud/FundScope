#!/usr/bin/env python3
"""Build AMC coverage from the AMFI directory, published portfolios and staging validation."""
from __future__ import annotations

import json
from datetime import date, datetime, timezone
from pathlib import Path

DATA_DIR = Path("frontend/public/data")
REGISTRY = DATA_DIR / "amc-registry.json"
MANIFEST = DATA_DIR / "portfolio-manifest.json"
STAGING = Path("data-ingestion/staging")
VALIDATION = STAGING / "validation-report.json"
OVERRIDES = Path("data-ingestion/coverage-status-overrides.json")
OUTPUT = STAGING / "coverage-report.json"
STATUSES = ("supported", "missing", "stale", "blocked")


def key(value: str) -> str:
    return " ".join(str(value).casefold().split())


def build_coverage_report(registry, validation, overrides, today=None, stale_days=45, manifest=None):
    today = today or date.today()
    successful = {key(row["amc"]): row for row in validation.get("sources", [])}
    failures = {key(row["amc"]): row.get("error", "Staging failed")
                for row in validation.get("failures", [])}
    override_map = {key(name): config for name, config in overrides.items()}
    published = {
        key(row["amc"]): row
        for row in (manifest or {}).get("portfolios", [])
        if row.get("amc")
    }
    rows = []
    for amc in registry.get("amcs", []):
        name = amc.get("name") or amc.get("amcName")
        if not name:
            continue
        normalized = key(name)
        override = override_map.get(normalized, {})
        published_row = published.get(normalized)
        staged_row = successful.get(normalized)
        result = published_row or staged_row
        as_of = result.get("asOf") if result else None
        age = None
        if as_of:
            try:
                age = (today - date.fromisoformat(as_of)).days
            except ValueError:
                age = None

        if override.get("status") == "blocked":
            status = "blocked"
            reason = override.get("reason", "Official source is blocked.")
        elif result and age is None:
            status = "stale"
            reason = f"Reporting date is missing or invalid: {as_of!r}"
        elif result and age is not None and 0 <= age <= stale_days:
            status = "supported"
            reason = ("Latest published portfolio passed validation."
                      if published_row else "Staging passed validation; publication is still pending.")
        elif result:
            status = "stale"
            reason = f"Latest portfolio is {age} days old (limit {stale_days})."
        elif "stale" in failures.get(normalized, "").lower():
            status = "stale"
            reason = failures[normalized]
        else:
            status = "missing"
            reason = failures.get(normalized, "No validated holdings dataset is available yet.")

        rows.append({
            "amcName": name,
            "amfiFundId": amc.get("amfiFundId"),
            "status": status,
            "publicationStatus": "published" if published_row else ("staging-only" if staged_row else "not-published"),
            "reason": reason,
            "monthlyDisclosureUrl": amc.get("monthlyPortfolioDisclosureUrl"),
            "latestReportingDate": as_of,
            "schemeCount": result.get("schemeCount", 0) if result else 0,
            "disclosedSchemeCount": result.get("disclosedSchemeCount", result.get("schemeCount", 0)) if result else 0,
            "holdingCount": result.get("recordCount", 0) if result else 0,
        })

    counts = {status: sum(row["status"] == status for row in rows) for status in STATUSES}
    total = len(rows)
    return {
        "schemaVersion": 2,
        "generatedAt": datetime.now(timezone.utc).replace(microsecond=0).isoformat(),
        "source": "AMFI central AMC directory and official AMC portfolio disclosures",
        "totalAmcs": total,
        "statusCounts": counts,
        "supportedCoveragePercent": round(counts["supported"] * 100 / total, 2) if total else 0,
        "staleAfterDays": stale_days,
        "amcs": sorted(rows, key=lambda row: row["amcName"].casefold()),
    }


def main():
    if not REGISTRY.exists():
        raise RuntimeError(f"AMFI AMC registry missing: {REGISTRY}")
    registry = json.loads(REGISTRY.read_text(encoding="utf-8"))
    manifest = json.loads(MANIFEST.read_text(encoding="utf-8")) if MANIFEST.exists() else {}
    validation = json.loads(VALIDATION.read_text(encoding="utf-8")) if VALIDATION.exists() else {}
    overrides = json.loads(OVERRIDES.read_text(encoding="utf-8")) if OVERRIDES.exists() else {}
    report = build_coverage_report(registry, validation, overrides, manifest=manifest)
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"AMC coverage: {report['statusCounts']} / {report['totalAmcs']} AMCs")
    print(f"Coverage report: {OUTPUT}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
