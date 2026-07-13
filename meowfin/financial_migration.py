from __future__ import annotations

from pathlib import Path

from . import financial_candidates, financial_compiler, persistence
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
            items.append(
                {
                    "ticker": symbol,
                    "accession_number": packet.get("accession_number"),
                    "status": "reused",
                    "compilation_status": current.get("status"),
                    "issue_codes": [],
                }
            )
            continue
        legacy = persistence.load_latest_fundamental_baseline(db_path, symbol)
        profile = _profile(db_path, symbol, legacy, _profile_loader)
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
            items.append(
                {
                    "ticker": symbol,
                    "accession_number": packet.get("accession_number"),
                    "status": result.get("status", "failed"),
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
