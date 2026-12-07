#!/usr/bin/env python3
"""Build an honest AMC coverage report from AMFI's directory and validated staging output."""
from __future__ import annotations
import json
from datetime import date, datetime, timezone
from pathlib import Path

ROOT = Path("data-ingestion/staging")
CATALOG = ROOT / "amfi" / "amc-catalog.json"
VALIDATION = ROOT / "validation-report.json"
OVERRIDES = Path("data-ingestion/coverage-status-overrides.json")
OUTPUT = ROOT / "coverage-report.json"
STATUSES = ("supported", "missing", "stale", "blocked")

def key(value: str) -> str:
    return " ".join(str(value).casefold().split())

def build_coverage_report(catalog, validation, overrides, today=None, stale_days=45):
    today = today or date.today()
    successful = {key(row["amc"]): row for row in validation.get("sources", [])}
    failures = {key(row["amc"]): row.get("error", "Staging failed") for row in validation.get("failures", [])}
    override_map = {key(name): config for name, config in overrides.items()}
    rows = []
    for amc in catalog.get("amcs", []):
        name = amc["amcName"]
        normalized = key(name)
        override = override_map.get(normalized, {})
        result = successful.get(normalized)
        error = failures.get(normalized)
        as_of = result.get("asOf") if result else None
        age = (today - date.fromisoformat(as_of)).days if as_of else None
        if override.get("status") == "blocked":
            status = "blocked"
            reason = override.get("reason", "Official source is blocked.")
        elif result and age is not None and 0 <= age <= stale_days:
            status = "supported"
            reason = "Latest staged portfolio passed validation."
        elif (age is not None and (age < 0 or age > stale_days)) or (error and "stale" in error.lower()):
            status = "stale"
            reason = error or f"Latest portfolio is {age} days old (limit {stale_days})."
        else:
            status = "missing"
            reason = error or "No validated holdings dataset is available yet."
        rows.append({
            "amcName": name, "amfiFundId": amc.get("amfiFundId"), "status": status,
            "reason": reason, "monthlyDisclosureUrl": amc.get("monthlyPortfolioDisclosureUrl"),
            "latestReportingDate": as_of,
            "schemeCount": result.get("schemeCount", 0) if result else 0,
            "holdingCount": result.get("recordCount", 0) if result else 0,
        })
    counts = {status: sum(row["status"] == status for row in rows) for status in STATUSES}
    total = len(rows)
    return {
        "schemaVersion": 1, "generatedAt": datetime.now(timezone.utc).replace(microsecond=0).isoformat(),
        "source": "AMFI central AMC portfolio-disclosure directory", "totalAmcs": total,
        "statusCounts": counts,
        "supportedCoveragePercent": round(counts["supported"] * 100 / total, 2) if total else 0,
        "staleAfterDays": stale_days,
        "amcs": sorted(rows, key=lambda row: row["amcName"].casefold()),
    }

def main():
    if not CATALOG.exists():
        raise RuntimeError(f"AMFI catalog missing: {CATALOG}")
    catalog = json.loads(CATALOG.read_text(encoding="utf-8"))
    validation = json.loads(VALIDATION.read_text(encoding="utf-8")) if VALIDATION.exists() else {}
    overrides = json.loads(OVERRIDES.read_text(encoding="utf-8")) if OVERRIDES.exists() else {}
    report = build_coverage_report(catalog, validation, overrides)
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"AMC coverage: {report['statusCounts']} / {report['totalAmcs']} AMCs")
    print(f"Coverage report: {OUTPUT}")
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
