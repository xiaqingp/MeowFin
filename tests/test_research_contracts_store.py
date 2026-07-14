import sys
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "meowfin"))

import research_contracts
import research_store


def snapshot(kind: str, cycle_id: int, as_of: str, *, parent_ids=None):
    return {
        "ticker": "GOOGL",
        "cycle_id": cycle_id,
        "kind": kind,
        "as_of": as_of,
        "information_cutoff": as_of,
        "target_date": "2027-03-31",
        "status": "ready",
        "prompt_version": "test-v1",
        "model_version": "model-v1",
        "parent_snapshot_ids": parent_ids or [],
        "financial_inputs": {"revenue": 100},
        "assumptions": {},
        "valuation": {"fair_value_range": [100, 120]},
        "forecast": {},
        "source_refs": [],
        "limitations": [],
    }


class ResearchContractsTests(unittest.TestCase):
    def test_probability_delta_requires_ancestry_and_total_one(self):
        value = {
            "before": {"bear": 0.25, "base": 0.50, "bull": 0.25},
            "delta": {"bear": 0.05, "base": -0.05, "bull": 0.0},
            "after": {"bear": 0.30, "base": 0.45, "bull": 0.25},
        }
        self.assertEqual(research_contracts.validate_probabilities(value)["status"], "ready")
        value["after"]["bull"] = 0.30
        self.assertEqual(research_contracts.validate_probabilities(value)["status"], "invalid")

    def test_week_key_uses_eastern_time(self):
        before = datetime(2026, 7, 13, 20, 29, tzinfo=timezone.utc)
        after = datetime(2026, 7, 13, 20, 31, tzinfo=timezone.utc)
        self.assertIsNone(research_contracts.weekly_due_key(before))
        self.assertEqual(research_contracts.weekly_due_key(after), "2026-W29")


class ResearchStoreTests(unittest.TestCase):
    def test_cycles_snapshots_events_and_runs_are_append_only(self):
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            db = Path(tmp) / "meowfin.db"
            research_store.init_research_schema(db)
            cycle = research_store.open_cycle(db, "GOOGL", "0001", "2026-Q1")
            same_cycle = research_store.open_cycle(db, "GOOGL", "0001", "2026-Q1")
            self.assertEqual(cycle["id"], same_cycle["id"])

            first = research_store.save_snapshot(db, snapshot("2a", cycle["id"], "2026-07-06T20:30:00+00:00"))
            second = research_store.save_snapshot(db, snapshot("2a", cycle["id"], "2026-07-13T20:30:00+00:00", parent_ids=[first["id"]]))
            self.assertNotEqual(first["id"], second["id"])
            self.assertEqual(research_store.latest_snapshot(db, "GOOGL", "2a")["id"], second["id"])

            event = research_store.upsert_event_revision(
                db,
                {"ticker": "GOOGL", "event_key": "cloud-capex", "current_status": "observation"},
                {"news_run_id": None, "prior_status": None, "new_status": "observation", "payload": {"headline_zh": "云资本开支"}},
            )
            revised = research_store.upsert_event_revision(
                db,
                {"ticker": "GOOGL", "event_key": "cloud-capex", "current_status": "credible_evidence"},
                {"news_run_id": None, "prior_status": "observation", "new_status": "credible_evidence", "payload": {"headline_zh": "云资本开支获得新证据"}},
            )
            self.assertEqual(event["id"], revised["id"])
            self.assertEqual(len(research_store.event_revisions(db, event["id"])), 2)

            run = research_store.save_codex_run(db, {
                "ticker": "GOOGL", "entity_type": "news", "entity_id": "run-1",
                "prompt_id": "weekly_news_intelligence", "prompt_version": "1.0.0",
                "prompt_hash": "a", "context_hash": "b", "requested_model": "configured_default",
                "cli_version": "0.144", "web_search": True, "information_cutoff": "2026-07-13T20:30:00+00:00",
                "timeout_seconds": 600, "status": "ready", "started_at": "2026-07-13T20:30:00+00:00",
                "finished_at": "2026-07-13T20:35:00+00:00", "output_hash": "c", "diagnostics": {},
            })
            self.assertEqual(run["prompt_id"], "weekly_news_intelligence")

    def test_news_sources_overlays_reviews_and_versions_round_trip(self):
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            db = Path(tmp) / "meowfin.db"
            cycle = research_store.open_cycle(db, "GOOGL", "0002", "2026-Q2")
            run = research_store.save_news_run(db, {
                "ticker": "GOOGL", "cycle_id": cycle["id"], "week_key": "2026-W29", "revision": 1,
                "cutoff_at": "2026-07-13T20:30:00+00:00", "status": "ready", "prompt_version": "1.0.0",
                "result": {"economic_events": []}, "error": None,
            })
            self.assertEqual(research_store.latest_news_run(db, "GOOGL", "2026-W29")["id"], run["id"])

            source = research_store.save_source_document(db, {
                "canonical_url": "https://example.com/news", "publisher": "Example", "published_at": "2026-07-12",
                "retrieved_at": "2026-07-13", "access_status": "full_text", "body_read": True,
                "source_role": "independent_reporting", "content_hash": "abc", "metadata": {"title": "Example news"},
            })
            self.assertTrue(source["body_read"])

            event = research_store.upsert_event_revision(
                db, {"ticker": "GOOGL", "event_key": "contract", "current_status": "credible_evidence"},
                {"news_run_id": run["id"], "prior_status": None, "new_status": "credible_evidence", "payload": {}},
            )
            overlay = research_store.save_overlay(db, {
                "ticker": "GOOGL", "cycle_id": cycle["id"], "event_id": event["id"], "target_kind": "2a",
                "assumption_path": "financial_inputs.revenue", "status": "active", "change": {"old_value": 100, "new_value": 110},
                "valid_from": "2026-07-13T20:30:00+00:00", "valid_to": None,
            })
            self.assertEqual(research_store.active_overlays(db, "GOOGL", "2a")[0]["id"], overlay["id"])

            snap = research_store.save_snapshot(db, snapshot("1b", cycle["id"], "2026-06-30T20:30:00+00:00"))
            review = research_store.save_review(db, {
                "ticker": "GOOGL", "snapshot_id": snap["id"], "review_type": "weekly_process", "as_of": "2026-07-13",
                "matured": False, "metrics": {"direction": "not_testable"}, "explanation": {},
            })
            self.assertFalse(review["matured"])

            version = research_store.save_prompt_version(db, {
                "prompt_id": "weekly_news_intelligence", "version": "1.0.0", "status": "active",
                "content_hash": "prompt-hash", "content": {"rules": []}, "parent_version": None,
            })
            proposal = research_store.save_improvement_proposal(db, {
                "ticker": "GOOGL", "scope": "company", "proposal_type": "prompt", "target_id": version["id"],
                "status": "proposed", "proposal": {"instruction_zh": "测试"}, "evaluation": {},
            })
            self.assertEqual(proposal["status"], "proposed")


if __name__ == "__main__":
    unittest.main()
