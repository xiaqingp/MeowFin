import unittest

from meowfin.financial_contracts import (
    artifact,
    fact_key,
    normalize_candidate,
    normalize_unit_value,
)


class FinancialContractsTests(unittest.TestCase):
    def test_normalize_candidate_preserves_period_dimensions_and_provenance(self):
        fact = normalize_candidate(
            {
                "concept": "revenue",
                "value": 41.456,
                "unit": "USD billions",
                "period": {
                    "kind": "quarter",
                    "start": "2026-03-06",
                    "end": "2026-06-04",
                    "fiscal_period": "2026-Q3",
                },
                "dimensions": {"product": "DRAM"},
                "provenance": {
                    "source_kind": "filing_table",
                    "source_url": "https://sec.example/mu",
                    "accession_number": "abc",
                    "source_claim_ids": ["claim:dram"],
                },
                "fact_type": "reported_fact",
            }
        )

        self.assertEqual(fact["value"], 41_456_000_000)
        self.assertEqual(fact["unit"], "USD")
        self.assertEqual(fact["confidence"], "candidate")
        self.assertEqual(
            fact_key(fact),
            (
                "revenue",
                "2026-Q3",
                "quarter",
                "2026-03-06",
                "2026-06-04",
                (("product", "DRAM"),),
            ),
        )
        self.assertEqual(fact["period"]["kind"], "quarter")
        self.assertEqual(fact["provenance"]["accession_number"], "abc")

    def test_fact_key_keeps_quarter_ytd_and_comparative_periods_separate(self):
        base = {
            "concept": "revenue",
            "value": 1,
            "unit": "USD",
            "dimensions": {},
            "provenance": {"source_kind": "system_derivation"},
            "fact_type": "system_calculation",
        }
        quarter = normalize_candidate({**base, "period": {"kind": "quarter", "start": "2026-01-01", "end": "2026-03-31", "fiscal_period": "2026-Q1"}})
        ytd = normalize_candidate({**base, "period": {"kind": "ytd", "start": "2025-10-01", "end": "2026-03-31", "fiscal_period": "2026-Q1"}})
        prior = normalize_candidate({**base, "period": {"kind": "quarter", "start": "2025-01-01", "end": "2025-03-31", "fiscal_period": "2026-Q1"}})
        self.assertEqual(len({fact_key(quarter), fact_key(ytd), fact_key(prior)}), 3)

    def test_normalize_unit_value_supports_declared_units(self):
        self.assertEqual(normalize_unit_value(12.5, "USD millions"), (12_500_000, "USD"))
        self.assertEqual(normalize_unit_value(7, "shares"), (7, "shares"))
        self.assertEqual(normalize_unit_value(4.5, "percent"), (4.5, "percent"))

    def test_artifact_rejects_unknown_status(self):
        with self.assertRaises(ValueError):
            artifact("ready-ish")

    def test_artifact_normalizes_issues(self):
        self.assertEqual(
            artifact("partial", data={"value": 1}, issues=[{"code": "missing"}]),
            {"status": "partial", "data": {"value": 1}, "issues": [{"code": "missing"}]},
        )

    def test_candidate_rejects_invalid_contract_fields(self):
        valid = {
            "concept": "revenue",
            "value": 1,
            "unit": "USD",
            "period": {"kind": "quarter", "fiscal_period": "2026-Q3"},
            "provenance": {
                "source_kind": "sec_xbrl",
                "source_url": "https://sec.example/filing",
                "accession_number": "abc",
            },
            "fact_type": "reported_fact",
        }
        for change in (
            {"concept": ""},
            {"value": "not-a-number"},
            {"unit": "bananas"},
            {"period": {}},
            {"provenance": {}},
        ):
            with self.subTest(change=change):
                with self.assertRaises(ValueError):
                    normalize_candidate({**valid, **change})

    def test_codex_candidate_requires_filing_provenance(self):
        with self.assertRaises(ValueError):
            normalize_candidate(
                {
                    "concept": "revenue",
                    "value": 1,
                    "unit": "USD",
                    "period": {"kind": "quarter", "fiscal_period": "2026-Q3"},
                    "provenance": {"source_kind": "codex_candidate"},
                    "fact_type": "reported_fact",
                }
            )


if __name__ == "__main__":
    unittest.main()
