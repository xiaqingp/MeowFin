import unittest

from meowfin.financial_templates import (
    TEMPLATE_VERSION,
    classify_template,
    template_for,
)


class FinancialTemplateTests(unittest.TestCase):
    def test_classification_uses_industry_and_concepts_not_ticker(self):
        cases = (
            (
                {"sector": "Technology", "industry": "Semiconductors"},
                {"revenue", "cost_of_revenue"},
                "standard_corporate",
            ),
            (
                {"sector": "Financial Services", "industry": "Banks - Diversified"},
                {"interest_income", "deposits"},
                "bank",
            ),
            (
                {"sector": "Financial Services", "industry": "Insurance"},
                {"premiums", "claims_expense"},
                "insurance",
            ),
            (
                {"sector": "Real Estate", "industry": "REIT - Retail"},
                {"rental_revenue", "funds_from_operations"},
                "reit",
            ),
            (
                {"sector": "Financial Services", "industry": "Asset Management"},
                {"advisory_revenue", "assets_under_management"},
                "broker_asset_manager",
            ),
        )
        for profile, concepts, expected in cases:
            with self.subTest(expected=expected):
                self.assertEqual(classify_template(profile, concepts), expected)

    def test_uncertain_specialized_company_is_not_forced_to_standard(self):
        self.assertEqual(
            classify_template(
                {"sector": "Financial Services", "industry": "Unknown"}, set()
            ),
            "unsupported_financial_template",
        )

    def test_templates_are_versioned_and_declarative(self):
        self.assertRegex(TEMPLATE_VERSION, r"^financial_templates@\d+\.\d+\.\d+$")
        template = template_for("standard_corporate")
        self.assertEqual(template["required_core"], ["revenue", "net_income"])
        self.assertIn("revenue_flow", template)

    def test_unknown_template_is_rejected(self):
        with self.assertRaises(ValueError):
            template_for("conglomerate_magic")


if __name__ == "__main__":
    unittest.main()
