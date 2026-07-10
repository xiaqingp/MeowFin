# Tech Design

## Status

- Project: MeowFin
- Approval: Approved by user on 2026-07-08
- Last updated: 2026-07-08
- Based on PRD version/date: Draft PRD, 2026-07-08

## Overview

MeowFin currently uses a lightweight Python stdlib backend and static HTML/CSS/JS frontend. The backend owns all data fetching, valuation, offline memo/profile generation, persistence, and job execution. The frontend renders cached/generated JSON and periodically refreshes quote fields.

## Architecture

- Backend: `meowfin/app.py`
  - HTTP server and API endpoints.
  - Quote, SEC financials, valuation, report assembly, memo context, Codex CLI invocation, generation jobs, snapshots, and API compatibility wrappers.
- Persistence: `meowfin/persistence.py`
  - SQLite schema, active watchlist, profile seeds, latest reports, and report history.
- Valuation engine: `meowfin/valuation_engine.py`
  - Financial metrics, five valuation models, valuation basis, price zones, and risk-adjusted valuation enrichment.
- Generation helpers: `meowfin/generation.py`
  - Codex CLI discovery, safe local CLI environment, JSON prompt execution, and JSON parsing.
- API endpoints: `meowfin/api_endpoints.py`
  - HTTP-independent API path dispatch for watchlist, quote, report, and generation-job endpoints.
- Source registry: `meowfin/sources.py`
  - Generic source construction per ticker using profile, SEC, IR, Tavily, finance media, peers, and fallback evidence.
- Frontend: `meowfin/static/index.html`, `meowfin/static/app.js`, `meowfin/static/styles.css`
  - Watchlist overview, selected stock report, value map, valuation basis, valuation model details, news/evidence sections, and manual generation controls.
  - M15 reorganizes selected-stock rendering into Overview, Filing Interpretation, Valuation, and Evidence views while preserving the existing left watchlist and home overview.
- Local data: `meowfin/data/`
  - SQLite is the source of truth for business state: active watchlist, profiles, latest reports, and report history.
  - Legacy JSON files remain readable as fallback for previously generated local data.
  - Raw/disposable caches such as quote, news, market stats, and SEC companyfacts remain file-backed.
- Tests: `tests/test_meowfin_milestones.py`
  - Current regression suite for backend behavior and frontend structure.

### Approved Quarterly Fundamental-analysis Extension

- Filing monitor:
  - Detects new 10-Q filings for Q1-Q3 and new 10-K filings for Q4/annual results.
  - Uses SEC accession number plus fiscal period for idempotency.
- Filing fact extraction:
  - Produces structured financial, segment, MD&A, KPI, guidance, and provenance records.
  - Reconciles periods, units, segment totals, and operating-expense flows before downstream use.
- Historical review:
  - Compares eight recent quarters and three recent annual interpretations by default.
  - Tracks management commitments and fulfillment outcomes.
- Fundamental interpretation:
  - Uses Codex CLI after deterministic extraction to explain business economics, causal changes, durability, moat, and valuation implications in Chinese.
  - Persists one current fundamental baseline while retaining every historical interpretation.
- Valuation handoff:
  - Converts source-backed fundamental conclusions into traceable changes to growth, margin, capital intensity, normalized earnings, model applicability, and confidence.
- Presentation:
  - Adds the quarterly interpretation, historical comparison, valuation-assumption changes, and a reconciled Sankey diagram to the persisted report surface.
  - Keeps Overview concise; Filing Interpretation owns filing history and Sankey; Valuation owns models and assumptions; Evidence owns source links and news.
  - Tab changes are client-side render state only and never trigger Codex CLI.

Planned stabilization keeps product behavior stable while improving boundaries:

- Cleanup layer:
  - Remove or isolate remaining GOOGL-specific defaults, fixtures, stale docs, and misleading status text.
- Analysis-quality layer:
  - Improve Chinese memo/evidence summaries without expanding finance-media ingestion.
- Profile/data reliability layer:
  - Validate and normalize ticker profile fields, peers, thesis breaks, and unsupported ticker behavior.
- Data-hygiene layer:
  - Move business state toward SQLite and keep file-backed JSON only for raw cache and legacy compatibility.
- Modularization layer:
  - Split `app.py` into focused modules only after tests cover current behavior.

