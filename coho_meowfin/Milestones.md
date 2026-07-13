# Milestones

## Status

- Project: MeowFin
- Approval: M16-M23 approved by user on 2026-07-12
- Last updated: 2026-07-13
- Approved scope: M16 -> M17 -> M18 -> M19 -> M22 -> M24 -> M20 -> M21 -> M23

## Milestone Summary

Execution order for the new scope: M16 -> M17 -> M18 -> M19 -> M22 -> M20 -> M21 -> M23.

| Milestone | Goal | Status | Test summary |
| --- | --- | --- | --- |
| M1 - Product Shell | Local light-mode app with watchlist and selected report | Completed | Covered by frontend structure tests and manual browser checks |
| M2 - Value Data And Valuation | SEC/quote-backed value report with multi-model valuation | Foundation retained; legacy duplicate cleanup moves to M17 | Unit tests cover explicit-assumption valuation fields and model details |
| M3 - Offline Generation | Backend-only Codex CLI memo/profile generation | CLI foundation retained; generic memo role superseded | Tests cover local CLI and offline UI read behavior |
| M4 - Generic Ticker Support | Remove GOOGL-only assumptions for normal US ticker flow | Completed and retained | Non-GOOGL runtime defaults covered by tests; legacy GOOGL fixture remains isolated |
| M5 - Evidence And News | Earlier crawler/ranking/summary pipeline | Superseded by M18 for authoritative research | Legacy source tests remain; new evidence semantics move to News Intelligence |
| M6 - Local Operations | Tailscale-ready server, manual generation, docs, scheduler | Server/job foundation retained; scheduler replaced by M20 | Server runs on `0.0.0.0:8091`; new weekly scheduler is separately tested |
| M7 - Persistence And Review Memory | Earlier report snapshots and prior-vs-current comparison | Superseded by M16/M20/M21 | Legacy history remains readable; new research history is append-only SQLite |
| M8 - Refactor | Split prototype backend into maintainable modules | Superseded by M13 | M13 completed the approved modularization scope |
| M9 - Current Cleanup And Stabilization | Clean current product shell and remove misleading prototype leftovers | Completed | `python -m unittest tests.test_meowfin_milestones`; py/node syntax checks; HTTP smoke |
| M10 - Analysis Quality Without New News Providers | Improve Chinese summaries and evidence-to-judgment quality | Quality rules retained; old summary path superseded by M18 | Prompt/normalization/UI tests remain regression coverage |
| M11 - Data And Profile Reliability | Make profile/ticker/company metadata predictable and honest | Completed | Profile normalization/API/frontend tests plus full regression passed |
| M12 - Persistence And Data Hygiene | Move durable business state to SQLite while keeping raw cache file-backed | Completed | DB-first persistence tests plus full regression passed |
| M13 - Backend Modularization | Split the large backend into tested modules without product behavior changes | Completed foundation; continued by M16-M21 | Persistence, valuation, generation CLI, and API endpoint modules extracted |
| M14 - Auto Review And Historical Memory | Earlier deferred review placeholder | Superseded by M20-M21 | New PRD defines the concrete weekly/quarterly review loop |
| M15 - Quarterly Fundamental Analysis | Turn each new 10-Q/10-K into a durable business-economics baseline that constrains valuation | Completed for current GOOGL scope | 55 tests pass, 1 skipped; real GOOGL baseline/API/UI smoke exists |
| M16 - Research Contracts And Storage | Add immutable cycles, four-view snapshots, events, reviews, and version records | Completed | Contract and SQLite round-trip tests passed |
| M17 - Shared Valuation And Filing Forecast | Refactor shared calculator and produce versioned 1a/1b | Completed | Valuation compatibility and filing-forecast tests passed; real GOOGL 1a/1b persisted |
| M18 - Codex News Intelligence | Add one-prompt live-search research and durable event ledger | Completed | Prompt, source-access, deduplication, and real GOOGL P4 run passed |
| M19 - Weekly 2a/2b Valuation | Convert credible and monitored evidence into recomputed 2a/2b | Completed | Overlay ancestry and four snapshot persistence tests passed; real GOOGL 2a/2b persisted |
| M22 - Research APIs And Core UI | Present four values, evidence maturity, and changes before automation | Completed | API, JS syntax, HTTP smoke, and 74-test regression passed |
| M20 - Weekly Scheduling And Review | Run Monday cycles and review prior 2a/2b without hindsight | Not started | Due-key, idempotency, interim/final review tests |
| M21 - Quarterly Review And Learning | Score prior forecasts, complete Review UI, and propose replay-tested improvements | Not started | Metrics, proposal lifecycle, no-leakage replay, and Review UI tests |
| M23 - GOOGL End-To-End Validation | Verify live current research and real historical-quarter replay | Not started | Full regression, real Codex search, historical replay, HTTP and browser smoke |
| M24 - Financial Fact Compiler | Make filing numbers deterministic, versioned, reconciled, and source-linked | Completed | 172 tests passed, 1 skipped; real MU/GOOGL/AAPL/NVDA compile plus desktop/mobile browser acceptance |

## Milestone Details

### M1 - Product Shell

- Goal: Build a local app that preserves the liked layout: search/add ticker, left watchlist, right stock report, plus home watchlist overview.
- Scope: Static frontend, light mode, watchlist rendering, selected ticker report, manual generation buttons.
- Out of scope: Full redesign system, mobile optimization, authentication.
- Status: Completed foundation; company research UI is extended by M22.
- Acceptance criteria:
  - Home shows watchlist value overview.
  - Selecting a ticker shows that ticker's report.
  - No dark mode default.

#### Tasks

