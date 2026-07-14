# Lessons

## 2026-07-14 - Git remote continuity

- Issue: The rewritten MeowFin repository accumulated local commits without an `origin`, so completed work was not present on GitHub.
- Cause: `C:\Users\surreal\Documents\Finance` was initialized as a new Git history on 2026-07-09 while the GitHub repository still contained the legacy daily-stock-analysis history.
- Fix: Preserve the legacy remote `main` as `legacy-daily-stock-analysis`, commit the complete rewritten worktree, and publish the rewritten history as `main`.
- Prevention: Before the first delivery commit in a replacement repository, verify `git remote -v`, fetch the remote, and confirm ancestry or document the intentional history replacement.
- Affected docs: `coho_meowfin/knowledge.md`.

## 2026-07-08 - Product direction

- Issue: Early versions leaned too much on K-line/trading concepts and underweighted valuation, business quality, and margin of safety.
- Cause: The inherited daily stock analysis framing was trading-oriented.
- Fix: Product baseline now explicitly bans K-line/trading logic as the investment basis.
- Prevention: Every report and UI section must answer value-investing questions first: business quality, valuation, safety margin, thesis status, and source-backed changes.
- Affected docs: PRD.md, TechDesign.md, Milestones.md

## 2026-07-08 - Frontend generation

- Issue: UI appeared slow/confusing when generation behavior was not clearly offline/backend-only.
- Cause: The boundary between rendered cached report and generation pipeline was not explicit enough.
- Fix: Frontend only calls backend job endpoints; report reads must not call Codex CLI.
- Prevention: Keep tests that `read_report_for_ui` does not run memo generation.
- Affected docs: PRD.md, TechDesign.md, Milestones.md

## 2026-07-08 - GOOGL hardcoding

- Issue: Non-GOOGL tickers showed generic labels or empty news because several paths were GOOGL-first.
- Cause: Prototype was initially built as a GOOGL page and then expanded.
- Fix: Add generic profile seeds and `build_sources(ticker, profile, cik, sec_cache)`.
- Prevention: Add/keep tests for MU/AAPL/META or at least one non-GOOGL supported ticker before claiming generic support.
- Affected docs: Milestones.md

## 2026-07-08 - MU valuation basis

- Issue: MU appeared to have a 100x+ P/E while current Yahoo-style key statistics showed a much lower trailing P/E.
- Cause: Latest fiscal-year earnings, TTM earnings, forward estimates, and market quote timing can diverge sharply, especially in cyclical companies.
- Fix: Show valuation basis separately: latest FY P/E, SEC TTM P/E, forward P/E when available, EV/EBITDA, owner earnings multiple, and normalized cycle P/E.
- Prevention: Do not let one ratio drive the conclusion; explain which period and source each valuation metric uses.
- Affected docs: TechDesign.md, Milestones.md

## 2026-07-08 - News quality

- Issue: Generic Chinese summaries were too repetitive and sometimes mostly English.
- Cause: Summary generation used shallow templates and did not consistently compress actual body evidence into specific Chinese points.
- Fix: Keep this as an active milestone item; included evidence needs specific Chinese summaries, excluded evidence only needs a reason.
- Prevention: Review generated summaries manually for duplicated language before marking news pipeline complete.
- Affected docs: Milestones.md

## 2026-07-08 - Coho planning gate

- Issue: A user feedback batch was partially implemented before being fully translated into the Coho plan.
- Cause: The change was treated as a small obvious fix instead of a Coho-scoped product update.
- Fix: Added M9-M14 to Milestones and marked automatic review as deferred while current stabilization work is approved.
- Prevention: When Coho is active, convert feedback into PRD/TechDesign/Milestones first, get explicit approval, then execute implementation.
- Affected docs: PRD.md, TechDesign.md, Milestones.md, Lessons.md

## 2026-07-09 - Real generation quality check

- Issue: Mock tests passed for M10, but real MU Codex generation exposed finance-media candidates with navigation/search shell text entering included evidence.
- Cause: Tavily results were not normalized through the same source schema and selection only checked `included`, not whether key facts were usable.
- Fix: Route Tavily candidates through `source_item()` and require usable, non-navigation key facts before an item can be included.
- Prevention: Analysis-quality milestones need at least one real Codex generation smoke test after mock/unit tests.
- Affected docs: Milestones.md, Lessons.md

## 2026-07-12 - Quarterly filing contract

- Issue: AAPL had a persisted `ready` filing interpretation, but the Filing Interpretation page rendered its sections as empty.
- Cause: Codex emitted Chinese nested keys while the frontend expected English nested keys; the normalizer did not validate required sections and still marked the record `ready`. Sankey input also mixed revenue with negative operating uses.
- Fix: Normalize legacy and new filing payloads to one versioned API/UI schema, validate core sections before allowing `ready`, and canonicalize Sankey operating uses to positive expense/profit flows.
- Prevention: Test a Codex-like Chinese payload through normalizer and API contract before declaring filing analysis complete; a `ready` status must mean the UI-required sections exist.
- Affected docs: TechDesign.md, Milestones.md, Lessons.md

## 2026-07-12 - Oversized filing override scope

