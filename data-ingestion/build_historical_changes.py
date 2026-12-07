#!/usr/bin/env python3
"""Build month-over-month stock holding changes from complete AMC snapshots."""
import json
import re
import sys
from collections import defaultdict
from datetime import date, datetime, timezone
from pathlib import Path

from isin_utils import is_valid_isin

DATA_DIR = Path("frontend/public/data")
HISTORY_DIR = DATA_DIR / "history"
OUTPUT = DATA_DIR / "historical-stock-changes.json"
NON_EQUITY_TERMS = (
    "bond", "debenture", "ncd", "commercial paper", "certificate of deposit",
    "fixed deposit", "treasury", "t-bill", "tbill", "government security",
    "government of india", "g-sec", "state development loan", "sdl ",
    "mutual fund", "fund units", " etf units", "cash", "repo", "reverse repo",
    "term deposit", "bank balance", "margin money",
)


def is_equity(row):
    isin = str(row.get("isin") or "").strip().upper()
    name = re.sub(r"\\s+", " ", str(row.get("securityName") or "").lower()).strip()
    asset_class = str(row.get("assetClass") or "").strip().upper()
    listing_status = str(row.get("listedStatus") or "").strip().upper()
    if asset_class and asset_class != "EQUITY":
        return False
    if listing_status and listing_status != "LISTED":
        return False
    return isin.startswith("INE") and is_valid_isin(isin) and not any(term in name for term in NON_EQUITY_TERMS)

def month_distance(left, right):
    return (right.year - left.year) * 12 + right.month - left.month


def metric_changed(old, new):
    for key in ("quantity", "marketValue", "weightPercent"):
        if old.get(key) != new.get(key):
            return True
    return False


def main():
    if not HISTORY_DIR.exists():
        raise RuntimeError("No monthly history directory exists yet.")

    grouped = defaultdict(list)
    for path in sorted(HISTORY_DIR.glob("*/*.json")):
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
            as_of = date.fromisoformat(str(payload.get("asOf") or ""))
        except Exception as exc:
            raise RuntimeError(f"Invalid history snapshot {path}: {exc}") from exc
        amc = str(payload.get("amc") or "").strip()
        holdings = payload.get("holdings")
        if not amc or not isinstance(holdings, list) or not holdings:
            raise RuntimeError(f"History snapshot {path} is incomplete.")
        schemes = defaultdict(dict)
        scheme_names = {}
        for row in holdings:
            if not is_equity(row):
                continue
            code = str(row.get("schemeCode") or "").strip()
            name = str(row.get("schemeName") or "").strip()
            isin = str(row.get("isin") or "").strip().upper()
            if not code or not name or not isin:
                continue
            schemes[code][isin] = row
            scheme_names[code] = name
        grouped[amc].append((as_of, schemes, scheme_names))

    changes = []
    comparisons = 0
    for amc, snapshots in grouped.items():
        snapshots.sort(key=lambda item: item[0])
        for previous, current in zip(snapshots, snapshots[1:]):
            old_date, old_schemes, old_names = previous
            new_date, new_schemes, new_names = current
            # Never infer exits or additions across missing reporting months.
            if month_distance(old_date, new_date) != 1:
                print(f"Skipping non-consecutive snapshots for {amc}: {old_date} -> {new_date}")
                continue
            for scheme_code in sorted(set(old_schemes) & set(new_schemes)):
                comparisons += 1
                old_rows = old_schemes[scheme_code]
                new_rows = new_schemes[scheme_code]
                for isin in sorted(set(old_rows) | set(new_rows)):
                    old = old_rows.get(isin)
                    new = new_rows.get(isin)
                    if old is None:
                        change_type = "added"
                    elif new is None:
                        change_type = "exited"
                    elif metric_changed(old, new):
                        change_type = "changed"
                    else:
                        continue
                    reference = new or old
                    changes.append({
                        "amc": amc,
                        "schemeCode": scheme_code,
                        "schemeName": new_names.get(scheme_code) or old_names.get(scheme_code),
                        "isin": isin,
                        "securityName": reference.get("securityName"),
                        "changeType": change_type,
                        "fromAsOf": old_date.isoformat(),
                        "toAsOf": new_date.isoformat(),
                        "previous": {
                            "quantity": old.get("quantity") if old else None,
                            "marketValue": old.get("marketValue") if old else None,
                            "weightPercent": old.get("weightPercent") if old else None,
                        },
                        "current": {
                            "quantity": new.get("quantity") if new else None,
                            "marketValue": new.get("marketValue") if new else None,
                            "weightPercent": new.get("weightPercent") if new else None,
                        },
                    })

    changes.sort(key=lambda item: (
        item["toAsOf"], item["amc"], item["schemeName"], item["changeType"], item["securityName"] or ""
    ), reverse=True)
    result = {
        "schemaVersion": 1,
        "generatedAt": datetime.now(timezone.utc).replace(microsecond=0).isoformat(),
        "comparisonCount": comparisons,
        "changeCount": len(changes),
        "addedCount": sum(row["changeType"] == "added" for row in changes),
        "exitedCount": sum(row["changeType"] == "exited" for row in changes),
        "changedCount": sum(row["changeType"] == "changed" for row in changes),
        "changes": changes,
    }
    temporary = OUTPUT.with_suffix(".tmp")
    temporary.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    temporary.replace(OUTPUT)
    print(
        f"Built historical stock changes: {comparisons} consecutive scheme comparisons, "
        f"{len(changes)} changes ({result['addedCount']} additions, "
        f"{result['exitedCount']} exits, {result['changedCount']} position changes)."
    )
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        print(f"Historical change build failed: {exc}", file=sys.stderr)
        raise SystemExit(1)
