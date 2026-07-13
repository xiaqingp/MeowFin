from __future__ import annotations

from pathlib import Path

from . import financial_candidates, financial_compiler, persistence
from .financial_contracts import normalize_candidate
from .financial_templates import TEMPLATE_VERSION


def _default_compile(ticker, packet, profile, **kwargs):
    try:
        import app as app_module
    except ImportError:
        from meowfin import app as app_module
    return app_module.compile_filing_financials(ticker, packet, profile, **kwargs)


def _profile(db_path: Path, ticker: str, legacy: dict | None, loader=None) -> dict:
    if loader is not None:
        return loader(ticker)
    stored = persistence.load_profile(db_path, ticker)
    if stored:
        return stored
    return {
        "ticker": ticker,
        "company_name": (legacy or {}).get("company_name") or ticker,
        "sector": (legacy or {}).get("sector"),
        "industry": (legacy or {}).get("industry"),
        "needs_review": True,
    }


def _partial_without_raw(db_path: Path, ticker: str, packet: dict, profile: dict, legacy: dict | None) -> dict:
    filing = {
        key: packet.get(key)
        for key in (
            "ticker",
            "accession_number",
            "form",
            "fiscal_period",
            "period_end",
            "filed_at",
            "source_url",
        )
    }
    candidates = financial_candidates.from_sec_packet(packet)
    if legacy:
        candidates.extend(financial_candidates.from_legacy_interpretation(legacy, filing))
    compiled = financial_compiler.compile_financial_packet(filing, profile, candidates)
    history = persistence.financial_compilation_history(
        db_path, ticker, packet["accession_number"]
    )
    revision = max((item["revision"] for item in history), default=0) + 1
    validation = dict(compiled.get("coverage") or {})
    validation.setdefault("migration", []).append(
        {"code": "raw_filing_unavailable", "field": "filing_text"}
    )
    persistence.save_financial_compilation(
        db_path,
        {
            "ticker": ticker,
            "accession_number": packet["accession_number"],
            "compiler_version": compiled["compiler_version"],
            "template_version": compiled["template_version"],
            "revision": revision,
            "status": "partial",
            "candidate_facts": candidates,
            "packet": compiled,
            "validation": validation,
        },
    )
    return {
        "ticker": ticker,
        "accession_number": packet["accession_number"],
        "status": "partial",
        "issue_codes": ["raw_filing_unavailable"],
    }


def _compilation_status(compiled: dict) -> str:
    statuses = [
        (compiled.get(key) or {}).get("status")
        for key in ("facts_artifact", "revenue_flow", "cash_conversion", "financial_metrics")
    ]
    blocking = {"invalid", "conflicted", "unsupported_financial_template"}
    if any(status in blocking for status in statuses):
        return next(status for status in statuses if status in blocking)
    if any(status in {"partial", "missing"} for status in statuses):
        return "partial"
    return "ready"


def _canonicalize_saved_candidates(candidates):
    normalized = []
    for candidate in candidates or ():
        row = dict(candidate)
        provenance = row.get("provenance") or {}
        concept = str(row.get("concept") or "").lower()
        if provenance.get("source_kind") == "codex_candidate":
            if concept.endswith("_revenue") and row.get("dimensions"):
                concept = "revenue"
            concept = financial_candidates.CODEX_CONCEPT_ALIASES.get(concept, concept)
            row["concept"] = concept
        try:
            normalized.append(normalize_candidate(row))
        except ValueError:
            continue
    return normalized


def _refresh_interpretation(db_path, ticker, packet, compiled, compilation_id):
    interpretation = persistence.load_fundamental_interpretation(
        db_path, ticker, packet["accession_number"]
    )
    if not interpretation:
        return None
    refreshed = {
        **interpretation,
        "schema_version": "fundamental-ui-v2",
        "revenue_flow": compiled["revenue_flow"],
        "cash_conversion": compiled["cash_conversion"],
        "financial_metrics": compiled["financial_metrics"],
        "artifact_statuses": {key: compiled[key]["status"] for key in ("revenue_flow", "cash_conversion", "financial_metrics")},
        "coverage": compiled["coverage"],
        "compiler": {"compiler_version": compiled["compiler_version"], "template_version": compiled["template_version"], "template_id": compiled["template_id"]},
        "compilation_id": compilation_id,
    }
    persistence.save_fundamental_interpretation(
        db_path,
        refreshed,
        update_latest=(compiled.get("facts_artifact") or {}).get("status") == "ready",
    )
    return refreshed


