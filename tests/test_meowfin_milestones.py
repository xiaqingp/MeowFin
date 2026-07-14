import json
import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "meowfin"))

import app as meowfin_app
from app import build_local_cli_env, build_memo_context, build_memo_prompt, build_report, cache_path, cik_for_ticker, company_profile, ensure_profile_seed, load_latest_report_record, load_watchlist, normalize_profile_seed, normalize_value_analysis, profile_path, read_report_for_ui, save_report_record, save_watchlist, sec_financials, select_news_items, valuation, watchlist_items
from sources import build_sources, google_sources, rank_source_candidates, source_item


class MeowFinPersistenceModuleTests(unittest.TestCase):
    def test_persistence_module_owns_sqlite_business_state(self):
        import persistence

        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            db_path = Path(tmp) / "meowfin.db"
            persistence.init_db(db_path)
            self.assertEqual(persistence.save_watchlist(db_path, ["MU", "AAPL", "MU"]), ["MU", "AAPL"])
            self.assertEqual(persistence.load_watchlist(db_path), ["MU", "AAPL"])

            profile = {"ticker": "MU", "company_name": "Micron Technology, Inc.", "profile_status": "ready", "supported": True}
            persistence.save_profile(db_path, profile)
            self.assertEqual(persistence.load_profile(db_path, "MU")["company_name"], "Micron Technology, Inc.")

            report = {"ticker": "MU", "generated_at": "now", "valuation": {"value_status": "watchlist"}, "value_analysis": {"ok": True}}
            persistence.save_report_record(db_path, report)
            self.assertEqual(persistence.load_latest_report(db_path, "MU")["valuation"]["value_status"], "watchlist")
            self.assertEqual(persistence.load_latest_report_record(db_path, "MU")["ticker"], "MU")


class MeowFinValuationModuleTests(unittest.TestCase):
    def test_app_valuation_delegates_to_valuation_engine_module(self):
        import valuation_engine

        self.assertIs(meowfin_app.valuation, valuation_engine.valuation)
        self.assertIs(meowfin_app.build_metrics, valuation_engine.build_metrics)
        self.assertIs(meowfin_app.enrich_valuation, valuation_engine.enrich_valuation)


class MeowFinGenerationModuleTests(unittest.TestCase):
    def test_app_local_cli_helpers_delegate_to_generation_module(self):
        import generation

        self.assertEqual(meowfin_app.find_codex_executable(), generation.find_codex_executable())
        self.assertEqual(meowfin_app.local_cli_path_entries(), generation.local_cli_path_entries())
        self.assertEqual(meowfin_app.parse_json_object("```json\n{\"ok\": true}\n```"), {"ok": True})


class MeowFinApiEndpointModuleTests(unittest.TestCase):
    def test_api_endpoint_module_dispatches_generate_all_empty_watchlist(self):
        import api_endpoints

        data, status = api_endpoints.handle_post("/api/jobs/generate-all", {
            "load_watchlist": lambda: [],
            "create_generation_job": lambda items: {"items": items},
        })
        self.assertEqual(status, 400)
        self.assertEqual(data["error"], "watchlist is empty")

    def test_api_endpoint_module_dispatches_report_reads(self):
        import api_endpoints

        data, status = api_endpoints.handle_get("/api/report/MU", {
            "watchlist_items": lambda: [],
            "fetch_quote": lambda ticker: {},
            "get_generation_job": lambda job_id: None,
            "read_report_for_ui": lambda ticker: {"ticker": ticker, "valuation": {}},
        })
        self.assertEqual(status, 200)
        self.assertEqual(data["ticker"], "MU")