| Task | Description | Status | Test plan | Test result |
| --- | --- | --- | --- | --- |
| T1 | Build local Python/static frontend shell | Completed | Frontend DOM tests and manual browser check | Passed |
| T2 | Add watchlist add/select flow | Completed | API and JS tests | Passed |
| T3 | Reposition watchlist overview to home instead of under selected stock | Completed | Manual UI check | Passed |
| T4 | Add default watchlist removal that preserves history | Completed | UI/API contract test | Passed |

#### Delivery Notes

- Current app is served from `meowfin/app.py`.

### M2 - Value Data And Valuation

- Goal: Replace K-line/trading logic with financial quality, valuation, and margin-of-safety analysis.
- Scope: SEC financials, quote data, multi-model valuation, valuation basis, price zones, final judgment.
- Out of scope: Complex DCF UI beyond first-pass model explanation.
- Status: Core completed and retained; duplicate legacy valuation/enrichment cleanup moves to M17.
- Acceptance criteria:
  - Report shows normalized fair value, conservative floor, optimistic range, buy/watch/expensive zones.
  - Shows five valuation models with explanations.
  - Shows FY P/E, SEC TTM P/E, forward P/E when available, EV/EBITDA, owner earnings multiple.

#### Tasks

| Task | Description | Status | Test plan | Test result |
| --- | --- | --- | --- | --- |
| T1 | Build SEC-backed financial metrics | Completed | Unit tests for SEC/valuation | Passed |
| T2 | Add five valuation models | Completed | Tests assert model ids and model details | Passed |
| T3 | Add valuation basis to address stale P/E differences | Completed | Test `valuation_basis` | Passed |
| T4 | Format numbers with `M`/`B` and commas | Completed | Frontend render/manual check | Passed |

#### Delivery Notes

- MU case drove the decision to show both latest fiscal-year and TTM valuation basis.

### M3 - Offline Generation

- Goal: Use local Codex CLI to generate Chinese profile/memo content through backend-only pipeline.
- Scope: Codex CLI path handling, profile seed on add, memo generation on backend generate, persistent generated report.
- Out of scope: OpenAI Platform API key, LiteLLM, frontend LLM calls.
- Status: Local CLI boundary completed and retained; generic memo output is superseded by filing/news/forecast-specific prompts.
- Acceptance criteria:
  - `GET /api/report/{ticker}` does not call Codex CLI.
  - Generate-current triggers backend pipeline.
  - Missing Codex CLI/login gives a clear local CLI error.

#### Tasks

| Task | Description | Status | Test plan | Test result |
| --- | --- | --- | --- | --- |
| T1 | Prefer npm `codex.cmd` local CLI path | Completed | CLI smoke and generation test | Passed previously |
| T2 | Add offline memo persistence | Completed | Test cached memo survives UI read | Passed |
| T3 | Add one-time profile seed for unknown ticker | Completed | Tests for `ensure_profile_seed` | Passed |
| T4 | Make frontend generation a backend job, not direct generation | Completed | Offline read test | Passed |

#### Delivery Notes

- No OpenAI API key is required for this path.

### M4 - Generic Ticker Support

- Goal: Make normal US tickers work without GOOGL-specific labels, news branches, or report branches.
- Scope: SEC CIK lookup, generic profile labels, generic source construction, non-GOOGL reports for MU/AAPL/META.
- Out of scope: Perfect support for unsupported/speculative/non-public tickers.
- Status: Completed.
- Acceptance criteria:
  - MU/AAPL/META show names, sector/industry, and non-empty evidence when sources are available.
  - Watchlist labels do not say "美股 ticker" except as a true fallback.
  - GOOGL-only code is either removed or isolated as optional fallback/test fixture.

#### Tasks

| Task | Description | Status | Test plan | Test result |
| --- | --- | --- | --- | --- |
| T1 | Generalize source registry through `build_sources` | Completed | MU generic source test | Passed |
| T2 | Persist non-GOOGL profile seeds | Completed | Profile tests and manual MU check | Passed |
| T3 | Remove GOOGL-only report/news branch | Completed | Non-GOOGL report tests | Passed |
| T4 | Audit remaining GOOGL defaults and fixture code | In progress | `rg GOOGL google_sources` audit | Needs cleanup decision |

#### Delivery Notes

- Some GOOGL defaults remain as startup defaults, fixtures, examples, and fallback profile logic.

### M5 - Evidence And News

- Goal: Build a trustworthy evidence layer that uses full accessible content, not just titles, and explains inclusion/exclusion.
- Scope: SEC/company IR, optional Tavily, finance media when body is accessible, peers, industry/market evidence, recency sorting.
- Out of scope: Paid Bloomberg/Reuters/WSJ/FT full-text access.
- Status: Superseded by M18 as the authoritative semantic news path; legacy source utilities remain compatibility/discovery inputs only.
- Acceptance criteria:
  - Included evidence has usable body/source content.
  - Excluded evidence gives an exclusion reason and is not translated.
  - Included evidence has Chinese summaries generated in the offline pipeline.
  - News is sorted by publication time.

#### Tasks

| Task | Description | Status | Test plan | Test result |
| --- | --- | --- | --- | --- |
| T1 | Add generic source registry | Completed | Source tests | Passed |
| T2 | Add include/exclude reasons | Completed | Report/news tests | Passed |
| T3 | Sort news by publication time | Completed | Frontend/manual check | Passed |
| T4 | Improve finance-media body ingestion in the crawler path | Superseded by M18 | News Intelligence source-access tests | Superseded |
| T5 | Generate Chinese summaries in the crawler/template path | Superseded by M18 | One-prompt included-summary tests | Superseded |

#### Delivery Notes

