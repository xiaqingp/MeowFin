import sys
import unittest
from pathlib import Path
from unittest.mock import patch


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "meowfin"))

import app
import api_endpoints
import generation


class ResearchGenerationJobTests(unittest.TestCase):
    def test_large_filing_api_creates_an_explicit_override_job(self):
        calls = []
        services = {"create_generation_job": lambda tickers, allow_large_filing=False, mode="full": calls.append((tickers, allow_large_filing, mode)) or {"tickers": tickers, "allow_large_filing": allow_large_filing, "mode": mode}}

        payload, status = api_endpoints.handle_post("/api/jobs/generate-large-filing/META", services)

        self.assertEqual(status, 202)
        self.assertEqual(calls, [(["META"], True, "large_filing_only")])
        self.assertTrue(payload["allow_large_filing"])

    def test_large_filing_job_propagates_override_only_to_filing_stage(self):
        job_id = "test-large-filing-job"
        app.JOBS[job_id] = {"id": job_id, "tickers": ["META"], "allow_large_filing": True, "status": "queued", "results": [], "current_ticker": None, "started_at": None, "finished_at": None, "error": None}
        calls = []
        try:
            with patch.object(app, "ensure_filing_research_snapshots", side_effect=lambda ticker, allow_large_filing=False: calls.append(("filing", ticker, allow_large_filing)) or {"status": "ready", "one_a": {"valuation": {}}, "one_b": {"valuation": {}}}), patch.object(app, "ensure_news_intelligence", side_effect=lambda ticker: calls.append(("weekly", ticker)) or {"status": "ready"}), patch.object(app, "build_report", return_value={"ticker": "META", "valuation": {}, "value_analysis": {}}), patch.object(app, "read_fundamental", return_value={"history": []}), patch.object(app, "save_report_record"):
                app.run_generation_job(job_id)
            self.assertEqual(calls, [("filing", "META", True), ("weekly", "META")])
        finally:
            app.JOBS.pop(job_id, None)
            app.RUNNING_TICKERS.discard("META")

    def test_large_filing_job_stops_after_the_durable_filing_interpretation(self):
        job_id = "test-large-filing-only-job"
        app.JOBS[job_id] = {"id": job_id, "tickers": ["META"], "allow_large_filing": True, "mode": "large_filing_only", "status": "queued", "results": [], "current_ticker": None, "started_at": None, "finished_at": None, "error": None}
        try:
            with patch.object(app, "ensure_fundamental_baseline", return_value={"ticker": "META", "status": "ready", "fundamental_conclusion": {"conclusion": "完整财报解读"}}) as baseline, patch.object(app, "ensure_filing_research_snapshots", side_effect=AssertionError("large filing override must not start P2/P3")), patch.object(app, "ensure_news_intelligence", side_effect=AssertionError("large filing override must not start P4")), patch.object(app, "build_report", return_value={"ticker": "META", "valuation": {}, "value_analysis": {}}), patch.object(app, "read_fundamental", return_value={"history": []}), patch.object(app, "save_report_record"):
                app.run_generation_job(job_id)
            baseline.assert_called_once_with("META", force=True, allow_large_filing=True)
            self.assertEqual(app.JOBS[job_id]["status"], "complete")
            self.assertTrue(app.JOBS[job_id]["results"][0]["ok"])
        finally:
            app.JOBS.pop(job_id, None)
            app.RUNNING_TICKERS.discard("META")

    def test_runtime_metadata_reads_local_codex_model_configuration(self):
        metadata = generation.codex_runtime_metadata("model = \"gpt-5.6-sol\"\nmodel_reasoning_effort = \"medium\"\n")
        self.assertEqual(metadata["model"], "gpt-5.6-sol")
        self.assertEqual(metadata["reasoning_effort"], "medium")

    def test_ready_filing_suppresses_stale_oversized_filing_report_error(self):
        cached = {"ticker": "META", "valuation": {"value_status": "data_insufficient"}, "value_analysis": {"ok": False, "error": "原始 filing 规范化后为 403,086 字符，超过 240,000 字符的单文档 Codex 上限；未生成部分解读。"}}
        with patch.object(app, "load_latest_report", return_value=cached), patch.object(app, "fetch_quote", return_value={"price": 1}), patch.object(app, "sec_financials", return_value=None), patch.object(app, "read_fundamental", return_value={"status": "ready", "fundamental_conclusion": {"conclusion": "已生成"}}):
            result = app.read_report_for_ui("META")
        self.assertEqual(result["offline_status"], "filing_ready")
        self.assertNotIn("240,000", result["offline_message"])

    def test_existing_ready_oversized_filing_is_reused_by_normal_generation(self):
        packet = {"ticker": "META", "accession_number": "meta-q1", "status": "content_too_large", "limitations": ["超过 240,000"]}
        existing = {"ticker": "META", "accession_number": "meta-q1", "status": "ready", "fundamental_conclusion": {"conclusion": "已生成"}}
        with patch.object(app, "latest_filing_package", return_value=packet), patch.object(app.persistence, "save_filing_packet"), patch.object(app.persistence, "load_latest_fundamental_baseline", return_value=existing):
            result = app.ensure_fundamental_baseline("META")
        self.assertIs(result, existing)

    def test_generate_job_runs_filing_then_weekly_research(self):
        job_id = "test-research-job"
        app.JOBS[job_id] = {"id": job_id, "tickers": ["AAPL"], "status": "queued", "results": [], "current_ticker": None, "started_at": None, "finished_at": None, "error": None}
        calls = []
        try:
            with patch.object(app, "ensure_filing_research_snapshots", side_effect=lambda ticker: calls.append(("filing", ticker)) or {"status": "ready", "one_a": {"valuation": {}}, "one_b": {"valuation": {}}}), patch.object(app, "ensure_news_intelligence", side_effect=lambda ticker: calls.append(("weekly", ticker)) or {"status": "ready"}), patch.object(app, "current_baseline_for_generation", return_value={"status": "ready", "valuation": {}}), patch.object(app, "build_report", return_value={"ticker": "AAPL", "valuation": {}, "value_analysis": {}}), patch.object(app, "read_fundamental", return_value={"history": []}), patch.object(app, "save_report_record"):
                app.run_generation_job(job_id)
            self.assertEqual(calls, [("filing", "AAPL"), ("weekly", "AAPL")])
            self.assertEqual(app.JOBS[job_id]["status"], "complete")
        finally:
            app.JOBS.pop(job_id, None)
            app.RUNNING_TICKERS.discard("AAPL")


if __name__ == "__main__":
    unittest.main()
