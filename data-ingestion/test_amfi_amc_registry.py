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

    def test_registry_defaults_unknown_amc_to_discovered(self):
        registry = merge_registry([{
            "name": "Example Mutual Fund",
            "sebiRegistrationId": "MF/999/99/9",
            "website": "https://example.com",
            "slug": "example-mutual-fund",
        }], {})
        adapter = registry["amcs"][0]["adapter"]
        self.assertEqual(adapter["status"], "discovered")
        self.assertEqual(adapter["type"], "not-configured")
        self.assertIsNone(adapter["handler"])

    def test_duplicate_amc_names_fail(self):
        rows = [
            {"name": "AMC One", "sebiRegistrationId": "MF/1", "slug": "amc-one"},
            {"name": "AMC One", "sebiRegistrationId": "MF/2", "slug": "amc-one-2"},
        ]
        with self.assertRaises(RuntimeError):
            validate_catalog(rows)

    def test_duplicate_registration_id_fails(self):
        rows = [
            {"name": "AMC One", "sebiRegistrationId": "MF/1", "slug": "amc-one"},
            {"name": "AMC Two", "sebiRegistrationId": "MF/1", "slug": "amc-two"},
        ]
        with self.assertRaises(RuntimeError):
            validate_catalog(rows)


if __name__ == "__main__":
    unittest.main()
