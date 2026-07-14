from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

from research_contracts import validate_snapshot


def now_iso() -> str:
    return datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")


def _connect(db_path: Path) -> sqlite3.Connection:
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    return conn


def _json(value) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True)


def _loads(value: str | None, fallback):
    try:
        return json.loads(value) if value else fallback
    except json.JSONDecodeError:
        return fallback


def init_research_schema(db_path: Path) -> None:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    with _connect(db_path) as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS research_cycles (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                ticker TEXT NOT NULL,
                accession_number TEXT NOT NULL,
                fiscal_period TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'open',
                opened_at TEXT NOT NULL,
                closed_at TEXT,
                created_at TEXT NOT NULL,
                UNIQUE(ticker, accession_number)
            );
            CREATE TABLE IF NOT EXISTS valuation_snapshots (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                ticker TEXT NOT NULL,
                cycle_id INTEGER NOT NULL,
                kind TEXT NOT NULL,
                as_of TEXT NOT NULL,
                information_cutoff TEXT NOT NULL,
                target_date TEXT,
                status TEXT NOT NULL,
                prompt_version TEXT NOT NULL,
                model_version TEXT NOT NULL,
                parent_snapshot_ids_json TEXT NOT NULL,
                financial_inputs_json TEXT NOT NULL,
                assumptions_json TEXT NOT NULL,
                valuation_json TEXT NOT NULL,
                forecast_json TEXT NOT NULL,
                source_refs_json TEXT NOT NULL,
                limitations_json TEXT NOT NULL,
                created_at TEXT NOT NULL,
                FOREIGN KEY(cycle_id) REFERENCES research_cycles(id)
            );
            CREATE INDEX IF NOT EXISTS idx_valuation_snapshots_latest ON valuation_snapshots(ticker, kind, id DESC);
            CREATE TABLE IF NOT EXISTS news_runs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                ticker TEXT NOT NULL,
                cycle_id INTEGER NOT NULL,
                week_key TEXT NOT NULL,
                revision INTEGER NOT NULL,
                cutoff_at TEXT NOT NULL,
                status TEXT NOT NULL,
                prompt_version TEXT NOT NULL,
                result_json TEXT NOT NULL,
                error TEXT,
                created_at TEXT NOT NULL,
                UNIQUE(ticker, week_key, revision)
            );
            CREATE TABLE IF NOT EXISTS source_documents (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                canonical_url TEXT NOT NULL UNIQUE,
                publisher TEXT,
                published_at TEXT,
                retrieved_at TEXT,
                access_status TEXT NOT NULL,
                body_read INTEGER NOT NULL,
                source_role TEXT,
                content_hash TEXT,
                metadata_json TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS economic_events (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                ticker TEXT NOT NULL,
                event_key TEXT NOT NULL,
                current_status TEXT NOT NULL,
                current_json TEXT NOT NULL,
                first_seen_at TEXT NOT NULL,
                last_seen_at TEXT NOT NULL,
                UNIQUE(ticker, event_key)
            );
            CREATE TABLE IF NOT EXISTS event_revisions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                event_id INTEGER NOT NULL,
                news_run_id INTEGER,
                prior_status TEXT,
                new_status TEXT NOT NULL,
                payload_json TEXT NOT NULL,
                created_at TEXT NOT NULL,
                FOREIGN KEY(event_id) REFERENCES economic_events(id)
            );
            CREATE TABLE IF NOT EXISTS valuation_overlays (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                ticker TEXT NOT NULL,
                cycle_id INTEGER NOT NULL,
                event_id INTEGER NOT NULL,
                target_kind TEXT NOT NULL,
                assumption_path TEXT NOT NULL,
                status TEXT NOT NULL,
                change_json TEXT NOT NULL,
                valid_from TEXT NOT NULL,
                valid_to TEXT
            );
            CREATE TABLE IF NOT EXISTS forecast_reviews (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                ticker TEXT NOT NULL,
                snapshot_id INTEGER NOT NULL,
                review_type TEXT NOT NULL,
                as_of TEXT NOT NULL,
                matured INTEGER NOT NULL,
                metrics_json TEXT NOT NULL,
                explanation_json TEXT NOT NULL,
                created_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS prompt_versions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                prompt_id TEXT NOT NULL,
                version TEXT NOT NULL,
                status TEXT NOT NULL,
                content_hash TEXT NOT NULL,
                content_json TEXT NOT NULL,
                parent_version TEXT,
                created_at TEXT NOT NULL,
                UNIQUE(prompt_id, version)
            );
            CREATE TABLE IF NOT EXISTS model_versions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                model_id TEXT NOT NULL,
                version TEXT NOT NULL,
                status TEXT NOT NULL,
                config_json TEXT NOT NULL,
                parent_version TEXT,
                created_at TEXT NOT NULL,
                UNIQUE(model_id, version)
            );
            CREATE TABLE IF NOT EXISTS improvement_proposals (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                ticker TEXT,
                scope TEXT NOT NULL,
                proposal_type TEXT NOT NULL,
                target_id TEXT NOT NULL,
                status TEXT NOT NULL,
                proposal_json TEXT NOT NULL,
                evaluation_json TEXT NOT NULL,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS codex_runs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                ticker TEXT,
                entity_type TEXT NOT NULL,
                entity_id TEXT,
                prompt_id TEXT NOT NULL,
                prompt_version TEXT NOT NULL,
                prompt_hash TEXT NOT NULL,
                context_hash TEXT NOT NULL,
                requested_model TEXT,
                cli_version TEXT,
                web_search INTEGER NOT NULL,
                information_cutoff TEXT,
                timeout_seconds INTEGER NOT NULL,
                status TEXT NOT NULL,
                started_at TEXT NOT NULL,
                finished_at TEXT,
                output_hash TEXT,
                diagnostics_json TEXT NOT NULL
            );
            """
        )


def _cycle_from_row(row: sqlite3.Row) -> dict:
    return dict(row)


def open_cycle(db_path: Path, ticker: str, accession_number: str, fiscal_period: str) -> dict:
    init_research_schema(db_path)
    ticker = ticker.upper()
    with _connect(db_path) as conn:
        row = conn.execute("SELECT * FROM research_cycles WHERE ticker=? AND accession_number=?", (ticker, accession_number)).fetchone()
        if row:
            return _cycle_from_row(row)
        timestamp = now_iso()
        cursor = conn.execute(
            "INSERT INTO research_cycles(ticker, accession_number, fiscal_period, status, opened_at, created_at) VALUES (?, ?, ?, 'open', ?, ?)",
            (ticker, accession_number, fiscal_period, timestamp, timestamp),
        )
        row = conn.execute("SELECT * FROM research_cycles WHERE id=?", (cursor.lastrowid,)).fetchone()
    return _cycle_from_row(row)


def save_snapshot(db_path: Path, snapshot: dict) -> dict:
    checked = validate_snapshot(snapshot)
    if checked["status"] != "ready":
        raise ValueError("; ".join(checked["errors"]))
    init_research_schema(db_path)
    timestamp = now_iso()
    value = {**snapshot, "ticker": snapshot["ticker"].upper()}
    columns = (
        "ticker, cycle_id, kind, as_of, information_cutoff, target_date, status, prompt_version, model_version, "
        "parent_snapshot_ids_json, financial_inputs_json, assumptions_json, valuation_json, forecast_json, source_refs_json, limitations_json, created_at"
    )
    payload = (
        value["ticker"], value["cycle_id"], value["kind"], value.get("as_of") or timestamp,
        value["information_cutoff"], value.get("target_date"), value["status"], value["prompt_version"], value["model_version"],
        _json(value.get("parent_snapshot_ids", [])), _json(value.get("financial_inputs", {})), _json(value.get("assumptions", {})),
        _json(value.get("valuation", {})), _json(value.get("forecast", {})), _json(value.get("source_refs", [])),
        _json(value.get("limitations", [])), timestamp,
    )
    with _connect(db_path) as conn:
        cursor = conn.execute(f"INSERT INTO valuation_snapshots({columns}) VALUES ({','.join('?' for _ in payload)})", payload)
        row = conn.execute("SELECT * FROM valuation_snapshots WHERE id=?", (cursor.lastrowid,)).fetchone()
    return _snapshot_from_row(row)


def _snapshot_from_row(row: sqlite3.Row | None) -> dict | None:
    if not row:
        return None
    value = dict(row)
    for name, key, fallback in (
        ("parent_snapshot_ids_json", "parent_snapshot_ids", []), ("financial_inputs_json", "financial_inputs", {}),
        ("assumptions_json", "assumptions", {}), ("valuation_json", "valuation", {}),
        ("forecast_json", "forecast", {}), ("source_refs_json", "source_refs", []), ("limitations_json", "limitations", []),
    ):
        value[key] = _loads(value.pop(name), fallback)
    return value


def latest_snapshot(db_path: Path, ticker: str, kind: str) -> dict | None:
    init_research_schema(db_path)
    with _connect(db_path) as conn:
        row = conn.execute("SELECT * FROM valuation_snapshots WHERE ticker=? AND kind=? ORDER BY id DESC LIMIT 1", (ticker.upper(), kind)).fetchone()
    return _snapshot_from_row(row)


def _news_run_from_row(row: sqlite3.Row | None) -> dict | None:
    if not row:
        return None
    value = dict(row)
    value["result"] = _loads(value.pop("result_json"), {})
    return value


def save_news_run(db_path: Path, run: dict) -> dict:
    init_research_schema(db_path)
    value = {**run, "ticker": run["ticker"].upper()}
    with _connect(db_path) as conn:
        cursor = conn.execute(
            """INSERT INTO news_runs(ticker, cycle_id, week_key, revision, cutoff_at, status, prompt_version, result_json, error, created_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (value["ticker"], value["cycle_id"], value["week_key"], value["revision"], value["cutoff_at"], value["status"],
             value["prompt_version"], _json(value.get("result", {})), value.get("error"), now_iso()),
        )
        row = conn.execute("SELECT * FROM news_runs WHERE id=?", (cursor.lastrowid,)).fetchone()
    return _news_run_from_row(row)


