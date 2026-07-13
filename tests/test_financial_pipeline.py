import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from meowfin import persistence

import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "meowfin"))

import app


PACKET = {
    "ticker": "MU",
    "accession_number": "abc",
    "form": "10-Q",
    "fiscal_period": "2026-Q3",
    "period_end": "2026-06-04",
    "filed_at": "2026-06-20",
    "source_url": "https://sec.example/mu",
    "status": "facts_ready",
    "facts": [{"id": "revenue", "value": 100, "unit": "USD"}],
    "filing_text": "Revenue table and management discussion.",
    "sections": [
        {"label": "income statement", "text": "Revenue was 100."},
    ],
    "limitations": [],
}
PROFILE = {"ticker": "MU", "sector": "Technology", "industry": "Semiconductors"}


def candidate(concept, value, dimensions=None):
    return {
        "concept": concept,
        "value": value,
        "unit": "USD",
        "period": {"kind": "quarter", "fiscal_period": "2026-Q3"},
        "dimensions": dimensions or {},
        "provenance": {
            "source_kind": "codex_candidate",
            "source_url": PACKET["source_url"],
            "accession_number": PACKET["accession_number"],
            "source_section": "income statement",
            "source_claim_ids": [f"claim:{concept}"],
        },
        "fact_type": "reported_fact",
    }


class SequenceRunner:
    def __init__(self, results):
        self.results = iter(results)
        self.labels = []

    def __call__(self, prompt, *, timeout, label, **kwargs):
        self.labels.append(label)
        return next(self.results)


def extraction_result_missing_uses():
    return {
        "ok": True,
        "data": {
            "candidate_facts": [
                candidate("revenue", 60, {"product": "DRAM"}),
                candidate("revenue", 40, {"product": "NAND"}),
                candidate("net_income", 20),
            ],
            "limitations": [],
        },
    }


def repair_result_still_missing():
    return {"ok": True, "data": {"candidate_facts": [], "limitations": ["uses absent"]}}


def interpretation_result():
    return {
        "ok": True,
        "data": {
            "fundamental_conclusion": {"conclusion": "公司具备长期研究价值。"},
            "economic_understanding": {
                "investment_thesis": {"thesis": "盈利能力需要后续财报验证。"}
            },
            "source_claims": [],
        },
    }


class FinancialPipelineTests(unittest.TestCase):
    def setUp(self):
        self.tempdir = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.db = Path(self.tempdir.name) / "meowfin.db"

    def tearDown(self):
        self.tempdir.cleanup()

    def test_pipeline_repairs_once_then_persists_partial_if_still_invalid(self):
        runner = SequenceRunner(
            [
                extraction_result_missing_uses(),
                repair_result_still_missing(),
                interpretation_result(),
            ]
        )
        with patch.object(app, "DB_PATH", self.db):
            result = app.compile_filing_financials(
                "MU", PACKET, PROFILE, runner=runner
            )

        self.assertEqual(runner.labels.count("Codex CLI filing fact repair"), 1)
        self.assertEqual(result["revenue_flow"]["status"], "partial")
        self.assertEqual(
            len(persistence.filing_repair_runs(self.db, "MU", "abc")), 1
        )
        self.assertEqual(
            len(persistence.financial_compilation_history(self.db, "MU", "abc")),
            2,
        )
        self.assertEqual(result["schema_version"], "fundamental-ui-v2")
        self.assertIsNotNone(persistence.load_latest_fundamental_baseline(self.db, "MU"))

    def test_pipeline_without_repair_makes_only_extraction_and_interpretation_calls(self):
        runner = SequenceRunner(
            [extraction_result_missing_uses(), interpretation_result()]
        )
        with patch.object(app, "DB_PATH", self.db):
            result = app.compile_filing_financials(
                "MU", PACKET, PROFILE, runner=runner, allow_repair=False
            )
        self.assertEqual(
            runner.labels,
            [
                "Codex CLI filing fact extraction",
                "Codex CLI quarterly business interpretation",
            ],
        )
        self.assertEqual(result["revenue_flow"]["status"], "partial")

    def test_read_fundamental_never_downloads_or_runs_compilation(self):
        with patch.object(app, "DB_PATH", self.db), patch.object(
            app.persistence, "load_latest_fundamental_baseline", return_value=None
        ), patch.object(
            app, "latest_filing_package", side_effect=AssertionError("read must not download")
        ), patch.object(
            app, "compile_filing_financials", side_effect=AssertionError("read must not compile")
        ):
            result = app.read_fundamental("MU")
        self.assertEqual(result["ticker"], "MU")
        self.assertEqual(result["status"], "not_generated")


if __name__ == "__main__":
    unittest.main()
