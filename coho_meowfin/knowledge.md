# Knowledge

## 2026-07-14 - GitHub publication layout

- Fact: The canonical remote is `https://github.com/xiaqingp/MeowFin.git`; rewritten MeowFin is published on `main`, while the pre-rewrite repository history is retained on `legacy-daily-stock-analysis`.
- Scope: Repository publication and recovery.
- Source: Local/remote ancestry audit performed before the 2026-07-14 migration.
- Usage: Never force-update `main` until the legacy branch exists remotely and points to the previous remote `main` commit.

## 2026-07-08 - Project location

- Fact: The repo root is `C:\Users\surreal\Documents\Finance`.
- Scope: Local development for this thread.
- Source: Current workspace and git root.
- Usage: Run commands from this directory unless a task needs a subdirectory.

## 2026-07-08 - App location

- Fact: The current MeowFin app code lives under `C:\Users\surreal\Documents\Finance\meowfin`.
- Scope: Current prototype implementation.
- Source: Local filesystem.
- Usage: Backend is `meowfin\app.py`; source registry is `meowfin\sources.py`; frontend is `meowfin\static`.

## 2026-07-08 - Run commands

- Fact: Start local server with `python meowfin\app.py --host 0.0.0.0 --port 8091` or `meowfin\start-meowfin.bat`.
- Scope: Local app operation.
- Source: `meowfin\README.md` and current implementation.
- Usage: Local URL is `http://127.0.0.1:8091`; Tailscale uses the Windows Tailscale IP plus `:8091`.

## 2026-07-08 - Refresh model

- Fact: Quote refresh is intended to be about every 60 seconds; heavy report/news/fundamental generation is manual in the current phase.
- Scope: Current product behavior.
- Source: User decision and app README.
- Usage: Do not add automatic heavy refresh until later milestone approval.

## 2026-07-08 - Watchlist removal

- Fact: Default delete removes a ticker only from the watchlist; report/profile/news/quote/snapshot/SQLite history is retained.
- Scope: Watchlist management and future automatic updates.
- Source: User decision.
- Usage: `Generate all` and future automatic update jobs must only use current watchlist tickers, so removed tickers are excluded until added back.

## 2026-07-08 - Codex CLI policy

- Fact: MeowFin uses local Codex CLI login state for offline generation and should not require `OPENAI_API_KEY`.
- Scope: Memo/profile generation.
- Source: User requirement and current implementation.
- Usage: Do not configure `codex_cli` as a LiteLLM model; do not introduce OpenAI API fallback.

## 2026-07-08 - Optional Tavily key

- Fact: A Tavily key is configured in local `.env`; `.env` is gitignored.
- Scope: Optional news search.
- Source: Local config and `.gitignore`.
- Usage: Never print or commit the key; code should work without it but may have fewer recent news items.

## 2026-07-08 - Verification commands

- Fact: Current verification commands include `python -m py_compile meowfin\app.py meowfin\sources.py`, `node --check meowfin\static\app.js`, and `python -m unittest tests.test_meowfin_milestones`.
- Scope: Regression testing.
- Source: Current test suite.
- Usage: Run these before claiming backend/frontend changes are complete.

## 2026-07-09 - Runtime sources vs legacy fixture

- Fact: Normal runtime source construction uses `build_sources(ticker, profile, cik, sec_cache)`. `google_sources()`, `seed_sources()`, and `GOOGL_CIK` are legacy GOOGL regression fixtures.
- Scope: News/evidence source construction.
- Source: M9 cleanup and `meowfin\sources.py`.
- Usage: Do not wire `google_sources()` back into normal report generation; add generic sources through `generic_seed_sources()` or `build_sources()`.

## 2026-07-09 - Evidence summary quality gate

- Fact: Codex memo prompts are built through `build_memo_prompt()`, and memo output is normalized by `normalize_value_analysis()` before it reaches the UI.
- Scope: Offline value-analysis memo generation and evidence presentation.
- Source: M10 cleanup.
- Usage: Keep included evidence summaries source-specific and Chinese; excluded sources must not get Chinese summaries; do not bypass the normalization gate when adding new memo paths.

## 2026-07-09 - Profile status contract

