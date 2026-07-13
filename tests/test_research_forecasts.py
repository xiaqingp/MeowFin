import copy
import sys
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "meowfin"))

import forecast_engine
import research_pipeline
import research_store
import valuation_engine


def baseline_assumptions():
    claim = {"id": "filing-claim", "source_url": "https://www.sec.gov/Archives/example", "as_of": "2026-03-31"}
    return {
        "status": "ready",
        "source_claims": [claim],
        "required_margin_of_safety": {"ideal_discount": 0.25, "acceptable_discount": 0.12, "source_claim_ids": [claim["id"]]},
        "models": {
            "conservative_fcf_floor": {"applicable": True, "multiples": [14, 18], "source_claim_ids": [claim["id"]]},
            "owner_earnings": {"applicable": True, "maintenance_capex": 300, "multiples": [18, 24], "source_claim_ids": [claim["id"]]},
            "multistage_dcf": {"applicable": True, "source_claim_ids": [claim["id"]], "scenarios": {
                "bear": {"base_cash_flow": 700, "stage1_growth": 0.02, "stage2_growth": 0.01, "terminal_growth": 0.01, "discount_rate": 0.11},
                "base": {"base_cash_flow": 1000, "stage1_growth": 0.07, "stage2_growth": 0.03, "terminal_growth": 0.02, "discount_rate": 0.09},
                "bull": {"base_cash_flow": 1100, "stage1_growth": 0.10, "stage2_growth": 0.04, "terminal_growth": 0.025, "discount_rate": 0.085},
            }},
            "eps_multiple": {"applicable": True, "multiples": [18, 25], "source_claim_ids": [claim["id"]]},
            "relative_valuation": {"applicable": True, "fcf_yield_thresholds": [5, 3], "source_claim_ids": [claim["id"]]},
        },
    }


def financials():
    return {"values": {"free_cash_flow": 1000, "net_income": 1200, "revenue": 10000, "operating_cash_flow": 1800, "capex": 600, "equity": 5000, "shares": 10, "eps": 120}}


def dcf(cash_flow):
    return {"base_cash_flow": cash_flow, "stage1_growth": 0.07, "stage2_growth": 0.03, "terminal_growth": 0.02, "discount_rate": 0.09}


