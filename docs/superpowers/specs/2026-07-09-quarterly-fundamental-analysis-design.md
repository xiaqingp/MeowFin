# MeowFin Quarterly Fundamental Analysis Design

## Status

- Product and page-architecture design approved by the user on 2026-07-09.
- Implementation has not started.
- This design strengthens the existing value-investing analysis without resuming automatic daily review.

## Objective

MeowFin should understand the business before estimating its value. A quarterly filing interpretation becomes the durable fundamental baseline for each company. Later valuation runs reuse that baseline and combine it with current price, valuation data, and post-filing evidence.

The analysis must answer:

1. Where does the company earn revenue and operating profit?
2. What does it cost to sustain the business and growth?
3. Which business engines can support future growth?
4. Did management deliver prior guidance and commitments?
5. Is the latest change structural, cyclical, one-time, or unconfirmed?
6. Which valuation assumptions should change, and why?
7. At which price ranges does the research conclusion imply action?

## Lifecycle

### Filing-triggered fundamental update

- Q1, Q2, and Q3 update when a new Form 10-Q is filed.
- Q4 and the annual update use Form 10-K; there is no separate Q4 10-Q.
- The SEC accession number and fiscal period form the idempotency key. Each filing produces at most one completed interpretation.
- Earnings releases do not independently produce the durable baseline.
- Official IR transcripts, prepared remarks, and investor presentations are optional supporting evidence.
- Missing call transcripts do not block the filing interpretation.
- Third-party transcript pages are not a required ingestion source and must not be bulk-scraped without a reliable usage right.

### Current valuation update

The latest fundamental baseline is reused by manual or future scheduled valuation runs. These runs may refresh price, market data, valuation metrics, and post-filing evidence without rereading the entire filing or rebuilding the business interpretation.

The frontend renders persisted output. It does not invoke Codex CLI.

## Analysis Architecture

The approved approach is a structured fact layer followed by a Codex reasoning layer.

```text
10-Q / 10-K + optional official IR materials
                    |
                    v
       structured facts and citations
                    |
                    v
  historical comparison and commitment ledger
                    |
                    v
      Codex business-economics reasoning
                    |
                    v
       persisted fundamental baseline
                    |
          +---------+----------+
          |                    |
     latest price        post-filing evidence
          |                    |
          +---------+----------+
                    v
       valuation and purchase guidance
```

The structured layer owns numeric extraction, reconciliation, period alignment, provenance, and deterministic calculations. Codex owns business interpretation, causality, durability assessment, management credibility, and Chinese presentation.

## Company-specific Fundamental Model

Every company uses a common analysis skeleton plus company-specific drivers.

Common dimensions:

- Revenue and profit sources.
- Gross margin and operating expense structure.
- Research and development, sales and marketing, and general administration intensity.
- Operating cash conversion, capital expenditure, working capital, debt, dilution, and capital allocation.
- Business quality, moat evidence, and thesis-break conditions.

Company-specific dimensions include the segments, operational KPIs, customers, pricing variables, capacity constraints, backlog, unit economics, and industry cycle indicators that actually explain that company's results. Examples include Search, Cloud, traffic acquisition costs, and backlog for Alphabet, or average selling prices, bit shipments, inventory, and fabrication capital expenditure for Micron.

The model should capture causal statements such as: higher AI infrastructure spending may enable future Cloud growth while increasing depreciation and reducing near-term free cash flow. These statements must identify evidence, uncertainty, and a verification condition.

## Historical Balance

History establishes the normal state; the current filing identifies deviations. No universal current-versus-history percentage is used.

The default reasoning window is:

- Eight recent quarters of structured metrics and management commitments.
- Three recent 10-K fundamental interpretations.
- Older data remains stored and is retrieved only for a cycle turn, acquisition, restructuring, or another material regime change.

Every material change is classified as:

- `structural`: supported by business evidence and likely durable;
- `cyclical`: driven by an industry or demand cycle and normalized across a fuller period;
- `one_time`: tax, disposal, restructuring, litigation, or another non-recurring item;
- `unconfirmed`: plausible but not yet supported enough to change the durable baseline.

