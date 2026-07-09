# MeowFin V1 Implementation Plan

Historical note: this was the original GOOGL-first prototype plan. The current product baseline, implementation plan, and execution state live in `coho_meowfin/`.

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build a local US-stock value-investing research app focused on one working GOOGL page first.

**Architecture:** A small Python stdlib HTTP server serves static HTML/CSS/JS and JSON endpoints. Data is fetched/cached locally with separate TTLs: quote refreshes frequently, fundamentals/news refresh daily-ish.

**Tech Stack:** Python stdlib, browser-native HTML/CSS/JS, Yahoo chart/quote endpoints, SEC cached companyfacts, optional Tavily via `TAVILY_API_KEY`.

## Global Constraints

- Only US stocks in V1.
- No K-line, no technical trading recommendation.
- Price refresh is separate from fundamentals/news refresh.
- News must display original published date; fetch time is separate.
- Do not analyze title-only news.
- Do not require OpenAI API key for V1 deterministic analysis.
- Do not delete `C:\Users\surreal\MyProjects\daily_stock_analysis`; treat it as archived/reference.

---

### Task 1: Local App Shell

**Files:**
- Create: `meowfin/app.py`
- Create: `meowfin/static/index.html`
- Create: `meowfin/static/app.js`
- Create: `meowfin/static/styles.css`

**Interfaces:**
- Produces: `GET /`, `GET /api/watchlist`, `GET /api/report/{ticker}`, `GET /api/quote/{ticker}`

- [x] Build a one-process server.
- [x] Render a GOOGL-first value page.
- [x] Keep quote refresh independent in the frontend.

### Task 2: Data And Analysis

**Files:**
- Modify: `meowfin/app.py`

**Interfaces:**
- Produces: `build_report(ticker: str) -> dict`
- Produces: `fetch_quote(ticker: str) -> dict`

- [x] Pull current quote from Yahoo chart API.
- [x] Pull/fallback SEC facts from local cache.
- [x] Compute margins, ROE, ROIC, FCF yield, valuation ranges.
- [x] Represent news with `published_at`, `fetched_at`, `included`, and `reason`.

### Task 3: Archive Note

**Files:**
- Create: `docs/archive-daily-stock-analysis.md`

**Interfaces:**
- Produces: human-readable note that DSA is reference-only.

- [x] Document that old code remains untouched.
- [x] Document which ideas can be copied later: Codex CLI backend, fetchers, diagnostics.

### Task 4: Verification

**Files:**
- Modify: `meowfin/app.py`

**Interfaces:**
- Produces: `python meowfin/app.py --check`

- [x] Add a no-server smoke check.
- [x] Verify report has quote, financial metrics, news timestamps, and no technical advice.