def latest_news_run(db_path: Path, ticker: str, week_key: str | None = None) -> dict | None:
    init_research_schema(db_path)
    query = "SELECT * FROM news_runs WHERE ticker=?"
    args = [ticker.upper()]
    if week_key:
        query += " AND week_key=?"
        args.append(week_key)
    query += " ORDER BY id DESC LIMIT 1"
    with _connect(db_path) as conn:
        row = conn.execute(query, args).fetchone()
    return _news_run_from_row(row)


def save_source_document(db_path: Path, source: dict) -> dict:
    init_research_schema(db_path)
    value = {**source}
    with _connect(db_path) as conn:
        conn.execute(
            """INSERT INTO source_documents(canonical_url, publisher, published_at, retrieved_at, access_status, body_read, source_role, content_hash, metadata_json)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
               ON CONFLICT(canonical_url) DO UPDATE SET publisher=excluded.publisher, published_at=excluded.published_at,
               retrieved_at=excluded.retrieved_at, access_status=excluded.access_status, body_read=excluded.body_read,
               source_role=excluded.source_role, content_hash=excluded.content_hash, metadata_json=excluded.metadata_json""",
            (value["canonical_url"], value.get("publisher"), value.get("published_at"), value.get("retrieved_at"),
             value["access_status"], 1 if value.get("body_read") else 0, value.get("source_role"), value.get("content_hash"), _json(value.get("metadata", {}))),
        )
        row = conn.execute("SELECT * FROM source_documents WHERE canonical_url=?", (value["canonical_url"],)).fetchone()
    result = dict(row)
    result["body_read"] = bool(result["body_read"])
    result["metadata"] = _loads(result.pop("metadata_json"), {})
    return result


