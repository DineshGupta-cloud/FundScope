import tempfile
import unittest
from datetime import date
from pathlib import Path

from openpyxl import Workbook

from fetch_nippon_portfolio import parse_workbook


class NipponPortfolioTests(unittest.TestCase):
    def make_workbook(self, invalid_isin=False, missing_value=False, wrong_unit=False):
        book = Workbook()
        index = book.active
        index.title = "Index"
        index.append(["CODE", "SCHEME NAME"])
        catalogue = {
            "EQ": "Example Equity Fund (Open ended equity scheme)",
            "DEBT": "Example Debt Fund (Open ended debt scheme)",
            "GB": "Nippon India ETF Gold BeES (Gold ETF)",
            "LB": "Nippon India Liquid BeES (Liquid ETF)",
            "SI": "Nippon India Silver ETF (Silver ETF)",
            "LD": "Nippon India 1D Rate Liquid ETF (Liquid ETF)",
        }
        for code, name in catalogue.items():
            index.append([code, name])

        def add_header(sheet, row=4):
            headers = [
                None, "ISIN", "Name of the Instrument", "Industry / Rating",
                "Quantity", "Market/Fair Value (Rs. in Lacs)" if not wrong_unit else "Market Value (INR)",
                "% to NAV", "YIELD",
            ]
            for col, value in enumerate(headers, start=1):
                sheet.cell(row=row, column=col, value=value)

        for code, name in catalogue.items():
            sheet = book.create_sheet(code)
            sheet.cell(1, 1, code)
            sheet.cell(1, 2, name)
            sheet.cell(2, 2, "Monthly Portfolio Statement as on October 31,2026")
            add_header(sheet)
            if code == "EQ":
                sheet.cell(5, 3, "Equity & Equity related")
                sheet.cell(6, 3, "(a) Listed / awaiting listing on Stock Exchanges")
                row = [None, "INE040A01034", "Example Equity Limited", "Banks", 100, 1.5, 0.05, None]
                for col, value in enumerate(row, start=1):
                    sheet.cell(7, col, value)
                sheet.cell(7, 7).number_format = "#,##0.00%"
                sheet.cell(8, 3, "Debt Instruments")
                sheet.cell(9, 3, "(a) Listed / awaiting listing on Stock Exchanges")
                row = [None, "INE171A08032", "8.2% Example Bank Bond", "CRISIL AAA", 10, 2.0, 0.01, 0.08]
                for col, value in enumerate(row, start=1):
                    sheet.cell(10, col, value)
                sheet.cell(10, 7).number_format = "#,##0.00%"
                sheet.cell(11, 2, "Disclosure of Yield to Call")
                sheet.cell(12, 2, "isin_code")
                sheet.cell(12, 3, "security_name")
                sheet.cell(12, 4, "Yield to Call")
                sheet.cell(13, 2, "INE171A08032")
                sheet.cell(13, 3, "Auxiliary bond call data")
                sheet.cell(13, 4, 0.08)
                sheet.cell(15, 2, "Example Equity Fund - SEGREGATED PORTFOLIO 2")
                add_header(sheet, row=16)
                sheet.cell(17, 3, "Debt Instruments")
                row = [None, "INE528G08352", "9.5% Example Bank Segregated Bond", "ICRA D", 10, 0, "$0.00%", None]
                for col, value in enumerate(row, start=1):
                    sheet.cell(18, col, value)
                sheet.cell(18, 7).number_format = "General"
            elif code == "DEBT":
                sheet.cell(5, 3, "Debt Instruments")
                row = [None, "INE171A08032", "8.2% Example Bank Bond", "CRISIL AAA", 10, 2.0, 0.01, 0.08]
                for col, value in enumerate(row, start=1):
                    sheet.cell(6, col, value)
                sheet.cell(6, 7).number_format = "#,##0.00%"
                if invalid_isin:
                    sheet.cell(6, 2, "INE171A08033")
                if missing_value:
                    sheet.cell(6, 6).value = None
            else:
                sheet.cell(5, 3, "Gold")
                sheet.cell(6, 3, "GOLD 995 1KG BAR")
                sheet.cell(6, 5, 100)
                sheet.cell(6, 6, 500)
                sheet.cell(6, 7, 1.0)
        return book

    def parse(self, book):
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / "nippon.xlsx"
            book.save(path)
            return parse_workbook(path, "https://mf.nipponindiaim.com/sample.xls", date(2026, 10, 31), minimum_schemes=6)

    def test_parses_equity_debt_and_segregated_schemes(self):
        payload = self.parse(self.make_workbook())
        self.assertEqual(payload["schemeCount"], 3)
        self.assertEqual(payload["disclosedSchemeCount"], 7)
        self.assertEqual(payload["recordCount"], 4)
        self.assertIn("EQ-SEG2", {row["code"] for row in payload["schemeCatalogue"]})
        equity = next(row for row in payload["holdings"] if row["isin"] == "INE040A01034")
        self.assertEqual(equity["assetClass"], "EQUITY")
        self.assertEqual(equity["listedStatus"], "LISTED")
        self.assertEqual(equity["marketValue"], 150000)
        self.assertEqual(equity["weightPercent"], 5.0)
        self.assertTrue(all(row["marketValueUnit"] == "INR" for row in payload["holdings"]))

    def test_invalid_isin_checksum_fails_closed(self):
        with self.assertRaisesRegex(RuntimeError, "invalid ISIN check digit"):
            self.parse(self.make_workbook(invalid_isin=True))

    def test_missing_financial_value_fails_closed(self):
        with self.assertRaisesRegex(RuntimeError, "incomplete financial fields"):
            self.parse(self.make_workbook(missing_value=True))

    def test_unverified_market_value_unit_fails_closed(self):
        with self.assertRaisesRegex(RuntimeError, "market-value unit not verified"):
            self.parse(self.make_workbook(wrong_unit=True))

    def test_reporting_date_mismatch_fails_closed(self):
        book = self.make_workbook()
        book["EQ"]["B2"] = "Monthly Portfolio Statement as on September 30,2026"
        with self.assertRaisesRegex(RuntimeError, "one consistent reporting date"):
            self.parse(book)


if __name__ == "__main__":
    unittest.main()