- Optional Tavily key is configured locally in `.env` and ignored by git.

### M6 - Local Operations

- Goal: Make the app easy to run locally and accessible from iPad over Tailscale.
- Scope: Startup batch file, host/port config, smoke commands, optional scheduler.
- Out of scope: Admin firewall changes, hosted deployment.
- Status: Server, Tailscale, CLI, and job foundation retained; interval scheduler is replaced by M20 weekly scheduling.
- Acceptance criteria:
  - Server listens on `0.0.0.0:8091`.
  - Local URL works.
  - Tailscale URL works if Windows firewall/network allows it.

#### Tasks

| Task | Description | Status | Test plan | Test result |
| --- | --- | --- | --- | --- |
| T1 | Add `start-meowfin.bat` for `0.0.0.0:8091` | Completed | Port listen check | Passed |
| T2 | Document local and Tailscale URLs | Completed | README check | Passed |
| T3 | Add optional interval scheduler CLI | Superseded by M20 | Monday due-key and idempotency tests | Superseded |
| T4 | Windows firewall allow rule | Blocked outside app | Requires admin/user action | Non-admin command failed |

#### Delivery Notes

- Last known Tailscale IP in this thread was `100.119.212.4`; verify before relying on it.

### M7 - Persistence And Review Memory

- Goal: Roll history and prior analysis into future analysis without drifting or wasting tokens.
- Scope: Snapshot schema, prior-vs-current comparison, monthly/biweekly review, evidence compression.
- Out of scope: Cloud sync.
- Status: Superseded by M16/M20/M21; legacy report history remains readable.
- Acceptance criteria:
  - Each new generation can compare with the previous generated report.
  - Memo states what changed, what did not, and why.
  - Token usage stays bounded by compressed evidence and selected history.

#### Tasks

| Task | Description | Status | Test plan | Test result |
| --- | --- | --- | --- | --- |
| T1 | Define durable snapshot schema | Superseded by M16 | Research-store schema tests | Superseded |
| T2 | Add prior-vs-current analysis block | Superseded by M20-M21 | Weekly/quarterly review tests | Superseded |
| T3 | Add review cadence controls | Superseded by M20 | Monday ET scheduler tests | Superseded |

#### Delivery Notes

- Some snapshot files already exist, but the review memory contract is not finished.
- Historical note: the earlier design was postponed; the approved 2026-07-11 PRD replaces it with M16/M20/M21.

### M8 - Refactor

- Goal: Split the growing prototype into maintainable backend modules.
- Scope: Data providers, valuation service, source service, generation service, persistence service, API server.
- Out of scope: Changing product behavior.
- Status: Superseded by M13.
- Acceptance criteria:
  - Behavior-preserving tests pass before and after split.
  - No product regression in GOOGL/MU/AAPL/META flows.

#### Tasks

| Task | Description | Status | Test plan | Test result |
| --- | --- | --- | --- | --- |
| T1 | Extract valuation module | Superseded by M13 | Existing valuation tests | Passed under M13 |
| T2 | Extract sources/news module boundaries further | Superseded by M13 | Source tests | Passed under M13 |
| T3 | Extract generation/profile service | Superseded by M13 | Codex mock tests | Passed under M13 |

#### Delivery Notes

- M8 was the original broad refactor placeholder. M13 replaced it with an approved, test-backed modularization scope and completed the relevant persistence, valuation, generation, and API boundary extractions.
- No separate M8 implementation remains planned.

### M9 - Current Cleanup And Stabilization

- Goal: Finish the current product cleanup before adding larger capabilities.
- Scope: GOOGL leftover audit, stale docs, current UI state text, watchlist removal semantics, generate-all watchlist-only guarantee.
- Out of scope: New finance-media ingestion and automatic review.
- Status: Completed.
- Acceptance criteria:
  - Remaining GOOGL-specific code is either removed, generalized, or explicitly isolated as fixture/fallback.
  - Docs no longer describe old GOOGL-only behavior as current truth.
  - Removed watchlist tickers do not participate in generate-all or future automatic update jobs.
  - Current product status and errors are clear to the user.

#### Tasks

| Task | Description | Status | Test plan | Test result |
| --- | --- | --- | --- | --- |
| T1 | Audit and classify remaining GOOGL/Alphabet references | Completed | `rg GOOGL Alphabet google_sources` audit | Runtime defaults generalized; legacy GOOGL source helpers classified as regression fixture |
| T2 | Remove/generalize runtime GOOGL defaults where appropriate | Completed | Unit tests and HTTP smoke | Passed |
| T3 | Update stale docs to point to Coho baseline | Completed | Manual doc review | Passed |
| T4 | Verify watchlist removal and generate-all exclusion semantics | Completed | Existing UI/API contract test | Passed |

#### Delivery Notes

- Default watchlist is now empty instead of GOOGL-first.
- `--check` uses the current watchlist's first ticker or AAPL as a generic smoke fallback.
- `Generate all` reads only the current watchlist and returns a clear empty-watchlist error instead of silently running old defaults.
- `google_sources()` and related GOOGL seed helpers remain as regression fixtures; normal runtime source construction goes through `build_sources(ticker, profile, cik, sec_cache)`.
- Verification run on 2026-07-09:
  - `python -m unittest tests.test_meowfin_milestones` -> 30 tests passed, 1 skipped.
  - `python -m py_compile meowfin\app.py meowfin\sources.py` -> passed.
  - `node --check meowfin\static\app.js` -> passed.
  - Temporary HTTP smoke on `127.0.0.1:8092` for `/`, `/api/watchlist`, and `/api/report/MU` -> passed.

### M10 - Analysis Quality Without New News Providers

