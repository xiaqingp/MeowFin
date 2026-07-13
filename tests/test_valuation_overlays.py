import copy
import sys
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "meowfin"))

import valuation_overlay
import research_pipeline


class ValuationOverlayTests(unittest.TestCase):
    def test_credible_overlay_changes_only_allowed_input_with_ancestry(self):
        inputs = {"free_cash_flow": 1000, "revenue": 10000}
        event = {"state": "credible_evidence", "event_id": 7, "proposed_overlays": [{"target_kind": "2a", "assumption_path": "financial_inputs.free_cash_flow", "before": 1000, "delta": 100, "after": 1100, "rationale": "订单证据"}]}
        result = valuation_overlay.apply_event_overlays(inputs, [event], "2a")
        self.assertEqual(result["inputs"]["free_cash_flow"], 1100)
        self.assertEqual(result["applied"][0]["event_id"], 7)

    def test_observation_never_changes_current_research_value(self):
        inputs = {"free_cash_flow": 1000}
        event = {"state": "observation", "event_id": 7, "proposed_overlays": [{"target_kind": "2a", "assumption_path": "financial_inputs.free_cash_flow", "before": 1000, "delta": 100, "after": 1100}]}
        result = valuation_overlay.apply_event_overlays(inputs, [event], "2a")
        self.assertEqual(result["inputs"], inputs)
        self.assertFalse(result["applied"])

    def test_two_a_and_two_b_keep_distinct_parents(self):
        one_a = {"id": 10, "ticker": "GOOGL", "financial_inputs": {"free_cash_flow": 1000}, "assumptions": {}}
        one_b = {"id": 11, "ticker": "GOOGL", "financial_inputs": {"free_cash_flow": 1000}, "assumptions": {}, "forecast": {"forecast_scenarios": {"base": {"financial_input_overrides": {"free_cash_flow": 1200}}}}}
        event = {"event_id": 7, "state": "credible_evidence", "proposed_overlays": [{"target_kind": "2a", "assumption_path": "financial_inputs.free_cash_flow", "before": 1000, "delta": 100, "after": 1100}, {"target_kind": "2b", "assumption_path": "financial_inputs.free_cash_flow", "before": 1200, "delta": 100, "after": 1300}]}
        result = research_pipeline.build_research_input_sets(one_a, one_b, [event])
        self.assertEqual(result["2a"]["parent_snapshot_ids"], [10])
        self.assertEqual(result["2b"]["parent_snapshot_ids"], [11])
        self.assertEqual(result["2b"]["financial_inputs"]["free_cash_flow"], 1300)

    def test_synthesized_event_can_adjust_both_research_layers(self):
        event = {
            "event_id": 8, "event_key": "nvda-demand", "state": "observation",
            "evidence_access_state": "codex_synthesized", "source_urls": ["https://example.com/nvda"],
            "proposed_overlays": [
                {"target_kind": "2a", "assumption_path": "financial_inputs.free_cash_flow", "before": 100, "delta": -5, "after": 95, "rationale": "需求风险"},
                {"target_kind": "2b", "assumption_path": "financial_inputs.free_cash_flow", "before": 120, "delta": -10, "after": 110, "rationale": "需求风险"},
            ],
        }
        two_a = valuation_overlay.apply_event_overlays({"free_cash_flow": 100}, [event], "2a")
        two_b = valuation_overlay.apply_event_overlays({"free_cash_flow": 120}, [event], "2b")
        self.assertEqual(two_a["inputs"]["free_cash_flow"], 95)
        self.assertEqual(two_b["inputs"]["free_cash_flow"], 110)
        self.assertEqual(two_a["applied"][0]["evidence_access_state"], "codex_synthesized")
        self.assertEqual(two_a["applied"][0]["source_urls"], ["https://example.com/nvda"])

    def test_synthesized_overlay_rejects_inconsistent_arithmetic(self):
        event = {"event_id": 8, "state": "observation", "evidence_access_state": "codex_synthesized", "proposed_overlays": [{"target_kind": "2a", "assumption_path": "financial_inputs.free_cash_flow", "before": 100, "delta": -5, "after": 80}]}
        result = valuation_overlay.apply_event_overlays({"free_cash_flow": 100}, [event], "2a")
        self.assertEqual(result["inputs"]["free_cash_flow"], 100)
        self.assertFalse(result["applied"])

    def test_two_b_inherits_one_b_mixture_when_no_weekly_overlay_applies(self):
        one_b = {"id": 11, "valuation": {"fair_value_range": [131.05, 243.52], "mixture": {"p10": 131.05, "p50": 192.62, "p90": 243.52, "mean": 189.73}}}
        result = research_pipeline.two_b_valuation_without_overlays(one_b)
        self.assertEqual(result["fair_value_range"], [131.05, 243.52])
        self.assertEqual(result["mixture"]["p50"], 192.62)


if __name__ == "__main__":
    unittest.main()