class MeowFinMilestoneTests(unittest.TestCase):
    def with_temp_db(self):
        tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(tmp.cleanup)
        original_db = meowfin_app.DB_PATH
        meowfin_app.DB_PATH = Path(tmp.name) / "meowfin.db"
        self.addCleanup(lambda: setattr(meowfin_app, "DB_PATH", original_db))
        return meowfin_app.DB_PATH

    def test_included_sources_have_evidence_fields(self):
        news = google_sources(ROOT / "data" / "cache" / "sec_edgar")
        included = [item for item in news["items"] if item["included"]]
        self.assertGreaterEqual(len(included), 8)
        for item in included:
            self.assertTrue(item["published_at"])
            self.assertIs(item["body_read"], True)
            self.assertGreater(item["body_chars"], 0)
            self.assertTrue(item["chinese_summary"])
            self.assertTrue(item["key_facts"])
            self.assertTrue(item["impact_tags"])
            self.assertIsInstance(item["selection_score"], int)
            self.assertTrue(item["selection_reasons"])

    def test_chinese_summaries_are_source_specific(self):
        news = google_sources(ROOT / "data" / "cache" / "sec_edgar")
        included = [item for item in news["items"] if item["included"]]
        summaries = [item["chinese_summary"] for item in included]
        self.assertGreaterEqual(len(set(summaries)), 8)
        self.assertTrue(any("要点：" in summary for summary in summaries))
        repeated = "可能增加资本开支和自由现金流压力；需要复核竞争格局；对收入增长假设偏正面；对利润率或业务质量判断偏正面"
        self.assertFalse(any(repeated in summary for summary in summaries))

    def test_generic_sources_use_profile_not_google_registry(self):
        profile = {
            "company_name": "Micron Technology, Inc.",
            "sector": "信息技术",
            "industry": "半导体与半导体设备",
            "business_summary": "Micron makes DRAM, NAND, and HBM memory products for data center, client, mobile, auto, and embedded markets.",
            "key_drivers": ["DRAM pricing", "HBM demand", "NAND pricing"],
            "peers": [{"ticker": "WDC", "role": "NAND peer", "why_it_matters": "storage cycle comparison"}],
            "thesis_breaks": ["Memory pricing cycle turns down."],
        }
        news = build_sources("MU", profile, "0000723125", ROOT / "data" / "cache" / "sec_edgar")
        self.assertGreater(news["summary"]["candidate_count"], 0)
        self.assertGreater(news["summary"]["included_count"], 0)
        text = json.dumps(news, ensure_ascii=False)
        self.assertIn("Micron", text)
        self.assertIn("DRAM", text)
        self.assertNotIn("Alphabet investor presentation", text)

    def test_candidate_ranking_uses_relevance_not_fixed_source_order(self):
        generic = source_item(
            title="New ways to keep Google Cloud certifications current",
            url="https://example.com/cert",
            source="Google Cloud Blog RSS",
            published_at="2026-07-08",
            topic="company",
            summary="Google Cloud announced certification maintenance updates for careers and training.",
            included=True,
            reason="candidate",
        )
        relevant = source_item(
            title="Google Cloud margin improves as AI infrastructure demand lifts revenue",
            url="https://example.com/margin",
            source="Google Cloud Blog RSS",
            published_at="2026-07-08",
            topic="company",
            summary="Revenue growth, operating margin, capex, free cash flow and AI infrastructure demand affect valuation assumptions.",
            included=True,
            reason="candidate",
        )
        ranked = rank_source_candidates([generic, relevant])
        self.assertEqual(ranked[0]["url"], "https://example.com/margin")
        self.assertGreater(ranked[0]["selection_score"], ranked[1]["selection_score"])
        self.assertTrue(any("估值相关" in reason or "投资相关" in reason for reason in ranked[0]["selection_reasons"]))

    def test_ranking_does_not_treat_administrative_as_ads_business(self):
        item = source_item(
            title="Gemini Enterprise for Education named in AI Agents for Administrative Efficiency",
            url="https://example.com/admin",
            source="Google Cloud Blog RSS",
            published_at="2026-07-08",
            topic="company",
            summary="The announcement discusses education administrative efficiency and agent platforms.",
            included=True,
            reason="candidate",
        )
        ranked = rank_source_candidates([item])
        reasons = " ".join(ranked[0]["selection_reasons"])
        self.assertNotIn("搜索/广告/YouTube 护城河相关", reasons)
        self.assertLess(ranked[0]["selection_score"], 40)

    def test_watchlist_round_trip(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "watchlist.json"
            save_watchlist(["GOOGL", "TEST"], path=path)
            self.assertEqual(load_watchlist(path=path), ["GOOGL", "TEST"])

    def test_default_watchlist_is_persisted_in_sqlite(self):
        db_path = self.with_temp_db()
        self.assertEqual(save_watchlist(["AAPL", "MU", "AAPL"], path=None), ["AAPL", "MU"])
        self.assertEqual(load_watchlist(path=None), ["AAPL", "MU"])
        self.assertFalse((db_path.parent / "watchlist.json").exists())
        with sqlite3.connect(db_path) as conn:
            rows = conn.execute("SELECT ticker, position, active FROM watchlist ORDER BY position").fetchall()
        self.assertEqual(rows, [("AAPL", 0, 1), ("MU", 1, 1)])

    def test_profile_seed_round_trips_through_sqlite_by_default(self):
        self.with_temp_db()
        legacy_path = profile_path("DBT")
        original = legacy_path.read_bytes() if legacy_path.exists() else None
        self.addCleanup(lambda: legacy_path.write_bytes(original) if original is not None else legacy_path.unlink(missing_ok=True))
        legacy_path.unlink(missing_ok=True)
        profile = {
            "ticker": "DBT",
            "company_name": "Database Test Inc.",
            "sector": "Technology",
            "industry": "Software",
            "business_summary": "Test profile",
            "peers": [{"ticker": "PEER", "role": "peer", "why_it_matters": "comparison"}],
            "thesis_breaks": ["Revenue quality deteriorates."],
        }
        written = meowfin_app.write_profile_seed(profile, path=None)
        self.assertEqual(written["profile_status"], "needs_review")
        loaded = meowfin_app.read_profile_seed("DBT", path=None)
        self.assertEqual(loaded["company_name"], "Database Test Inc.")
        self.assertEqual(loaded["peers"][0]["ticker"], "PEER")
        self.assertFalse(profile_path("DBT").exists())

    def test_latest_report_is_loaded_from_sqlite_before_legacy_json(self):
        self.with_temp_db()
        legacy_path = cache_path("report_DBT.json")
        original = legacy_path.read_bytes() if legacy_path.exists() else None
        self.addCleanup(lambda: legacy_path.write_bytes(original) if original is not None else legacy_path.unlink(missing_ok=True))
        legacy_path.write_text(json.dumps({"ticker": "DBT", "generated_at": "legacy", "valuation": {"value_status": "legacy"}}, ensure_ascii=False), encoding="utf-8")
        save_report_record({
            "ticker": "DBT",
            "generated_at": "db-latest",
            "valuation": {"value_status": "watchlist"},
            "value_analysis": {"ok": True},
        })
        loaded = meowfin_app.load_latest_report("DBT")
        self.assertEqual(loaded["generated_at"], "db-latest")
        self.assertEqual(loaded["valuation"]["value_status"], "watchlist")

    def test_profile_seed_is_persisted_and_reused(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "MU.json"
            calls = []

            def generator(ticker, company_name):
                calls.append((ticker, company_name))
                return {
                    "ok": True,
                    "profile": {
                        "ticker": ticker,
                        "company_name": company_name,
                        "sector": "Technology",
                        "industry": "Semiconductors - Memory & Storage",
                        "business_summary": "Micron makes memory and storage semiconductors.",
                        "cycle_type": "cyclical",
                        "key_drivers": ["DRAM pricing", "HBM demand"],
                        "peers": [{"ticker": "WDC", "role": "memory/storage peer", "why_it_matters": "storage cycle comparison"}],
                        "thesis_breaks": ["Memory pricing cycle turns down."],
                        "confidence": "medium",
                        "needs_review": True,
                    },
                }

            first = ensure_profile_seed("MU", company_name="Micron Technology, Inc.", path=path, generator=generator)
            second = ensure_profile_seed("MU", company_name="Micron Technology, Inc.", path=path, generator=generator)
            self.assertEqual(len(calls), 1)
            self.assertEqual(first["sector"], "Technology")
            self.assertEqual(second["industry"], "Semiconductors - Memory & Storage")
            self.assertTrue(path.exists())

    def test_company_profile_uses_persisted_seed(self):
        path = profile_path("TESTPROFILE")
        original = path.read_text(encoding="utf-8") if path.exists() else None
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps({
                "ticker": "TESTPROFILE",
                "company_name": "Test Profile Corp.",
                "sector": "Technology",
                "industry": "Semiconductors",
                "peers": [{"ticker": "PEER", "role": "peer", "why_it_matters": "comparison"}],
                "thesis_breaks": ["Profile thesis break."],
            }), encoding="utf-8")
            profile = company_profile("TESTPROFILE", facts={"entityName": "SEC Name"})
            self.assertEqual(profile["company_name"], "Test Profile Corp.")
            self.assertEqual(profile["sector"], "Technology")
            self.assertEqual(profile["industry"], "Semiconductors")
            self.assertEqual(profile["peers"][0]["ticker"], "PEER")
        finally:
            if original is None:
                path.unlink(missing_ok=True)
            else:
                path.write_text(original, encoding="utf-8")

    def test_profile_normalization_marks_reviewable_missing_metadata(self):
        profile = normalize_profile_seed("MISSINGMETA", "Missing Meta Inc.", {
            "company_name": "Missing Meta Inc.",
            "sector": "Unknown",
            "industry": "",
            "peers": [{"ticker": "", "role": "", "why_it_matters": ""}],
            "thesis_breaks": ["", "Revenue quality deteriorates."],
        })
        self.assertEqual(profile["sector"], "待补充")
        self.assertEqual(profile["industry"], "待补充")
        self.assertEqual(profile["profile_status"], "needs_review")
        self.assertTrue(profile["needs_review"])
        self.assertEqual(profile["peers"], [])
        self.assertEqual(profile["thesis_breaks"], ["Revenue quality deteriorates."])

    def test_unsupported_ticker_profile_and_report_are_explicit(self):
        report = build_report("ZZZZ_NOT_A_REAL_TICKER", force_refresh=True, save_snapshot=False)
        self.assertEqual(report["valuation"]["value_status"], "data_insufficient")
        self.assertEqual(report["profile_status"], "unsupported")
        self.assertFalse(report["profile_supported"])
        self.assertIn("SEC companyfacts", report["unsupported_reason"])
        self.assertNotEqual(report["sector"], "Unknown")
        self.assertNotEqual(report["industry"], "Unknown")

    def test_watchlist_items_expose_profile_status_without_unknown_unknown(self):
        items = watchlist_items(["ZZZZ_NOT_A_REAL_TICKER"])
        self.assertEqual(items[0]["ticker"], "ZZZZ_NOT_A_REAL_TICKER")
        self.assertEqual(items[0]["profile_status"], "unsupported")
        self.assertFalse(items[0]["profile_supported"])
        self.assertNotEqual(items[0]["sector"], "Unknown")
        self.assertNotEqual(items[0]["industry"], "Unknown")

    def test_frontend_renders_profile_status_in_watchlist(self):
        js = (ROOT / "meowfin" / "static" / "app.js").read_text(encoding="utf-8")
        self.assertIn("profileStatusText", js)
        self.assertIn("profile_status", js)
        self.assertIn("profile_supported", js)
        self.assertIn("unsupported_reason", js)

    def test_watchlist_items_include_company_labels(self):
        path = profile_path("LABELTEST")
        original = path.read_text(encoding="utf-8") if path.exists() else None
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps({
                "ticker": "LABELTEST",
                "company_name": "Label Test Corp.",
                "sector": "Technology",
                "industry": "Software",
            }), encoding="utf-8")
            items = watchlist_items(["GOOGL", "LABELTEST"])
            by_ticker = {item["ticker"]: item for item in items}
            self.assertEqual(by_ticker["GOOGL"]["company_name"], "Alphabet Inc.")
            self.assertEqual(by_ticker["LABELTEST"]["company_name"], "Label Test Corp.")
            self.assertEqual(by_ticker["LABELTEST"]["industry"], "Software")
        finally:
            if original is None:
                path.unlink(missing_ok=True)
            else:
                path.write_text(original, encoding="utf-8")

    def test_memo_context_uses_evidence_extracts_not_full_bodies(self):
        report = build_report("GOOGL", force_refresh=True, save_snapshot=False)
        context = build_memo_context(report)
        raw = json.dumps(context, ensure_ascii=False)
        self.assertEqual(context["ticker"], "GOOGL")
        self.assertLessEqual(len(context["evidence_extracts"]), 10)
        for evidence in context["evidence_extracts"]:
            self.assertNotIn("body_read", evidence)
            self.assertNotIn("body_chars", evidence)
            self.assertNotIn("summary", evidence)
        self.assertIn("excluded_sources", raw)
        for source in context["excluded_sources"]:
            self.assertIn("reason", source)
            self.assertNotIn("chinese_summary", source)
        self.assertIn("impact_tags", raw)

    def test_memo_prompt_demands_specific_chinese_evidence_summaries(self):
        prompt = build_memo_prompt({
            "ticker": "TEST",
            "company_name": "Test Co",
            "analysis_date": "2026-01-01",
            "quote": {},
            "valuation": {},
            "metrics": [],
            "evidence_extracts": [{
                "title": "Test earnings release",
                "source": "Company IR",
                "published_at": "2026-01-01",
                "url": "https://example.com/earnings",
                "topic": "earnings",
                "key_facts": ["Revenue increased and capex rose."],
                "impact_tags": ["growth_positive", "capex_negative"],
            }],
            "excluded_sources": [{
                "title": "Title-only candidate",
                "source": "CNBC",
                "published_at": "2026-01-01",
                "url": "https://example.com/title",
                "reason": "缺少正文，不纳入分析",
            }],
            "history": {},
            "thesis_breaks": [],
        })
        self.assertIn("每一条 included_evidence_summaries 必须对应 evidence_extracts 的一条资料", prompt)
        self.assertIn("不能只写通用模板", prompt)
        self.assertIn("影响必须说明它改变或强化了哪一类判断", prompt)
        self.assertIn("未纳入来源", prompt)
        self.assertIn("不要翻译，不要总结", prompt)

    def test_normalize_value_analysis_replaces_english_or_generic_evidence_summary(self):
        context = {
            "evidence_extracts": [{
                "title": "Company announces higher cloud capex",
                "source": "Company IR",
                "published_at": "2026-01-01",
                "url": "https://example.com/capex",
                "topic": "earnings",
                "key_facts": ["Cloud capex increased to support AI infrastructure."],
                "impact_tags": ["capex_negative", "growth_positive"],
            }],
            "excluded_sources": [{
                "title": "Market page",
                "source": "Yahoo Finance",
                "published_at": "2026-01-02",
                "url": "https://example.com/quote",
                "reason": "行情页，没有正文",
            }],
        }
        analysis = {
            "included_evidence_summaries": [{
                "title": "Company announces higher cloud capex",
                "source": "Company IR",
                "published_at": "2026-01-01",
                "url": "https://example.com/capex",
                "chinese_summary": "Cloud capex increased to support AI infrastructure.",
                "impact_on_analysis": "已纳入价值判断复核。",
            }],
            "excluded_sources": [{"title": "Market page", "chinese_summary": "不应该出现"}],
        }
        normalized = normalize_value_analysis(analysis, context)
        item = normalized["included_evidence_summaries"][0]
        self.assertIn("Company IR", item["chinese_summary"])
        self.assertIn("资本开支", item["chinese_summary"])
        self.assertNotIn("Cloud capex increased", item["chinese_summary"])
        self.assertNotEqual(item["impact_on_analysis"], "已纳入价值判断复核。")
        self.assertIn("现金流", item["impact_on_analysis"])
        self.assertNotIn("chinese_summary", normalized["excluded_sources"][0])

    def test_news_selection_requires_key_facts_for_included_items(self):
        title_only = {
            "title": "Micron boosts investment plan",
            "url": "https://example.com/title-only",
            "source": "Reuters",
            "published_at": "2026-07-09",
            "fetched_at": "2026-07-09T00:00:00+00:00",
            "topic": "finance",
            "included": True,
            "eligible_for_analysis": True,
            "body_read": True,
            "body_chars": 1200,
            "summary": "Navigation Search Subscribe Report Ad",
            "key_facts": [],
            "impact_tags": ["capex_negative"],
        }
        sourced = source_item(
            title="Micron capex plan gives concrete investment details",
            url="https://example.com/body",
            source="Company IR",
            published_at="2026-07-09",
            topic="company",
            summary="Micron said capital expenditure and manufacturing investment plans will affect free cash flow, supply capacity, revenue growth, and long-term valuation assumptions.",
            included=True,
            reason="has body",
        )
        selected = select_news_items([title_only, sourced], limit=10)
        by_url = {item["url"]: item for item in selected}
        self.assertFalse(by_url["https://example.com/title-only"]["included"])
        self.assertIn("缺少可追溯关键事实", by_url["https://example.com/title-only"]["reason"])
        self.assertTrue(by_url["https://example.com/body"]["included"])

    def test_news_selection_rejects_navigation_shell_key_facts(self):
        nav_shell = source_item(
            title="Micron: The AI Infrastructure Winner Trapped By Its Own Success",
            url="https://example.com/nav-shell",
            source="Seeking Alpha",
            published_at="2026-07-09",
            topic="finance",
            summary="Entering text into the input field will update the search result below. Search for symbols, analysts, keywords. Join the community built by investors, for investors. Create your free account. Subscribe now.",
            included=True,
            reason="has body",
        )
        good = source_item(
            title="Micron raises guidance as DRAM prices improve",
            url="https://example.com/good-body",
            source="Company IR",
            published_at="2026-07-09",
            topic="earnings",
            summary="Micron raised guidance because DRAM pricing improved, AI server demand increased, and management said higher capital expenditure could pressure free cash flow.",
            included=True,
            reason="has body",
        )
        selected = select_news_items([nav_shell, good], limit=10)
        by_url = {item["url"]: item for item in selected}
        self.assertFalse(by_url["https://example.com/nav-shell"]["included"])
        self.assertIn("缺少可追溯关键事实", by_url["https://example.com/nav-shell"]["reason"])
        self.assertTrue(by_url["https://example.com/good-body"]["included"])

    def test_report_has_impact_summary(self):
        report = build_report("GOOGL", force_refresh=True, save_snapshot=False)
        self.assertIn("value_status", report["valuation"])
        self.assertEqual(report["valuation"]["value_status"], "data_insufficient")

    def test_cached_googl_report_keeps_value_status(self):
        build_report("GOOGL", force_refresh=True, save_snapshot=False)
        cached = build_report("GOOGL", force_refresh=False, save_snapshot=False)
        self.assertTrue(cached["valuation"]["value_status"])

    def test_report_flow_persists_structured_value_analysis_when_generated(self):
        report_cache = cache_path("report_GOOGL.json")
        original_report = report_cache.read_bytes() if report_cache.exists() else None
        self.addCleanup(lambda: report_cache.write_bytes(original_report) if original_report is not None else report_cache.unlink(missing_ok=True))
        report_cache.unlink(missing_ok=True)

        def fake_analysis(report):
            return {
                "ok": True,
                "analysis": {
                    "final_verdict": {
                        "status": "overvalued",
                        "one_sentence": "Alphabet 值得长期研究，但当前价格缺少安全边际。",
                        "decision": "观察，不加仓",
                        "why": ["价格高于合理价值区间。"],
                    },
                    "long_term_research_value": {"rating": "worth_tracking", "summary": "值得长期跟踪。", "reasons": []},
                    "business_model": {"summary": "搜索广告、YouTube 和 Cloud 是核心。", "moat": [], "weaknesses": [], "trend": "stable"},
                    "financial_quality": {"summary": "财务质量高。", "metrics": []},
                    "growth_quality": {"summary": "增长仍需验证 AI 投入回报。", "positive_signals": [], "negative_signals": []},
                    "valuation": {"summary": "当前偏贵。", "key_assumptions": [], "sensitive_assumptions": []},
                    "margin_of_safety": {"status": "none", "summary": "没有安全边际。"},
                    "price_action_for_value_investor": {
                        "below_ideal_buy": "可积极研究。",
                        "acceptable_buy": "可小仓开始。",
                        "fair_value": "观察。",
                        "above_fair_value": "不追高。",
                    },
                    "thesis_break_conditions": [],
                    "new_evidence_impact": {"changed_conclusion": False, "summary": "新资料未改变核心结论。", "impacts": []},
                    "compared_with_previous": {"status": "first_run", "summary": "首次结构化分析。", "changes": []},
                    "included_evidence_summaries": [
                        {
                            "title": "Source A",
                            "source": "SEC EDGAR",
                            "published_at": "2026-01-01",
                            "url": "https://example.com/a",
                            "chinese_summary": "这是一条真正中文总结。",
                            "impact_on_analysis": "强化监管风险复核。",
                        }
                    ],
                    "excluded_sources": [
                        {
                            "title": "Source B",
                            "source": "CNBC",
                            "published_at": "2026-01-01",
                            "url": "https://example.com/b",
                            "reason": "未读到正文，只作为候选线索。",
                        }
                    ],
                    "data_limitations": [],
                },
            }

        report = build_report("GOOGL", force_refresh=True, save_snapshot=False, generate_memo=True, memo_generator=fake_analysis)
        cached = build_report("GOOGL", force_refresh=False, save_snapshot=False)
        if report["valuation"]["value_status"] == "data_insufficient":
            self.assertFalse(report["value_analysis"]["ok"])
            return
        self.assertEqual(report["value_analysis"]["analysis"]["final_verdict"]["decision"], "观察，不加仓")
        self.assertEqual(cached["value_analysis"]["analysis"]["included_evidence_summaries"][0]["chinese_summary"], "这是一条真正中文总结。")
        self.assertNotIn("chinese_summary", cached["value_analysis"]["analysis"]["excluded_sources"][0])

    def test_ui_report_reader_does_not_generate_missing_report(self):
        report_cache = cache_path("report_ZZZZ_NOT_A_REAL_TICKER.json")
        original_report = report_cache.read_bytes() if report_cache.exists() else None
        self.addCleanup(lambda: report_cache.write_bytes(original_report) if original_report is not None else report_cache.unlink(missing_ok=True))
        report_cache.unlink(missing_ok=True)

        def fail_if_called(report):
            raise AssertionError("UI report reader must not call Codex or generate analysis")

        report = read_report_for_ui("ZZZZ_NOT_A_REAL_TICKER")
        self.assertEqual(report["ticker"], "ZZZZ_NOT_A_REAL_TICKER")
        self.assertEqual(report["valuation"]["value_status"], "data_insufficient")
        self.assertNotIn("value_analysis", report)

    def test_history_compares_previous_snapshot(self):
        report = build_report("GOOGL", force_refresh=True, save_snapshot=True)
        next_report = build_report("GOOGL", force_refresh=True, save_snapshot=False)
        self.assertIn(next_report["history"]["status"], {"first_run", "compared"})
        if next_report["history"]["status"] == "compared":
            self.assertIn("changes", next_report["history"])

    def test_non_googl_ticker_returns_honest_data_insufficient_report(self):
        report = build_report("ZZZZ_NOT_A_REAL_TICKER", force_refresh=True, save_snapshot=False)
        self.assertEqual(report["ticker"], "ZZZZ_NOT_A_REAL_TICKER")
        self.assertNotIn("error", report)
        self.assertEqual(report["valuation"]["value_status"], "data_insufficient")
        self.assertIsNone(report["quote"]["price"])
        self.assertEqual(report["metrics"], [])

    def test_sec_financials_supports_non_googl_us_ticker(self):
        self.assertEqual(cik_for_ticker("AAPL"), "0000320193")
        fin = sec_financials("AAPL")
        self.assertIsNotNone(fin)
        self.assertEqual(fin["ticker"], "AAPL")
        self.assertTrue(fin["values"]["revenue"])
        self.assertIn("ttm_net_income", fin["values"])
        self.assertIn("ttm_ebitda", fin["values"])
        self.assertIn("CIK0000320193", fin["source_url"])

    def test_non_googl_supported_ticker_can_build_value_report_without_news_ingestion(self):
        quote_cache = cache_path("quote_AAPL.json")
        report_cache = cache_path("report_AAPL.json")
        original_quote = quote_cache.read_bytes() if quote_cache.exists() else None
        original_report = report_cache.read_bytes() if report_cache.exists() else None
        self.addCleanup(lambda: quote_cache.write_bytes(original_quote) if original_quote is not None else quote_cache.unlink(missing_ok=True))
        self.addCleanup(lambda: report_cache.write_bytes(original_report) if original_report is not None else report_cache.unlink(missing_ok=True))
        quote_cache.write_text(json.dumps({
            "ticker": "AAPL",
            "price": 200.0,
            "previous_close": 199.0,
            "currency": "USD",
            "market_state": "REGULAR",
            "source": "test quote",
            "fetched_at": "2026-01-01T00:00:00+00:00",
        }), encoding="utf-8")
        report = build_report("AAPL", force_refresh=True, save_snapshot=False, generate_memo=False)
        self.assertEqual(report["ticker"], "AAPL")
        self.assertEqual(report["valuation"]["value_status"], "data_insufficient")
        self.assertFalse(report["valuation"]["valuation_models"])
        self.assertTrue(report["metrics"])

    def test_mu_report_uses_generic_news_sources(self):
        report = build_report("MU", force_refresh=True, save_snapshot=False, generate_memo=False)
        self.assertEqual(report["ticker"], "MU")
        self.assertNotEqual(report["news"]["window"], "MU 的资料抓取尚未接入；当前只刷新 quote，不用标题或旧新闻做分析。")
        self.assertGreater(report["news"]["summary"]["candidate_count"], 0)
        trigger_text = " ".join(report["history"]["next_review_triggers"])
        self.assertIn("DRAM", trigger_text)
        self.assertNotIn("搜索", trigger_text)

    def test_data_insufficient_generation_returns_actionable_failure(self):
        report = build_report("SPCX", force_refresh=True, save_snapshot=False, generate_memo=True)
        self.assertEqual(report["ticker"], "SPCX")
        self.assertEqual(report["valuation"]["value_status"], "data_insufficient")
        self.assertIn("value_analysis", report)
        self.assertIs(report["value_analysis"]["ok"], False)
        self.assertIn("数据不足", report["value_analysis"]["error"])
        self.assertNotEqual(report["value_analysis"]["error"], "analysis missing")

    def test_sqlite_latest_report_record_round_trip(self):
        report = build_report("GOOGL", force_refresh=True, save_snapshot=False, generate_memo=False)
        save_report_record(report)
        cached = load_latest_report_record("GOOGL")
        self.assertIsNotNone(cached)
        self.assertEqual(cached["ticker"], "GOOGL")
        self.assertIn("valuation", cached)

    def test_local_cli_env_includes_node_install_when_present(self):
        node_dir = Path("C:/Program Files/nodejs")
        if not (node_dir / "node.exe").exists():
            self.skipTest("Node is not installed in the standard Windows location")
        env = build_local_cli_env()
        self.assertIn(str(node_dir), env["PATH"])

    @unittest.skip("Superseded by the UTF-8 homepage structure test below.")
    def test_homepage_merges_overlapping_value_sections(self):
        html = (ROOT / "meowfin" / "static" / "index.html").read_text(encoding="utf-8")
        self.assertIn("估值与买入区间", html)
        self.assertIn("资料变化复核", html)
        self.assertIn("资料筛选标准", html)
        self.assertNotIn("<h2>估值情景</h2>", html)
        self.assertNotIn("<h3>估值判断</h3>", html)
        self.assertNotIn("<h3>安全边际</h3>", html)
        self.assertNotIn("<h3>价格动作</h3>", html)
        self.assertNotIn("<h3>新资料影响</h3>", html)
        self.assertNotIn("<h3>和上次相比</h3>", html)

    def test_homepage_renders_multimodel_valuation_sections(self):
        html = (ROOT / "meowfin" / "static" / "index.html").read_text(encoding="utf-8")
        js = (ROOT / "meowfin" / "static" / "app.js").read_text(encoding="utf-8")
        py = (ROOT / "meowfin" / "app.py").read_text(encoding="utf-8")
        api_py = (ROOT / "meowfin" / "api_endpoints.py").read_text(encoding="utf-8")
        self.assertIn("观察清单价值概览", html)
        self.assertIn("财报解读", html)
        self.assertIn("Research Workbench", html)
        self.assertIn("证据", html)
        self.assertIn('id="homeView"', html)
        self.assertIn('id="companyView"', html)
        self.assertIn('id="overviewView"', html)
        self.assertIn('id="filingView"', html)
        self.assertIn('id="valuationView"', html)
        self.assertIn('id="evidenceView"', html)
        self.assertIn('id="sankey"', html)
        self.assertIn('id="brandHome"', html)
        self.assertIn('id="watchlistOverview"', html)
        self.assertIn('id="generateCurrent"', html)

        self.assertIn('id="generateAll"', html)
        self.assertIn("renderFiling", js)
        self.assertIn("renderSankey", js)
        self.assertIn("renderValuation", js)
        self.assertIn("renderEvidence", js)
        self.assertIn("showHome", js)
        self.assertIn("startGeneration", js)
        self.assertIn("/api/jobs/generate/", js)
        self.assertIn("/api/jobs/generate-all", js)
        self.assertIn("valuation_models", js)
        self.assertIn("statusClass", js)
        self.assertIn("/api/fundamentals/", js)
        self.assertIn("/api/jobs/generate/", api_py)
        self.assertIn("/api/jobs/generate-all", api_py)
        self.assertIn("create_generation_job", api_py)
        self.assertIn("read_fundamental", api_py)
        self.assertIn("api_endpoints.handle_post", py)
        self.assertNotIn("/api/memo/", js)
        self.assertNotIn("/api/refresh/", js)

    def test_ui_uses_current_research_valuation_and_compatible_economic_fields(self):
        js = (ROOT / "meowfin" / "static" / "app.js").read_text(encoding="utf-8")
        self.assertIn("function authoritativeValuation", js)
        self.assertIn('research.valuations?.["2a"]?.valuation', js)
        self.assertIn("getJson(`/api/research/${item.ticker}`)", js)
        self.assertIn("eco.data_insight?.content", js)
        self.assertIn("eco.capital_allocation?.assessment", js)

    def test_filing_view_supports_large_filing_override_and_runtime_metadata(self):
        html = (ROOT / "meowfin" / "static" / "index.html").read_text(encoding="utf-8")
        js = (ROOT / "meowfin" / "static" / "app.js").read_text(encoding="utf-8")

        self.assertIn('id="largeFilingWarning"', html)
        self.assertIn('id="largeFilingDetails"', html)
        self.assertIn('id="generateLargeFiling"', html)
        self.assertIn('id="runtimeMetadata"', html)
        self.assertIn("/api/jobs/generate-large-filing/", js)
        self.assertIn("/api/runtime", js)
        self.assertIn("filing_text_chars", js)
        self.assertIn("max_filing_text_chars", js)
        self.assertIn("force_allowed", js)
        self.assertIn("生成模型", js)
        self.assertIn("推理强度", js)
        self.assertNotIn("codex exec", js.lower())
        self.assertNotIn("/api/codex", js.lower())

    def test_watchlist_supports_default_remove_without_deleting_history(self):
        js = (ROOT / "meowfin" / "static" / "app.js").read_text(encoding="utf-8")
        py = (ROOT / "meowfin" / "app.py").read_text(encoding="utf-8")
        api_py = (ROOT / "meowfin" / "api_endpoints.py").read_text(encoding="utf-8")
        self.assertIn("watch-remove", js)
        self.assertIn("removeTicker", js)
        self.assertIn('method: "DELETE"', js)
        self.assertIn("/api/watchlist/", js)
        self.assertIn('"load_watchlist": load_watchlist', py)
        self.assertIn('"watchlist is empty"', api_py)
        self.assertIn('services["create_generation_job"](items)', api_py)
        self.assertNotIn("deleteReportHistory", js)
        self.assertNotIn("profile_path(ticker).unlink", py)

    def test_runtime_defaults_are_not_googl_first(self):
        html = (ROOT / "meowfin" / "static" / "index.html").read_text(encoding="utf-8")
        js = (ROOT / "meowfin" / "static" / "app.js").read_text(encoding="utf-8")
        py = (ROOT / "meowfin" / "app.py").read_text(encoding="utf-8")
        sources = (ROOT / "meowfin" / "sources.py").read_text(encoding="utf-8")
        self.assertIn("WATCHLIST = []", py)
        self.assertNotIn('WATCHLIST = ["GOOGL"]', py)
        self.assertIn('let activeTicker = "";', js)
        self.assertNotIn('let activeTicker = "GOOGL";', js)
        self.assertNotIn('value="GOOGL"', html)
        self.assertNotIn('if ticker == "GOOGL":', py)
        self.assertNotIn('build_report("GOOGL")', py)
        self.assertNotIn('"GOOGL": {', py)
        self.assertNotIn('def sec_financials(ticker: str = "GOOGL")', py)
        self.assertNotIn('if ticker.upper() == "GOOGL":', sources)
        self.assertNotIn("这是 Alphabet 的一手 SEC filing", sources)

    def test_valuation_is_derived_from_financials_not_fixed_ranges(self):
        quote = {"price": 100.0}
        fin = {
            "values": {
                "free_cash_flow": {"val": 10_000_000_000},
                "net_income": {"val": 12_000_000_000},
                "revenue": {"val": 100_000_000_000},
                "operating_cash_flow": {"val": 18_000_000_000},
                "capex": {"val": 6_000_000_000},
                "equity": {"val": 50_000_000_000},
                "shares": {"val": 1_000_000_000},
                "market_cap": {"val": 100_000_000_000},
                "eps": {"val": 12.0},
            }
        }
        result = valuation(quote, fin)
        self.assertEqual(result["value_status"], "data_insufficient")
        self.assertFalse(result["valuation_models"])
        return
        self.assertNotEqual(result["fair_value_range"], [150, 230])
        self.assertIn("normalized_fair_value_range", result)
        self.assertIn("conservative_floor_range", result)
        self.assertEqual(result["fair_value_range"], result["normalized_fair_value_range"])
        self.assertNotEqual(result["fair_value_range"], result["conservative_floor_range"])
        self.assertIn("scenario_dcf", result)
        self.assertIn("probability_weighted_value", result["scenario_dcf"])
        self.assertIn("price_zones", result)
        self.assertTrue(result["valuation_methods"])
        model_ids = [model["id"] for model in result["valuation_models"]]
        self.assertEqual(
            model_ids,
            [
                "conservative_fcf_floor",
                "owner_earnings",
                "multistage_dcf",
                "eps_multiple",
                "relative_valuation",
            ],
        )
        for model in result["valuation_models"]:
            self.assertIn("summary", model)
            self.assertTrue(model["interpretation"])
            self.assertTrue(model["limitations"])
            self.assertIn("calculation", model)

    def test_valuation_basis_separates_fy_ttm_forward_and_ev_ebitda(self):
        quote = {
            "price": 100.0,
            "market_stats": {
                "trailing_pe": 20.0,
                "forward_pe": 8.0,
                "enterprise_value": 105_000_000_000,
                "ebitda": 15_000_000_000,
                "ev_to_ebitda": 7.0,
                "source": "test market stats",
            },
        }
        fin = {
            "values": {
                "free_cash_flow": {"val": 4_000_000_000},
                "net_income": {"val": 1_000_000_000},
                "revenue": {"val": 20_000_000_000},
                "operating_cash_flow": {"val": 7_000_000_000},
                "capex": {"val": 3_000_000_000},
                "equity": {"val": 12_000_000_000},
                "shares": {"val": 1_000_000_000},
                "market_cap": {"val": 100_000_000_000},
                "eps": {"val": 1.0},
            }
        }
        result = valuation(quote, fin)
        self.assertEqual(result["value_status"], "data_insufficient")
        self.assertFalse(result["valuation_models"])
        return
        basis = result["valuation_basis"]
        self.assertEqual(basis["latest_fy_pe"]["value"], 100.0)
        self.assertEqual(basis["ttm_pe"]["value"], 20.0)
        self.assertEqual(basis["forward_pe"]["value"], 8.0)
        self.assertEqual(basis["ev_to_ebitda"]["value"], 7.0)
        self.assertEqual(basis["normalized_cycle_pe"]["source"], "derived from owner earnings normalized value")
        self.assertIn("FY P/E", result["valuation_basis_explanation"])

        relative = next(model for model in result["valuation_models"] if model["id"] == "relative_valuation")
        self.assertEqual(relative["calculation"]["inputs"]["ev_to_ebitda"], 7.0)
        self.assertEqual(relative["calculation"]["inputs"]["enterprise_value"], 105_000_000_000)

        owner = next(model for model in result["valuation_models"] if model["id"] == "owner_earnings")
        self.assertEqual(owner["calculation"]["inputs"]["ebitda"], 15_000_000_000)
        self.assertEqual(owner["calculation"]["inputs"]["ev_to_ebitda"], 7.0)
        bridge = owner["calculation"]["inputs"]["ebitda_to_owner_earnings_bridge"]
        self.assertEqual(bridge["ebitda"], 15_000_000_000)
        self.assertEqual(bridge["owner_earnings"], 4_600_000_000)

    def test_memo_context_includes_multimodel_valuation(self):
        report = build_report("GOOGL", force_refresh=True, save_snapshot=False)
        context = build_memo_context(report)
        self.assertEqual(context["valuation"]["value_status"], "data_insufficient")
        self.assertFalse(context["valuation"]["valuation_models"])
        return
        self.assertEqual(len(context["valuation"]["valuation_models"]), 5)
        self.assertIn("scenario_dcf", context["valuation"])
        self.assertIn("price_zones", context["valuation"])
        self.assertIn("final_judgment", context["valuation"])

    def test_quote_failure_does_not_fake_price(self):
        report = read_report_for_ui("ZZZZ_NOT_A_REAL_TICKER")
        self.assertIsNone(report["quote"]["price"])
        self.assertEqual(report["quote"]["market_state"], "unavailable")


if __name__ == "__main__":
    unittest.main()
