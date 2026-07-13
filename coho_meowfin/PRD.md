# PRD

## Status

- Project: MeowFin
- Owner: surreal
- Approval: Approved by user on 2026-07-11
- Last updated: 2026-07-11
- Supersedes: Approved 2026-07-08 product baseline after approval

## Summary

MeowFin is a local-first US-stock value-investing research system. It builds a durable business and valuation baseline from each company's official 10-Q/10-K, updates that understanding with source-backed weekly news research, produces four distinct valuation views, and preserves every prediction for later review.

The product is designed to answer four different questions without mixing their information boundaries:

1. What is the company worth based only on the latest reported financial facts?
2. What could the company be worth next quarter and over the next year based on the filing and historical business understanding?
3. What is the company worth now after incorporating credible post-filing evidence?
4. What could the company be worth in the future after considering credible evidence, monitored signals, industry developments, and company-specific understanding?

MeowFin reviews its own forecasts every week and quarter. The backend computes objective errors; Codex CLI explains why errors occurred and proposes improvements to both prompts and the 1b/2a/2b forecasting models. Proposed improvements must be versioned and validated through historical replay before promotion.

The preferred product shell remains unchanged: the homepage shows a watchlist value overview, the left side contains the active watchlist, and selecting a ticker opens that company's research views on the right.

## Problem

Most stock tools either emphasize short-term price signals or present a static fair-value estimate with little accountability. Static valuation misses meaningful developments between filings, while news-driven commentary often reacts to headlines without connecting them to revenue, margins, capital requirements, cash flow, risk, or long-term value.

The user needs a system that:

- understands how a company makes money before estimating value;
- separates reported facts from forecasts and speculative signals;
- updates valuation before every uncertainty is fully resolved, without treating weak evidence as confirmed fact;
- preserves original forecasts so future information cannot rewrite history;
- measures whether filing-only analysis, credible news, and monitored signals actually improve prediction quality;
- learns from mistakes by improving both reasoning instructions and forecasting models.

## Goals

- Focus exclusively on US stocks for the current product line.
- Make value investing the default and only investment-analysis framework.
- Generate one durable business interpretation for each new 10-Q/10-K.
- Produce and clearly distinguish four valuation views: 1a, 1b, 2a, and 2b.
- Refresh 2a and 2b every Monday after the US market close.
- Review the prior weekly 2a and 2b before generating the new weekly versions.
- Refresh 1a and 1b when a new 10-Q/10-K is available.
- At each new filing, review the prior quarter's 1a, 1b, and every 2a/2b snapshot against realized results.
- Use one Codex CLI news-intelligence task per ticker to search, read, deduplicate, summarize, assess relevance, map financial impact, classify evidence maturity, and propose assumption changes.
- Keep every material claim linked to an accessible original or substitute source actually read by the system.
- Improve prompts and the 1b/2a/2b forecasting models through versioned, replay-tested review proposals.
- Keep all heavy analysis offline in the backend; the frontend only renders persisted results and refreshes quote-level fields.
- Use the user's local Codex CLI login state without requiring an OpenAI Platform API key.

## Non-Goals

- No K-line, support/resistance, sniper points, short-term technical signals, or trading-oriented backtests.
- No A-share or Hong Kong market support in the current product line.
- No real-time or minute-level news reaction system.
- No mandatory paid market-data or news subscription.
- No bypassing paywalls, authentication barriers, robots restrictions, or publisher access controls.
- No title-only or search-snippet-only investment analysis.
- No frontend calls to Codex CLI or any LLM service.
- No automatic production prompt or model mutation based on a single review.
- No rewriting historical predictions with newer data, prompts, or model versions.
- No claim that scenario probabilities or price forecasts are certainties.
- No GitHub Actions or API-key replacement for the local Codex CLI workflow.

## Users and Use Cases

| User | Use case | Success outcome |
| --- | --- | --- |
| Individual US-stock value investor | Add and remove companies from the active watchlist | Active companies participate in future updates; removed companies retain historical research but stop updating |
| Individual US-stock value investor | Review a company after a filing | User sees the business model, financial quality, cash economics, risks, 1a baseline value, and 1b forecast |
| Individual US-stock value investor | Review weekly developments | User sees new evidence, changes from last week, 2a current research value, and 2b forecast research value |
| Individual US-stock value investor | Understand why valuation changed | Every changed assumption is connected to an economic event, readable source, impact path, and model output |
| Individual US-stock value investor | Evaluate research quality | Weekly and quarterly review shows which forecasts worked, which failed, why, and whether news improved the filing-only prediction |
| System maintainer | Improve future analysis | Review produces testable prompt and model improvement proposals with version history and replay results |

