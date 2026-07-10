# Milestones

## Status

- Project: MeowFin
- Approval: Approved by user on 2026-07-08
- Last updated: 2026-07-09
- Approved scope: M9-M13 completed; M14 automatic review remains deferred; M15 product design approved and implementation plan pending

## Milestone Summary

| Milestone | Goal | Status | Test summary |
| --- | --- | --- | --- |
| M1 - Product Shell | Local light-mode app with watchlist and selected report | Completed | Covered by frontend structure tests and manual browser checks |
| M2 - Value Data And Valuation | SEC/quote-backed value report with multi-model valuation | Mostly completed | Unit tests cover valuation fields and model details |
| M3 - Offline Generation | Backend-only Codex CLI memo/profile generation | Mostly completed | Tests cover offline UI read behavior and memo context |
| M4 - Generic Ticker Support | Remove GOOGL-only assumptions for normal US ticker flow | Mostly completed | Non-GOOGL runtime defaults covered by tests; legacy GOOGL fixture remains isolated |
| M5 - Evidence And News | Credible evidence collection, inclusion/exclusion, Chinese summaries | In progress | Generic source tests exist; finance-media coverage still shallow |
| M6 - Local Operations | Tailscale-ready server, manual generation, docs, scheduler later | Partially completed | Server runs on `0.0.0.0:8091`; firewall is outside app control |
| M7 - Persistence And Review Memory | Durable analysis history and prior-vs-current review | Deferred | User explicitly deferred automatic review |
| M8 - Refactor | Split prototype backend into maintainable modules | Superseded by M13 | M13 completed the approved modularization scope |
| M9 - Current Cleanup And Stabilization | Clean current product shell and remove misleading prototype leftovers | Completed | `python -m unittest tests.test_meowfin_milestones`; py/node syntax checks; HTTP smoke |
| M10 - Analysis Quality Without New News Providers | Improve Chinese summaries and evidence-to-judgment quality without expanding news ingestion | Completed | Prompt/normalization/UI tests plus full milestone regression passed |
| M11 - Data And Profile Reliability | Make profile/ticker/company metadata predictable and honest | Completed | Profile normalization/API/frontend tests plus full regression passed |
| M12 - Persistence And Data Hygiene | Move durable business state to SQLite while keeping raw cache file-backed | Completed | DB-first persistence tests plus full regression passed |
| M13 - Backend Modularization | Split the large backend into tested modules without product behavior changes | Completed | Persistence, valuation, generation CLI, and API endpoint modules extracted; full regression passed |
| M14 - Auto Review And Historical Memory | Design automatic recap/update later | Deferred | Explicitly postponed |
| M15 - Quarterly Fundamental Analysis | Turn each new 10-Q/10-K into a durable business-economics baseline that constrains valuation | Plan drafted; approval pending | Detailed eight-task TDD plan written; implementation not started |

## Milestone Details

### M1 - Product Shell

- Goal: Build a local app that preserves the liked layout: search/add ticker, left watchlist, right stock report, plus home watchlist overview.
- Scope: Static frontend, light mode, watchlist rendering, selected ticker report, manual generation buttons.
- Out of scope: Full redesign system, mobile optimization, authentication.
- Status: Completed.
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
- Status: Mostly completed.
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
- Status: Mostly completed.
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
- Status: In progress.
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
| T4 | Improve finance-media body ingestion | In progress | Manual source audit | Needs more providers and fetch logic |
| T5 | Ensure unique, specific Chinese summaries per included item | In progress | Manual report review | Needs continued refinement |

#### Delivery Notes

- Optional Tavily key is configured locally in `.env` and ignored by git.

### M6 - Local Operations

- Goal: Make the app easy to run locally and accessible from iPad over Tailscale.
- Scope: Startup batch file, host/port config, smoke commands, optional scheduler.
- Out of scope: Admin firewall changes, hosted deployment.
- Status: Partially completed.
- Acceptance criteria:
  - Server listens on `0.0.0.0:8091`.
  - Local URL works.
  - Tailscale URL works if Windows firewall/network allows it.

#### Tasks

| Task | Description | Status | Test plan | Test result |
| --- | --- | --- | --- | --- |
| T1 | Add `start-meowfin.bat` for `0.0.0.0:8091` | Completed | Port listen check | Passed |
| T2 | Document local and Tailscale URLs | Completed | README check | Passed |
| T3 | Add optional scheduler CLI | Completed first pass | CLI smoke | Basic check only |
| T4 | Windows firewall allow rule | Blocked outside app | Requires admin/user action | Non-admin command failed |

#### Delivery Notes