The report compares prior guidance and commitments with actual results and records `delivered`, `partially_delivered`, `missed`, or `not_yet_testable`. This quarterly review does not resume the deferred daily automatic-review milestone.

## Quarterly Interpretation Output

Each filing generates one independently readable interpretation with these sections:

1. One-sentence fundamental conclusion.
2. What strengthened, weakened, and remains unconfirmed.
3. Business model and money flow.
4. Segment revenue, segment profit where disclosed, and company-specific KPIs.
5. Margin, operating expenses, and capital intensity.
6. Cash conversion, balance-sheet resilience, and capital allocation.
7. Historical trend and management commitment review.
8. Moat and competitive changes.
9. Risks, thesis-break conditions, and next-quarter verification items.
10. Required changes to valuation assumptions.
11. Source evidence and filing links.

Important facts distinguish:

- company-reported fact;
- deterministic system calculation;
- analytical inference.

Every important numeric claim should link to its filing, section, exhibit, or extracted fact provenance.

## Sankey Money-flow Diagram

The report includes a Sankey diagram after the business-model summary.

The primary flow is:

```text
reported segment revenue
        -> total revenue
        -> cost of revenue / R&D / S&M and G&A / operating income
```

Rules:

- Link width represents a real amount from the same period and currency.
- Segment revenue reconciles to total revenue, including explicit `Other` or `Eliminations` when required.
- Aggregate expenses reconcile to operating income.
- The system does not invent undisclosed segment costs.
- Operating income is not represented as operating cash flow.
- Operating cash flow, capital expenditure, and free cash flow appear as a separate cash-conversion strip below the Sankey.
- If data cannot reconcile, the chart shows an honest insufficient-data state instead of fabricated flows.
- Hover or click details show amount, percentage of total, period, and source link.

## Fundamental-to-Valuation Handoff

The fundamental baseline constrains valuation parameters. It is not narrative attached after valuation has already been calculated.

Production valuation paths must not use universal fixed growth rates, model multiples, scenario probabilities, maintenance-capex ratios, or buy-zone discounts. Each numeric assumption must come from the persisted filing baseline or a validated, source-backed current-evidence overlay. Missing assumptions make the affected model unavailable; they do not activate hidden defaults.

Examples:

| Fundamental evidence | Permitted valuation effect |
| --- | --- |
| Segment growth is supported by volume, contracts, or customers and persists | Adjust medium-term growth and scenario duration |
| Mix, pricing, or scale effects appear in reported segment profit | Adjust normalized margin with evidence |
| Capital expenditure rises before returns are proven | Keep long-term free-cash-flow assumptions cautious and add downside sensitivity |
| Cyclical profit is far from the historical center | Normalize across the cycle instead of annualizing the quarter |
| Management repeatedly misses key guidance | Lower forecast confidence, widen the value range, and require more margin of safety |

The five current valuation models remain available:

- multistage DCF;
- owner earnings;
- normalized EPS multiple;
- relative valuation;
- conservative free-cash-flow floor.

Model applicability and weight are company-specific. A model with invalid inputs is excluded instead of being forced into the average.

News may initially change scenario probabilities, risks, or verification items. It changes the durable fundamental baseline only when strong evidence confirms a structural change. Price changes the margin of safety and suggested action, not intrinsic value by itself.

## Purchase Guidance

Purchase guidance passes three gates:

1. Is the company worth researching or owning as a business?
2. Can its value be estimated with acceptable reliability?
3. Does the current price provide enough margin of safety?

The output includes:

- rational fair-value range;
- conservative floor where supportable;
- ideal and acceptable purchase ranges derived from model dispersion and uncertainty, not a universal fixed discount;
- current price position and corresponding action;
- why the action follows from the evidence;
- expectations already implied by the market price;
- fragile assumptions and evidence that would raise or lower value;
- filing period and data timestamps.

Fundamental vetoes take priority. `data_insufficient`, `not_researchable`, or `thesis_broken` cannot automatically become a buy recommendation because the price is low.

V1 does not provide portfolio position sizing or personalized asset-allocation advice.

