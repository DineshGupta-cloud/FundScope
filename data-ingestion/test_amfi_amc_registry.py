import unittest

from fetch_amfi_amc_catalog import (
    merge_registry,
    normalize_website,
    slug,
    validate_catalog,
)


class AmfiAmcRegistryTests(unittest.TestCase):
    def test_slug_is_stable(self):
        self.assertEqual(slug("Aditya Birla Sun Life Mutual Fund"), "aditya-birla-sun-life-mutual-fund")

    def test_website_gets_scheme(self):
        self.assertEqual(normalize_website("www.example.com"), "https://www.example.com")

    def sample(self, name="Example Mutual Fund", fund_id="64"):
        return {
            "name": name,
            "slug": slug(name),
            "amfiFundId": fund_id,
            "legalEntityName": "Example AMC Limited",
            "website": "https://example.com",
            "monthlyPortfolioDisclosureUrl": "https://example.com/portfolio",
        }

    def test_registry_defaults_unknown_amc_to_discovered(self):
        registry = merge_registry([self.sample()], {})
        adapter = registry["amcs"][0]["adapter"]
        self.assertEqual(adapter["status"], "discovered")
        self.assertEqual(adapter["type"], "not-configured")
        self.assertIsNone(adapter["handler"])
        self.assertEqual(registry["amcs"][0]["amfiFundId"], "64")

    def test_duplicate_amc_names_fail(self):
        with self.assertRaises(RuntimeError):
            validate_catalog([self.sample("AMC One", "1"), self.sample("AMC One", "2")])

    def test_duplicate_amfi_fund_ids_fail(self):
        with self.assertRaises(RuntimeError):
            validate_catalog([self.sample("AMC One", "1"), self.sample("AMC Two", "1")])

    def test_empty_disclosure_url_is_not_accepted_as_a_catalogue_entry(self):
        from fetch_amfi_amc_catalog import normalize_member
        member = {"mf_id": "64", "mf_name": "Example Mutual Fund",
                  "amc_monthly_portfolio_disclosure": ""}
        self.assertIsNone(normalize_member(member))


if __name__ == "__main__":
    unittest.main()
