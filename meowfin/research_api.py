from __future__ import annotations

import research_store


def read_research(db_path, ticker: str) -> dict:
    ticker = ticker.upper()
    valuations = {kind: research_store.latest_snapshot(db_path, ticker, kind) for kind in ("1a", "1b", "2a", "2b")}
    events = research_store.current_events(db_path, ticker)
    credible = []
    observations = []
    for event in events:
        current = event.get("current") or {}
        if isinstance(current.get("event"), dict):
            current = current["event"]
        item = {"id": event["id"], "event_key": event["event_key"], "state": event["current_status"], **current}
        item["sources"] = research_store.source_documents_by_url(db_path, list(current.get("source_urls") or []))
        (credible if item["state"] in {"credible_evidence", "financially_confirmed"} else observations).append(item)
    news_run = research_store.latest_news_run(db_path, ticker)
    news_result = (news_run or {}).get("result") or {}
    news_sources = news_result.get("sources") or []
    news_intelligence = {
        "status": (news_run or {}).get("status") or "not_generated",
        "cutoff_at": (news_run or {}).get("cutoff_at"),
        "source_count": len(news_sources),
        "readable_source_count": sum(bool(source.get("body_read")) for source in news_sources if isinstance(source, dict)),
        "event_count": len(news_result.get("events") or []),
        "limitations": list(news_result.get("limitations") or []),
    }
    return {"ticker": ticker, "valuations": valuations, "events": {"credible": credible, "observations": observations}, "news_intelligence": news_intelligence, "freshness": {kind: (value or {}).get("information_cutoff") for kind, value in valuations.items()}}