def _overlay_from_row(row: sqlite3.Row | None) -> dict | None:
    if not row:
        return None
    value = dict(row)
    value["change"] = _loads(value.pop("change_json"), {})
    return value


def save_overlay(db_path: Path, overlay: dict) -> dict:
    init_research_schema(db_path)
    value = {**overlay, "ticker": overlay["ticker"].upper()}
    with _connect(db_path) as conn:
        cursor = conn.execute(
            """INSERT INTO valuation_overlays(ticker, cycle_id, event_id, target_kind, assumption_path, status, change_json, valid_from, valid_to)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (value["ticker"], value["cycle_id"], value["event_id"], value["target_kind"], value["assumption_path"],
             value["status"], _json(value.get("change", {})), value["valid_from"], value.get("valid_to")),
        )
        row = conn.execute("SELECT * FROM valuation_overlays WHERE id=?", (cursor.lastrowid,)).fetchone()
    return _overlay_from_row(row)


def active_overlays(db_path: Path, ticker: str, target_kind: str) -> list[dict]:
    init_research_schema(db_path)
    with _connect(db_path) as conn:
        rows = conn.execute(
            "SELECT * FROM valuation_overlays WHERE ticker=? AND target_kind=? AND status='active' AND valid_to IS NULL ORDER BY id",
            (ticker.upper(), target_kind),
        ).fetchall()
    return [_overlay_from_row(row) for row in rows]


def save_review(db_path: Path, review: dict) -> dict:
    init_research_schema(db_path)
    value = {**review, "ticker": review["ticker"].upper()}
    with _connect(db_path) as conn:
        cursor = conn.execute(
            """INSERT INTO forecast_reviews(ticker, snapshot_id, review_type, as_of, matured, metrics_json, explanation_json, created_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
            (value["ticker"], value["snapshot_id"], value["review_type"], value["as_of"], 1 if value.get("matured") else 0,
             _json(value.get("metrics", {})), _json(value.get("explanation", {})), now_iso()),
        )
        row = conn.execute("SELECT * FROM forecast_reviews WHERE id=?", (cursor.lastrowid,)).fetchone()
    result = dict(row)
    result["matured"] = bool(result["matured"])
    result["metrics"] = _loads(result.pop("metrics_json"), {})
    result["explanation"] = _loads(result.pop("explanation_json"), {})
    return result


def save_prompt_version(db_path: Path, version: dict) -> dict:
    init_research_schema(db_path)
    value = {**version}
    with _connect(db_path) as conn:
        conn.execute(
            """INSERT INTO prompt_versions(prompt_id, version, status, content_hash, content_json, parent_version, created_at)
               VALUES (?, ?, ?, ?, ?, ?, ?)
               ON CONFLICT(prompt_id, version) DO UPDATE SET status=excluded.status, content_hash=excluded.content_hash,
               content_json=excluded.content_json, parent_version=excluded.parent_version""",
            (value["prompt_id"], value["version"], value["status"], value["content_hash"], _json(value.get("content", {})),
             value.get("parent_version"), now_iso()),
        )
        row = conn.execute("SELECT * FROM prompt_versions WHERE prompt_id=? AND version=?", (value["prompt_id"], value["version"])).fetchone()
    result = dict(row)
    result["content"] = _loads(result.pop("content_json"), {})
    return result


def save_improvement_proposal(db_path: Path, proposal: dict) -> dict:
    init_research_schema(db_path)
    value = {**proposal, "ticker": str(proposal.get("ticker") or "").upper() or None}
    timestamp = now_iso()
    with _connect(db_path) as conn:
        cursor = conn.execute(
            """INSERT INTO improvement_proposals(ticker, scope, proposal_type, target_id, status, proposal_json, evaluation_json, created_at, updated_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (value["ticker"], value["scope"], value["proposal_type"], str(value["target_id"]), value["status"],
             _json(value.get("proposal", {})), _json(value.get("evaluation", {})), timestamp, timestamp),
        )
        row = conn.execute("SELECT * FROM improvement_proposals WHERE id=?", (cursor.lastrowid,)).fetchone()
    result = dict(row)
    result["proposal"] = _loads(result.pop("proposal_json"), {})
    result["evaluation"] = _loads(result.pop("evaluation_json"), {})
    return result


def upsert_event_revision(db_path: Path, event: dict, revision: dict) -> dict:
    init_research_schema(db_path)
    ticker, event_key = event["ticker"].upper(), event["event_key"]
    timestamp = now_iso()
    with _connect(db_path) as conn:
        row = conn.execute("SELECT * FROM economic_events WHERE ticker=? AND event_key=?", (ticker, event_key)).fetchone()
        if row:
            event_id = row["id"]
            conn.execute("UPDATE economic_events SET current_status=?, current_json=?, last_seen_at=? WHERE id=?", (event["current_status"], _json(event), timestamp, event_id))
        else:
            cursor = conn.execute(
                "INSERT INTO economic_events(ticker, event_key, current_status, current_json, first_seen_at, last_seen_at) VALUES (?, ?, ?, ?, ?, ?)",
                (ticker, event_key, event["current_status"], _json(event), timestamp, timestamp),
            )
            event_id = cursor.lastrowid
        conn.execute(
            "INSERT INTO event_revisions(event_id, news_run_id, prior_status, new_status, payload_json, created_at) VALUES (?, ?, ?, ?, ?, ?)",
            (event_id, revision.get("news_run_id"), revision.get("prior_status"), revision["new_status"], _json(revision.get("payload", {})), timestamp),
        )
        out = conn.execute("SELECT * FROM economic_events WHERE id=?", (event_id,)).fetchone()
    value = dict(out)
    value["current"] = _loads(value.pop("current_json"), {})
    return value


def event_revisions(db_path: Path, event_id: int) -> list[dict]:
    init_research_schema(db_path)
    with _connect(db_path) as conn:
        rows = conn.execute("SELECT * FROM event_revisions WHERE event_id=? ORDER BY id", (event_id,)).fetchall()
    return [{**dict(row), "payload": _loads(row["payload_json"], {})} for row in rows]


def current_events(db_path: Path, ticker: str) -> list[dict]:
    init_research_schema(db_path)
    with _connect(db_path) as conn:
        rows = conn.execute("SELECT * FROM economic_events WHERE ticker=? ORDER BY last_seen_at DESC", (ticker.upper(),)).fetchall()
    return [{**dict(row), "current": _loads(row["current_json"], {})} for row in rows]


def source_documents_by_url(db_path: Path, urls: list[str]) -> list[dict]:
    if not urls:
        return []
    init_research_schema(db_path)
    placeholders = ",".join("?" for _ in urls)
    with _connect(db_path) as conn:
        rows = conn.execute(f"SELECT * FROM source_documents WHERE canonical_url IN ({placeholders})", urls).fetchall()
    found = {row["canonical_url"]: dict(row) for row in rows}
    return [{"url": url, "publisher": found.get(url, {}).get("publisher"), "published_at": found.get(url, {}).get("published_at"), "access_status": found.get(url, {}).get("access_status"), "body_read": bool(found.get(url, {}).get("body_read"))} for url in urls]


def save_codex_run(db_path: Path, run: dict) -> dict:
    init_research_schema(db_path)
    required = ("entity_type", "prompt_id", "prompt_version", "prompt_hash", "context_hash", "timeout_seconds", "status", "started_at")
    missing = [key for key in required if key not in run]
    if missing:
        raise ValueError(f"codex run missing: {', '.join(missing)}")
    value = {**run, "ticker": str(run.get("ticker") or "").upper() or None}
    with _connect(db_path) as conn:
        cursor = conn.execute(
            """INSERT INTO codex_runs(ticker, entity_type, entity_id, prompt_id, prompt_version, prompt_hash, context_hash,
               requested_model, cli_version, web_search, information_cutoff, timeout_seconds, status, started_at, finished_at,
               output_hash, diagnostics_json) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (value["ticker"], value["entity_type"], value.get("entity_id"), value["prompt_id"], value["prompt_version"],
             value["prompt_hash"], value["context_hash"], value.get("requested_model"), value.get("cli_version"),
             1 if value.get("web_search") else 0, value.get("information_cutoff"), value["timeout_seconds"], value["status"],
             value["started_at"], value.get("finished_at"), value.get("output_hash"), _json(value.get("diagnostics", {}))),
        )
        row = conn.execute("SELECT * FROM codex_runs WHERE id=?", (cursor.lastrowid,)).fetchone()
    result = dict(row)
    result["web_search"] = bool(result["web_search"])
    result["diagnostics"] = _loads(result.pop("diagnostics_json"), {})
    return result