- Goal: Improve the quality of generated Chinese analysis and evidence explanation without expanding the news-provider surface.
- Scope: Specific Chinese summaries for included evidence, clearer impact-on-analysis text, value overview integration, and less templated language.
- Out of scope: Bloomberg/Reuters/WSJ/FT/CNBC/Barron's/Seeking Alpha full-body ingestion expansion.
- Status: Quality rules completed and retained; old templated news-summary implementation is superseded by M18.
- Acceptance criteria:
  - Included evidence summaries are specific, natural Chinese, and not repeated boilerplate.
  - Excluded items are not translated; they show only reason/source/title/time/link.
  - The value judgment overview incorporates memo conclusions instead of duplicating a separate memo section.
  - The final conclusion explains both the decision and why.

#### Tasks

| Task | Description | Status | Test plan | Test result |
| --- | --- | --- | --- | --- |
| T1 | Tighten Codex memo prompt/schema for source-specific Chinese summaries | Completed | Mock prompt/normalization tests | Passed |
| T2 | Improve fallback copy so missing memo does not look like final analysis | Completed | Frontend structure/manual test | Passed |
| T3 | Merge memo output into value overview presentation cleanly | Completed | DOM/static test and HTTP smoke | Passed |
| T4 | Keep finance-media ingestion unchanged in this milestone | Completed | Source audit | Passed; `meowfin\sources.py` unchanged in M10 |

#### Delivery Notes

- Added `build_memo_prompt()` so the Codex memo prompt is testable and explicitly requires source-specific Chinese summaries.
- `build_memo_context()` now passes selection score/reasons into evidence extracts so Codex can explain why an item matters.
- `normalize_value_analysis()` now rejects English-heavy or templated evidence summaries and replaces them with source-specific Chinese fallback text.
- The value judgment overview now contains the memo's evidence-impact and compared-with-previous context inside the final judgment card via `judgmentContext`.
- Removed the separate `资料变化复核` panel to avoid duplicating memo conclusions outside the value overview.
- Finance-media ingestion breadth was not changed.
- Verification run on 2026-07-09:
  - `python -m unittest tests.test_meowfin_milestones` -> 34 tests passed, 1 skipped.
  - `python -m py_compile meowfin\app.py meowfin\sources.py` -> passed.
  - `node --check meowfin\static\app.js` -> passed.
  - Temporary HTTP smoke on `127.0.0.1:8092` for `/` and `/api/report/MU` -> passed.
  - Real `python meowfin\app.py --generate MU` was run after M10; it generated a structured Codex value analysis successfully.
- Follow-up from real MU generation:
  - Initial real generation showed some finance-media candidates with navigation/search shell text getting into included evidence.
  - Added regression tests and stricter `select_news_items()` filtering so included evidence must have usable, non-navigation key facts.
  - Re-ran `python meowfin\app.py --generate MU`; generated report has 10 included summaries, 0 included items missing key facts, and excluded sources still have no Chinese summary.

### M11 - Data And Profile Reliability

- Goal: Make ticker profile data reliable enough for multi-stock watchlist use.
- Scope: Profile schema, ticker/company/sector/industry fields, peer list, thesis-break conditions, unsupported ticker states.
- Out of scope: Paid data providers and broad market coverage beyond US stocks.
- Status: Completed.
- Acceptance criteria:
  - Newly added supported US tickers get stable company labels and profile fields.
  - Unsupported/non-public tickers are clearly marked and do not produce fake valuation.
  - Profile generation failures degrade to honest fallback status.

#### Tasks

| Task | Description | Status | Test plan | Test result |
| --- | --- | --- | --- | --- |
| T1 | Define required/optional profile fields and normalization rules | Completed | Unit tests | Passed |
| T2 | Validate peers and thesis-break fields from profile seed | Completed | Mock profile tests | Passed |
| T3 | Improve unsupported ticker UX/status | Completed | API/frontend tests | Passed |

#### Delivery Notes

- `normalize_profile_seed()` now converts empty/Unknown sector and industry to `待补充`, filters empty peers/thesis-break conditions, and emits `profile_status`.
- Watchlist items and reports now include `profile_status`, `profile_supported`, and `unsupported_reason`.
- Unsupported/non-public/no-SEC tickers remain addable but render as `unsupported` / `data_insufficient` with `不适用` sector and industry instead of `Unknown / Unknown`.
- The frontend watchlist now shows a profile status hint such as `资料待复核` or an unsupported reason.
- Verification run on 2026-07-09:
  - `python -m unittest tests.test_meowfin_milestones` -> 38 tests passed, 1 skipped.
  - `python -m py_compile meowfin\app.py meowfin\sources.py` -> passed.
  - `node --check meowfin\static\app.js` -> passed.
  - Temporary HTTP smoke on `127.0.0.1:8092` for `/`, `/app.js`, `/api/watchlist`, and `/api/report/ZZZZ_NOT_A_REAL_TICKER` -> passed.

### M12 - Persistence And Data Hygiene

- Goal: Move durable business state to SQLite and leave file-backed JSON for raw cache and legacy fallback.
- Scope: Watchlist, profile seeds, latest reports, report history, legacy JSON fallback, retention rules, delete semantics, SQLite/JSON boundary documentation.
- Out of scope: Cloud sync and destructive cleanup by default.
- Status: Completed.
- Acceptance criteria:
  - Default remove preserves history but excludes ticker from active updates.
  - User-owned watchlist/profile/latest-report/history state is distinguishable from disposable raw cache.
  - Legacy JSON data remains readable when SQLite rows are absent.
  - Test/demo artifacts are not required as source-of-truth business data.

#### Tasks

