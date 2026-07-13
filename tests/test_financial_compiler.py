import unittest

from meowfin.financial_compiler import (
    compile_financial_packet,
    compiled_valuation_inputs,
    resolve_facts,
)
from meowfin.financial_contracts import normalize_candidate


FILING = {
    "ticker": "TEST",
    "accession_number": "abc",
    "source_url": "https://sec.example/filing",
    "fiscal_period": "2026-Q3",
    "period_end": "2026-06-04",
    "form": "10-Q",
}
TECH_PROFILE = {"sector": "Technology", "industry": "Semiconductors"}
MU_FILING = {**FILING, "ticker": "MU"}


def fact(
    concept,
    value,
    *,
    kind="quarter",
    source_kind="sec_xbrl",
    dimensions=None,
    fiscal_period="2026-Q3",
    start=None,
    end=None,
):
    return normalize_candidate(
        {
            "concept": concept,
            "value": value,
            "unit": "USD",
            "period": {"kind": kind, "start": start, "end": end, "fiscal_period": fiscal_period},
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


def mu_candidates():
    streams = [
        ("DRAM", 31_328_000_000),
        ("NAND", 9_943_000_000),
        ("Other products", 185_000_000),
    ]
    facts = [
        fact("revenue", value, dimensions={"product": name})
        for name, value in streams
    ]
    return facts + [
        fact("revenue", 41_456_000_000),
        fact("cost_of_revenue", 6_400_000_000),
        fact("research_and_development", 1_316_000_000),
        fact("sales_and_marketing", 203_500_000),
        fact("general_and_administrative", 203_500_000),
        fact("operating_income", 33_333_000_000),
    ]


def mu_revenue_only_candidates():
    return [item for item in mu_candidates() if item["concept"] == "revenue"]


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

    def test_noncore_balance_sheet_alias_conflict_does_not_block_core_packet(self):
        packet = compile_financial_packet(
            FILING,
            TECH_PROFILE,
            [
                sec_fact("revenue", 100),
                sec_fact("net_income", 20),
                sec_fact("total_debt", 8, kind="instant"),
                sec_fact("total_debt", 80, kind="instant"),
            ],
        )
        self.assertEqual(packet["facts_artifact"]["status"], "ready")
        self.assertNotIn("total_debt", packet["facts"])
        self.assertTrue(packet["coverage"]["conflicts"])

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

    def test_current_quarter_is_selected_over_ytd_and_prior_comparative(self):
        packet = compile_financial_packet(
            FILING,
            TECH_PROFILE,
            [
                fact("revenue", 100, kind="quarter", start="2026-03-06", end="2026-06-04"),
                fact("revenue", 250, kind="ytd", start="2025-12-01", end="2026-06-04"),
                fact("revenue", 80, kind="quarter", start="2025-03-06", end="2025-06-04"),
                fact("net_income", 20, kind="quarter", start="2026-03-06", end="2026-06-04"),
            ],
        )
        self.assertEqual(packet["facts_artifact"]["status"], "ready")
        self.assertEqual(packet["facts"]["revenue"]["value"], 100)

    def test_current_ytd_cash_flow_and_current_instant_balance_are_selected(self):
        packet = compile_financial_packet(
            FILING,
            TECH_PROFILE,
            [
                fact("revenue", 100, start="2026-03-06", end="2026-06-04"),
                fact("net_income", 20, start="2026-03-06", end="2026-06-04"),
                fact("operating_cash_flow", 45, kind="ytd", start="2025-12-01", end="2026-06-04"),
                fact("capex", 15, kind="ytd", start="2025-12-01", end="2026-06-04"),
                fact("cash_and_equivalents", 30, kind="instant", end="2026-06-04"),
                fact("cash_and_equivalents", 25, kind="instant", end="2025-12-01"),
            ],
        )
        self.assertEqual(packet["cash_conversion"]["data"]["free_cash_flow"], 30)
        self.assertEqual(packet["facts"]["cash_and_equivalents"]["value"], 30)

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

    def test_mu_revenue_streams_reconcile_and_percentage_is_recalculated(self):
        packet = compile_financial_packet(MU_FILING, TECH_PROFILE, mu_candidates())
        flow = packet["revenue_flow"]
        self.assertEqual(flow["status"], "ready")
        other = next(row for row in flow["data"]["sources"] if row["name"] == "Other products")
        self.assertEqual(round(other["percentage"], 2), 0.45)
        self.assertEqual(
            sum(row["value"] for row in flow["data"]["sources"]),
            41_456_000_000,
        )
        self.assertEqual(
            sum(row["value"] for row in flow["data"]["uses"]),
            41_456_000_000,
        )

    def test_revenue_flow_selects_one_reconciling_business_taxonomy(self):
        packet = compile_financial_packet(
            FILING,
            TECH_PROFILE,
            [
                fact("revenue", 100),
                fact("net_income", 20),
                fact("revenue", 70, dimensions={"revenue_type": "Products"}),
                fact("revenue", 30, dimensions={"revenue_type": "Services"}),
                fact("revenue", 45, dimensions={"geography": "Americas"}),
                fact("revenue", 25, dimensions={"geography": "Europe"}),
                fact("revenue", 30, dimensions={"geography": "Asia"}),
            ],
        )
        sources = packet["revenue_flow"]["data"]["sources"]
        self.assertEqual([row["name"] for row in sources], ["Products", "Services"])

    def test_missing_operating_uses_returns_partial_with_exact_dependencies(self):
        packet = compile_financial_packet(
            MU_FILING, TECH_PROFILE, mu_revenue_only_candidates()
        )
        self.assertEqual(packet["revenue_flow"]["status"], "partial")
        self.assertGreater(len(packet["revenue_flow"]["data"]["sources"]), 0)
        self.assertGreaterEqual(
            {issue["field"] for issue in packet["revenue_flow"]["issues"]},
            {"cost_of_revenue", "operating_income"},
        )

    def test_cash_conversion_uses_same_period_and_derives_percentages(self):
        packet = compile_financial_packet(
            FILING,
            TECH_PROFILE,
            [
                fact("revenue", 100),
                fact("net_income", 20),
                fact("operating_cash_flow", 40),
                fact("capex", 10),
            ],
        )
        cash = packet["cash_conversion"]
        self.assertEqual(cash["status"], "ready")
        self.assertEqual(cash["data"]["free_cash_flow"], 30)
        self.assertEqual(cash["data"]["capex_to_ocf_percent"], 25)
        self.assertEqual(
            cash["data"]["derivation"], "operating_cash_flow - capex"
        )

    def test_cash_conversion_does_not_mix_quarter_and_ytd(self):
        packet = compile_financial_packet(
            FILING,
            TECH_PROFILE,
            [
                fact("revenue", 100),
                fact("operating_cash_flow", 40, kind="ytd"),
                fact("capex", 10, kind="quarter"),
            ],
        )
        self.assertEqual(packet["cash_conversion"]["status"], "partial")
        self.assertIsNone(packet["cash_conversion"]["data"]["free_cash_flow"])

    def test_financial_metrics_are_derived_from_validated_values(self):
        packet = compile_financial_packet(
            FILING,
            TECH_PROFILE,
            [
                fact("revenue", 100),
                fact("cost_of_revenue", 40),
                fact("operating_income", 30),
                fact("net_income", 20),
            ],
        )
        metrics = packet["financial_metrics"]
        self.assertEqual(metrics["status"], "ready")
        self.assertEqual(metrics["data"]["gross_margin_percent"], 60)
        self.assertEqual(metrics["data"]["operating_margin_percent"], 30)

    def test_valuation_inputs_use_validated_facts_and_market_quote(self):
        compiled = compile_financial_packet(
            FILING,
            TECH_PROFILE,
            [
                fact("revenue", 100),
                fact("net_income", 20),
                fact("operating_cash_flow", 30),
                fact("capex", 10),
                fact("shareholder_equity", 60),
            ],
        )
        inputs = compiled_valuation_inputs(
            compiled,
            {
                "price": 10,
                "shares": 5,
                "market_cap": 50,
                "source_refs": {
                    "price": {"source": "Yahoo chart", "as_of": "2026-07-13"},
                    "shares": {"source": "Yahoo quoteSummary", "as_of": "2026-07-13"},
                },
            },
        )
        self.assertEqual(inputs["revenue"], 100)
        self.assertEqual(inputs["free_cash_flow"], 20)
        self.assertEqual(inputs["price"], 10)
        self.assertEqual(inputs["shares"], 5)
        self.assertEqual(
            inputs["source_refs"]["revenue"],
            compiled["facts"]["revenue"]["provenance"],
        )
        self.assertEqual(inputs["source_refs"]["price"]["source"], "Yahoo chart")

    def test_conflicted_fact_is_invalid_and_not_reintroduced_from_market_input(self):
        compiled = compile_financial_packet(
            FILING,
            TECH_PROFILE,
            [
                fact("revenue", 100),
                fact("net_income", 20),
                fact("net_income", 30),
            ],
        )
        result = compiled_valuation_inputs(
            compiled,
            {"price": 10, "shares": 5, "net_income": 999},
        )
        self.assertEqual(result["status"], "partial")
        self.assertIn("net_income", result["invalid_inputs"])
        self.assertIsNone(result["net_income"])

    def test_only_explicit_validated_period_facts_can_supply_ttm_values(self):
        compiled = compile_financial_packet(
            FILING, TECH_PROFILE, [fact("revenue", 100), fact("net_income", 20)]
        )
        result = compiled_valuation_inputs(
            compiled,
            {
                "price": 10,
                "shares": 5,
                "ttm_net_income": 999,
                "validated_period_facts": {
                    "ttm_net_income": {
                        "value": 80,
                        "provenance": {"source": "validated SEC TTM bridge"},
                    }
                },
            },
        )
        self.assertEqual(result["ttm_net_income"], 80)
        self.assertEqual(
            result["source_refs"]["ttm_net_income"]["source"],
            "validated SEC TTM bridge",
        )


if __name__ == "__main__":
    unittest.main()