def _recompile_saved_candidates(db_path, ticker, packet, profile, current):
    candidates = _canonicalize_saved_candidates(current.get("candidate_facts") or [])
    if not candidates:
        return None
    filing = {
        key: packet.get(key)
        for key in ("ticker", "accession_number", "form", "fiscal_period", "period_end", "filed_at", "source_url")
    }
    compiled = financial_compiler.compile_financial_packet(filing, profile, candidates)
    history = persistence.financial_compilation_history(db_path, ticker, packet["accession_number"])
    revision = max((item["revision"] for item in history), default=0) + 1
    validation = dict(compiled.get("coverage") or {})
    if not packet.get("filing_text"):
        validation.setdefault("migration", []).append(
            {"code": "raw_filing_unavailable", "field": "filing_text"}
        )
    saved = persistence.save_financial_compilation(
        db_path,
        {
            "ticker": ticker, "accession_number": packet["accession_number"],
            "compiler_version": compiled["compiler_version"], "template_version": compiled["template_version"],
            "revision": revision, "status": _compilation_status(compiled),
            "candidate_facts": candidates, "packet": compiled, "validation": validation,
        },
    )
    _refresh_interpretation(db_path, ticker, packet, compiled, saved["id"])
    return saved


def migrate_active_watchlist(
    db_path: Path,
    *,
    runner,
    ticker: str | None = None,
    _compile=None,
    _profile_loader=None,
) -> dict:
    db_path = Path(db_path)
    tickers = [ticker.upper()] if ticker else persistence.load_watchlist(db_path)
    compile_fn = _compile or _default_compile
    items = []
    for symbol in tickers:
        packet = persistence.load_latest_filing_packet(db_path, symbol)
        if not packet:
            items.append(
                {
                    "ticker": symbol,
                    "status": "partial",
                    "issue_codes": ["stored_filing_unavailable"],
                }
            )
            continue
        current = persistence.latest_financial_compilation(
            db_path, symbol, packet.get("accession_number")
        )
        if (
            current
            and current.get("compiler_version") == financial_compiler.COMPILER_VERSION
            and current.get("template_version") == TEMPLATE_VERSION
        ):
            if (current.get("packet") or {}).get("facts_artifact"):
                _refresh_interpretation(
                    db_path, symbol, packet, current["packet"], current["id"]
                )
            items.append(
                {
                    "ticker": symbol,
                    "accession_number": packet.get("accession_number"),
                    "status": "reused",
                    "compilation_status": current.get("status"),
                    "issue_codes": [] if packet.get("filing_text") else ["raw_filing_unavailable"],
                }
            )
            continue
        legacy = persistence.load_latest_fundamental_baseline(db_path, symbol)
        profile = _profile(db_path, symbol, legacy, _profile_loader)
        if current:
            recompiled = _recompile_saved_candidates(db_path, symbol, packet, profile, current)
            if recompiled:
                items.append(
                    {
                        "ticker": symbol,
                        "accession_number": packet.get("accession_number"),
                        "status": recompiled["status"],
                        "core_status": (recompiled.get("packet", {}).get("facts_artifact") or {}).get("status"),
                        "issue_codes": [] if packet.get("filing_text") else ["raw_filing_unavailable"],
                    }
                )
                continue
        if not packet.get("filing_text"):
            items.append(
                _partial_without_raw(db_path, symbol, packet, profile, legacy)
            )
            continue
        try:
            result = compile_fn(
                symbol,
                packet,
                profile,
                runner=runner,
                legacy=legacy,
                db_path=db_path,
            )
            compilation = persistence.latest_financial_compilation(
                db_path, symbol, packet.get("accession_number")
            )
            items.append(
                {
                    "ticker": symbol,
                    "accession_number": packet.get("accession_number"),
                    "status": compilation.get("status") if compilation else "failed",
                    "core_status": ((compilation or {}).get("packet", {}).get("facts_artifact") or {}).get("status"),
                    "issue_codes": [
                        issue.get("code")
                        for issue in result.get("limitations") or []
                        if isinstance(issue, dict) and issue.get("code")
                    ],
                }
            )
        except Exception as exc:
            items.append(
                {
                    "ticker": symbol,
                    "accession_number": packet.get("accession_number"),
                    "status": "failed",
                    "issue_codes": ["migration_exception"],
                    "error": f"{type(exc).__name__}: {exc}",
                }
            )
    failed = sum(item["status"] == "failed" for item in items)
    return {
        "status": "failed" if failed else "complete",
        "processed": len(items),
        "failed": failed,
        "items": items,
    }
