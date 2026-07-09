# Lessons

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
