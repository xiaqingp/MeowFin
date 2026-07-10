# PRD

## Status

- Project: MeowFin
- Owner: surreal
- Approval: Approved by user on 2026-07-08
- Last updated: 2026-07-08

## Summary

MeowFin is a local-first US stock value-investing research app. It helps the user answer whether a company is worth long-term research, whether current price offers a rational margin of safety, and whether new filings, financial data, or credible news changed the prior thesis. The product keeps the preferred interaction model: search/add ticker on the left, watchlist on the left, selected stock report on the right, and a homepage watchlist value overview.

## Problem

The prior daily stock analysis product leaned toward trading signals, K-line interpretation, sniper points, and short-term buy/sell language. The user wants a product that avoids technical trading advice and instead makes value-investing judgments based on business quality, financial history, valuation, margin of safety, original source evidence, and thesis changes.

## Goals

- Focus only on US stocks for the first product line.
- Default all analysis to value investing, not trading.
- Show a watchlist-level value overview on the home view.
- Show one selected stock's full analysis after the user selects a ticker.
- Generate analysis offline through the local backend; the frontend must only render cached/generated data and refresh quotes.
- Use local Codex CLI login state for memo generation, with no OpenAI API key requirement.
- Use English source collection and Chinese presentation.
- Include company, industry, market, SEC filing, and relevant news evidence when available.
- Keep evidence honest: do not analyze title-only news; mark missing data as missing.

## Non-Goals

- No K-line, support/resistance, sniper points, short-term trading signals, or backtesting in V1.
- No A-share or Hong Kong market support in V1.
- No paid data providers as mandatory dependencies.
- No frontend direct calls to Codex CLI or LLM services.
- No GitHub Actions or CI-based local-login generation path.

## Users and Use Cases

| User | Use case | Success outcome |
| --- | --- | --- |
| Individual US-stock investor | Add a ticker and get a value-investing report | User sees company quality, valuation range, margin of safety, thesis risks, and source evidence |
| Individual US-stock investor | Review existing watchlist | User sees which names are near buy zone, expensive, data-insufficient, or need review |
| Individual US-stock investor | Refresh one stock manually | Backend runs the offline pipeline once and the frontend renders the completed result |
| Individual US-stock investor | Compare new information with the previous analysis | Report explains whether new facts changed the prior judgment |

## Requirements

### Functional Requirements

- Add ticker from search input to watchlist.
- Remove ticker from watchlist with the default remove action.
- Persist watchlist locally.
- Resolve company profile for newly added tickers, preferably once through Codex CLI if public data is incomplete.
- Fetch quotes frequently and separately from heavier report generation.
- Build value reports from SEC financials, quote data, valuation models, profile data, and included evidence.
- Generate one durable fundamental interpretation when a new 10-Q is filed for Q1-Q3 or a new 10-K is filed for Q4/annual results.
- Use the latest filing interpretation as the fundamental baseline for later valuation runs instead of rereading the entire company history every time.
- Combine a common business-economics framework with company-specific segments, KPIs, growth drivers, capital requirements, and competitive constraints.
- Compare each filing with historical results, prior management guidance, and prior fundamental judgments.
- Include a reconciled Sankey money-flow diagram when the filing provides sufficient data; never invent undisclosed segment costs or unreconciled flows.
- Include only news/evidence with usable body or source content; excluded items need a reason, not a Chinese translation.
- Select up to 10 included news/evidence items using a combined relevance score: recency, body quality, source type, company/industry/market relevance, and valuation impact.
- Generate structured Chinese analysis offline and persist it.
- Support manual "generate current" and "generate all" backend jobs.
- `Generate all` and future automatic update jobs must only include tickers currently in the watchlist.
- Default watchlist removal keeps local history/report/profile/cache data but excludes the ticker from future watchlist generation until it is added back.
- Serve on `0.0.0.0:8091` for local and Tailscale access.

### UX Requirements

- Default view is the watchlist value overview.
- Selecting a ticker changes the right pane to that stock's analysis.
- Light mode only for now.
- Use color to distinguish valuation states and margin-of-safety conditions.
- Display source links next to source-backed financial and news claims where practical.
- Format large numbers with `M`/`B` and comma separators.
- Sort news by publication time.
- Keep the watchlist overview as the home view and the left watchlist as the primary company selector.
- Organize selected-company research into four views: Overview, Filing Interpretation, Valuation, and Evidence.
- Default a selected company to Overview; place full filing analysis, model detail, and evidence in their owning views instead of stacking one long report.

