import sys
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "meowfin"))

import generation
import news_intelligence
import research_store


def raw_news(state="credible_evidence", body_read=True):
    return {
        "status": "ready",
        "information_cutoff": "2026-07-12T16:30:00-04:00",
        "sources": [{"url": "https://example.com/google-cloud", "publisher": "Example", "published_at": "2026-07-11T10:00:00-04:00", "access_status": "full_text" if body_read else "partial", "body_read": body_read, "source_role": "independent"}],
        "events": [{"event_key": "google-cloud-demand-2026-07", "title": "Cloud demand evidence", "state": state, "source_urls": ["https://example.com/google-cloud"], "chinese_summary": "云需求出现可验证的新证据。", "relevance": "影响未来收入和资本开支。", "impact_path": {"affected_assumption_paths": ["financial_inputs.revenue"], "direction": "up", "mechanism": "订单需求"}, "conditions_to_confirm": ["下一季云收入持续增长"], "conditions_to_disconfirm": ["客户订单取消"]}],
    }


class NewsIntelligenceTests(unittest.TestCase):
    def test_json_parser_keeps_first_complete_object_when_model_adds_trailing_text(self):
        self.assertEqual(generation.parse_json_object('note {"status":"ready"} trailing {not json}'), {"status": "ready"})

    def test_only_news_intelligence_command_enables_web_search(self):
        standard = generation.build_codex_command("codex", Path("out.txt"), web_search=False)
        news = generation.build_codex_command("codex", Path("out.txt"), web_search=True)
        self.assertNotIn("standalone_web_search", standard)
        self.assertIn("standalone_web_search", news)

    def test_prompt_forbids_returning_sources_without_analyzed_events(self):
        prompt = news_intelligence.build_news_intelligence_prompt({"ticker": "NVDA"})
        self.assertIn("Put the complete event analysis inside every source record", prompt)
        self.assertIn("chinese_summary", prompt)

    def test_enriched_source_is_normalized_into_an_event(self):
        payload = raw_news(body_read=False)
        source = payload["sources"][0]
        source.update(payload["events"][0])
        payload["events"] = []

        normalized = news_intelligence.normalize_news_intelligence(payload)

        self.assertEqual(normalized["status"], "ready")
        self.assertEqual(normalized["events"][0]["event_key"], "google-cloud-demand-2026-07")
        self.assertEqual(normalized["events"][0]["source_urls"], [source["url"]])
        self.assertEqual(normalized["events"][0]["evidence_access_state"], "codex_synthesized")

    def test_cli_diagnostic_keeps_the_error_tail_instead_of_the_prompt_header(self):
        stderr = "OpenAI Codex\nuser\n" + ("prompt " * 200) + "ERROR: Selected model is at capacity"
        excerpt = generation.diagnostic_excerpt(stderr, 120)
        self.assertIn("Selected model is at capacity", excerpt)
        self.assertNotIn("OpenAI Codex", excerpt)

    def test_partial_source_cannot_support_credible_evidence(self):
        normalized = news_intelligence.normalize_news_intelligence(raw_news(body_read=False))
        self.assertEqual(normalized["status"], "ready")
        self.assertEqual(normalized["events"][0]["state"], "observation")
        self.assertTrue(normalized["events"][0]["limitations"])

    def test_unread_source_with_complete_codex_synthesis_creates_synthesized_event(self):
        normalized = news_intelligence.normalize_news_intelligence(raw_news(body_read=False))
        self.assertEqual(normalized["events"][0]["evidence_access_state"], "codex_synthesized")
        self.assertEqual(normalized["sources"][0]["evidence_access_state"], "codex_synthesized")

    def test_unread_source_without_summary_or_impact_remains_discovery_only(self):
        raw = raw_news(body_read=False)
        raw["events"][0]["chinese_summary"] = ""
        raw["events"][0]["impact_path"]["mechanism"] = ""
        normalized = news_intelligence.normalize_news_intelligence(raw)
        self.assertEqual(normalized["events"], [])

    def test_success_status_is_normalized_to_ready(self):
        payload = raw_news()
        payload["status"] = "success"
        self.assertEqual(news_intelligence.normalize_news_intelligence(payload)["status"], "ready")

    def test_event_payload_is_accepted_when_cli_uses_an_unrecognized_success_word(self):
        payload = raw_news()
        payload["status"] = "complete"
        self.assertEqual(news_intelligence.normalize_news_intelligence(payload)["status"], "ready")

    def test_second_run_appends_event_revision_without_duplicate_event(self):
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            db = Path(tmp) / "research.db"
            cycle = research_store.open_cycle(db, "GOOGL", "abc", "2026-Q1")
            first = news_intelligence.persist_news_intelligence(db, cycle, "2026-W28", raw_news("observation"))
            second = news_intelligence.persist_news_intelligence(db, cycle, "2026-W29", raw_news("credible_evidence"))
            self.assertEqual(first["events"][0]["event_id"], second["events"][0]["event_id"])
            self.assertEqual(len(research_store.event_revisions(db, first["events"][0]["event_id"])), 2)


if __name__ == "__main__":
    unittest.main()
