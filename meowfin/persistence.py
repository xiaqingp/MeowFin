from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path


def now_iso() -> str:
    return datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")


def json_loads(raw: str | bytes | None) -> dict | list | None:
    if raw is None:
        return None
    try:
        return json.loads(raw)
    except (TypeError, json.JSONDecodeError):
        return None


def init_db(db_path: Path) -> None:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(db_path) as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS reports (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                ticker TEXT NOT NULL,
                generated_at TEXT NOT NULL,
                offline_status TEXT NOT NULL,
                report_json TEXT NOT NULL,
                created_at TEXT NOT NULL
            )
            """
        )
        conn.execute("CREATE INDEX IF NOT EXISTS idx_reports_ticker_id ON reports(ticker, id)")
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS latest_reports (
                ticker TEXT PRIMARY KEY,
                generated_at TEXT NOT NULL,
                offline_status TEXT NOT NULL,
                report_json TEXT NOT NULL,
                updated_at TEXT NOT NULL
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS watchlist (
                ticker TEXT PRIMARY KEY,
                position INTEGER NOT NULL,
                active INTEGER NOT NULL DEFAULT 1,
                updated_at TEXT NOT NULL
            )
            """
        )
        conn.execute("CREATE INDEX IF NOT EXISTS idx_watchlist_active_position ON watchlist(active, position)")
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS profiles (
                ticker TEXT PRIMARY KEY,
                profile_json TEXT NOT NULL,
                profile_status TEXT NOT NULL,
                supported INTEGER NOT NULL,
                updated_at TEXT NOT NULL
            )
            """
        )


def report_status(report: dict) -> str:
    return "ready" if report.get("value_analysis", {}).get("ok") else "analysis_missing"


def save_report_record(db_path: Path, report: dict) -> None:
    init_db(db_path)
    status = report_status(report)
    timestamp = now_iso()
    raw = json.dumps(report, ensure_ascii=False)
    with sqlite3.connect(db_path) as conn:
        conn.execute(
            "INSERT INTO reports(ticker, generated_at, offline_status, report_json, created_at) VALUES (?, ?, ?, ?, ?)",
            (
                report["ticker"].upper(),
                report.get("generated_at") or timestamp,
                status,
                raw,
                timestamp,
            ),
        )
        conn.execute(
            """
            INSERT INTO latest_reports(ticker, generated_at, offline_status, report_json, updated_at)
            VALUES (?, ?, ?, ?, ?)
            ON CONFLICT(ticker) DO UPDATE SET
                generated_at = excluded.generated_at,
                offline_status = excluded.offline_status,
                report_json = excluded.report_json,
                updated_at = excluded.updated_at
            """,
            (
                report["ticker"].upper(),
                report.get("generated_at") or timestamp,
                status,
                raw,
                timestamp,
            ),
        )


def load_latest_report_record(db_path: Path, ticker: str) -> dict | None:
    init_db(db_path)
    with sqlite3.connect(db_path) as conn:
        row = conn.execute(
            "SELECT report_json FROM reports WHERE ticker = ? ORDER BY id DESC LIMIT 1",
            (ticker.upper(),),
        ).fetchone()
    if not row:
        return None
    parsed = json_loads(row[0])
    return parsed if isinstance(parsed, dict) else None


def load_latest_report(db_path: Path, ticker: str) -> dict | None:
    init_db(db_path)
    with sqlite3.connect(db_path) as conn:
        row = conn.execute(
            "SELECT report_json FROM latest_reports WHERE ticker = ?",
            (ticker.upper(),),
        ).fetchone()
    if not row:
        return None
    parsed = json_loads(row[0])
    return parsed if isinstance(parsed, dict) else None


def clean_watchlist(items: list[str]) -> list[str]:
    cleaned = []
    for item in items:
        ticker = str(item).upper().strip()
        if ticker and ticker not in cleaned:
            cleaned.append(ticker)
    return cleaned


def save_watchlist(db_path: Path, items: list[str]) -> list[str]:
    cleaned = clean_watchlist(items)
    init_db(db_path)
    with sqlite3.connect(db_path) as conn:
        conn.execute("UPDATE watchlist SET active = 0, updated_at = ?", (now_iso(),))
        for position, ticker in enumerate(cleaned):
            conn.execute(
                """
                INSERT INTO watchlist(ticker, position, active, updated_at)
                VALUES (?, ?, 1, ?)
                ON CONFLICT(ticker) DO UPDATE SET
                    position = excluded.position,
                    active = 1,
                    updated_at = excluded.updated_at
                """,
                (ticker, position, now_iso()),
            )
    return cleaned


def load_watchlist(db_path: Path) -> list[str]:
    init_db(db_path)
    with sqlite3.connect(db_path) as conn:
        rows = conn.execute("SELECT ticker FROM watchlist WHERE active = 1 ORDER BY position, ticker").fetchall()
    return [row[0] for row in rows]


def save_profile(db_path: Path, profile: dict) -> dict:
    init_db(db_path)
    ticker = str(profile["ticker"]).upper()
    with sqlite3.connect(db_path) as conn:
        conn.execute(
            """
            INSERT INTO profiles(ticker, profile_json, profile_status, supported, updated_at)
            VALUES (?, ?, ?, ?, ?)
            ON CONFLICT(ticker) DO UPDATE SET
                profile_json = excluded.profile_json,
                profile_status = excluded.profile_status,
                supported = excluded.supported,
                updated_at = excluded.updated_at
            """,
            (
                ticker,
                json.dumps({**profile, "ticker": ticker}, ensure_ascii=False),
                profile.get("profile_status", "needs_review"),
                1 if profile.get("supported", True) else 0,
                now_iso(),
            ),
        )
    return {**profile, "ticker": ticker}


def load_profile(db_path: Path, ticker: str) -> dict | None:
    init_db(db_path)
    with sqlite3.connect(db_path) as conn:
        row = conn.execute("SELECT profile_json FROM profiles WHERE ticker = ?", (ticker.upper(),)).fetchone()
    if not row:
        return None
    parsed = json_loads(row[0])
    return parsed if isinstance(parsed, dict) else None
