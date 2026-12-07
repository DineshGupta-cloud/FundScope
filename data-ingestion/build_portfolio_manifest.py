#!/usr/bin/env python3
"""Build the AMC portfolio manifest and preserve dated monthly snapshots."""
import json
import re
import sys
from datetime import date, datetime, timezone
from pathlib import Path

DATA_DIR = Path("frontend/public/data")
MANIFEST = DATA_DIR / "portfolio-manifest.json"


def slug(value):
    value = re.sub(r"[^a-z0-9]+", "-", str(value).lower()).strip("-")
    if not value:
        raise ValueError("AMC name cannot be converted to a stable slug.")
    return value


def atomic_json(path, payload):
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    temporary.replace(path)


def main():
    files = sorted(DATA_DIR.glob("*-holdings.json"))
    if not files:
        raise RuntimeError("No AMC holdings JSON files found.")

    portfolios = []
    seen_amcs = set()
    for path in files:
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
        except Exception as exc:
            raise RuntimeError(f"Invalid JSON in {path}: {exc}") from exc

        amc = str(payload.get("amc") or "").strip()
        as_of = str(payload.get("asOf") or "").strip()
        holdings = payload.get("holdings")
        if not amc or not as_of or not isinstance(holdings, list) or not holdings:
            raise RuntimeError(f"{path} must contain AMC, asOf and a non-empty holdings array.")
        try:
            period = date.fromisoformat(as_of)
        except ValueError as exc:
            raise RuntimeError(f"{path} has invalid asOf date: {as_of}") from exc
        if amc.lower() in seen_amcs:
            raise RuntimeError(f"More than one current holdings file found for AMC: {amc}")
        seen_amcs.add(amc.lower())

        schemes = {}
        for row in holdings:
            code = str(row.get("schemeCode") or "").strip()
            name = str(row.get("schemeName") or "").strip()
            if not code or not name or code == name:
                raise RuntimeError(
                    f"{path} contains an unresolved scheme code/name: {code!r}/{name!r}"
                )
            schemes[code] = name

        actual_scheme_count = len(schemes)
        declared_count = payload.get("schemeCount")
        if declared_count is not None and int(declared_count) != actual_scheme_count:
            raise RuntimeError(
                f"{path} schemeCount mismatch: declared {declared_count}, found {actual_scheme_count}."
            )
        disclosed_schemes = payload.get("schemeCatalogue") or [
            {"code": code, "name": name} for code, name in sorted(schemes.items())
        ]
        if not isinstance(disclosed_schemes, list):
            raise RuntimeError(f"{path} schemeCatalogue must be an array.")
        disclosed_map = {
            str(row.get("code") or "").strip(): str(row.get("name") or "").strip()
            for row in disclosed_schemes if isinstance(row, dict)
        }
        if len(disclosed_map) != len(disclosed_schemes) or any(not code or not name for code, name in disclosed_map.items()):
            raise RuntimeError(f"{path} contains invalid or duplicate disclosed scheme catalogue entries.")
        if any(disclosed_map.get(code) != name for code, name in schemes.items()):
            raise RuntimeError(f"{path} disclosed scheme catalogue does not match its normalized holdings.")
        disclosed_count = int(payload.get("disclosedSchemeCount", len(disclosed_map)))
        if disclosed_count != len(disclosed_map) or disclosed_count < actual_scheme_count:
            raise RuntimeError(f"{path} disclosedSchemeCount does not match its catalogue.")

        history_path = Path("history") / slug(amc) / (period.strftime("%Y-%m") + ".json")
        history_file = history_path.as_posix()
        # A corrected disclosure for the same month replaces that month's snapshot;
        # snapshots for other months are never overwritten by this step.
        atomic_json(DATA_DIR / history_path, payload)

        portfolios.append({
            "amc": amc,
            "file": path.name,
            "historyFile": history_file,
            "asOf": as_of,
            "recordCount": len(holdings),
            "schemeCount": actual_scheme_count,
            "disclosedSchemeCount": disclosed_count,
            "schemes": [
                {"code": code, "name": name}
                for code, name in sorted(schemes.items(), key=lambda item: item[1].lower())
            ],
            "disclosedSchemes": [
                {"code": code, "name": name}
                for code, name in sorted(disclosed_map.items(), key=lambda item: item[1].lower())
            ],
            "sourcePage": payload.get("sourcePage"),
            "sourceFile": payload.get("sourceFile"),
        })

    portfolios.sort(key=lambda item: item["amc"].lower())
    result = {
        "schemaVersion": 1,
        "generatedAt": datetime.now(timezone.utc).replace(microsecond=0).isoformat(),
        "amcCount": len(portfolios),
        "recordCount": sum(item["recordCount"] for item in portfolios),
        "schemeCount": sum(item["schemeCount"] for item in portfolios),
        "disclosedSchemeCount": sum(item["disclosedSchemeCount"] for item in portfolios),
        "portfolios": portfolios,
    }
    atomic_json(MANIFEST, result)
    print(
        f"Built portfolio manifest: {result['amcCount']} AMCs, "
        f"{result['schemeCount']} schemes with ISIN holdings, "
        f"{result['disclosedSchemeCount']} disclosed schemes, {result['recordCount']} records."
    )
    for item in portfolios:
        print(
            f"- {item['amc']}: {item['schemeCount']} schemes with ISIN holdings "
            f"({item['disclosedSchemeCount']} disclosed), "
            f"{item['recordCount']} records, as of {item['asOf']}"
        )
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        print(f"Portfolio manifest build failed: {exc}", file=sys.stderr)
        raise SystemExit(1)