| Task | Description | Status | Test plan | Test result |
| --- | --- | --- | --- | --- |
| T1 | Document data ownership and retention rules | Completed | Manual doc review | Passed |
| T2 | Move active watchlist persistence to SQLite with legacy JSON fallback | Completed | Persistence tests | Passed |
| T3 | Move profile seed persistence to SQLite with legacy JSON fallback | Completed | Persistence tests | Passed |
| T4 | Store latest report in SQLite and prefer it over legacy report JSON | Completed | Persistence tests | Passed |
| T5 | Clarify raw cache versus business-state boundary | Completed | Full regression and docs | Passed |

#### Delivery Notes

- Business state is now DB-first:
  - `watchlist` table owns the active watchlist.
  - `profiles` table owns generated profile seeds for new writes.
  - `latest_reports` table owns the current latest report per ticker.
  - `reports` keeps append-only report history.
- Legacy JSON files remain readable as fallback for existing local data:
  - `watchlist.json`
  - `profiles/*.json`
  - `report_*.json`
- Raw/disposable cache remains file-backed for now:
  - `quote_*.json`
  - `news_*.json`
  - `market_stats_*.json`
  - SEC companyfacts under `data/cache/sec_edgar`.
- Default watchlist delete still only removes the ticker from active updates; it does not erase profile/report/history/cache.
- Verification run on 2026-07-09:
  - `python -m unittest tests.test_meowfin_milestones` -> 41 tests passed, 1 skipped.

### M13 - Backend Modularization

- Goal: Split the oversized prototype backend into modules while preserving behavior.
- Scope: valuation, sources/news, generation/profile, persistence, API/server boundaries.
- Out of scope: Product behavior changes.
- Status: Completed foundation and retained; focused research modules continue the split in M16-M21.
- Acceptance criteria:
  - Existing tests pass before and after each extraction.
  - Public API behavior remains compatible.
  - No regression in GOOGL/MU/AAPL/META flows.

#### Tasks

| Task | Description | Status | Test plan | Test result |
| --- | --- | --- | --- | --- |
| T1 | Extract valuation helpers into a valuation module | Completed | Existing valuation tests | Passed |
| T2 | Extract generation/profile helpers | Completed | Codex/local CLI tests | Passed |
| T3 | Extract persistence/watchlist/report storage helpers | Completed | Persistence tests | Passed |
| T4 | Keep API handler thin after extractions | Completed | API endpoint tests | Passed |

#### Delivery Notes

- This is an engineering cleanup milestone, not a feature milestone.
- First extraction completed:
  - Added `meowfin/persistence.py` for SQLite schema, watchlist, profile, latest report, and report history storage.
  - `meowfin/app.py` now keeps compatibility wrapper functions but delegates DB work to `persistence.py`.
  - Product behavior is unchanged; legacy JSON fallback remains in `app.py`.
- Remaining M13 extractions completed:
  - Added `meowfin/valuation_engine.py` for metrics, valuation models, valuation basis, price zones, and valuation enrichment.
  - Added `meowfin/generation.py` for Codex CLI discovery, safe local CLI environment, JSON prompt execution, and JSON parsing.
  - Added `meowfin/api_endpoints.py` for API path dispatch so `Handler` is thinner and HTTP-independent endpoint behavior is testable.
- Verification run on 2026-07-09:
  - `python -m unittest tests.test_meowfin_milestones` -> 46 tests passed, 1 skipped.
  - `python -m py_compile meowfin\app.py meowfin\sources.py meowfin\persistence.py meowfin\valuation_engine.py meowfin\generation.py meowfin\api_endpoints.py` -> passed.
  - `node --check meowfin\static\app.js` -> passed.

### M14 - Auto Review And Historical Memory

- Goal: Eventually add automatic recap/update to continuously improve analysis quality.
- Scope: Review queue, review triggers, token budget control, previous-vs-current comparison, cadence.
- Out of scope: Current approved stabilization work.
- Status: Superseded by M20-M21.
- Acceptance criteria:
  - Not applicable until user resumes this milestone.

#### Tasks

| Task | Description | Status | Test plan | Test result |
| --- | --- | --- | --- | --- |
| T1 | Earlier review-trigger placeholder | Superseded by M20 | M20 scheduler/review tests | Superseded |
| T2 | Earlier recap-context placeholder | Superseded by M18/M21 | News-map and review-context tests | Superseded |
| T3 | Earlier automatic-update placeholder | Superseded by M20 | Weekly job and idempotency tests | Superseded |

#### Delivery Notes

- Historical note: this placeholder was deferred in the prior phase. The 2026-07-11 PRD formally resumed and replaced it with M20-M21.

### M15 - Quarterly Fundamental Analysis

- Goal: Add the business-understanding layer above raw financial metrics and below current valuation.
- Scope: 10-Q/10-K triggers, structured filing facts, company-specific KPI model, historical comparison, management commitment tracking, Codex fundamental interpretation, Sankey money-flow diagram, valuation-assumption handoff, and purchase-guidance gates.
- Out of scope: Automatic daily/biweekly review, paid data dependencies, unlicensed transcript scraping, position sizing, and technical analysis.
- Status: Completed for the current GOOGL-first filing-baseline scope. Weekly evidence overlays moved to M18-M19.
- Design: `docs/superpowers/specs/2026-07-09-quarterly-fundamental-analysis-design.md`.
- Plan: `docs/superpowers/plans/2026-07-09-quarterly-fundamental-analysis.md`.
- Acceptance criteria:
  - Each new accession produces at most one durable interpretation.
  - Q1-Q3 use 10-Q; Q4/annual uses 10-K.
  - The report explains where money comes from, the cost of sustaining growth, and future growth engines using company-specific evidence.
  - Historical comparison covers eight quarters and three annual interpretations by default.
  - Prior management commitments are evaluated against actual results.
  - Every valuation-assumption change points to source-backed fundamental evidence.
  - Sankey flows reconcile or render an explicit insufficient-data state.
  - Purchase guidance cannot bypass fundamental or data-quality vetoes.
  - Frontend report reads remain offline and never invoke Codex CLI.
  - Selected-company UI has Overview, Filing Interpretation, Valuation, and Evidence views; the watchlist overview remains home.
  - Filing and valuation details have one owning view instead of being duplicated throughout a single long report.