## Data Model

- Watchlist item:
  - `ticker`, `company_name`, `sector`, `industry`, `profile_status`, `profile_supported`, `unsupported_reason`.
- Profile seed:
  - `ticker`, `company_name`, `sector`, `industry`, `business_summary`, `revenue_drivers`, `key_drivers`, `peers`, `customers_or_partners`, `thesis_breaks`, `search_keywords`, `profile_status`, `supported`, `unsupported_reason`.
- Report:
  - `ticker`, `company`, `quote`, `financials`, `valuation`, `news`, `thesis`, `memo`, `offline_status`, `generated_at`.
- Valuation:
  - `valuation_basis`: latest FY P/E, SEC TTM P/E, forward P/E when available, EV/EBITDA, owner earnings multiple, normalized cycle P/E.
  - `valuation_models`: conservative FCF floor, owner earnings, multistage DCF, EPS multiple, relative valuation.
  - `normalized_fair_value_range`, `conservative_floor_range`, `optimistic_value_range`, `price_zones`, `final_judgment`.
- News/evidence:
  - `title`, `url`, `source`, `published_at`, `fetched_at`, `included`, `reason`, `summary`, `relevance_score`, `tags`.
- Filing interpretation:
  - `ticker`, `accession_number`, `form`, `fiscal_period`, `filed_at`, `status`, `source_documents`, `limitations`, `generated_at`.
  - Structured facts retain `value`, `unit`, `period`, `source_url`, `source_section`, and fact type.
- Fundamental baseline:
  - Business model, segment economics, company-specific KPIs, normalized operating assumptions, moat status, thesis risks, and next verification items.
- Management commitment:
  - Original statement, period, metric or condition, expected timing, source, and outcome (`delivered`, `partially_delivered`, `missed`, `not_yet_testable`).
- Valuation assumption change:
  - Parameter, prior value or range, new value or range, evidence, classification, confidence, and affected valuation models.
- Sankey flow:
  - `source`, `target`, `value`, `unit`, `period`, and provenance; flows must reconcile before rendering.

### Persistence Source Of Truth

- SQLite `meowfin/data/meowfin.db` owns durable business state:
  - `watchlist`: active tickers, order, and active/inactive status for future generation.
  - `profiles`: normalized company profile seeds.
  - `latest_reports`: latest generated report per ticker.
  - `reports`: append-only report history.
- File-backed JSON remains for:
  - Legacy compatibility: older `watchlist.json`, `profiles/*.json`, and `report_*.json` can still be read when SQLite rows are absent.
  - Raw/disposable cache: quote, market stats, news, and SEC companyfacts responses.
- Default watchlist removal updates SQLite active state only. It does not delete profile rows, latest report rows, historical report rows, snapshots, or raw cache files.

## Interfaces and Contracts

- `GET /` serves the app.
- `GET /api/watchlist` returns watchlist items with profile labels.
- `POST /api/watchlist/{ticker}` adds ticker and runs one-time profile seed if needed.
- `GET /api/report/{ticker}` returns the latest offline report or an honest data-insufficient report; it must not call Codex CLI.
- `GET /api/quote/{ticker}` refreshes quote-level fields.
- `POST /api/generate/{ticker}` starts or runs backend generation for one ticker.
- `POST /api/generate-all` starts or runs backend generation for the watchlist.
- `DELETE /api/watchlist/{ticker}` removes the ticker from the active watchlist only; report/profile/cache/history files remain.
- CLI:
  - `python meowfin\app.py --check`
  - `python meowfin\app.py --generate TICKER`
  - `python meowfin\app.py --generate-all`
  - `python meowfin\app.py --host 0.0.0.0 --port 8091`

## Dependencies

| Dependency | Purpose | Risk or constraint |
| --- | --- | --- |
| Python stdlib | HTTP server, JSON, subprocess, local persistence | Simple but large `app.py` should be refactored after behavior stabilizes |
| SEC EDGAR/companyfacts | Financial history and filings | Requires User-Agent, tag fallback, caching, and honest missing-data handling |
| Free quote endpoints | Price and market data | May change or rate-limit; should be cached and fail open |
| Tavily key | Optional recent news/body search | Optional, secret must stay in `.env`, not reliable as the only source |
| Codex CLI | Offline Chinese memo/profile generation | Requires local install/login; must not run from frontend |

