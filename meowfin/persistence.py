from __future__ import annotations

import json
import sqlite3
from contextlib import closing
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
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS filing_packages (
                ticker TEXT NOT NULL,
                accession_number TEXT NOT NULL,
                form TEXT NOT NULL,
                fiscal_period TEXT NOT NULL,
                period_end TEXT,
                filed_at TEXT NOT NULL,
                status TEXT NOT NULL,
                packet_json TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                PRIMARY KEY (ticker, accession_number)
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS fundamental_interpretations (
                ticker TEXT NOT NULL,
                accession_number TEXT NOT NULL,
                fiscal_period TEXT NOT NULL,
                filed_at TEXT NOT NULL,
                interpretation_json TEXT NOT NULL,
                generated_at TEXT NOT NULL,
                PRIMARY KEY (ticker, accession_number)
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS latest_fundamental_baselines (
                ticker TEXT PRIMARY KEY,
                accession_number TEXT NOT NULL,
                baseline_json TEXT NOT NULL,
                updated_at TEXT NOT NULL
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
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS financial_compilations (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                ticker TEXT NOT NULL,
                accession_number TEXT NOT NULL,
                compiler_version TEXT NOT NULL,
                template_version TEXT NOT NULL,
                revision INTEGER NOT NULL,
                status TEXT NOT NULL,
                candidate_facts_json TEXT NOT NULL,
                packet_json TEXT NOT NULL,
                validation_json TEXT NOT NULL,
                created_at TEXT NOT NULL,
                UNIQUE(ticker, accession_number, compiler_version, revision)
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS filing_repair_runs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                ticker TEXT NOT NULL,
                accession_number TEXT NOT NULL,
                attempt INTEGER NOT NULL CHECK(attempt = 1),
                prompt_version TEXT NOT NULL,
                status TEXT NOT NULL,
                request_json TEXT NOT NULL,
                result_json TEXT,
                error TEXT,
                created_at TEXT NOT NULL,
                UNIQUE(ticker, accession_number, prompt_version, attempt)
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


def save_filing_packet(db_path: Path, packet: dict) -> dict:
    init_db(db_path)
    ticker = str(packet["ticker"]).upper()
    value = {**packet, "ticker": ticker}
    with sqlite3.connect(db_path) as conn:
        conn.execute(
            """INSERT INTO filing_packages(ticker, accession_number, form, fiscal_period, period_end, filed_at, status, packet_json, updated_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
               ON CONFLICT(ticker, accession_number) DO UPDATE SET form=excluded.form, fiscal_period=excluded.fiscal_period,
               period_end=excluded.period_end, filed_at=excluded.filed_at, status=excluded.status, packet_json=excluded.packet_json, updated_at=excluded.updated_at""",
            (ticker, value["accession_number"], value["form"], value["fiscal_period"], value.get("period_end"), value["filed_at"], value.get("status", "facts_ready"), json.dumps(value, ensure_ascii=False), now_iso()),
        )
    return value


def load_filing_packet(db_path: Path, ticker: str, accession_number: str) -> dict | None:
    init_db(db_path)
    with sqlite3.connect(db_path) as conn:
        row = conn.execute("SELECT packet_json FROM filing_packages WHERE ticker=? AND accession_number=?", (ticker.upper(), accession_number)).fetchone()
    value = json_loads(row[0]) if row else None
    return value if isinstance(value, dict) else None


def load_latest_filing_packet(db_path: Path, ticker: str) -> dict | None:
    init_db(db_path)
    with closing(sqlite3.connect(db_path)) as conn, conn:
        row = conn.execute(
            """
            SELECT packet_json FROM filing_packages
            WHERE ticker = ?
            ORDER BY filed_at DESC, updated_at DESC
            LIMIT 1
            """,
            (ticker.upper(),),
        ).fetchone()
    value = json_loads(row[0]) if row else None
    return value if isinstance(value, dict) else None


def save_fundamental_interpretation(
    db_path: Path, interpretation: dict, *, update_latest: bool = True
) -> dict:
    init_db(db_path)
    ticker = str(interpretation["ticker"]).upper()
    value = {**interpretation, "ticker": ticker}
    generated_at = value.get("generated_at") or now_iso()
    with sqlite3.connect(db_path) as conn:
        conn.execute(
            """INSERT INTO fundamental_interpretations(ticker, accession_number, fiscal_period, filed_at, interpretation_json, generated_at)
               VALUES (?, ?, ?, ?, ?, ?)
               ON CONFLICT(ticker, accession_number) DO UPDATE SET fiscal_period=excluded.fiscal_period, filed_at=excluded.filed_at,
               interpretation_json=excluded.interpretation_json, generated_at=excluded.generated_at""",
            (ticker, value["accession_number"], value["fiscal_period"], value["filed_at"], json.dumps(value, ensure_ascii=False), generated_at),
        )
        if update_latest:
            conn.execute(
                """INSERT INTO latest_fundamental_baselines(ticker, accession_number, baseline_json, updated_at) VALUES (?, ?, ?, ?)
                   ON CONFLICT(ticker) DO UPDATE SET accession_number=excluded.accession_number, baseline_json=excluded.baseline_json, updated_at=excluded.updated_at""",
                (ticker, value["accession_number"], json.dumps(value, ensure_ascii=False), now_iso()),
            )
    return value


def load_latest_fundamental_baseline(db_path: Path, ticker: str) -> dict | None:
    init_db(db_path)
    with sqlite3.connect(db_path) as conn:
        row = conn.execute("SELECT baseline_json FROM latest_fundamental_baselines WHERE ticker=?", (ticker.upper(),)).fetchone()
    value = json_loads(row[0]) if row else None
    return value if isinstance(value, dict) else None


def load_fundamental_history(db_path: Path, ticker: str, limit: int = 12) -> list[dict]:
    init_db(db_path)
    with sqlite3.connect(db_path) as conn:
        rows = conn.execute("SELECT interpretation_json FROM fundamental_interpretations WHERE ticker=? ORDER BY filed_at DESC, generated_at DESC LIMIT ?", (ticker.upper(), int(limit))).fetchall()
    return [value for row in rows if isinstance((value := json_loads(row[0])), dict)]


def load_fundamental_interpretation(db_path: Path, ticker: str, accession_number: str) -> dict | None:
    init_db(db_path)
    with sqlite3.connect(db_path) as conn:
        row = conn.execute(
            "SELECT interpretation_json FROM fundamental_interpretations WHERE ticker=? AND accession_number=?",
            (ticker.upper(), accession_number),
        ).fetchone()
    value = json_loads(row[0]) if row else None
    return value if isinstance(value, dict) else None


def _financial_compilation_row(row) -> dict:
    return {
        "id": row[0],
        "ticker": row[1],
        "accession_number": row[2],
        "compiler_version": row[3],
        "template_version": row[4],
        "revision": row[5],
        "status": row[6],
        "candidate_facts": json_loads(row[7]) or [],
        "packet": json_loads(row[8]) or {},
        "validation": json_loads(row[9]) or {},
        "created_at": row[10],
    }


def save_financial_compilation(db_path: Path, compilation: dict) -> dict:
    init_db(db_path)
    ticker = str(compilation["ticker"]).upper()
    created_at = compilation.get("created_at") or now_iso()
    with closing(sqlite3.connect(db_path)) as conn, conn:
        cursor = conn.execute(
            """
            INSERT INTO financial_compilations(
                ticker, accession_number, compiler_version, template_version,
                revision, status, candidate_facts_json, packet_json,
                validation_json, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                ticker,
                compilation["accession_number"],
                compilation["compiler_version"],
                compilation["template_version"],
                int(compilation["revision"]),
                compilation["status"],
                json.dumps(compilation.get("candidate_facts") or [], ensure_ascii=False),
                json.dumps(compilation.get("packet") or {}, ensure_ascii=False),
                json.dumps(compilation.get("validation") or {}, ensure_ascii=False),
                created_at,
            ),
        )
        row_id = cursor.lastrowid
    return {**compilation, "id": row_id, "ticker": ticker, "created_at": created_at}


def latest_financial_compilation(
    db_path: Path, ticker: str, accession_number: str | None = None
) -> dict | None:
    init_db(db_path)
    query = "SELECT * FROM financial_compilations WHERE ticker = ?"
    params = [ticker.upper()]
    if accession_number is not None:
        query += " AND accession_number = ?"
        params.append(accession_number)
    query += " ORDER BY id DESC LIMIT 1"
    with closing(sqlite3.connect(db_path)) as conn, conn:
        row = conn.execute(query, params).fetchone()
    return _financial_compilation_row(row) if row else None


def financial_compilation_history(
    db_path: Path, ticker: str, accession_number: str
) -> list[dict]:
    init_db(db_path)
    with closing(sqlite3.connect(db_path)) as conn, conn:
        rows = conn.execute(
            """
            SELECT * FROM financial_compilations
            WHERE ticker = ? AND accession_number = ?
            ORDER BY id DESC
            """,
            (ticker.upper(), accession_number),
        ).fetchall()
    return [_financial_compilation_row(row) for row in rows]


def _filing_repair_row(row) -> dict:
    return {
        "id": row[0],
        "ticker": row[1],
        "accession_number": row[2],
        "attempt": row[3],
        "prompt_version": row[4],
        "status": row[5],
        "request": json_loads(row[6]) or {},
        "result": json_loads(row[7]),
        "error": row[8],
        "created_at": row[9],
    }


def save_filing_repair_run(db_path: Path, run: dict) -> dict:
    init_db(db_path)
    ticker = str(run["ticker"]).upper()
    created_at = run.get("created_at") or now_iso()
    with closing(sqlite3.connect(db_path)) as conn, conn:
        cursor = conn.execute(
            """
            INSERT INTO filing_repair_runs(
                ticker, accession_number, attempt, prompt_version, status,
                request_json, result_json, error, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                ticker,
                run["accession_number"],
                int(run.get("attempt", 1)),
                run["prompt_version"],
                run["status"],
                json.dumps(run.get("request") or {}, ensure_ascii=False),
                json.dumps(run.get("result"), ensure_ascii=False)
                if run.get("result") is not None
                else None,
                run.get("error"),
                created_at,
            ),
        )
        row_id = cursor.lastrowid
    return {**run, "id": row_id, "ticker": ticker, "created_at": created_at}


def filing_repair_runs(
    db_path: Path, ticker: str, accession_number: str
) -> list[dict]:
    init_db(db_path)
    with closing(sqlite3.connect(db_path)) as conn, conn:
        rows = conn.execute(
            """
            SELECT * FROM filing_repair_runs
            WHERE ticker = ? AND accession_number = ?
            ORDER BY id DESC
            """,
            (ticker.upper(), accession_number),
        ).fetchall()
    return [_filing_repair_row(row) for row in rows]
