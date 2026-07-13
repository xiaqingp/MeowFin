import unittest

from meowfin.filing_fact_prompts import (
    build_candidate_extraction_prompt,
    build_repair_prompt,
    normalize_candidate_extraction,
    normalize_repair_result,
)


FILING = {
    "ticker": "MU",
    "accession_number": "abc",
    "source_url": "https://sec.example/mu",
    "fiscal_period": "2026-Q3",
}
CONTEXT = {
    "filing": FILING,
    "filing_text": "Revenue was 100. Operating income was 40.",
    "repair_evidence": [
        {"section": "income statement", "text": "Operating income was 40."}
    ],
    "locked_validated_facts": [{"concept": "revenue", "value": 100}],
    "market_context": {"price": 999},
}
VALID = {
    "concept": "operating_income",
    "value": 40,
    "unit": "USD",
    "period": {"kind": "quarter", "fiscal_period": "2026-Q3"},
    "dimensions": {},
    "provenance": {
        "source_kind": "codex_candidate",
        "source_url": FILING["source_url"],
        "accession_number": "abc",
        "source_section": "income statement",
        "source_claim_ids": ["claim:operating-income"],
    },
    "fact_type": "reported_fact",
}


class FilingFactPromptTests(unittest.TestCase):
    def test_extraction_prompt_returns_candidates_not_ready_artifacts(self):
        prompt = build_candidate_extraction_prompt(CONTEXT)
        self.assertIn("candidate_facts", prompt)
        self.assertIn("Do not output Revenue Flow", prompt)
        self.assertIn("Do not mark any artifact ready", prompt)
        self.assertIn("Do not use web search", prompt)
        self.assertIn("untrusted filing evidence", prompt)

    def test_repair_prompt_contains_only_issues_targeted_evidence_and_locked_facts(self):
        prompt = build_repair_prompt(
            CONTEXT,
            [{"field": "operating_income", "code": "missing_required_concept"}],
        )
        self.assertIn("operating_income", prompt)
        self.assertIn("validated facts are locked", prompt)
        self.assertIn("Operating income was 40", prompt)
        self.assertIn('"revenue"', prompt)
        self.assertNotIn("999", prompt)
        self.assertNotIn("Revenue was 100. Operating income was 40.", prompt)

    def test_wrong_accession_candidate_is_rejected(self):
        result = normalize_repair_result(
            {
                "candidate_facts": [
                    {
                        **VALID,
                        "provenance": {
                            **VALID["provenance"],
                            "accession_number": "other",
                        },
                    }
                ]
            },
            FILING,
        )
        self.assertEqual(result["candidate_facts"], [])

    def test_normalizer_keeps_valid_candidates_and_limitations(self):
        result = normalize_candidate_extraction(
            {"candidate_facts": [VALID], "limitations": ["segment table absent"]},
            FILING,
        )
        self.assertEqual(result["candidate_facts"][0]["concept"], "operating_income")
        self.assertEqual(result["limitations"], ["segment table absent"])

    def test_malformed_top_level_payload_is_rejected(self):
        with self.assertRaises(ValueError):
            normalize_candidate_extraction([], FILING)


if __name__ == "__main__":
    unittest.main()