## Requirements

### Functional Requirements

#### Watchlist and navigation

- Add a US ticker from search to the active watchlist.
- Remove a ticker from the active watchlist without deleting its reports, profiles, events, forecasts, or review history.
- Exclude inactive tickers from manual generate-all and future scheduled updates until re-added.
- Keep the watchlist overview as the default homepage.
- Selecting a ticker opens its persisted company research without triggering generation.

#### Filing ingestion and interpretation

- Detect a new official 10-Q for Q1-Q3 or a new 10-K for Q4/annual reporting.
- Use SEC accession number plus fiscal period as the idempotency key.
- Store the original filing package and source provenance.
- Reject filings that exceed the supported full-document analysis limit rather than silently truncating them.
- Generate one durable Chinese filing interpretation covering:
  - revenue and segment composition;
  - business and profit engines;
  - gross margin and operating economics;
  - R&D, sales and marketing, and other operating costs;
  - CapEx, operating cash flow, free-cash-flow conversion, and balance-sheet capacity;
  - company-specific KPIs;
  - management commitments and credibility;
  - moat, competition, regulation, and thesis-break conditions;
  - changes from historical filings;
  - valuation implications and next-period verification questions.
- Generate a reconciled Revenue Flow/Sankey view when disclosed data is sufficient; otherwise show an explicit insufficient-data state.
- Use Earnings Releases and optional official transcripts only as supporting evidence; they do not independently replace the durable 10-Q/10-K baseline.

#### Four valuation views

- Generate and persist the following four views with separate information cutoffs and model versions.

##### 1a - Filing baseline value

- Use only the latest filing facts, source-backed normalized financial inputs, market environment inputs required by the valuation models, and the approved five-model valuation framework.
- Answer what the company is worth based on currently reported financial facts.
- Output model-level values, normalized fair-value range, uncertainty, limitations, and valuation provenance.
- Do not include post-cutoff news or later outcomes.

##### 1b - Filing forecast value

- Generate immediately after 1a and freeze permanently for that filing cycle.
- Use the filing, historical filings, historical company execution, management guidance, business understanding, and information available at the filing cutoff.
- Forecast the next quarter and the next 12 months, including where applicable:
  - segment revenue and growth;
  - gross and operating margins;
  - CapEx, operating cash flow, and free cash flow;
  - EPS and other company-specific KPIs;
  - bear/base/bull assumptions and research probabilities;
  - future fair-value range and expected market-price range.
- Preserve supporting evidence, contrary evidence, required conditions, and confidence for every scenario.
- Own the initial bear/base/bull research probabilities for the filing cycle. Each probability must include a qualitative derivation from filing evidence and historical behavior; it must not be a universal fixed split.

##### 2a - Current research value

- Refresh weekly using the latest filing baseline plus credible post-filing evidence.
- Include events supported by official filings, company guidance, confirmed transactions, regulatory decisions, verified contracts/orders, or consistent independent full-text evidence.
- Map every event through an explicit path from fact to business driver to financial assumption to valuation model.
- Update the current research value by recomputing affected valuation models from the filing baseline and active evidence overlays.
- Never add or subtract arbitrary amounts from a previous target price.
- Prevent multiple articles about one economic event from being counted multiple times.
- Inherit scenario probabilities from the latest frozen 1b or prior 2a state. Every probability change must record the prior value, evidence-driven delta, resulting value, and reason; a weekly news run must not invent a fresh unrelated probability split.

##### 2b - Forecast research value

- Refresh weekly using the filing baseline, credible evidence, monitored signals, industry and macro developments, peer/partner evidence, and company-specific historical understanding.
- Quantify conditional outcomes for monitored events even when they are not ready for 2a.
- Distinguish facts, inferences, scenario assumptions, and research probabilities.
- Produce next-quarter, 6-month, and 12-month forecast ranges where data is sufficient.
- State which monitored signals are included, what must happen for each scenario to hold, and how the signal could be disproved.
- Inherit the same filing-cycle scenario baseline, then show separately how credible evidence and monitored signals change the forward research distribution.

#### News Intelligence