## Page Architecture

The existing interaction model remains:

- MeowFin brand opens the watchlist value overview.
- Search adds a ticker to the persistent left watchlist.
- Selecting a ticker opens that company's research detail.
- Removing a ticker keeps historical business data but excludes it from future watchlist updates.

The selected-company detail is reorganized from one long report into four stable views:

### Overview

This is the default selected-company view and should answer in one screen:

- Is this a high-quality business worth long-term research?
- Did the latest filing strengthen, weaken, or leave the thesis unchanged?
- How reliable is the current valuation?
- Where is the current price relative to the rational value range?
- What is the current action and why?
- Did post-filing evidence change the conclusion?

The overview links into the other three views instead of duplicating all detail.

### Filing Interpretation

This view owns the latest 10-Q/10-K fundamental baseline:

- filing-period selector and historical interpretations;
- one-sentence fundamental conclusion;
- strengthened, weakened, and unconfirmed changes;
- business model and money-flow explanation;
- Sankey diagram;
- segment results and company-specific KPIs;
- cost structure, capital intensity, and cash conversion;
- management commitment fulfillment;
- moat, risks, thesis-break conditions, and next verification items.

### Valuation

This view owns:

- fair-value range and price-action zones;
- filing-driven valuation-assumption changes;
- expectations implied by the current market price;
- all five model results, applicability, inputs, explanations, and sensitivity;
- fundamental vetoes and uncertainty.

### Evidence

This view owns:

- 10-Q/10-K and official IR materials;
- original links and provenance for key financial claims;
- source-health diagnostics;
- included post-filing evidence in publication-time order;
- excluded evidence and exclusion reasons without Chinese translation.

The frontend continues to render persisted data. Switching views, selecting filing history, and refreshing quote fields must not invoke Codex CLI. On mobile, the left watchlist becomes an unframed top section and the four views remain horizontally scrollable tabs.

## Persistence

SQLite stores:

- filing metadata and processing state;
- structured filing facts and provenance;
- quarterly interpretations;
- the latest fundamental baseline per ticker;
- management commitments and fulfillment outcomes;
- company-specific KPI definitions and observations;
- valuation-assumption changes;
- report history and comparison metadata.

Raw filing documents and disposable extraction caches may remain file-backed, following the existing DB-first business-state boundary.

## Failure Handling

- Missing filing sections produce explicit limitations.
- Failed reconciliation blocks the affected visualization or calculation, not the whole report.
- Missing optional transcript does not block generation.
- Codex failure leaves structured facts available and marks interpretation incomplete.
- A filing is not marked complete until required structured extraction, reasoning, persistence, and validation finish.
- Retrying an accession is idempotent and does not create duplicate baselines.

## Verification Strategy

Backend tests should cover:

- 10-Q/10-K trigger and accession idempotency;
- filing-period and unit normalization;
- segment and expense reconciliation;
- company-specific KPI persistence;
- historical-window construction;
- commitment outcome tracking;
- structural/cyclical/one-time/unconfirmed classification contract;
- Sankey source-target-value generation and insufficient-data fallback;
- valuation assumption provenance;
- model applicability and fundamental vetoes;
- frontend report reads that never call Codex CLI.

Frontend tests should cover:

- watchlist overview remains the home view;
- selecting a ticker opens the Overview view by default;
- the four selected-company views switch without generation calls;
- Filing Interpretation renders the latest filing period, Sankey or insufficient-data state, and historical selector;
- Valuation owns model details rather than duplicating them on Overview;
- Evidence owns filing links, source health, included evidence, and excluded reasons;
- mobile layout does not overlap or hide the selected-company navigation.

Acceptance smoke tests should use at least Alphabet and Micron because their business economics and capital cycles are materially different. Each smoke report must preserve source links and explain why the latest filing did or did not change valuation assumptions.

## Out of Scope

- Automatic daily or biweekly fundamental review.
- Paid transcript or filing-data providers as mandatory dependencies.
- Third-party transcript scraping without a stable usage right.
- Position sizing and personalized portfolio advice.
- Technical-analysis signals.
