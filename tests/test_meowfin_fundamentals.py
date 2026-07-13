import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "meowfin"))

import valuation_engine
import fundamental_analysis
import persistence
import sec_filings
import tempfile


def supported_assumptions():
    claim = {"id": "filing-claim", "source_url": "https://www.sec.gov/Archives/example", "as_of": "2026-03-31"}
    return {
        "status": "ready",
        "source_claims": [claim],
        "required_margin_of_safety": {"ideal_discount": 0.25, "acceptable_discount": 0.12, "source_claim_ids": [claim["id"]]},
        "models": {
            "conservative_fcf_floor": {"applicable": True, "multiples": [14, 18], "source_claim_ids": [claim["id"]]},
            "owner_earnings": {"applicable": True, "maintenance_capex": 300, "multiples": [18, 24], "source_claim_ids": [claim["id"]]},
            "multistage_dcf": {"applicable": True, "scenarios": {
                "bear": {"base_cash_flow": 700, "stage1_growth": 0.02, "stage2_growth": 0.01, "terminal_growth": 0.01, "discount_rate": 0.11, "probability": 0.25},
                "base": {"base_cash_flow": 1000, "stage1_growth": 0.07, "stage2_growth": 0.03, "terminal_growth": 0.02, "discount_rate": 0.09, "probability": 0.50},
                "bull": {"base_cash_flow": 1100, "stage1_growth": 0.10, "stage2_growth": 0.04, "terminal_growth": 0.025, "discount_rate": 0.085, "probability": 0.25},
            }, "source_claim_ids": [claim["id"]]},
            "eps_multiple": {"applicable": True, "multiples": [18, 25], "source_claim_ids": [claim["id"]]},
            "relative_valuation": {"applicable": True, "fcf_yield_thresholds": [5, 3], "source_claim_ids": [claim["id"]]},
        },
    }


class FundamentalValuationTests(unittest.TestCase):
    def test_market_context_claims_allow_first_baseline_valuation_when_p1_claims_are_empty(self):
        baseline = {"source_claims": [], "source_url": "https://www.sec.gov/Archives/example"}
        claims = fundamental_analysis.valuation_context_claims(baseline, {"price": 100, "free_cash_flow": 1000, "operating_cash_flow": 1800, "capex": 600})
        self.assertIn("market:price", {item["id"] for item in claims})
        self.assertIn("fact:capex", {item["id"] for item in claims})

    def test_valuation_without_fundamental_assumptions_is_insufficient(self):
        result = valuation_engine.valuation(
            {"price": 100, "market_stats": {}},
            {"values": {"free_cash_flow": {"val": 1000}, "shares": {"val": 10}}},
            assumptions=None,
        )
        self.assertEqual(result["value_status"], "data_insufficient")
        self.assertFalse(result["valuation_models"])

    def test_models_use_explicit_sourced_assumptions(self):
        result = valuation_engine.valuation(
            {"price": 100, "market_stats": {}},
            {"values": {"free_cash_flow": 1000, "net_income": 1200, "revenue": 10000, "operating_cash_flow": 1800, "capex": 600, "equity": 5000, "shares": 10, "eps": 120}},
            assumptions=supported_assumptions(),
        )
        dcf = next(model for model in result["valuation_models"] if model["id"] == "multistage_dcf")
        self.assertEqual(dcf["calculation"]["inputs"]["scenario_dcf"]["base"]["assumptions"]["stage1_growth"], 0.07)
        self.assertEqual(result["assumption_source"], "quarterly_fundamental_baseline")
        self.assertEqual(result["value_status"], "buy_zone")

    def test_invalid_probability_and_missing_claims_are_insufficient(self):
        assumptions = supported_assumptions()
        assumptions["models"]["multistage_dcf"]["scenarios"]["bull"]["probability"] = 0.4
        assumptions["models"]["eps_multiple"]["source_claim_ids"] = ["missing"]
        checked = valuation_engine.validate_assumptions(assumptions)
        self.assertEqual(checked["status"], "data_insufficient")
        self.assertTrue(checked["limitations"])

    def test_price_zones_require_explicit_margin_of_safety(self):
        zones = valuation_engine.derive_price_zones(100, [120, 160], None)
        self.assertEqual(zones[1], "data_insufficient")
        zones = valuation_engine.derive_price_zones(100, [120, 160], {"ideal_discount": 0.25, "acceptable_discount": 0.12})
        self.assertEqual(zones[1], "near_buy_zone")