- Run one Codex CLI prompt per ticker per weekly research update with live web search enabled.
- In the same task, Codex must:
  - construct company-specific search topics from the filing baseline and unresolved questions;
  - search recent company, industry, peer, partner, regulatory, and macro developments;
  - open and read source bodies;
  - deduplicate articles into economic events;
  - select at most 10 valuation-relevant events without forcing a minimum count;
  - produce specific Chinese summaries for included material;
  - assess relevance and evidence maturity;
  - explain potential revenue, margin, OpEx, CapEx, cash-flow, discount-rate, terminal-value, moat, or one-time-cash impact;
  - compare each event with prior event state;
  - propose scenario, probability, and valuation-assumption changes.
- Preserve publication time separately from retrieval time.
- Included sources prefer readable body evidence. When a complete body is unavailable, a source may still be included as `codex_synthesized` only if Codex provides a source-specific Chinese summary, valuation relevance, causal impact path, and confirmation/disconfirmation conditions. Excluded sources receive an exclusion reason and no Chinese body summary.
- Treat company-owned sources as evidence of company actions, not independent proof of adoption or financial impact.
- Distinguish source roles: official fact, independent reporting, regulatory fact, customer/partner evidence, or commentary.

#### Evidence maturity

- Support these user-facing states:
  - `observation`: meaningful possibility with insufficient adoption or financial evidence;
  - `credible_evidence`: reliable evidence exists before full financial confirmation;
  - `financially_confirmed`: the effect appears in official financial or operating results;
  - `disconfirmed`: later evidence weakens or rejects the hypothesis;
  - `expired`: the event is no longer relevant to the forecast horizon;
  - `noise`: no material long-term valuation path.
- Observation events may produce conditional what-if valuation ranges for 2b.
- Credible evidence may alter 2a assumptions or research probabilities when the change is source-backed and explicit.
- Financially confirmed events are absorbed into the next filing baseline and must not remain as duplicate overlays.
- Every status change must retain its prior state, supporting evidence, and timestamp.

#### Paywalled and inaccessible sources

- Never bypass a paywall or access control.
- Record source access as `full_text`, `partial`, `snippet_only`, or `inaccessible`.
- `partial`, `snippet_only`, and `inaccessible` sources must never be represented as verified full text. They may support a clearly labeled `codex_synthesized` event and auditable 2a/2b proposal when the returned evidence is source-specific and includes an impact mechanism plus confirmation/disconfirmation conditions; title-only or generic snippet analysis remains prohibited.
- Search for accessible substitutes in this order: SEC/regulator, company IR, event participant, accessible independent reporting.
- Attribute analysis to the source actually read, not to the inaccessible article that revealed the lead.

#### Weekly update and review

- Run scheduled heavy research every Monday after the US market close for active watchlist tickers.
- Before reading the new weekly evidence set, freeze the outcome state and review the previous 2a/2b snapshots.
- Weekly review must distinguish:
  - process review: whether new evidence supports, weakens, resolves, or leaves prior reasoning unchanged;
  - final forecast review: performed only when the original forecast horizon is reached.
- Generate new 2a/2b versions only after the prior versions are frozen and reviewed.
- Preserve the original target dates so weekly forecasts can be compared against the same future outcome.

#### Quarterly update and review

- When a new 10-Q/10-K arrives, first freeze the realized filing results and score the previous cycle before generating the new baseline.
- Review the prior 1a, 1b, and all weekly 2a/2b snapshots against:
  - realized revenue and segment growth;
  - realized margins;
  - CapEx, operating cash flow, and free cash flow;
  - EPS and company-specific KPIs;
  - updated fair value;
  - realized price direction and forecast-range coverage.
- Compare whether 2a improved on 1b and whether 2b improved on 2a.
- Identify which monitored signals led the filing, which were noise, and which credible events were over- or underweighted.
- Absorb confirmed events into the new filing baseline and carry unresolved events forward with explicit status.

#### Prompt and model improvement

- The backend computes objective forecast and valuation errors; Codex does not invent its own score.
- Codex explains error causes and proposes two independent classes of improvements:
  - prompt improvements to evidence interpretation, reasoning, source handling, and output discipline;
  - model improvements to the 1b, 2a, and 2b forecasting and valuation methods.
- Improvement proposals must include scope, evidence, expected benefit, overfitting risk, and validation cases.
- Separate company-specific lessons from global research rules.
- Manage each proposal through `proposed`, `trial`, `promoted`, `rejected`, and `retired` states.
- Validate candidate prompt/model versions against frozen historical snapshots without access to future information beyond each historical cutoff.
- Do not promote an improvement that helps one target case but materially degrades broader validation cases.
- Store the exact prompt version, model version, information cutoff, sources, assumptions, and outputs for every forecast.
- Preserve historical results under their original versions after newer versions are promoted.

