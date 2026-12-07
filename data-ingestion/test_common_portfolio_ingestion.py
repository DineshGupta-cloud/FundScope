import tempfile
import unittest
from pathlib import Path
from datetime import date
from openpyxl import Workbook
from common_portfolio_ingestion import Source, parse_month_key, parse_number, parse_workbook
from build_coverage_report import build_coverage_report
from isin_utils import is_valid_isin

class CommonPortfolioIngestionTests(unittest.TestCase):
    def test_isin_check_digit_validation(self):
        self.assertTrue(is_valid_isin("INE040A01034"))
        self.assertTrue(is_valid_isin("US0378331005"))
        self.assertFalse(is_valid_isin("INE040A01035"))
        self.assertFalse(is_valid_isin("INE040A0103X"))

    def test_month_only_filename_does_not_invent_day(self):
        self.assertEqual(parse_month_key("October_2026"), (2026, 10, None))

    def test_currency_and_text_percent_values_are_parsed(self):
        self.assertEqual(parse_number("$0.00%"), 0.0)

    def test_filename_day_is_preserved(self):
        self.assertEqual(parse_month_key("October_31_2026"), (2026, 10, 31))

    def make_workbook(self, missing_market_value=False):
        book = Workbook()
        sheet = book.active
        sheet.title = "TEST"
        sheet["B3"] = "Monthly Portfolio Statement as on October 31, 2026"
        headers = ["", "Name of the Instrument", "ISIN", "Industry / Rating",
                   "Quantity", "Market/Fair Value (Rs. in Lakhs)", "% to Net Assets"]
        for col, value in enumerate(headers, 1):
            sheet.cell(row=4, column=col, value=value)
        values = ["TEST01", "Example Industries Limited", "INE040A01034",
                  "Industrial Products", 1000, None if missing_market_value else 403.6, 0.0749]
        for col, value in enumerate(values, 1):
            sheet.cell(row=7, column=col, value=value)
        sheet["G7"].number_format = "0.00%"
        return book

    def test_lakhs_and_excel_percent_are_normalized(self):
        source = Source(slug="test", amc="Test Mutual Fund", page="https://example.test",
                        scheme_names={"TEST": "Test Fund"}, market_value_multiplier=100000)
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "test.xlsx"
            self.make_workbook().save(path)
            rows, as_of = parse_workbook(path, source, "https://example.test/test.xlsx", "2026-10", 31)
        self.assertEqual(as_of, "2026-10-31")
        self.assertEqual(rows[0]["securityName"], "Example Industries Limited")
        self.assertEqual(rows[0]["marketValue"], 40360000.0)
        self.assertAlmostEqual(rows[0]["weightPercent"], 7.49, places=8)
        self.assertEqual(rows[0]["sourceMarketValueUnit"], "INR_LAKHS")

    def test_missing_market_value_fails_closed(self):
        source = Source(slug="test", amc="Test Mutual Fund", page="https://example.test",
                        scheme_names={"TEST": "Test Fund"}, market_value_multiplier=100000)
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "test.xlsx"
            self.make_workbook(missing_market_value=True).save(path)
            with self.assertRaisesRegex(RuntimeError, "incomplete financial fields"):
                parse_workbook(path, source, "https://example.test/test.xlsx", "2026-10", 31)

    def test_workbook_date_must_match_discovered_month(self):
        source = Source(slug="test", amc="Test Mutual Fund", page="https://example.test",
                        scheme_names={"TEST": "Test Fund"}, market_value_multiplier=100000)
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "test.xlsx"
            self.make_workbook().save(path)
            with self.assertRaisesRegex(RuntimeError, "does not match workbook reporting date"):
                parse_workbook(path, source, "https://example.test/test.xlsx", "2026-09", 31)

    def test_coverage_report_counts_existing_published_portfolios(self):
        registry = {"amcs": [
            {"name": "Abakkus Mutual Fund", "amfiFundId": "85",
             "monthlyPortfolioDisclosureUrl": "https://example.test/abakkus"}]}
        manifest = {"portfolios": [{
            "amc": "Abakkus Mutual Fund", "asOf": "2026-10-31",
            "schemeCount": 4, "recordCount": 195}]}
        report = build_coverage_report(
            registry, {"sources": [], "failures": []}, {},
            today=date(2026, 12, 7), stale_days=45, manifest=manifest)
        self.assertEqual(report["statusCounts"]["supported"], 1)
        self.assertEqual(report["amcs"][0]["publicationStatus"], "published")
        self.assertEqual(report["amcs"][0]["holdingCount"], 195)

    def test_coverage_report_distinguishes_supported_missing_stale_blocked(self):
        catalog = {"amcs": [
            {"amcName": "PPFAS Mutual Fund", "amfiFundId": "64"},
            {"amcName": "Abakkus Mutual Fund", "amfiFundId": "85"},
            {"amcName": "HDFC Mutual Fund", "amfiFundId": "9"},
            {"amcName": "Old Mutual Fund", "amfiFundId": "10"}]}
        validation = {
            "sources": [{"amc": "PPFAS Mutual Fund", "asOf": "2026-11-30",
                         "schemeCount": 7, "recordCount": 543}],
            "failures": [{"amc": "Old Mutual Fund", "error": "Latest workbook is stale"}]}
        report = build_coverage_report(
            catalog, validation, {"HDFC Mutual Fund": {"status": "blocked", "reason": "403"}},
            today=date(2026, 12, 7), stale_days=45)
        self.assertEqual(report["statusCounts"],
                         {"supported": 1, "missing": 1, "stale": 1, "blocked": 1})

if __name__ == "__main__":
    unittest.main()