#### Tasks

| Task | Description | Status | Test plan | Test result |
| --- | --- | --- | --- | --- |
| T1 | Persist filing packages and fundamental history | Completed | SQLite round-trip and accession-idempotency tests | Passed |
| T2 | Detect and fetch the correct SEC filing | Completed | Filing selection, fiscal-period, provenance, and text-section tests | Passed |
| T3 | Build structured facts, historical context, Q4 derivation, and Sankey data | Completed | Fact normalization, history-window, derivation, and reconciliation tests | Passed |
| T4 | Generate and validate quarterly fundamental interpretations | Completed | Prompt, source-claim, enum, transcript-optional, and idempotency tests | Passed |
| T5 | Replace hardcoded production assumptions with the fundamental contract | Completed | Explicit-assumption, veto, model-applicability, and source-scan tests | Passed |
| T6 | Integrate the baseline into reports and read APIs | Completed; weekly overlay superseded by M18-M19 | Pipeline, API, and frontend-no-generation tests | Passed |
| T7 | Build the approved four-view company page | Completed | DOM contract, JavaScript syntax, responsive browser checks | Passed |
| T8 | Run real GOOGL filing smoke and document delivery | Completed after user narrowed scope to GOOGL | Full regression, real Codex generation, HTTP/browser smoke | Passed |

#### Delivery Notes

- GOOGL has a persisted ready 10-Q interpretation, valuation baseline, Sankey, API response, and browser views.
- Verification on 2026-07-11: 55 tests passed, 1 skipped; Python compilation and JavaScript syntax checks passed.
- 2026-07-12 compatibility repair: AAPL exposed a nested Codex-schema/UI mismatch despite `ready` status. The filing normalizer now emits `fundamental-ui-v1`, rejects missing core sections, normalizes legacy stored records on API read, and canonicalizes Sankey operating uses. Real AAPL 10-Q regeneration and API smoke passed; 85 tests passed, 1 skipped.
- 2026-07-12 oversized filing override: explicit META-only override retains the 240k default guard, permits complete single-document filing interpretation up to 450k, exposes model metadata and filing size in the UI, and separates filing-only success from later 1b/P3 forecasting.

### M16 - Research Contracts And Storage

- Goal: Establish append-only research identities and durable storage before adding new generation behavior.
- Scope: Four valuation kinds, evidence states, probability contract, research cycles, snapshots, events, revisions, overlays, reviews, and version/proposal records.
- Out of scope: Codex calls, valuation changes, scheduler, and UI.
- Status: Completed.
- Acceptance criteria:
  - One accession opens at most one research cycle.
  - 1a/1b/2a/2b snapshots are append-only and retain information cutoffs and versions.
  - Event revisions and rerun revisions do not overwrite history.
  - Invalid kinds, states, probabilities, or snapshot ancestry are rejected.

#### Tasks

| Task | Description | Status | Test plan | Test result |
| --- | --- | --- | --- | --- |
| T1 | Add pure research contracts and validators | Completed | Enum, probability, ancestry, and identifier unit tests | Passed |
| T2 | Add research SQLite schema and migrations | Completed | Temporary-DB schema and idempotency tests | Passed |
| T3 | Add cycle/snapshot/event/review/version CRUD | Completed | Append-only round-trip and latest-selection tests | Passed |

### M17 - Shared Valuation And Filing Forecast

- Goal: Produce reproducible 1a and 1b snapshots through one deterministic calculator.
- Scope: Valuation-from-inputs refactor, filing-cycle service, 1a persistence, 1b prompt/normalization, forecast inputs, model/version provenance.
- Out of scope: Live news and weekly overlays.
- Status: In progress.
- Acceptance criteria:
  - Existing valuation callers remain compatible.
  - 1a matches the current filing baseline calculation.
  - 1b uses only filing-cutoff information and owns initial scenario probabilities.
  - Future financial inputs are stored separately from current TTM inputs.

#### Tasks

| Task | Description | Status | Test plan | Test result |
| --- | --- | --- | --- | --- |
| T1 | Extract `valuation_from_inputs()` while preserving `valuation()` | Not started | Old/new output equivalence and invalid-assumption tests | Pending |
| T2 | Implement common prompt envelope and P0-P3 contracts, including 1b | Not started | Prompt id/version/hash, cutoff, probability rationale, and forecast-field tests | Pending |
| T3 | Orchestrate one immutable filing cycle with 1a/1b | Not started | First-cycle and same-accession idempotency integration tests | Pending |

### M18 - Codex News Intelligence

- Goal: Replace shallow weekly semantic selection with one company-aware Codex live-search research task.
- Scope: `--search` invocation, compact research map, one-prompt JSON contract, source access, event deduplication, event revisions, overlay proposals.
- Out of scope: Final 2a/2b arithmetic and scheduling.
- Status: Completed.
- Acceptance criteria:
  - Search is enabled only for News Intelligence.
  - Included events are labeled `full_text_verified` or `codex_synthesized`; title-only and generic snippet records remain discovery-only.
  - Multiple reports about one event share one event key.
  - A second run revises existing events instead of recreating them.

#### Tasks

