import sys
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "meowfin"))

import research_api
import research_store
import app
import persistence
from unittest.mock import patch


class ResearchApiTests(unittest.TestCase):
    def test_fundamental_api_exposes_compiler_component_status_and_issues(self):
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            db = Path(tmp) / "research.db"
            persistence.save_fundamental_interpretation(db, {
                "ticker": "MU", "accession_number": "abc", "form": "10-Q", "fiscal_period": "2026-Q3", "filed_at": "2026-06-20", "status": "ready", "schema_version": "fundamental-ui-v2",
                "compiler": {"compiler_version": "financial_compiler@1.0.0", "template_version": "financial_templates@1.0.0", "template_id": "standard_corporate"},
                "artifact_statuses": {"revenue_flow": "partial", "cash_conversion": "ready", "financial_metrics": "ready"},
                "coverage": {"conflicts": [], "artifacts": {"revenue_flow": [{"field": "operating_income"}]}},
                "revenue_flow": {"status": "partial", "data": {"sources": []}, "issues": [{"field": "operating_income"}]},
                "cash_conversion": {"status": "ready", "data": {}, "issues": []},
                "financial_metrics": {"status": "ready", "data": {}, "issues": []},
            })
            with patch.object(app, "DB_PATH", db):
                payload = app.read_fundamental("MU")
            self.assertEqual(payload["artifact_statuses"]["revenue_flow"], "partial")
            self.assertIn("coverage", payload)
            self.assertEqual(payload["revenue_flow"]["issues"][0]["field"], "operating_income")

    def test_read_model_exposes_four_valuation_slots_and_events(self):
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            db = Path(tmp) / "research.db"
            cycle = research_store.open_cycle(db, "GOOGL", "abc", "2026-Q1")
            research_store.save_snapshot(db, {"ticker": "GOOGL", "cycle_id": cycle["id"], "kind": "1a", "information_cutoff": "2026-04-30", "status": "ready", "prompt_version": "p", "model_version": "m", "parent_snapshot_ids": [], "financial_inputs": {}, "assumptions": {}, "valuation": {"fair_value_range": [100, 120]}, "forecast": {}, "source_refs": [], "limitations": []})
            research_store.upsert_event_revision(db, {"ticker": "GOOGL", "event_key": "cloud", "current_status": "observation"}, {"new_status": "observation", "payload": {"title": "Cloud"}})
            value = research_api.read_research(db, "GOOGL")
            self.assertIn("1a", value["valuations"])
            self.assertIn("2b", value["valuations"])
            self.assertEqual(value["events"]["observations"][0]["event_key"], "cloud")

    def test_event_read_model_exposes_published_source_links(self):
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            db = Path(tmp) / "research.db"
            research_store.save_source_document(db, {"canonical_url": "https://example.com/source", "publisher": "Example", "published_at": "2026-07-10T09:30:00-04:00", "retrieved_at": "2026-07-10T10:00:00-04:00", "access_status": "full_text", "body_read": True, "source_role": "independent", "metadata": {}})
            research_store.upsert_event_revision(db, {"ticker": "GOOGL", "event_key": "cloud", "current_status": "credible_evidence", "source_urls": ["https://example.com/source"]}, {"new_status": "credible_evidence", "payload": {"title": "Cloud", "source_urls": ["https://example.com/source"]}})
            event = research_api.read_research(db, "GOOGL")["events"]["credible"][0]
            self.assertEqual(event["sources"][0]["published_at"], "2026-07-10T09:30:00-04:00")
            self.assertEqual(event["sources"][0]["url"], "https://example.com/source")

    def test_event_read_model_exposes_synthesized_evidence_state(self):
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            db = Path(tmp) / "research.db"
            research_store.upsert_event_revision(db, {"ticker": "NVDA", "event_key": "demand", "current_status": "observation", "evidence_access_state": "codex_synthesized", "source_urls": ["https://example.com/nvda"]}, {"new_status": "observation", "payload": {"title": "Demand", "evidence_access_state": "codex_synthesized", "source_urls": ["https://example.com/nvda"]}})
            event = research_api.read_research(db, "NVDA")["events"]["observations"][0]
            self.assertEqual(event["evidence_access_state"], "codex_synthesized")

    def test_read_model_distinguishes_completed_empty_news_run_from_not_generated(self):
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            db = Path(tmp) / "research.db"
            cycle = research_store.open_cycle(db, "NVDA", "abc", "2027-Q1")
            research_store.save_news_run(db, {
                "ticker": "NVDA", "cycle_id": cycle["id"], "week_key": "2026-W28", "revision": 1,
                "cutoff_at": "2026-07-12", "status": "ready", "prompt_version": "p", "error": None,
                "result": {"status": "ready", "sources": [{"url": "https://example.com", "access_status": "inaccessible", "body_read": False}], "events": [], "limitations": []},
            })

            news = research_api.read_research(db, "NVDA")["news_intelligence"]

            self.assertEqual(news["status"], "ready")
            self.assertEqual(news["source_count"], 1)
            self.assertEqual(news["readable_source_count"], 0)
            self.assertEqual(news["event_count"], 0)


if __name__ == "__main__":
    unittest.main()
