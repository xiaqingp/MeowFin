# MeowFin Generalization Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Complete the unfinished MeowFin prototype work except news-ingestion expansion: multi-US-stock value reports, persistence, history, UI controls, scheduling, startup docs, and tests.

**Architecture:** Keep the current lightweight Python + static frontend shape. Add generic SEC/yfinance-like free data paths and SQLite persistence behind the existing JSON-compatible API. Do not add new paid data providers or make the frontend call Codex CLI.

**Tech Stack:** Python stdlib HTTP/server/sqlite/json, static HTML/CSS/JS, local Codex CLI for offline memo generation.

## Global Constraints

- Do not upgrade news ingestion in this pass.
- Frontend must not call Codex CLI or generate analysis in real time.
- Quote refresh stays lightweight and can run every 60 seconds.
- Heavy analysis remains manual/offline from CLI or backend endpoint.
- Non-supported/data-insufficient tickers must not invent valuation.
- Keep current GOOGL behavior working.
- No new paid APIs.

---

### Task 1: Generic US Stock Data Package

**Files:**
- Modify: `meowfin/app.py`
- Modify: `tests/test_meowfin_milestones.py`

**Interfaces:**
- Produces: `build_us_stock_package(ticker: str) -> dict`
- Produces: `sec_financials(ticker: str = "GOOGL") -> dict`
- Produces: `company_profile(ticker: str) -> dict`

- [ ] Add ticker-to-CIK lookup from SEC `company_tickers.json`.
- [ ] Make SEC companyfacts work for arbitrary ticker with tag fallbacks.
- [ ] Keep data-insufficient behavior when SEC data is missing.
- [ ] Add tests for GOOGL and at least one non-GOOGL ticker path using cached/mockable data.

### Task 2: Multi-Ticker Report Pipeline

**Files:**
- Modify: `meowfin/app.py`
- Modify: `tests/test_meowfin_milestones.py`

**Interfaces:**
- Produces: `build_report(ticker, ...)` that can compute valuation for any supported US ticker.
- Preserves: `read_report_for_ui(ticker)` offline-only behavior.

- [ ] Remove hard-coded GOOGL-only branch for supported SEC tickers.
- [ ] Use generic profile, metrics, peers fallback, news fallback, valuation, and thesis breaks.
- [ ] Add CLI support for generating one ticker or all watchlist tickers.
- [ ] Add tests for non-GOOGL supported generation without Codex.

### Task 3: SQLite Persistence and History Memo

**Files:**
- Modify: `meowfin/app.py`
- Create: `meowfin/data/meowfin.db` at runtime
- Modify: `tests/test_meowfin_milestones.py`

**Interfaces:**
- Produces: `init_db() -> None`
- Produces: `save_report_record(report: dict) -> None`
- Produces: `load_latest_report_record(ticker: str) -> dict | None`

- [ ] Store latest reports and historical report versions in SQLite.
- [ ] Preserve JSON cache compatibility while API first reads SQLite/latest report when available.
- [ ] Add previous-report comparison based on persisted report records.
- [ ] Add tests that report history survives process-level cache refresh.

### Task 4: Frontend Multi-Ticker Controls

**Files:**
- Modify: `meowfin/static/index.html`
- Modify: `meowfin/static/app.js`
- Modify: `meowfin/static/styles.css`
- Modify: `tests/test_meowfin_milestones.py`

**Interfaces:**
- Consumes: existing `/api/watchlist`, `/api/report/{ticker}`, `/api/quote/{ticker}`
- Produces: manual rebuild buttons calling backend rebuild endpoints.

- [ ] Show per-ticker status in the left watchlist.
- [ ] Add manual "生成当前" and "生成全部" buttons.
- [ ] Add value overview table for watchlist.
- [ ] Keep quote refresh separate from heavy report generation.
- [ ] Add tests for required DOM ids and no frontend Codex/memo calls.

### Task 5: Local Scheduler and Startup

**Files:**
- Modify: `meowfin/app.py`
- Create: `meowfin/start-meowfin.bat`
- Modify: `meowfin/README.md`

**Interfaces:**
- Produces: `--generate-all`
- Produces: `--scheduler`

- [ ] Add manual CLI: `python meowfin/app.py --generate-all`.
- [ ] Add optional scheduler loop for watchlist analysis refresh.
- [ ] Add Windows batch file using `HOST=0.0.0.0` and `PORT=8091`.
- [ ] Document local/Tailscale usage.

### Task 6: Verification

**Files:**
- Modify: `tests/test_meowfin_milestones.py`

**Checks:**
- [ ] `python tests\test_meowfin_milestones.py`
- [ ] `python meowfin\app.py --check`
- [ ] `node --check meowfin\static\app.js`
- [ ] `python meowfin\app.py --generate GOOGL`
- [ ] API `/api/report/GOOGL` returns `offline_status=ready`.