class FundamentalFoundationTests(unittest.TestCase):
    def _fetch_filing_package(self, filing_text, **kwargs):
        submissions = {"filings": {"recent": {"form": ["10-Q"], "accessionNumber": ["1"], "filingDate": ["2026-04-30"], "reportDate": ["2026-03-31"], "primaryDocument": ["meta.htm"]}}}

        def fake_json(url):
            return submissions if "/submissions/" in url else {"facts": {}}

        return sec_filings.fetch_filing_package("META", "1", fetch_json=fake_json, fetch_text=lambda _: filing_text, **kwargs)

    def test_large_filing_reports_default_limit_and_force_eligibility(self):
        packet = self._fetch_filing_package("x" * 300_000)

        self.assertEqual(packet["status"], "content_too_large")
        self.assertTrue(packet["force_allowed"])
        self.assertEqual(packet["max_filing_text_chars"], 240_000)
        self.assertFalse(packet["filing_text_truncated"])
        self.assertNotIn("filing_text", packet)

    def test_explicit_large_filing_override_preserves_the_full_text(self):
        filing_text = "x" * 300_000
        packet = self._fetch_filing_package(filing_text, max_filing_text_chars=450_000)

        self.assertEqual(packet["status"], "facts_ready")
        self.assertEqual(packet["filing_text"], filing_text)
        self.assertEqual(packet["filing_text_chars"], 300_000)
        self.assertFalse(packet["filing_text_truncated"])

    def test_large_filing_override_cannot_exceed_hard_ceiling(self):
        packet = self._fetch_filing_package("x" * 450_001, max_filing_text_chars=500_000)

        self.assertEqual(packet["status"], "content_too_large")
        self.assertFalse(packet["force_allowed"])
        self.assertEqual(packet["max_filing_text_chars"], 450_000)
        self.assertFalse(packet["filing_text_truncated"])
        self.assertNotIn("filing_text", packet)

    def test_normalizer_canonicalizes_chinese_filing_sections_for_the_ui(self):
        context = {
            "filing": {"ticker": "AAPL", "accession_number": "abc", "form": "10-Q", "fiscal_period": "2026-Q2", "period_end": "2026-03-28", "filed_at": "2026-05-01", "source_url": "https://www.sec.gov/Archives/abc"},
            "facts": [{"id": "revenue", "value": 100}],
            "limitations": [],
        }
        claim = {"id": "filing:revenue", "source_url": "https://www.sec.gov/Archives/abc", "accession_number": "abc"}
        raw = {
            "source_claims": [claim],
            "fundamental_conclusion": {"结论": "中文结论"},
            "business_model_report": {
                "revenue_segments": {"项目": [{"名称": "服务", "金额": 40, "收入占比": "40%", "source_claim_ids": ["filing:revenue"]}, {"名称": "硬件", "金额": 60, "收入占比": "60%", "source_claim_ids": ["filing:revenue"]}]},
                "gross_margin_and_moat": {"毛利率": {"value": "55%"}, "护城河解读": "生态"},
                "operating_expenses": {"研发": {"amount": 10, "占收入比例": "10%"}},
                "cash_flow_and_balance_sheet": {"经营现金流": {"value": 60}, "资本开支": {"value": 5}, "自由现金流代理": {"value": 55}, "资本开支占经营现金流": {"value": "8.3%"}},
            },
            "economic_understanding": {
                "data_insight": {"内容": "核心洞察"},
                "capital_allocation": {"内容": "资本回报判断"},
                "investment_thesis": {"论点": "可证伪论点", "thesis_break_conditions": ["服务放缓"]},
            },
            "reported_segments": [{"name": "美洲", "value": 40, "source_claim_ids": ["filing:revenue"]}, {"name": "欧洲", "value": 60, "source_claim_ids": ["filing:revenue"]}],
            "operating_uses": [{"name": "收入", "value": 100, "source_claim_ids": ["filing:revenue"]}, {"name": "营业成本", "value": -50, "source_claim_ids": ["filing:revenue"]}, {"name": "研发", "value": -10, "source_claim_ids": ["filing:revenue"]}, {"name": "销售与营销", "value": -5, "source_claim_ids": ["filing:revenue"]}, {"name": "管理费用", "value": -5, "source_claim_ids": ["filing:revenue"]}, {"name": "营业利润", "value": 30, "source_claim_ids": ["filing:revenue"]}],
            "cash_conversion": {"经营现金流": {"value": 60}, "资本开支": {"value": -5}, "自由现金流代理": {"value": 55}},
            "mda_analysis": {}, "company_specific_kpis": [], "change_classifications": [], "management_commitments": [], "moat_and_competition": {}, "risks_and_verification": [],
        }

        result = fundamental_analysis.normalize_fundamental_interpretation(raw, context)

        self.assertEqual(result["status"], "ready")
        self.assertEqual(result["fundamental_conclusion"]["conclusion"], "中文结论")
        self.assertEqual(result["business_model_report"]["revenue_segments"]["streams"][0]["name"], "服务")
        self.assertEqual(result["business_model_report"]["gross_margin_and_moat"]["gross_margin_percent"], 55.0)
        self.assertEqual(result["economic_understanding"]["investment_thesis"]["thesis"], "可证伪论点")
        self.assertEqual(result["economic_understanding"]["data_insight"]["insight"], "核心洞察")
        self.assertEqual(result["economic_understanding"]["capital_allocation"]["roic_question"], "资本回报判断")
        self.assertEqual(result["sankey"]["status"], "ready")
        self.assertEqual([flow["source"] for flow in result["sankey"]["flows"] if flow["target"] == "Total revenue"], ["服务", "硬件"])

    def test_canonicalizer_normalizes_nvda_insight_and_question_shapes(self):
        result = fundamental_analysis.canonicalize_fundamental_interpretation({
            "economic_understanding": {
                "data_insight": {"insight": "", "assessment": "核心洞察"},
                "next_filing_questions": [
                    {"question": "下一季收入能否兑现？", "source_claim_ids": ["claim:revenue"]},
                    {"question": "资本开支回报如何？", "source_claim_ids": ["claim:capex"]},
                ],
            },
        })

        economics = result["economic_understanding"]
        self.assertEqual(economics["data_insight"]["insight"], "核心洞察")
        self.assertEqual(economics["next_filing_questions"]["questions"], [
            "下一季收入能否兑现？",
            "资本开支回报如何？",
        ])

    def test_normalizer_does_not_mark_missing_core_sections_ready(self):
        context = {"filing": {"ticker": "AAPL", "accession_number": "abc", "form": "10-Q", "fiscal_period": "2026-Q2", "period_end": "2026-03-28", "filed_at": "2026-05-01", "source_url": "https://www.sec.gov/Archives/abc"}, "facts": [], "limitations": []}
        result = fundamental_analysis.normalize_fundamental_interpretation({"source_claims": [{"id": "x", "source_url": "https://www.sec.gov/Archives/abc", "accession_number": "abc"}]}, context)
        self.assertEqual(result["status"], "data_insufficient")
        self.assertTrue(any("核心章节" in item for item in result["limitations"]))

    def test_prompt_requires_economic_understanding_and_falsifiability(self):
        prompt = fundamental_analysis.build_fundamental_prompt({
            "filing": {"ticker": "GOOGL", "accession_number": "abc", "form": "10-Q", "fiscal_period": "2026-Q1", "source_url": "https://www.sec.gov/Archives/abc"},
            "facts": [], "history": {}, "profile": {}, "optional_ir": [], "market_context": {}, "filing_text": "test", "limitations": [],
        })
        self.assertIn("economic_understanding", prompt)
        self.assertIn("business_model_transition", prompt)
        self.assertIn("incremental_economics", prompt)
        self.assertIn("thesis_break_conditions", prompt)
        self.assertIn("next_filing_questions", prompt)

    def test_prompt_requires_the_canonical_nested_ui_schema(self):
        prompt = fundamental_analysis.build_fundamental_prompt({
            "filing": {"ticker": "AAPL", "accession_number": "abc", "form": "10-Q", "fiscal_period": "2026-Q2", "source_url": "https://www.sec.gov/Archives/abc"},
            "facts": [], "history": {}, "profile": {}, "optional_ir": [], "market_context": {}, "filing_text": "test", "limitations": [],
        })
        self.assertIn('"conclusion"', prompt)
        self.assertIn('"streams"', prompt)
        self.assertIn('"operating_cash_flow"', prompt)
        self.assertIn("positive values", prompt)

    def test_persistence_is_idempotent_by_accession(self):
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            db = Path(tmp) / "meowfin.db"
            packet = {"ticker": "GOOGL", "accession_number": "abc", "form": "10-Q", "fiscal_period": "2026-Q1", "period_end": "2026-03-31", "filed_at": "2026-04-30", "status": "facts_ready", "facts": [], "limitations": []}
            persistence.save_filing_packet(db, packet)
            persistence.save_filing_packet(db, {**packet, "status": "interpreted"})
            self.assertEqual(persistence.load_filing_packet(db, "GOOGL", "abc")["status"], "interpreted")
            persistence.save_fundamental_interpretation(db, {**packet, "status": "ready", "generated_at": "2026-05-01T00:00:00+00:00"})
            self.assertEqual(len(persistence.load_fundamental_history(db, "GOOGL")), 1)

    def test_sec_selection_and_fiscal_period_are_accession_aware(self):
        submissions = {"filings": {"recent": {"form": ["8-K", "10-K"], "accessionNumber": ["x", "y"], "filingDate": ["2026-02-01", "2026-01-30"], "reportDate": ["2026-02-01", "2025-12-31"], "primaryDocument": ["x.htm", "y.htm"]}}}
        self.assertEqual(sec_filings.select_latest_supported_filing(submissions)["form"], "10-K")
        self.assertEqual(sec_filings.fiscal_period_for_filing("10-Q", "2025-12-27", [{"fy": 2026, "fp": "Q2"}]), "2026-Q2")

    def test_history_window_and_sankey_are_honest(self):
        history = [{"form": "10-Q", "filed_at": f"2025-{i:02d}-01"} for i in range(1, 11)] + [{"form": "10-K", "filed_at": f"{year}-12-31"} for year in range(2021, 2026)]
        context = fundamental_analysis.build_history_context(history)
        self.assertEqual(len(context["quarters"]), 8)
        self.assertEqual(len(context["annuals"]), 3)
        sankey = fundamental_analysis.reconcile_sankey([{"name": "Ads", "value": 60, "source_claim_ids": ["a"]}, {"name": "Cloud", "value": 40, "source_claim_ids": ["b"]}], [{"name": "Cost", "value": 40, "source_claim_ids": ["c"]}, {"name": "Operating income", "value": 60, "source_claim_ids": ["d"]}], total_revenue=100)
        self.assertEqual(sankey["status"], "ready")

    def test_normalizer_rejects_unsourced_assumptions(self):
        context = {"filing": {"ticker": "GOOGL", "accession_number": "abc", "form": "10-Q", "fiscal_period": "2026-Q1", "period_end": "2026-03-31", "filed_at": "2026-04-30", "source_url": "https://www.sec.gov/Archives/abc"}, "facts": [], "limitations": []}
        result = fundamental_analysis.normalize_fundamental_interpretation({"valuation_assumptions": {"status": "ready", "models": {"x": {"source_claim_ids": ["missing"]}}}}, context)
        self.assertEqual(result["valuation_assumptions"]["status"], "data_insufficient")

    def test_business_prompt_uses_validated_packet_and_cannot_replace_numbers(self):
        context = {
            "filing": {"ticker": "MU", "accession_number": "abc", "source_url": "https://sec.example/mu", "fiscal_period": "2026-Q3"},
            "filing_text": "Management discussion and filing tables.",
            "history": {},
            "profile": {"sector": "Technology"},
        }
        compiled = {
            "compiler_version": "financial_compiler@1.0.0",
            "template_version": "financial_templates@1.0.0",
            "facts": {"revenue": {"value": 100}},
            "revenue_flow": {"status": "ready", "data": {"sources": []}, "issues": []},
            "cash_conversion": {"status": "partial", "data": {}, "issues": []},
            "financial_metrics": {"status": "ready", "data": {"gross_margin_percent": 50}, "issues": []},
        }

        prompt = fundamental_analysis.build_business_interpretation_prompt(context, compiled)

        self.assertIn("VALIDATED FINANCIAL PACKET", prompt)
        self.assertIn("Do not replace, correct, or invent validated numbers", prompt)
        self.assertIn("next_filing_questions", prompt)
        self.assertIn("All investor-facing prose must be Chinese", prompt)

    def test_business_normalizer_attaches_compiled_artifacts_not_codex_sankey(self):
        context = {
            "filing": {"ticker": "MU", "accession_number": "abc", "form": "10-Q", "fiscal_period": "2026-Q3", "period_end": "2026-06-04", "filed_at": "2026-06-20", "source_url": "https://sec.example/mu"},
            "limitations": [],
        }
        compiled = {
            "compiler_version": "financial_compiler@1.0.0",
            "template_version": "financial_templates@1.0.0",
            "template_id": "standard_corporate",
            "revenue_flow": {"status": "ready", "data": {"sources": [{"name": "DRAM", "value": 80}]}, "issues": []},
            "cash_conversion": {"status": "partial", "data": {"operating_cash_flow": 30}, "issues": [{"field": "capex"}]},
            "financial_metrics": {"status": "ready", "data": {"gross_margin_percent": 50}, "issues": []},
            "coverage": {"conflicts": []},
        }
        raw = {
            "fundamental_conclusion": {"conclusion": "长期结论"},
            "business_model_report": {
                "revenue_segments": {"streams": [{"name": "Wrong", "value": 999, "percentage_of_total_revenue": 999, "explanation": "业务解释"}]},
                "gross_margin_and_moat": {"gross_margin_percent": 999, "explanation": "护城河解释"},
                "cash_flow_and_balance_sheet": {"operating_cash_flow": 999, "explanation": "现金解释"},
            },
            "economic_understanding": {"investment_thesis": {"thesis": "可证伪论点"}},
            "reported_segments": [{"name": "Wrong", "value": 999}],
            "operating_uses": [{"name": "Wrong", "value": 999}],
            "cash_conversion": {"operating_cash_flow": 999},
            "sankey": {"status": "ready", "flows": [{"value": 999}]},
            "source_claims": [{"id": "claim:1", "source_url": "https://sec.example/mu", "accession_number": "abc"}],
        }

        result = fundamental_analysis.normalize_business_interpretation(raw, context, compiled)

        self.assertEqual(result["schema_version"], "fundamental-ui-v2")
        self.assertEqual(result["revenue_flow"], compiled["revenue_flow"])
        self.assertEqual(result["cash_conversion"], compiled["cash_conversion"])
        self.assertEqual(result["artifact_statuses"]["revenue_flow"], "ready")
        self.assertEqual(result["artifact_statuses"]["cash_conversion"], "partial")
        self.assertNotIn("sankey", result)
        self.assertNotIn("reported_segments", result)
        self.assertNotIn("operating_uses", result)
        self.assertIsNone(result["business_model_report"]["revenue_segments"]["streams"][0]["value"])
        self.assertIsNone(result["business_model_report"]["gross_margin_and_moat"]["gross_margin_percent"])


if __name__ == "__main__":
    unittest.main()
