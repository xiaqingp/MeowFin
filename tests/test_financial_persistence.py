import sqlite3
import tempfile
import unittest
from pathlib import Path

from meowfin.persistence import (
    filing_repair_runs,
    financial_compilation_history,
    latest_financial_compilation,
    save_filing_repair_run,
    save_financial_compilation,
)


def compilation(version="financial_compiler@1.0.0", revision=1):
    return {
        "ticker": "MU",
        "accession_number": "abc",
        "compiler_version": version,
        "template_version": "financial_templates@1.0.0",
        "revision": revision,
        "status": "ready",
        "candidate_facts": [{"concept": "revenue", "value": 100}],
        "packet": {"facts": {"revenue": {"value": 100}}},
        "validation": {"conflicts": []},
    }


class FinancialPersistenceTests(unittest.TestCase):
    def setUp(self):
        self.tempdir = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.db = Path(self.tempdir.name) / "meowfin.db"

    def tearDown(self):
        self.tempdir.cleanup()

    def test_compiler_versions_are_immutable_and_latest_is_selected(self):
        save_financial_compilation(self.db, compilation())
        save_financial_compilation(
            self.db, compilation(version="financial_compiler@1.1.0")
        )

        latest = latest_financial_compilation(self.db, "MU")
        self.assertEqual(latest["compiler_version"], "financial_compiler@1.1.0")
        self.assertEqual(
            len(financial_compilation_history(self.db, "MU", "abc")), 2
        )

    def test_duplicate_compiler_revision_is_rejected_not_overwritten(self):
        save_financial_compilation(self.db, compilation())
        with self.assertRaises(sqlite3.IntegrityError):
            save_financial_compilation(
                self.db, {**compilation(), "packet": {"changed": True}}
            )
        stored = financial_compilation_history(self.db, "MU", "abc")
        self.assertEqual(stored[0]["packet"]["facts"]["revenue"]["value"], 100)

    def test_latest_can_be_scoped_to_accession(self):
        save_financial_compilation(self.db, compilation())
        save_financial_compilation(
            self.db, {**compilation(revision=2), "accession_number": "def"}
        )
        self.assertEqual(
            latest_financial_compilation(self.db, "MU", "abc")["accession_number"],
            "abc",
        )

    def test_repair_request_and_result_are_auditable(self):
        saved = save_filing_repair_run(
            self.db,
            {
                "ticker": "MU",
                "accession_number": "abc",
                "attempt": 1,
                "prompt_version": "filing_repair@1.0.0",
                "status": "ready",
                "request": {"issues": []},
                "result": {"candidate_facts": []},
            },
        )
        rows = filing_repair_runs(self.db, "MU", "abc")
        self.assertEqual(rows[0]["id"], saved["id"])
        self.assertEqual(rows[0]["request"], {"issues": []})
        self.assertEqual(rows[0]["result"], {"candidate_facts": []})

    def test_only_one_repair_attempt_per_prompt_version_is_allowed(self):
        run = {
            "ticker": "MU",
            "accession_number": "abc",
            "attempt": 1,
            "prompt_version": "filing_repair@1.0.0",
            "status": "failed",
            "request": {"issues": [{"field": "revenue"}]},
            "result": None,
            "error": "missing",
        }
        save_filing_repair_run(self.db, run)
        with self.assertRaises(sqlite3.IntegrityError):
            save_filing_repair_run(self.db, run)


if __name__ == "__main__":
    unittest.main()
