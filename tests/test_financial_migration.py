import tempfile
import unittest
from pathlib import Path

from meowfin import persistence


class FinancialMigrationTests(unittest.TestCase):
    def setUp(self):
        self.tempdir = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.db = Path(self.tempdir.name) / "meowfin.db"

    def tearDown(self):
        self.tempdir.cleanup()

    @staticmethod
    def packet(ticker, *, accession=None, raw=True):
        return {
            "ticker": ticker,
            "accession_number": accession or f"{ticker.lower()}-new",
            "form": "10-Q",
            "fiscal_period": "2026-Q2",
            "period_end": "2026-06-30",
            "filed_at": "2026-07-10",
            "source_url": f"https://sec.example/{ticker.lower()}",
            "status": "facts_ready",
            "facts": [],
            "sections": [{"label": "income statement", "text": "Revenue table"}],
            "filing_text": "Complete stored filing text" if raw else None,
        }

    def test_migration_uses_only_active_watchlist_and_preserves_history(self):
        from meowfin.financial_migration import migrate_active_watchlist

        persistence.save_watchlist(self.db, ["MU", "AAPL", "META"])
        persistence.save_watchlist(self.db, ["MU", "AAPL"])
        for ticker in ("MU", "AAPL", "META"):
            persistence.save_filing_packet(self.db, self.packet(ticker))
        persistence.save_fundamental_interpretation(
            self.db,
            {
                "ticker": "MU",
                "accession_number": "old-accession",
                "fiscal_period": "2026-Q1",
                "filed_at": "2026-04-20",
                "status": "ready",
            },
        )
        called = []

        def compile_fn(ticker, packet, profile, **kwargs):
            called.append(ticker)
            return {"ticker": ticker, "status": "ready", "schema_version": "fundamental-ui-v2"}

        result = migrate_active_watchlist(
            self.db,
            runner=lambda *args, **kwargs: self.fail("fake compiler owns runner"),
            _compile=compile_fn,
        )

        self.assertEqual([item["ticker"] for item in result["items"]], ["MU", "AAPL"])
        self.assertEqual(called, ["MU", "AAPL"])
        self.assertIsNone(persistence.latest_financial_compilation(self.db, "META"))
        self.assertIsNotNone(
            persistence.load_fundamental_interpretation(self.db, "MU", "old-accession")
        )

    def test_missing_legacy_raw_filing_becomes_partial_without_redownload(self):
        from meowfin.financial_migration import migrate_active_watchlist

        persistence.save_filing_packet(self.db, self.packet("MU", raw=False))

        def runner(*args, **kwargs):
            self.fail("missing stored raw filing must not run Codex")

        result = migrate_active_watchlist(self.db, runner=runner, ticker="MU")

        self.assertEqual(result["items"][0]["status"], "partial")
        self.assertIn("raw_filing_unavailable", result["items"][0]["issue_codes"])
        self.assertIsNotNone(persistence.latest_financial_compilation(self.db, "MU"))

    def test_current_compilation_is_reused_idempotently(self):
        from meowfin import financial_compiler
        from meowfin.financial_migration import migrate_active_watchlist
        from meowfin.financial_templates import TEMPLATE_VERSION

        packet = self.packet("MU")
        persistence.save_filing_packet(self.db, packet)
        compiled_packet = {
            "compiler_version": financial_compiler.COMPILER_VERSION,
            "template_version": TEMPLATE_VERSION,
            "template_id": "standard_corporate",
            "facts_artifact": {"status": "ready", "data": {}, "issues": []},
            "revenue_flow": {"status": "partial", "data": {}, "issues": []},
            "cash_conversion": {"status": "ready", "data": {}, "issues": []},
            "financial_metrics": {"status": "ready", "data": {}, "issues": []},
            "coverage": {},
        }
        persistence.save_financial_compilation(
            self.db,
            {
                "ticker": "MU",
                "accession_number": packet["accession_number"],
                "compiler_version": financial_compiler.COMPILER_VERSION,
                "template_version": TEMPLATE_VERSION,
                "revision": 1,
                "status": "ready",
                "candidate_facts": [],
                "packet": compiled_packet,
                "validation": {},
            },
        )
        persistence.save_fundamental_interpretation(
            self.db,
            {"ticker": "MU", "accession_number": "mu-new", "fiscal_period": "2026-Q2", "filed_at": "2026-07-10", "schema_version": "fundamental-ui-v1", "status": "ready"},
        )

        result = migrate_active_watchlist(
            self.db,
            runner=lambda *args, **kwargs: self.fail("current compilation must be reused"),
            ticker="MU",
            _compile=lambda *args, **kwargs: self.fail("must not compile twice"),
        )

        self.assertEqual(result["items"][0]["status"], "reused")
        self.assertEqual(
            len(persistence.financial_compilation_history(self.db, "MU", "mu-new")), 1
        )
        self.assertEqual(
            persistence.load_latest_fundamental_baseline(self.db, "MU")["schema_version"],
            "fundamental-ui-v2",
        )

    def test_stale_compiler_reuses_saved_candidates_without_codex(self):
        from meowfin import financial_compiler
        from meowfin.financial_migration import migrate_active_watchlist

        packet = self.packet("MU")
        persistence.save_filing_packet(self.db, packet)
        candidate = {
            "concept": "revenue",
            "value": 100,
            "unit": "USD",
            "period": {"kind": "quarter", "start": None, "end": None, "fiscal_period": "2026-Q2"},
            "dimensions": {},
            "provenance": {"source_kind": "sec_xbrl", "source_url": packet["source_url"], "accession_number": packet["accession_number"]},
            "fact_type": "reported_fact",
        }
        persistence.save_financial_compilation(
            self.db,
            {
                "ticker": "MU", "accession_number": packet["accession_number"],
                "compiler_version": "financial_compiler@0.9.0", "template_version": "financial_templates@0.9.0",
                "revision": 1, "status": "partial", "candidate_facts": [candidate], "packet": {}, "validation": {},
            },
        )

        result = migrate_active_watchlist(
            self.db,
            runner=lambda *args, **kwargs: self.fail("stored candidates must not call Codex"),
            ticker="MU",
            _compile=lambda *args, **kwargs: self.fail("stored candidates must compile deterministically"),
        )

        latest = persistence.latest_financial_compilation(self.db, "MU")
        self.assertEqual(latest["compiler_version"], financial_compiler.COMPILER_VERSION)
        self.assertEqual(result["items"][0]["status"], latest["status"])

    def test_no_filing_is_reported_and_does_not_invoke_runner(self):
        from meowfin.financial_migration import migrate_active_watchlist

        result = migrate_active_watchlist(
            self.db,
            runner=lambda *args, **kwargs: self.fail("no filing must not run Codex"),
            ticker="MU",
        )

        self.assertEqual(result["items"][0]["status"], "partial")
        self.assertEqual(result["items"][0]["issue_codes"], ["stored_filing_unavailable"])


if __name__ == "__main__":
    unittest.main()