| Task | Description | Status | Test plan | Test result |
| --- | --- | --- | --- | --- |
| T1 | Add per-call Codex web-search support | Completed | Command construction and environment tests | Passed |
| T2 | Build compact research map and P4 single news prompt | Completed | Prompt contract, source-centric event fields, and injection-boundary tests | Passed |
| T3 | Normalize sources/events and persist first/second runs | Completed | Access state, event transition, revision, and real NVDA regeneration tests | Passed |

### M19 - Weekly 2a/2b Valuation

- Goal: Turn news evidence into traceable current and forecast research values.
- Scope: Overlay allowlist, evidence eligibility, probability ancestry, conflict resolution, 2a/2b recomputation, conditional observation scenarios.
- Out of scope: Automatic schedule and UI.
- Status: Approved; not started.
- Acceptance criteria:
  - 2a uses 1a plus credible overlays only.
  - 2b uses 1b plus credible and observation scenarios with explicit separation.
  - Probability changes preserve before/delta/after and sum to one.
  - Repeated reporting cannot duplicate a financial effect.

#### Tasks

| Task | Description | Status | Test plan | Test result |
| --- | --- | --- | --- | --- |
| T1 | Implement overlay validation and one-effective-value resolution | Not started | Allowlist, provenance, supersession, and conflict tests | Pending |
| T2 | Build deterministic 2a from credible evidence | Not started | Baseline ancestry and full model-recompute tests | Pending |
| T3 | Build deterministic 2b with conditional observations | Not started | Conditional range, probability, and no-leakage tests | Pending |

### M20 - Weekly Scheduling And Review

- Goal: Run one idempotent Monday research cycle and review the prior weekly predictions.
- Scope: ET due-key scheduler, active-watchlist selection, weekly orchestration, interim process review, matured horizon detection, job modes.
- Out of scope: Quarterly scoring and model promotion.
- Status: Approved; not started.
- Dependency: Execute after M22 core UI is approved and delivered.
- Acceptance criteria:
  - A successful ticker/week is not duplicated after restart.
  - Removed tickers do not run.
  - Previous snapshots are frozen before new results become current.
  - Interim review is not mislabeled as final forecast accuracy.

#### Tasks

| Task | Description | Status | Test plan | Test result |
| --- | --- | --- | --- | --- |
| T1 | Add Monday 16:30 ET due-key calculation | Not started | Timezone, before/after due, holiday-stale-price tests | Pending |
| T2 | Orchestrate P5 prior review then new weekly run | Not started | Prompt contract, ordering, failure preservation, and idempotency tests | Pending |
| T3 | Add weekly CLI/job modes and active-watchlist scheduling | Not started | CLI parse, API job, locking, and inactive-ticker tests | Pending |

### M21 - Quarterly Review And Learning

- Goal: Measure forecast quality and turn errors into validated prompt/model improvement candidates.
- Scope: Deterministic metrics, quarterly target resolution, Codex explanation, proposal lifecycle, replay runner, explicit promotion, and completed Review UI/API presentation.
- Out of scope: Autonomous production promotion.
- Status: Approved; not started.
- Dependency: Execute after M22 core UI and M20 weekly review are delivered.
- Acceptance criteria:
  - Reviews score only outcomes mature at the information cutoff.
  - 2a is compared with 1b and 2b with 2a for the same target/outcome.
  - Codex receives backend metrics and cannot replace them.
  - Candidate versions cannot access post-cutoff evidence during replay.
  - Review UI distinguishes weekly process review, mature outcome review, and inactive improvement proposals.

#### Tasks

| Task | Description | Status | Test plan | Test result |
| --- | --- | --- | --- | --- |
| T1 | Implement deterministic forecast metrics | Not started | Numeric error, interval, direction, Brier, and missing-data tests | Pending |
| T2 | Generate normalized P6 prompt/model improvement proposals | Not started | Prompt contract, scope, evidence, overfit-risk, and malformed-output tests | Pending |
| T3 | Add frozen-context replay, explicit promotion, and Review UI completion | Not started | No-future-data, champion/candidate, lifecycle, API, and browser tests | Pending |

### M22 - Research APIs And Core UI

- Goal: Make the four values and evidence changes understandable before scheduler/review automation is enabled.
- Scope: Research/event read model, four-value comparison, event maturity, changes, responsive styling, and an honest not-generated Review placeholder.
- Out of scope: New frontend framework.
- Status: Approved; not started.
- Dependency: Execute after M19 and before M20-M21.
- Acceptance criteria:
  - Homepage remains the watchlist overview.
  - Company view clearly distinguishes 1a/1b/2a/2b and information cutoffs.
  - Review navigation exists but clearly shows not generated until M20-M21 provide review data.
  - Browser reads never invoke Codex.

#### Tasks

| Task | Description | Status | Test plan | Test result |
| --- | --- | --- | --- | --- |
| T1 | Add research/event read APIs and stable Review placeholder contract | Not started | Dispatcher and offline-read tests | Pending |
| T2 | Add four-value and evidence-change UI | Not started | DOM, formatting, empty-state, and JS syntax tests | Pending |
| T3 | Add Review placeholder and responsive visual verification | Not started | Placeholder DOM, desktop/mobile screenshots, overlap checks | Pending |

### M23 - GOOGL End-To-End Validation

- Goal: Prove the complete approved workflow with live current GOOGL research and a real historical-quarter replay before broad rollout.
- Scope: Current filing cycle, 1a/1b, first weekly search, second incremental run, two consecutive historical GOOGL filings, review proposal, HTTP/browser/CLI verification.
- Out of scope: MU and broad multi-company calibration.
- Status: Approved; not started.
- Acceptance criteria:
  - Real Codex News Intelligence reads accessible bodies and records paywall limitations honestly.
  - The second run updates events without duplicate overlays.
  - 1a/1b/2a/2b are persisted and explainable.
  - A historical replay uses only information available before the earlier cutoff and scores against the later real filing.
  - Full regressions pass and local/Tailscale server remains operational.

