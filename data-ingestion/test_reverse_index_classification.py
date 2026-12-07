import unittest

from build_reverse_index import is_listed_equity
from build_historical_changes import is_equity


class ListedEquityClassificationTests(unittest.TestCase):
    def row(self, asset_class, listing_status="LISTED"):
        return {
            "isin": "INE040A01034",
            "securityName": "HDFC Bank Limited",
            "assetClass": asset_class,
            "listedStatus": listing_status,
        }

    def test_listed_equity_is_included(self):
        row = self.row("EQUITY")
        self.assertTrue(is_listed_equity(row["isin"], row["securityName"], row))
        self.assertTrue(is_equity(row))

    def test_debt_is_excluded_even_when_issuer_name_looks_like_a_stock(self):
        row = self.row("DEBT")
        row["securityName"] = "8.2% HDFC Bank Limited"
        self.assertFalse(is_listed_equity(row["isin"], row["securityName"], row))
        self.assertFalse(is_equity(row))

    def test_fund_units_are_excluded(self):
        row = self.row("FUND_UNITS")
        row["securityName"] = "Nippon India ETF Gold BeES"
        self.assertFalse(is_listed_equity(row["isin"], row["securityName"], row))
        self.assertFalse(is_equity(row))

    def test_unlisted_equity_is_excluded(self):
        row = self.row("EQUITY", "UNLISTED")
        self.assertFalse(is_listed_equity(row["isin"], row["securityName"], row))
        self.assertFalse(is_equity(row))

    def test_foreign_equity_is_not_in_indian_stock_index(self):
        row = self.row("EQUITY")
        row["isin"] = "US0378331005"
        self.assertFalse(is_listed_equity(row["isin"], row["securityName"], row))
        self.assertFalse(is_equity(row))

    def test_legacy_rows_without_classification_keep_existing_fallback(self):
        self.assertTrue(is_listed_equity("INE040A01034", "HDFC Bank Limited"))
        self.assertTrue(is_equity({"isin": "INE040A01034", "securityName": "HDFC Bank Limited"}))


if __name__ == "__main__":
    unittest.main()