### Data Requirements

- SEC EDGAR/companyfacts is the preferred source for financial history.
- Quote/market data can use available free endpoints.
- News should prefer credible original or finance sources when full content is available.
- Ticker quote refresh target: about every 60 seconds.
- Heavy report/news/fundamental refresh: manual in current phase; later scheduler can refresh daily or periodic reports.
- Store generated reports and prior snapshots locally for comparison.
- Store filing interpretations, company-specific KPI observations, management commitments, and valuation-assumption changes as durable business state.
- Default quarterly reasoning uses eight recent quarters and three recent 10-K interpretations; older history is retrieved for material regime changes.
- Automatic review/recap is a future capability and should not be implemented until explicitly resumed.

### Operational Requirements

- No `OPENAI_API_KEY` is required for normal local generation.
- Codex CLI must be installed and logged in locally for memo/profile generation.
- `.env` may hold optional source keys such as Tavily, but secrets must not be committed.
- If generation fails, errors should point to Codex CLI path/login/timeout or data-source failures, not silently fall back to OpenAI API.

## Market and References

| Reference | Type | Relevant finding | Link |
| --- | --- | --- | --- |
| SEC EDGAR | Official data source | Primary source for filings and companyfacts | https://www.sec.gov/search-filings/edgar-application-programming-interfaces |
| Yahoo Finance | Free market data surface | Useful for quote and valuation supplement, not authoritative financial source | https://finance.yahoo.com |
| ai-hedge-fund | Open-source reference | Inspired the multi-model/agent-style valuation discussion | https://github.com/virattt/ai-hedge-fund |
| Morningstar-style reports | Product reference | Useful for structured value thesis and valuation explanation | https://www.morningstar.com |

## Decisions

| Decision | Rationale | Date |
| --- | --- | --- |
| US stocks only | Keeps data model and source quality tractable | 2026-07-08 |
| Value investing only | User explicitly rejected K-line/trading analysis | 2026-07-08 |
| Frontend renders offline output | Avoids slow and unpredictable live LLM calls from the browser | 2026-07-08 |
| Local Codex CLI generation | User has ChatGPT/Codex login and does not want OpenAI API key setup | 2026-07-08 |
| Manual heavy refresh first | Easier to debug before adding scheduler automation | 2026-07-08 |
| Defer automatic review | User wants current cleanup and watchlist behavior first | 2026-07-08 |
| Default remove keeps history | Removing from watchlist should stop future updates without destroying past analysis | 2026-07-08 |
| Do current stabilization before auto review | User approved cleanup, summary quality, profile/data reliability, data hygiene, and modularization first | 2026-07-08 |
| Filing-triggered fundamental baseline | Business understanding should update once per official 10-Q/10-K and be reused by current valuation | 2026-07-09 |
| Structured facts plus Codex reasoning | Numeric extraction and provenance must be deterministic; Codex explains business causality and durability | 2026-07-09 |
| Company-specific analysis inside a common structure | Different companies require different operational KPIs without losing report consistency | 2026-07-09 |

## Open Questions

- Which finance/news providers should become first-class sources after the current generic ingestion layer?
- How much historical analysis memory should be rolled into each new memo before token usage becomes too high?
- Should unsupported/non-public tickers remain allowed in the watchlist, or be blocked at add time?

## Acceptance Criteria

- Watchlist overview loads as the default home screen.
- Selecting GOOGL, MU, AAPL, or META shows a stock-specific report or an honest data-insufficient state.
- Clicking generate current starts a backend job and does not require frontend LLM work.
- Removing a ticker removes it from the watchlist and excludes it from generate-all/future automatic updates while preserving historical local data.
- Quotes update separately from heavy report generation.
- Reports contain valuation ranges, valuation basis, multi-model valuation details, why-behind-the-conclusion, included/excluded evidence, and source links when available.
- A new filing can produce a source-linked quarterly interpretation that explains business economics, historical changes, management credibility, and valuation-assumption changes.
- The quarterly interpretation includes a reconciled Sankey diagram or an explicit insufficient-data state.
- Purchase guidance distinguishes business quality, valuation reliability, and margin of safety; low price cannot override `data_insufficient`, `not_researchable`, or `thesis_broken`.
- No K-line or trading signal language is used as the investment basis.
