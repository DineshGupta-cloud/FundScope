import tempfile
import unittest
from pathlib import Path

from openpyxl import Workbook

from fetch_abakkus_portfolio import SCHEME_NAMES, parse_workbook


class AbakkusPortfolioTests(unittest.TestCase):
    def make_workbook(self, invalid_isin=False, missing_value=False, wrong_unit=False):
        book = Workbook()
        book.remove(book.active)
        for code in SCHEME_NAMES:
            sheet = book.create_sheet(code)
            headers = [
                "Name of the Instrument",
                "ISIN",
                "Quantity",
                "Market/Fair Value (Rs. in Lakhs)" if not wrong_unit else "Market Value (INR)",
                "% to Net Assets",
            ]
            for column, value in enumerate(headers, start=1):
                sheet.cell(row=1, column=column, value=value)
            row = [
                f"Example Company {code}",
                "INE040A01035" if invalid_isin else "INE040A01034",
                1000,
                None if missing_value else 2.5,
                5.31,
            ]
            for column, value in enumerate(row, start=1):
                sheet.cell(row=2, column=column, value=value)
        return book

    def parse(self, book):
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / "abakkus.xlsx"
            book.save(path)
            return parse_workbook(path, "https://www.abakkusmf.com/sample.xlsx", "2026-10-31")

    def test_complete_four_scheme_workbook_normalizes_inr_lakhs(self):
        rows = self.parse(self.make_workbook())
        self.assertEqual(len(rows), 4)
        self.assertEqual({row["schemeCode"] for row in rows}, set(SCHEME_NAMES))
        self.assertEqual(rows[0]["marketValue"], 250000.0)
        self.assertEqual(rows[0]["marketValueUnit"], "INR")
        self.assertEqual(rows[0]["sourceMarketValueUnit"], "INR_LAKHS")
        self.assertEqual(rows[0]["weightPercent"], 5.31)

    def test_invalid_isin_checksum_fails_closed(self):
        with self.assertRaisesRegex(RuntimeError, "Invalid ISIN check digit"):
            self.parse(self.make_workbook(invalid_isin=True))

    def test_missing_financial_value_fails_closed(self):
        with self.assertRaisesRegex(RuntimeError, "Incomplete financial fields"):
            self.parse(self.make_workbook(missing_value=True))

    def test_unverified_market_value_unit_fails_closed(self):
        with self.assertRaisesRegex(RuntimeError, "Market-value unit not verified"):
            self.parse(self.make_workbook(wrong_unit=True))


if __name__ == "__main__":
    unittest.main()
