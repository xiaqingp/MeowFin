import unittest

from meowfin.financial_compiler import compile_financial_packet, resolve_facts
from meowfin.financial_contracts import normalize_candidate


FILING = {
    "ticker": "TEST",
    "accession_number": "abc",
    "source_url": "https://sec.example/filing",
    "fiscal_period": "2026-Q3",
}
TECH_PROFILE = {"sector": "Technology", "industry": "Semiconductors"}


def fact(
    concept,
    value,
    *,
    kind="quarter",
    source_kind="sec_xbrl",
    dimensions=None,
    fiscal_period="2026-Q3",
):
    return normalize_candidate(
        {
            "concept": concept,
            "value": value,
            "unit": "USD",
            "period": {"kind": kind, "fiscal_period": fiscal_period},
            "dimensions": dict(dimensions or {}),
            "provenance": {
                "source_kind": source_kind,
                "source_url": FILING["source_url"],
                "accession_number": FILING["accession_number"],
                "source_claim_ids": [f"claim:{concept}:{value}"],
            },
            "fact_type": "reported_fact",
        }
    )


def sec_fact(concept, value, **kwargs):
    return fact(concept, value, **kwargs)


def codex_fact(concept, value, **kwargs):
    return fact(concept, value, source_kind="codex_candidate", **kwargs)


class FinancialCompilerTests(unittest.TestCase):
    def test_authority_prefers_sec_then_derived_then_codex(self):
        packet = compile_financial_packet(
            FILING,
            TECH_PROFILE,
            [
                sec_fact("revenue", 100),
                codex_fact("revenue", 99),
                sec_fact("cost_of_revenue", 40),
                codex_fact("gross_profit", 58),
            ],
        )
        self.assertEqual(packet["facts"]["revenue"]["value"], 100)
        self.assertEqual(packet["facts"]["gross_profit"]["value"], 60)
        self.assertEqual(packet["facts"]["gross_profit"]["fact_type"], "system_calculation")
        self.assertEqual(packet["facts"]["gross_profit"]["provenance"]["source_kind"], "system_derivation")

    def test_conflicting_equal_authority_values_block_dependents(self):
        packet = compile_financial_packet(
            FILING,
            TECH_PROFILE,
            [sec_fact("revenue", 100), sec_fact("revenue", 120)],
        )
        self.assertEqual(packet["facts_artifact"]["status"], "conflicted")
        self.assertTrue(
            any(
                issue["code"] == "equal_authority_conflict"
                for issue in packet["coverage"]["conflicts"]
            )
        )
        self.assertNotIn("revenue", packet["facts"])

    def test_quarter_and_ytd_values_are_not_mixed(self):
        packet = compile_financial_packet(
            FILING,
            TECH_PROFILE,
            [
                fact("revenue", 100, kind="quarter"),
                fact("cost_of_revenue", 240, kind="ytd"),
            ],
        )
        self.assertNotIn("gross_profit", packet["facts"])

    def test_resolution_retains_lower_authority_candidates_for_audit(self):
        result = resolve_facts([sec_fact("revenue", 100), codex_fact("revenue", 99)])
        self.assertEqual(result["resolved"][0]["value"], 100)
        self.assertEqual(result["alternates"][0]["value"], 99)

    def test_same_authority_duplicate_value_is_not_a_conflict(self):
        result = resolve_facts([sec_fact("revenue", 100), sec_fact("revenue", 100)])
        self.assertEqual(len(result["resolved"]), 1)
        self.assertEqual(result["conflicts"], [])

    def test_same_period_derives_operating_income_fcf_and_net_debt(self):
        packet = compile_financial_packet(
            FILING,
            TECH_PROFILE,
            [
                sec_fact("revenue", 100),
                sec_fact("cost_of_revenue", 40),
                sec_fact("total_operating_expenses", 20),
                sec_fact("operating_cash_flow", 30),
                sec_fact("capex", 10),
                sec_fact("total_debt", 50),
                sec_fact("cash_and_equivalents", 15),
            ],
        )
        self.assertEqual(packet["facts"]["operating_income"]["value"], 40)
        self.assertEqual(packet["facts"]["free_cash_flow"]["value"], 20)
        self.assertEqual(packet["facts"]["net_debt"]["value"], 35)

    def test_reported_identity_outside_tolerance_is_invalid(self):
        packet = compile_financial_packet(
            FILING,
            TECH_PROFILE,
            [
                sec_fact("revenue", 100),
                sec_fact("cost_of_revenue", 40),
                sec_fact("gross_profit", 50),
            ],
        )
        self.assertEqual(packet["facts_artifact"]["status"], "invalid")
        self.assertTrue(
            any(issue["code"] == "identity_mismatch" for issue in packet["coverage"]["invalid"])
        )


if __name__ == "__main__":
    unittest.main()