- Fact: Watchlist items and reports expose `profile_status`, `profile_supported`, and `unsupported_reason`. Empty or Unknown sector/industry values are normalized to `待补充`; unsupported tickers use `不适用`.
- Scope: Profile seed normalization, watchlist display, unsupported ticker reports.
- Source: M11 implementation.
- Usage: New profile paths should call `normalize_profile_seed()` and should not render raw `Unknown / Unknown` to the user.

## 2026-07-09 - Quarterly fundamental baseline

- Fact: Q1-Q3 fundamental interpretations are triggered by new 10-Q filings; Q4/annual interpretation is triggered by a new 10-K. Earnings releases do not independently create the durable baseline.
- Scope: Future M15 filing analysis and valuation integration.
- Source: User-approved product design.
- Usage: Use the SEC accession number and fiscal period for idempotency; official IR transcripts and presentations are optional supporting evidence.

## 2026-07-09 - Historical analysis window

- Fact: Quarterly interpretation defaults to eight recent quarters and three recent 10-K interpretations, with older history retrieved only for a material regime change.
- Scope: Future M15 context construction and token control.
- Source: User-approved product design.
- Usage: History establishes the normal state; current data is classified as structural, cyclical, one-time, or unconfirmed before it changes valuation assumptions.

## 2026-07-09 - Sankey integrity

- Fact: The quarterly report includes a Sankey view of segment revenue to total revenue and aggregate operating uses, plus a separate operating-cash-flow/CapEx/free-cash-flow strip.
- Scope: Future M15 report generation and frontend rendering.
- Source: User-approved product design.
- Usage: Reconcile all flows, never invent undisclosed segment costs, and do not draw operating income as operating cash flow.

## 2026-07-11 - Four valuation research contract

- Fact: MeowFin separates 1a filing baseline value, 1b filing forecast value, 2a current research value from credible post-filing evidence, and 2b forecast research value including monitored signals.
- Scope: All future valuation, API, persistence, review, and UI work.
- Source: User-approved PRD dated 2026-07-11.
- Usage: Preserve separate information cutoffs and versions; never collapse the four views into one mutable target price.

## 2026-07-11 - Review cadence and learning

- Fact: Active watchlist tickers refresh 2a/2b each Monday after the US close and review prior weekly snapshots; each new 10-Q/10-K refreshes 1a/1b and reviews the previous cycle.
- Scope: Scheduler, forecast review, prompt/model governance.
- Source: User-approved PRD dated 2026-07-11.
- Usage: Freeze old predictions before new results become current; backend computes errors, Codex explains them and proposes replay-tested prompt/model improvements.

## 2026-07-11 - News Intelligence evidence rule

- Fact: One Codex live-search prompt performs search, body reading when available, Chinese summary, relevance, impact path, and evidence-state classification. Complete source-specific analysis without a verified body is retained as `codex_synthesized`; title-only or generic snippet material remains discovery-only.
- Scope: Weekly News Intelligence and 2a/2b overlays.
- Source: User-approved PRD, real GOOGL search experiment dated 2026-07-11, and synthesized-evidence revision dated 2026-07-12.
- Usage: Preserve `full_text_verified` versus `codex_synthesized`, distinguish company-owned sources from independent corroboration, and prevent duplicate economic events from double-counting.

## 2026-07-13 - Financial compiler operations

- Fact: Financial artifacts are generated by `financial_compiler@1.1.0`; Codex CLI only supplies bounded candidates and business prose.
- Scope: Quarterly filing generation, valuation inputs, migration, API, and Filing Interpretation UI.
- Source: M24 implementation and real MU/GOOGL/AAPL/NVDA acceptance.
- Usage: Run `python meowfin/app.py --recompile-financials TICKER` for one stored filing or `python meowfin/app.py --migrate-financials` for active watchlist records. Missing stored raw text must remain `raw_filing_unavailable` with no hidden download.

## 2026-07-13 - Financial compiler acceptance baseline

- Fact: Final regression is 172 passed and 1 skipped. GOOGL/AAPL are ready; MU/NVDA have ready core facts and explicit optional gaps. JPM/ALL/O classify as bank/insurance/REIT with honest partial states. Server listens on `0.0.0.0:8091` and browser checks passed at desktop and 375px mobile widths.
- Scope: M24 delivery baseline.
- Source: Local SQLite inspection, explicit CLI commands, unit suite, HTTP smoke, and in-app browser verification.
- Usage: Compare future compiler changes against these real-company states and do not downgrade partial artifacts into false-ready UI output.
