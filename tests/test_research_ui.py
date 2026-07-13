import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def extract_function(script, name):
    start = script.index(f"function {name}")
    next_function = script.find("\nfunction ", start + 1)
    return script[start:] if next_function < 0 else script[start:next_function]


class ResearchUiTests(unittest.TestCase):
    def test_ui_renders_compiled_artifact_states_without_generation_calls(self):
        script = (ROOT / "meowfin" / "static" / "app.js").read_text(encoding="utf-8")
        html = (ROOT / "meowfin" / "static" / "index.html").read_text(encoding="utf-8")
        css = (ROOT / "meowfin" / "static" / "styles.css").read_text(encoding="utf-8")
        self.assertIn("function renderArtifactStatus", script)
        self.assertIn("fundamental.revenue_flow.issues", script)
        self.assertNotIn("/api/jobs/", extract_function(script, "renderSankey"))
        self.assertIn('id="financialArtifactMeta"', html)
        self.assertIn("artifact-status.partial", css)
        self.assertIn("artifact-source", css)
        self.assertIn("if (initialTicker) { loadWatchlist(); loadCompany", script)

    def test_four_valuation_workbench_has_selector_and_detail_surfaces(self):
        html = (ROOT / "meowfin" / "static" / "index.html").read_text(encoding="utf-8")
        script = (ROOT / "meowfin" / "static" / "app.js").read_text(encoding="utf-8")
        self.assertIn('id="valuationWorkbench"', html)
        self.assertIn('id="valuationDetail"', html)
        self.assertIn('function renderValuationWorkbench', script)
        self.assertIn('function renderSnapshotDetail', script)
        self.assertIn('event.sources', script)
        self.assertIn('published_at', script)
        self.assertIn('mixture.p10', script)
        self.assertIn('mixture.p90', script)
        self.assertIn('function eventStatePill', script)
        self.assertIn('evidence-state', script)
        self.assertIn('data-tooltip', script)

    def test_valuation_view_has_no_stale_duplicate_detail_sections(self):
        html = (ROOT / "meowfin" / "static" / "index.html").read_text(encoding="utf-8")
        self.assertNotIn('id="valuationHero"', html)
        self.assertNotIn('id="priceZones"', html)
        self.assertNotIn('id="valuationModels"', html)

    def test_evidence_is_sorted_and_chinese_impact_directions_are_colored(self):
        script = (ROOT / "meowfin" / "static" / "app.js").read_text(encoding="utf-8")
        self.assertIn("function eventPublishedAt", script)
        self.assertIn(".sort((a, b) => eventPublishedAt(b) - eventPublishedAt(a))", script)
        self.assertIn('value.includes("上行")', script)
        self.assertIn('value.includes("下行")', script)

    def test_open_ended_ranges_and_minute_quote_refresh_are_supported(self):
        script = (ROOT / "meowfin" / "static" / "app.js").read_text(encoding="utf-8")
        self.assertIn('return `≤ ${price(high)}`', script)
        self.assertIn('return `≥ ${price(low)}`', script)
        self.assertIn("function refreshActiveQuote", script)
        self.assertIn("getJson(`/api/quote/${activeTicker}`)", script)
        self.assertIn("setInterval(refreshActiveQuote, 60_000)", script)

    def test_completed_empty_news_run_is_not_labeled_not_generated(self):
        script = (ROOT / "meowfin" / "static" / "app.js").read_text(encoding="utf-8")
        self.assertIn("research.news_intelligence?.status === \"ready\"", script)
        self.assertIn("没有可验证的完整正文", script)

    def test_ui_has_distinct_evidence_quality_badges_and_overlay_provenance(self):
        script = (ROOT / "meowfin" / "static" / "app.js").read_text(encoding="utf-8")
        css = (ROOT / "meowfin" / "static" / "styles.css").read_text(encoding="utf-8")
        self.assertIn("function evidenceAccessPill", script)
        self.assertIn("Codex 综合", script)
        self.assertIn("正文已验证", script)
        self.assertIn("item.delta", script)
        self.assertIn("item.evidence_access_state", script)
        self.assertIn(".evidence-access.synthesized", css)
        self.assertIn(".evidence-access.verified", css)


if __name__ == "__main__":
    unittest.main()