## Error Handling

- Unsupported ticker or insufficient SEC data returns `data_insufficient`, not invented valuation.
- Missing Codex CLI returns a clear local CLI installation/path/login error.
- Codex CLI timeout returns a timeout status and keeps deterministic report data.
- Missing news source body excludes the item from analysis and records a reason.
- Optional source failures are fail-open and recorded in source health/limitations.
- Missing optional earnings-call transcripts do not block a filing interpretation.
- Filing extraction or reconciliation failures block only unsupported claims, charts, or calculations and produce explicit limitations.
- A filing is not marked complete until required extraction, reasoning, persistence, and validation succeed; retries are idempotent.

## Security and Privacy

- `.env` is ignored by git and may contain optional source keys.
- Do not print or commit API keys.
- Local Codex CLI uses the user's local login state.
- Tailscale exposure is local-network exposure of the web app; avoid putting secrets in rendered pages.

## Performance and Scalability

- Quote refresh target: 60 seconds.
- Heavy data/report generation: manual in current milestone; future scheduler can run daily.
- Automatic review/recap is deferred and must not be added during the current stabilization scope.
- Cache SEC, quote, market stats, and source responses locally as raw/disposable files; keep business state in SQLite.
- Limit included news/evidence to about 10 items per ticker for first-pass token control.
- Frontend should render immediately from local JSON and not wait on LLM work.

## Testing Strategy

- Unit/regression tests in `tests/test_meowfin_milestones.py`.
- Syntax checks:
  - `python -m py_compile meowfin\app.py meowfin\sources.py`
  - `node --check meowfin\static\app.js`
- Smoke checks:
  - `python meowfin\app.py --check`
  - API report checks on `127.0.0.1:8091`
  - Browser/manual check for watchlist labels, report sections, and generate-current behavior.

## Risks

| Risk | Impact | Mitigation |
| --- | --- | --- |
| Finance media blocks full text | News may be sparse | Prefer full-body accessible sources, company IR, SEC, and clearly mark exclusions |
| P/E discrepancy between FY, TTM, and forward values | Wrong valuation narrative | Show multiple valuation bases and explain why they differ |
| Hidden GOOGL-specific logic | Other tickers look broken or mislabeled | Tests for non-GOOGL watchlist/profile/news/report paths |
| Frontend accidentally triggers generation | Slow UI and unpredictable cost | Keep generation behind backend job APIs and test `read_report_for_ui` offline-only behavior |
| Token usage grows with history/news | User quota pressure | Evidence compression and 10-item included evidence cap in V1 |
| SQLite/file compatibility ambiguity | Reports may appear missing after migration | Read SQLite first, then legacy JSON fallback; new business writes go to SQLite |

## Decisions

| Decision | Rationale | Date |
| --- | --- | --- |
| Keep current lightweight stack temporarily | Fast iteration and local-only usage | 2026-07-08 |
| Use multi-model valuation | Avoid one stale ratio or one depressed FCF range driving the conclusion | 2026-07-08 |
| Show FY/TTM/forward/EV/EBITDA basis separately | MU showed one P/E number can be misleading | 2026-07-08 |
| Profile seed via Codex CLI on add | Some tickers lack reliable profile metadata from simple quote sources | 2026-07-08 |
| Modularize after behavior is stabilized | The current backend is large, but behavior must remain test-protected during extraction | 2026-07-08 |
| Defer auto review | Current work should finish cleanup and reliability before recurring analysis logic | 2026-07-08 |
| Use DB-first persistence for business state | Watchlist, profiles, latest reports, and history need queryable durable state before auto review | 2026-07-09 |
| Generate fundamental baselines only from official filings | 10-Q/10-K provides the authoritative trigger and avoids duplicate earnings-release analysis | 2026-07-09 |
| Keep transcript support optional and official-first | IR transcripts improve management analysis but are neither universally available nor required | 2026-07-09 |
| Separate Sankey operating flows from cash conversion | Income-statement allocations must not falsely imply direct cash-flow causality | 2026-07-09 |

## Open Questions

- When should the single-file backend be split into modules?
- How should the app treat speculative/non-public tickers such as SPCX?