class FilingForecastTests(unittest.TestCase):
    def test_normalizes_ready_forecast_status_variants_as_ready(self):
        raw = {
            "status": "ready_frozen_1b_forecast", "information_cutoff": "2026-04-30", "next_quarter_target_date": "2026-06-30", "six_month_target_date": "2026-09-30", "twelve_month_target_date": "2027-03-31",
            "scenarios": {label: {"probability": probability, "probability_derivation": "支持证据：x；反向证据：y；改变条件：z", "financial_input_overrides": {"free_cash_flow": cash_flow}, "dcf_overrides": dcf(cash_flow)} for label, probability, cash_flow in (("bear", 0.25, 700), ("base", 0.50, 1000), ("bull", 0.25, 1400))},
        }
        self.assertEqual(forecast_engine.normalize_filing_forecast(raw)["status"], "ready")

    def test_mixture_summary_returns_known_uniform_mixture_quantiles(self):
        scenarios = {
            "bear": {"probability": 0.30, "valuation": {"fair_value_range": [75.95, 241.25]}},
            "base": {"probability": 0.50, "valuation": {"fair_value_range": [139.44, 251.50]}},
            "bull": {"probability": 0.20, "valuation": {"fair_value_range": [161.94, 282.25]}},
        }
        summary = forecast_engine.mixture_summary(scenarios)
        self.assertEqual(summary["p10"], 131.05)
        self.assertEqual(summary["p50"], 192.62)
        self.assertEqual(summary["p90"], 243.52)
        self.assertEqual(summary["mean"], 189.73)

    def test_one_a_accepts_filing_scenarios_without_research_probabilities(self):
        result = valuation_engine.valuation_from_inputs(
            valuation_engine.valuation_inputs({"price": 100, "market_stats": {}}, financials()),
            baseline_assumptions(),
            valuation_kind="1a",
        )
        self.assertEqual(result["assumption_source"], "quarterly_fundamental_baseline")
        self.assertIsNone(result["scenario_dcf"]["probability_weighted_value"])

    def test_one_b_requires_probability_derivation_and_target_dates(self):
        payload = forecast_engine.normalize_filing_forecast({
            "status": "ready",
            "information_cutoff": "2026-04-30T20:00:00-04:00",
            "next_quarter_target_date": "2026-07-31",
            "six_month_target_date": "2026-10-31",
            "twelve_month_target_date": "2027-04-30",
            "scenarios": {
                "bear": {"probability": 0.25, "probability_derivation": "competitive pressure", "financial_input_overrides": {"free_cash_flow": 850}, "dcf_overrides": dcf(850)},
                "base": {"probability": 0.50, "probability_derivation": "filing trend persists", "financial_input_overrides": {"free_cash_flow": 1100}, "dcf_overrides": dcf(1100)},
                "bull": {"probability": 0.25, "probability_derivation": "cloud margin expands", "financial_input_overrides": {"free_cash_flow": 1300}, "dcf_overrides": dcf(1300)},
            },
        })
        self.assertEqual(payload["status"], "ready")
        broken = copy.deepcopy(payload)
        del broken["scenarios"]["base"]["probability_derivation"]
        self.assertEqual(forecast_engine.normalize_filing_forecast(broken)["status"], "data_insufficient")

    def test_one_b_accepts_structured_probability_derivation(self):
        raw = {"status": "ready", "information_cutoff": "2026-04-30T20:00:00-04:00", "next_quarter_target_date": "2026-07-31", "six_month_target_date": "2026-10-31", "twelve_month_target_date": "2027-04-30", "scenarios": {}}
        for label, probability in (("bear", 0.25), ("base", 0.50), ("bull", 0.25)):
            raw["scenarios"][label] = {"probability": probability, "probability_derivation": {"supporting_evidence": "support", "contrary_evidence": "contrary", "conditions_that_would_change_the_scenario": "condition"}, "financial_input_overrides": {"free_cash_flow": 1000}, "dcf_overrides": dcf(1000)}
        result = forecast_engine.normalize_filing_forecast(raw)
        self.assertEqual(result["status"], "ready")
        self.assertIn("support", result["scenarios"]["base"]["probability_derivation"])

    def test_one_b_builds_weighted_forecast_from_initial_probabilities(self):
        forecast = forecast_engine.normalize_filing_forecast({
            "status": "ready", "information_cutoff": "2026-04-30T20:00:00-04:00",
            "next_quarter_target_date": "2026-07-31", "six_month_target_date": "2026-10-31", "twelve_month_target_date": "2027-04-30",
            "scenarios": {
                "bear": {"probability": 0.25, "probability_derivation": "downside", "financial_input_overrides": {"free_cash_flow": 850}, "dcf_overrides": dcf(850)},
                "base": {"probability": 0.50, "probability_derivation": "base", "financial_input_overrides": {"free_cash_flow": 1100}, "dcf_overrides": dcf(1100)},
                "bull": {"probability": 0.25, "probability_derivation": "upside", "financial_input_overrides": {"free_cash_flow": 1300}, "dcf_overrides": dcf(1300)},
            },
        })
        result = forecast_engine.build_one_b_valuation(
            valuation_engine.valuation_inputs({"price": 100, "market_stats": {}}, financials()),
            baseline_assumptions(),
            forecast,
        )
        self.assertEqual(result["valuation_kind"], "1b")
        self.assertEqual(set(result["forecast_scenarios"]), {"bear", "base", "bull"})
        self.assertIsInstance(result["forecast_weighted_value"], float)
        self.assertEqual(len(result["fair_value_range"]), 2)

    def test_one_b_requires_dcf_override_and_produces_distinct_scenario_values(self):
        raw = {"status": "ready", "information_cutoff": "2026-04-30T20:00:00-04:00", "next_quarter_target_date": "2026-07-31", "six_month_target_date": "2026-10-31", "twelve_month_target_date": "2027-04-30", "scenarios": {}}
        for label, probability, cash_flow, growth in (("bear", 0.25, 700, 0.02), ("base", 0.50, 1000, 0.07), ("bull", 0.25, 1400, 0.12)):
            raw["scenarios"][label] = {"probability": probability, "probability_derivation": label, "financial_input_overrides": {"free_cash_flow": cash_flow, "operating_cash_flow": cash_flow + 300, "net_income": cash_flow + 200, "eps": cash_flow / 10}, "dcf_overrides": {"base_cash_flow": cash_flow, "stage1_growth": growth, "stage2_growth": growth / 2, "terminal_growth": 0.02, "discount_rate": 0.09}}
        result = forecast_engine.build_one_b_valuation(valuation_engine.valuation_inputs({"price": 100, "market_stats": {}}, financials()), baseline_assumptions(), raw)
        mids = [result["forecast_scenarios"][label]["fair_value_midpoint"] for label in ("bear", "base", "bull")]
        self.assertEqual(len(set(mids)), 3)
        self.assertLess(result["fair_value_range"][0], result["fair_value_range"][1])
        del raw["scenarios"]["base"]["dcf_overrides"]
        self.assertEqual(forecast_engine.normalize_filing_forecast(raw)["status"], "data_insufficient")

    def test_filing_cycle_persists_separate_one_a_and_one_b_snapshots(self):
        import tempfile
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            db_path = Path(tmp) / "research.db"
            baseline = {"ticker": "GOOGL", "accession_number": "abc", "fiscal_period": "2026-Q1", "filed_at": "2026-04-30", "valuation_assumptions": baseline_assumptions(), "source_claims": baseline_assumptions()["source_claims"]}
            forecast = {"status": "ready", "information_cutoff": "2026-04-30T20:00:00-04:00", "next_quarter_target_date": "2026-07-31", "six_month_target_date": "2026-10-31", "twelve_month_target_date": "2027-04-30", "scenarios": {
                "bear": {"probability": 0.25, "probability_derivation": "downside", "financial_input_overrides": {"free_cash_flow": 850}, "dcf_overrides": dcf(850)},
                "base": {"probability": 0.50, "probability_derivation": "base", "financial_input_overrides": {"free_cash_flow": 1100}, "dcf_overrides": dcf(1100)},
                "bull": {"probability": 0.25, "probability_derivation": "upside", "financial_input_overrides": {"free_cash_flow": 1300}, "dcf_overrides": dcf(1300)},
            }}
            result = research_pipeline.persist_filing_valuations(db_path, baseline, valuation_engine.valuation_inputs({"price": 100, "market_stats": {}}, financials()), forecast)
            self.assertEqual(result["one_a"]["kind"], "1a")
            self.assertEqual(result["one_b"]["kind"], "1b")
            self.assertEqual(research_store.latest_snapshot(db_path, "GOOGL", "1a")["id"], result["one_a"]["id"])

    def test_filing_snapshots_preserve_compiled_input_ancestry(self):
        import tempfile
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            db_path = Path(tmp) / "research.db"
            baseline = {"ticker": "GOOGL", "accession_number": "abc", "fiscal_period": "2026-Q1", "filed_at": "2026-04-30", "valuation_assumptions": baseline_assumptions(), "source_claims": []}
            inputs = valuation_engine.valuation_inputs({"price": 100, "market_stats": {}}, financials())
            inputs.update({
                "status": "ready",
                "coverage": {"conflicts": []},
                "invalid_inputs": [],
                "source_refs": {
                    "revenue": {"source_kind": "sec_xbrl", "accession_number": "abc"},
                    "price": {"source": "Yahoo chart", "as_of": "2026-04-30"},
                },
            })
            forecast = {"status": "ready", "information_cutoff": "2026-04-30T20:00:00-04:00", "next_quarter_target_date": "2026-07-31", "six_month_target_date": "2026-10-31", "twelve_month_target_date": "2027-04-30", "scenarios": {
                "bear": {"probability": 0.25, "probability_derivation": "downside", "financial_input_overrides": {"free_cash_flow": 850}, "dcf_overrides": dcf(850)},
                "base": {"probability": 0.50, "probability_derivation": "base", "financial_input_overrides": {"free_cash_flow": 1100}, "dcf_overrides": dcf(1100)},
                "bull": {"probability": 0.25, "probability_derivation": "upside", "financial_input_overrides": {"free_cash_flow": 1300}, "dcf_overrides": dcf(1300)},
            }}

            result = research_pipeline.persist_filing_valuations(
                db_path, baseline, inputs, forecast
            )

            self.assertEqual(result["one_a"]["source_refs"], inputs["source_refs"])
            self.assertEqual(result["one_b"]["source_refs"], inputs["source_refs"])
            self.assertEqual(result["one_a"]["financial_inputs"]["coverage"], {"conflicts": []})


if __name__ == "__main__":
    unittest.main()