- Issue: A forced META filing job successfully persisted the 10-Q interpretation and 1a, but then failed in later 1b/P3 forecasting, making the UI report the entire filing action as failed.
- Cause: The oversized-filing action reused the normal full-research job despite being initiated from the Filing Interpretation surface.
- Fix: The explicit override uses `large_filing_only`: it generates only the durable complete filing interpretation and stops. Full research remains a separate user action.
- Prevention: Job modes must match the initiating UI surface and report success for the durable artifact the user explicitly requested.
- Affected docs: Large Filing Override design/plan, Lessons.md

## 2026-07-12 - Research UI authority and field aliases

- Issue: AAPL had ready filing and 2a research data, but the overview showed blank economic cards and a stale `data_insufficient` valuation.
- Cause: Persisted economic fields used `content` and `assessment` while the UI only read `insight` and `roic_question`; the overview and watchlist also preferred the legacy report valuation over current research snapshots.
- Fix: Canonicalize both economic field aliases and use the valuation authority order `2a -> 1a -> fundamental -> legacy report` across the overview and watchlist.
- Prevention: Contract tests must cover persisted payload aliases and every renderer must use one shared valuation authority selector.
- Affected docs: Lessons.md

## 2026-07-12 - AAPL end-to-end audit

- Issue: AAPL exposed stale duplicate valuation sections, malformed open-ended ranges, unsorted evidence, incorrect impact colors, missing minute quote refresh, and a test fixture that overwrote live quote/report caches.
- Cause: The new Research Workbench coexisted with legacy valuation renderers; event rendering assumed English directions and preserved storage order; a test wrote shared cache files without cleanup.
- Fix: Keep one snapshot-driven valuation surface, support open-ended ranges, sort evidence by publication time, map Chinese and English impact directions, refresh the active quote every minute, fetch a live quote on initial render, and restore shared caches after tests.
- Prevention: End-to-end acceptance must inspect every company tab and assert production cache contents remain unchanged after the full test suite.
- Affected docs: Lessons.md

## 2026-07-12 - Codex CLI failure diagnostics

- Issue: A failed long Codex run displayed only the CLI header and repeated prompt, hiding the actual terminal error.
- Cause: Generation errors retained the first bytes of stderr even though Codex writes actionable capacity, quota, and context errors at the end.
- Fix: Error reporting now preserves the stderr/stdout tail; a fresh AAPL full-generation retry completed successfully.
- Prevention: CLI adapters must retain terminal diagnostics and verify transient failures with a minimal CLI smoke followed by one real pipeline retry.
- Affected docs: Lessons.md

## 2026-07-12 - News Intelligence source-event contract

- Issue: Three real NVDA P4 runs returned useful sources but an empty `events[]`, leaving News Intelligence ready with no visible analysis.
- Cause: The prompt split source discovery and event analysis into separate sibling arrays, allowing Codex to complete the easier source list without producing the dependent event ledger.
- Fix: P4 `1.1.0` embeds the complete Chinese summary, relevance, impact path, verification conditions, and overlay proposals in each source record; normalization converts those records into durable events while preserving the legacy `events[]` input.
- Prevention: A ready P4 result must normalize to at least one source-linked event. Real smoke tests must inspect persisted event counts, not only CLI success or source counts.
- Affected docs: PRD.md, TechDesign.md, Milestones.md, Lessons.md

## 2026-07-12 - Fundamental overview alias normalization

- Issue: NVDA had a persisted core data insight and five next-filing questions, but both overview cards rendered empty.
- Cause: The canonicalizer ignored `data_insight.assessment` when an empty `insight` key existed, and the frontend expected `next_filing_questions.questions` while Codex returned a list of question objects.
- Fix: The API boundary now falls back from blank `insight` to `assessment` and canonicalizes question arrays to `{items, questions}` without discarding source metadata.
- Prevention: Contract tests must use real Codex-shaped payloads containing blank canonical aliases and list/object variants, then verify the API and rendered DOM.
- Affected docs: Lessons.md

## 2026-07-13 - False-ready financial artifacts

- Issue: Real GOOGL/AAPL/NVDA CLI runs reported `ready` even though the underlying financial compilation was `conflicted` and Revenue Flow was missing.
- Cause: The CLI summarized successful Chinese interpretation instead of the persisted compiler status, and SEC facts from quarter, YTD, comparative, and instant contexts shared an underspecified key.
- Fix: Include period kind/start/end in fact identity, select the current filing context by statement type, gate the latest pointer on core facts, and report the persisted compilation/core status from migration commands.
- Prevention: Real acceptance must inspect persisted compiler packets and artifact states, not only process exit code or top-level interpretation status.
- Affected docs: PRD.md, TechDesign.md, Milestones.md, Lessons.md, knowledge.md

## 2026-07-13 - Overlapping revenue taxonomies

- Issue: AAPL and NVDA filings exposed product, segment, and geography revenue simultaneously; combining all dimensional rows double-counted revenue. A migrated MU v1 record also hid valid v2 artifacts from the UI.
- Cause: Revenue Flow treated every dimensional revenue row as one taxonomy, and migration preserved the legacy UI schema marker after replacing its numeric artifacts.
- Fix: Select one reconciling business taxonomy deterministically, prefer compact business/product groupings over geography, canonicalize common filing aliases, and upgrade refreshed interpretations to `fundamental-ui-v2`.
- Prevention: Test multiple simultaneous taxonomies and direct-link browser rendering for ready and partial real-company records.
- Affected docs: TechDesign.md, Milestones.md, Lessons.md, knowledge.md