- Last known Tailscale IP in this thread was `100.119.212.4`; verify before relying on it.

### M7 - Persistence And Review Memory

- Goal: Roll history and prior analysis into future analysis without drifting or wasting tokens.
- Scope: Snapshot schema, prior-vs-current comparison, monthly/biweekly review, evidence compression.
- Out of scope: Cloud sync.
- Status: Deferred by user.
- Acceptance criteria:
  - Each new generation can compare with the previous generated report.
  - Memo states what changed, what did not, and why.
  - Token usage stays bounded by compressed evidence and selected history.

#### Tasks

| Task | Description | Status | Test plan | Test result |
| --- | --- | --- | --- | --- |
| T1 | Define durable snapshot schema | Not started | Schema tests | Pending |
| T2 | Add prior-vs-current analysis block | Not started | Golden report test | Pending |
| T3 | Add review cadence controls | Not started | Manual/CLI test | Pending |

#### Delivery Notes

- Some snapshot files already exist, but the review memory contract is not finished.
- Automatic review/update design is intentionally postponed until the current watchlist, cleanup, and product shell work is stable.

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
- Status: Completed.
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
- Status: Completed.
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
- Status: Deferred.
- Acceptance criteria:
  - Not applicable until user resumes this milestone.

#### Tasks

| Task | Description | Status | Test plan | Test result |
| --- | --- | --- | --- | --- |
| T1 | Design review triggers such as time elapsed, price move, new filing, and valuation-zone change | Deferred | Future design review | Pending |
| T2 | Design token-bounded recap context | Deferred | Future design review | Pending |
| T3 | Add automatic update controls | Deferred | Future design review | Pending |

#### Delivery Notes

- User explicitly said to discuss review later; do not implement automatic review until resumed.

### M15 - Quarterly Fundamental Analysis

- Goal: Add the business-understanding layer above raw financial metrics and below current valuation.
- Scope: 10-Q/10-K triggers, structured filing facts, company-specific KPI model, historical comparison, management commitment tracking, Codex fundamental interpretation, Sankey money-flow diagram, valuation-assumption handoff, and purchase-guidance gates.
- Out of scope: Automatic daily/biweekly review, paid data dependencies, unlicensed transcript scraping, position sizing, and technical analysis.
- Status: Product and page design approved; implementation plan drafted and awaiting approval.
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
| T1 | Persist filing packages and fundamental history | Pending approval | SQLite round-trip and accession-idempotency tests | Pending |
| T2 | Detect and fetch the correct SEC filing | Pending approval | Filing selection, fiscal-period, provenance, and text-section tests | Pending |
| T3 | Build structured facts, historical context, Q4 derivation, and Sankey data | Pending approval | Fact normalization, history-window, derivation, and reconciliation tests | Pending |
| T4 | Generate and validate quarterly fundamental interpretations | Pending approval | Prompt, source-claim, enum, transcript-optional, and idempotency tests | Pending |
| T5 | Replace hardcoded valuation assumptions with the fundamental contract | Pending approval | Explicit-assumption, veto, model-applicability, and source-scan tests | Pending |
| T6 | Integrate baselines and current evidence overlays into reports and APIs | Pending approval | Pipeline, overlay, API, and frontend-no-generation tests | Pending |
| T7 | Build the approved four-view company page | Pending approval | DOM contract, JavaScript syntax, responsive browser checks | Pending |
| T8 | Run GOOGL/MU real filing smoke and document delivery | Pending approval | Full regression, real Codex generation, HTTP/browser smoke | Pending |

#### Delivery Notes

- Product design was approved through the visual brainstorming flow on 2026-07-09.
- Do not start implementation until the written design is reviewed and the M15 implementation plan is approved.

## Change Log

| Date | Change | Reason | Affected milestone/task |
| --- | --- | --- | --- |
| 2026-07-08 | Created Coho milestone baseline | User started Coho after prototype implementation | All |
| 2026-07-08 | Deferred automatic review and added default watchlist removal semantics | User asked to revisit review later and confirmed default remove should stop future updates | M1, M7 |
| 2026-07-08 | Added approved next-phase plan from user feedback | User approved planning update after noting feedback had not entered the plan | M9-M14 |
| 2026-07-09 | Marked M8 as superseded by completed M13 | M13 replaced and delivered the earlier broad refactor placeholder | M8, M13 |
| 2026-07-09 | Added approved quarterly fundamental-analysis design | User approved filing-triggered business interpretation, historical review, Sankey flow, and valuation handoff | M15 |
| 2026-07-09 | Drafted M15 implementation plan and approved page architecture | User approved the four-view company page; detailed TDD tasks await plan approval | M15 |
