import json
import tempfile
import unittest
from pathlib import Path

from publish_validated_portfolios import PUBLISH_ALLOWLIST, promote, validate_portfolio


class PublishValidatedPortfoliosTests(unittest.TestCase):
    def setUp(self):
        self.amc = "PPFAS Mutual Fund"
        self.config = PUBLISH_ALLOWLIST[self.amc]
        self.as_of = "2026-11-30"
        self.rows = []
        for index, (code, name) in enumerate(self.config["schemes"].items(), start=1):
            self.rows.append({
                "amc": self.amc,
                "schemeCode": code,
                "schemeName": name,
                "securityName": f"Example Listed Company {index}",
                "isin": "INE040A01034",
                "quantity": 1000.0,
                "marketValue": 250000.0,
                "weightPercent": 1.25,
                "asOf": self.as_of,
                "sourceUrl": "https://amc.ppfas.com/disclosure/sample.xlsx",
                "sourcePage": "https://amc.ppfas.com/downloads/portfolio-disclosure/",
                "marketValueUnit": "INR",
                "sourceMarketValueUnit": "INR_LAKHS",
            })
        self.staging = {
            "amc": self.amc,
            "asOf": self.as_of,
            "sourcePage": "https://amc.ppfas.com/downloads/portfolio-disclosure/",
            "sourceFiles": [{"url": "https://amc.ppfas.com/disclosure/sample.xlsx", "asOf": self.as_of}],
            "fetchedAt": "2026-12-01T00:00:00+00:00",
            "recordCount": len(self.rows),
            "schemeCount": len(self.config["schemes"]),
            "holdings": self.rows,
        }
        self.validation = {
            "sources": [{
                "amc": self.amc,
                "asOf": self.as_of,
                "recordCount": len(self.rows),
                "schemeCount": len(self.config["schemes"]),
            }],
            "failures": [],
        }

    def test_valid_complete_dataset_is_promoted(self):
        result = validate_portfolio(self.amc, self.staging, self.validation)
        self.assertEqual(result["recordCount"], len(self.rows))
        self.assertEqual(result["schemeCount"], 7)
        self.assertEqual(result["holdings"][0]["marketValueUnit"], "INR")

    def test_missing_success_record_blocks_publication(self):
        with self.assertRaisesRegex(RuntimeError, "did not pass staging validation"):
            validate_portfolio(self.amc, self.staging, {"sources": [], "failures": []})

    def test_missing_scheme_blocks_publication(self):
        broken = dict(self.staging)
        broken["holdings"] = self.rows[:-1]
        broken["recordCount"] = len(broken["holdings"])
        report = dict(self.validation)
        report["sources"] = [dict(self.validation["sources"][0], recordCount=len(broken["holdings"]))]
        with self.assertRaisesRegex(RuntimeError, "incomplete scheme coverage"):
            validate_portfolio(self.amc, broken, report)

    def test_invalid_isin_check_digit_blocks_publication(self):
        broken = dict(self.staging)
        broken["holdings"] = [dict(row) for row in self.rows]
        broken["holdings"][0]["isin"] = "INE040A01035"
        with self.assertRaisesRegex(RuntimeError, "invalid ISIN"):
            validate_portfolio(self.amc, broken, self.validation)

    def test_missing_financial_value_blocks_publication(self):
        broken = dict(self.staging)
        broken["holdings"] = [dict(row) for row in self.rows]
        broken["holdings"][0]["marketValue"] = None
        with self.assertRaisesRegex(RuntimeError, "invalid marketValue"):
            validate_portfolio(self.amc, broken, self.validation)

    def make_nippon_staging(self):
        from isin_utils import is_valid_isin
        amc = "Nippon India Mutual Fund"
        catalogue = [{"code": code, "name": f"Scheme {code}"} for code in ("GB", "LB", "SI", "LD")]
        catalogue.extend({"code": f"SC{index:03d}", "name": f"Nippon Scheme {index}"}
                         for index in range(96))
        rows = []
        for index, scheme in enumerate(catalogue[4:], start=1):
            base = "INE" + f"{index:08d}"
            isin = next(candidate for digit in range(10)
                        if is_valid_isin(candidate := base + str(digit)))
            rows.append({
                "amc": amc, "schemeCode": scheme["code"], "schemeName": scheme["name"],
                "securityName": f"Listed Company {index}", "isin": isin,
                "quantity": 100.0, "marketValue": 100000.0, "weightPercent": 1.0,
                "asOf": self.as_of, "sourceUrl": "https://mf.nipponindiaim.com/sample.xls",
                "marketValueUnit": "INR", "sourceMarketValueUnit": "INR_LAKHS",
            })
        staging = {
            "amc": amc, "asOf": self.as_of, "recordCount": len(rows),
            "schemeCount": len(rows), "disclosedSchemeCount": len(catalogue),
            "schemeCatalogue": catalogue, "nonIsinSchemeCodes": ["GB", "LB", "SI", "LD"],
            "sourceFiles": [{"url": "https://mf.nipponindiaim.com/sample.xls"}],
            "holdings": rows,
        }
        validation = {"sources": [{
            "amc": amc, "asOf": self.as_of, "recordCount": len(rows),
            "schemeCount": len(rows), "disclosedSchemeCount": len(catalogue),
        }], "failures": []}
        return staging, validation

    def test_dynamic_nippon_catalogue_passes_with_non_isin_schemes(self):
        staging, validation = self.make_nippon_staging()
        result = validate_portfolio("Nippon India Mutual Fund", staging, validation)
        self.assertEqual(result["schemeCount"], 96)
        self.assertEqual(result["disclosedSchemeCount"], 100)
        self.assertEqual(len(result["schemeCatalogue"]), 100)

    def test_dynamic_nippon_missing_scheme_blocks_publication(self):
        staging, validation = self.make_nippon_staging()
        staging["holdings"] = staging["holdings"][:-1]
        staging["recordCount"] -= 1
        validation["sources"][0]["recordCount"] -= 1
        with self.assertRaisesRegex(RuntimeError, "incomplete scheme coverage"):
            validate_portfolio("Nippon India Mutual Fund", staging, validation)

    def test_publish_writes_only_after_full_validation(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            staging_root = root / "staging"
            data_dir = root / "public" / "data"
            normalized = staging_root / "normalized"
            normalized.mkdir(parents=True)
            (staging_root / "validation-report.json").write_text(json.dumps(self.validation), encoding="utf-8")
            (normalized / f"{self.config['slug']}-holdings.json").write_text(json.dumps(self.staging), encoding="utf-8")
            output = promote(staging_root, data_dir)
            self.assertEqual(len(output), 1)
            published = json.loads(output[0].read_text(encoding="utf-8"))
            self.assertEqual(published["recordCount"], len(self.rows))
            self.assertTrue(all(row["marketValue"] is not None for row in published["holdings"]))


if __name__ == "__main__":
    unittest.main()