### UX Requirements

- Use light mode as the current default.
- Use restrained but meaningful colors for valuation state, evidence maturity, uncertainty, and safety margin.
- Keep the homepage focused on watchlist-level value opportunities and research freshness.
- Keep the left watchlist as the primary company selector.
- Organize selected-company research into Overview, Filing Interpretation, Valuation, Evidence, and Review surfaces without duplicating the same content in multiple places.
- Display the four valuation views together with clear labels, information cutoffs, and explanations of what each includes.
- Show current price, 1a range, 1b forecast, 2a current research value, 2b forecast, and safety margin without implying false precision.
- Show why 2a/2b differ from 1a/1b, including event, affected assumption, old value, new value, and source.
- Show monitored events separately from evidence already included in 2a.
- Show weekly and quarterly scorecards with forecast-versus-actual comparisons and model/prompt version changes.
- Format large values with comma separators and `M`/`B` units.
- Sort included news by publication time and keep original links visible.
- Never display loading text that implies the frontend is running Codex; generation is a backend job and the completed result renders once persisted.

### Data Requirements

- Use SEC EDGAR filings and companyfacts as the authoritative financial source.
- Use free quote/market sources for current price and supplementary market metrics, with source and timestamp.
- Store all durable business state in SQLite, including:
  - filing packages and interpretations;
  - 1a/1b/2a/2b snapshots;
  - assumptions and model outputs;
  - news-intelligence runs;
  - source documents and access states;
  - deduplicated economic events and status histories;
  - active valuation overlays;
  - forecast targets and realized outcomes;
  - review scorecards;
  - prompt/model versions and improvement proposals.
- Keep raw/disposable HTTP responses in cache rather than treating them as durable business state.
- Preserve append-only historical snapshots; corrections create new revisions with an audit reason.
- Store `as_of`, `information_cutoff`, `forecast_horizon`, `target_date`, `prompt_version`, and `model_version` for every prediction.
- Keep quote refresh independent from heavy generation; quote target remains approximately 60 seconds.
- Use English source collection and Chinese analysis/presentation.

### Operational Requirements

- Normal generation must use local Codex CLI login state and require no `OPENAI_API_KEY`.
- Enable live web search only for News Intelligence tasks that require it; filing interpretation reuses SEC input directly.
- Do not silently fall back to LiteLLM/OpenAI API.
- Keep the frontend offline with respect to generation; only backend job endpoints may invoke Codex CLI.
- Continue serving locally on `0.0.0.0:8091` for local and Tailscale access.
- Scheduled jobs operate only on active watchlist tickers.
- Individual source, ticker, or generation failures must be recorded without corrupting previous valid snapshots.
- JSON/schema violations from Codex must be validated and either normalized safely or marked failed; malformed output must not modify valuation state.
- News research must complete before the new weekly 2a/2b snapshot becomes visible as current.
- Secrets remain in ignored local configuration and must never be rendered, logged, or committed.

## Market and References

The current product direction has already used SEC EDGAR, Yahoo Finance, Morningstar-style research structure, and the open-source `ai-hedge-fund` project as references. No new broad market scan was requested for this PRD revision. Deeper research may be useful later for forecast calibration and historical valuation datasets.

| Reference | Type | Relevant finding | Link |
| --- | --- | --- | --- |
| SEC EDGAR | Official financial source | Authoritative 10-Q/10-K, submissions, and companyfacts source | https://www.sec.gov/search-filings/edgar-application-programming-interfaces |
| Yahoo Finance | Free market-data supplement | Useful for quotes and valuation cross-checks, not authoritative financial reporting | https://finance.yahoo.com |
| ai-hedge-fund | Open-source valuation reference | Demonstrates multiple valuation perspectives and explicit model synthesis | https://github.com/virattt/ai-hedge-fund |
| Morningstar-style research | Product reference | Separates business quality, fair value, uncertainty, and thesis risks | https://www.morningstar.com |
| Codex CLI web search | Local research capability | Can discover and read accessible web sources but does not provide paywall bypass | Local verified capability, 2026-07-11 |

## Decisions

