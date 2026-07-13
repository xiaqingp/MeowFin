import unittest

from meowfin.financial_candidates import (
    from_codex_extraction,
    from_legacy_interpretation,
    from_sec_packet,
)


FILING = {
    "ticker": "MU",
    "accession_number": "abc",
    "source_url": "https://sec.example/mu",
    "fiscal_period": "2026-Q3",
    "period_end": "2026-06-04",
}


class FinancialCandidateTests(unittest.TestCase):
    def test_sec_adapter_keeps_source_authority_and_period(self):
        facts = from_sec_packet(
            {
                **FILING,
                "facts": [{"id": "revenue", "value": 41_456_000_000, "unit": "USD"}],
            }
        )

        self.assertEqual(facts[0]["concept"], "revenue")
        self.assertEqual(facts[0]["period"]["fiscal_period"], "2026-Q3")
        self.assertEqual(facts[0]["provenance"]["source_kind"], "sec_xbrl")

    def test_sec_adapter_maps_real_companyfacts_tags(self):
        facts = from_sec_packet(
            {
                **FILING,
                "facts": [
                    {
                        "name": "NetCashProvidedByUsedInOperatingActivities",
                        "value": 5_000_000,
                        "unit": "USD",
                        "period_start": "2026-01-01",
                        "period_end": "2026-06-04",
                        "source_tag": "us-gaap:NetCashProvidedByUsedInOperatingActivities",
                    }
                ],
            }
        )
        self.assertEqual(facts[0]["concept"], "operating_cash_flow")
        self.assertEqual(facts[0]["period"]["kind"], "ytd")

    def test_sec_adapter_marks_balance_sheet_context_as_instant(self):
        facts = from_sec_packet(
            {
                **FILING,
                "facts": [{"name": "CashAndCashEquivalentsAtCarryingValue", "value": 5, "unit": "USD", "period_start": None, "period_end": "2026-06-04"}],
            }
        )
        self.assertEqual(facts[0]["period"]["kind"], "instant")

    def test_codex_adapter_normalizes_common_filing_aliases(self):
        raw = {
            "candidate_facts": [
                {
                    "concept": "net_sales",
                    "value": 80,
                    "unit": "USD",
                    "period": {"kind": "quarter", "start": "2026-03-01", "end": "2026-06-04", "fiscal_period": "2026-Q3"},
                    "dimensions": {"revenue_type": "Products"},
                    "provenance": {"source_url": FILING["source_url"], "accession_number": "abc"},
                    "fact_type": "reported_fact",
                }
            ]
        }
        self.assertEqual(from_codex_extraction(raw, FILING)[0]["concept"], "revenue")

    def test_legacy_adapter_recalculates_percent_instead_of_trusting_codex(self):
        facts = from_legacy_interpretation(
            {
                "business_model_report": {
                    "gross_margin_and_moat": {"revenue": 41_456_000_000},
                    "revenue_segments": {
                        "streams": [
                            {
                                "name": "Other products",
                                "value": 185_000_000,
                                "percentage_of_total_revenue": 45,
                                "source_claim_ids": ["claim:other"],
                            }
                        ]
                    },
                }
            },
            FILING,
        )
        other = next(
            fact for fact in facts if fact.get("dimensions", {}).get("product") == "Other products"
        )
        self.assertNotIn("percentage_of_total_revenue", other)
        self.assertEqual(other["value"], 185_000_000)

    def test_legacy_adapter_reads_operating_uses_and_cash_conversion(self):
        facts = from_legacy_interpretation(
            {
                "operating_uses": [
                    {"name": "R&D", "value": 12, "unit": "USD", "source_claim_ids": ["r"]}
                ],
                "cash_conversion": {
                    "operating_cash_flow": {"value": 40, "unit": "USD"},
                    "capex": {"value": 10, "unit": "USD"},
                },
            },
            FILING,
        )
        self.assertEqual({fact["concept"] for fact in facts}, {"research_and_development", "operating_cash_flow", "capex"})

    def test_codex_adapter_rejects_malformed_and_wrong_filing_candidates(self):
        valid = {
            "concept": "revenue",
            "value": 10,
            "unit": "USD",
            "period": {"kind": "quarter", "fiscal_period": "2026-Q3"},
            "provenance": {
                "source_kind": "codex_candidate",
                "source_url": FILING["source_url"],
                "accession_number": "abc",
                "source_claim_ids": ["claim:revenue"],
            },
            "fact_type": "reported_fact",
        }
        facts = from_codex_extraction(
            {
                "candidate_facts": [
                    valid,
                    {**valid, "concept": ""},
                    {
                        **valid,
                        "concept": "net_income",
                        "provenance": {**valid["provenance"], "accession_number": "other"},
                    },
                ]
            },
            FILING,
        )
        self.assertEqual([fact["concept"] for fact in facts], ["revenue"])


if __name__ == "__main__":
    unittest.main()