#### Tasks

| Task | Description | Status | Test plan | Test result |
| --- | --- | --- | --- | --- |
| T1 | Run deterministic full regression and migration smoke | Not started | Unit suite, compile, JS, temporary DB | Pending |
| T2 | Run real GOOGL first/second weekly and historical-quarter review smoke | Not started | CLI, persisted rows, cutoff/source/event/valuation/review assertions | Pending |
| T3 | Verify APIs and browser on `0.0.0.0:8091` | Not started | HTTP checks and desktop/mobile screenshots | Pending |

### M24 - Financial Fact Compiler

- Goal: Remove Codex authority over financial numbers while retaining Codex for bounded filing candidate extraction and Chinese business interpretation.
- Scope: Versioned fact contracts, company-template classification, SEC/Codex/legacy candidate precedence, current-period selection, one-shot repair, deterministic Revenue Flow/cash/metrics, valuation inputs, SQLite history, explicit migration, and responsive artifact states.
- Status: Completed on 2026-07-13.
- Acceptance criteria:
  - Codex can propose filing candidates but cannot mark an artifact ready or replace validated values.
  - Quarter, YTD, annual, instant, and comparative contexts remain separate.
  - One non-overlapping business revenue taxonomy is selected; geography does not replace product/service when both reconcile.
  - Core fact validity controls the latest baseline pointer; optional artifacts may remain partial with exact issues.
  - API/browser reads remain SQLite-only and never invoke Codex.

#### Tasks

| Task | Description | Status | Test result |
| --- | --- | --- | --- |
| T1-T5 | Contracts, templates, candidate adapters, deterministic compiler, and versioned artifacts | Completed | Focused contract/template/compiler suites passed |
| T6-T8 | SQLite history, bounded extraction/repair prompts, and validated-packet interpretation | Completed | Persistence, prompt-boundary, and interpretation suites passed |
| T9-T10 | Staged pipeline, one-shot repair, and compiled valuation inputs | Completed | Pipeline and valuation integration suites passed |
| T11-T12 | Artifact-state UI/API and explicit active-watchlist migration | Completed | API/UI/migration tests and CLI help smoke passed |
| T13 | Real filing and browser acceptance | Completed | GOOGL/AAPL ready; MU/NVDA core ready with named optional gaps; JPM/ALL/O classified; desktop/mobile passed |

#### Delivery Notes

- Full regression: `172` tests passed, `1` environment-dependent test skipped; Python compile, JS syntax, and `python meowfin/app.py --check` passed.
- Real operating companies: GOOGL and AAPL artifacts are fully ready. MU and NVDA core facts, Revenue Flow sources, cash conversion, and metrics are valid; their overall state remains partial only for explicitly missing optional expense breakdowns.
- AAPL Revenue Flow uses Products `$80.208B` and Services `$30.976B`, not geography. GOOGL uses Google Services, Google Cloud, and Other Bets. MU totals `$41.456B`, including Other products at `0.45%`.
- Specialized real filings classified without valuation/news generation: JPM -> bank, ALL -> insurance, O -> REIT. Missing specialized concepts remain explicit partial/missing states.
- Server restarted on `0.0.0.0:8091`; desktop and 375px mobile checks found no horizontal overflow and no browser console errors.

## Change Log

| Date | Change | Reason | Affected milestone/task |
| --- | --- | --- | --- |
| 2026-07-08 | Created Coho milestone baseline | User started Coho after prototype implementation | All |
| 2026-07-08 | Deferred automatic review and added default watchlist removal semantics | User asked to revisit review later and confirmed default remove should stop future updates | M1, M7 |
| 2026-07-08 | Added approved next-phase plan from user feedback | User approved planning update after noting feedback had not entered the plan | M9-M14 |
| 2026-07-09 | Marked M8 as superseded by completed M13 | M13 replaced and delivered the earlier broad refactor placeholder | M8, M13 |
| 2026-07-09 | Added approved quarterly fundamental-analysis design | User approved filing-triggered business interpretation, historical review, Sankey flow, and valuation handoff | M15 |
| 2026-07-09 | Drafted M15 implementation plan and approved page architecture | User approved the four-view company page; detailed TDD tasks await plan approval | M15 |
| 2026-07-11 | Approved four-valuation research PRD and refreshed current M15 status | User approved 1a/1b/2a/2b, weekly/quarterly review, and learning loop | M14-M15 |
| 2026-07-11 | Added implementation milestones for the research loop | Technical plan derived from current code and approved PRD | M16-M23 |
| 2026-07-11 | Moved core UI before scheduler/review automation | User requested M22 before M20-M21 | M20-M22 |
| 2026-07-11 | Reclassified M1-M15 under the new News Intelligence architecture | Prevent two authoritative news/valuation paths while preserving working foundations and history | M1-M15, M17-M21 |
| 2026-07-11 | Replaced simulated final validation with real historical filing replay | Final quality evidence must use real consecutive filings | M23 |
| 2026-07-12 | Approved M16-M23 and added complete Codex prompt catalog | User approved the plan and requested every CLI prompt in TechDesign | M16-M23 |
| 2026-07-13 | Delivered deterministic Financial Fact Compiler | Real-filing acceptance exposed and fixed SEC-period collisions, overlapping revenue taxonomies, false-ready CLI summaries, and v1 migration rendering | M24 |