| Decision | Rationale | Date |
| --- | --- | --- |
| US stocks and value investing only | Keeps data quality and product reasoning focused | 2026-07-08 |
| Frontend renders persisted output | Prevents slow or unpredictable browser-side LLM work | 2026-07-08 |
| Local Codex CLI without OpenAI API key | Uses the user's existing local login and avoids API fallback | 2026-07-08 |
| Filing-triggered durable baseline | 10-Q/10-K provides the authoritative quarterly business reset | 2026-07-09 |
| Four distinct valuation views | Separates reported facts, filing forecasts, credible current evidence, and broader predictive research | 2026-07-11 |
| Monday post-close 2a/2b cycle | Provides a stable weekly price/evidence cutoff | 2026-07-11 |
| Quarterly review before new baseline generation | Prevents new filing information from rewriting the old forecast | 2026-07-11 |
| One semantic Codex news task | Search, body reading, deduplication, summary, relevance, impact, and status require shared company context | 2026-07-11 |
| Verified body preferred; synthesized evidence labeled | Titles and generic snippets are insufficient, but complete source-specific Codex synthesis may be retained with explicit provenance and deterministic validation | 2026-07-12 |
| Observation can affect 2b conditionally | Allows anticipatory research without presenting weak signals as confirmed value | 2026-07-11 |
| Credible evidence may affect 2a | Current value should change before every outcome is fully reflected in a filing | 2026-07-11 |
| Prompt and model learning are separate | Better reasoning instructions cannot correct a structurally weak forecasting model by themselves | 2026-07-11 |
| Candidate improvements require replay validation | Prevents one-case overfitting and self-approved model drift | 2026-07-11 |

## Open Questions

- Which historical periods and additional US tickers should form the first cross-company replay set after the GOOGL implementation works end to end?
- Which free historical estimate/valuation datasets, if any, are sufficiently reliable for calibrating 6-month and 12-month market-price forecasts?
- Should the Monday scheduler use a fixed Pacific Time execution time or derive execution from the US market calendar and confirmed market close?
- What minimum replay evidence is required before a company-specific or global prompt/model improvement can be promoted?

## Acceptance Criteria

- GOOGL can generate and persist a source-linked 1a filing baseline from its latest supported 10-Q/10-K.
- GOOGL can generate a frozen 1b next-quarter and 12-month forecast using only information available at the filing cutoff.
- A weekly News Intelligence run uses live Codex CLI search, reads accessible bodies when possible, and stores either `full_text_verified` or explicitly labeled `codex_synthesized` evidence. It never treats title-only or generic snippets as verified facts.
- The same weekly run produces specific Chinese summaries, impact paths, evidence states, and source-backed assumption proposals.
- GOOGL can generate versioned 2a and 2b snapshots with explicit differences from 1a and 1b.
- Observation-only events appear as conditional 2b scenarios without silently entering 2a.
- Credible events can update 2a through traceable assumptions and complete model recomputation.
- A second weekly run compares with the first, updates existing event states, avoids duplicate valuation effects, reviews the old 2a/2b, and preserves both versions.
- A real historical pair of consecutive GOOGL filings can replay the earlier information cutoff, generate historical 1a/1b/2a/2b, and review them against the later real filing before a future live filing is available.
- Review scorecards use backend-calculated forecast errors and distinguish process review from final horizon results.
- Codex review proposes both prompt and 1b/2a/2b model improvements with evidence, scope, expected benefit, and overfitting risk.
- Candidate improvements remain inactive until historical replay demonstrates improvement under frozen information cutoffs.
- Every prediction is reproducible from its stored sources, assumptions, prompt version, model version, and information cutoff.
- Historical predictions remain unchanged after later news, filings, prompt changes, or model promotions.
- The frontend shows the four valuation views, evidence maturity, changes from prior versions, and review results without invoking Codex.
- No K-line or technical-analysis signal is used to justify value or purchase guidance.

## Financial Fact Integrity Requirement

- SEC filings remain the authoritative source for reported financial facts.
- Codex may extract candidate facts and explain validated results, but it must not decide numeric truth, artifact readiness, or reconciliation.
- Revenue Flow, cash conversion, financial metrics, and valuation inputs must be constructed by a deterministic, versioned compiler.
- Every displayed financial row must retain period, unit, accession, source kind, and original source URL.
- Quarter, YTD, annual, instant, and comparative periods must not be mixed.
- When multiple revenue taxonomies exist, the product/business taxonomy that reconciles to total revenue is preferred over geography; overlapping taxonomies must never be added together.
- Partial and specialized-company states are valid product outcomes. The UI must show exact missing/conflicted dependencies and must not invent a complete Sankey.
- Existing stored interpretations remain readable, while explicit migration upgrades their financial artifacts without running during page reads.
