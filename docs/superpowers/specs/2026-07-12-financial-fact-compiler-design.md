# Financial Fact Compiler Design

## Goal

Replace company-specific normalization fallbacks with one auditable financial-data compilation pipeline for US SEC filers. Codex may discover candidate facts and explain validated facts, but it is not authoritative for numeric values, arithmetic, artifact readiness, Revenue Flow, or valuation inputs.

The design must support ordinary operating companies and industry-specific financial structures without ticker-specific code.

## Non-Goals

- Do not build a general accounting database for non-US issuers.
- Do not guarantee that every filing discloses every desired breakdown.
- Do not infer undisclosed segment costs or product profitability.
- Do not replace the existing value-investing report, four valuation views, or News Intelligence workflow.
- Do not invoke Codex while a user merely reads a page.

## Architecture

```text
SEC filing package
  |-- filing identity and raw filing
  |-- SEC XBRL facts
  |-- filing tables and narrative disclosures
  `-- existing interpreted history
                |
                v
Candidate Fact Registry
  |-- deterministic SEC facts
  |-- table-derived candidates
  `-- Codex-proposed candidates with exact provenance
                |
                v
Financial Fact Compiler
  |-- period and unit normalization
  |-- concept resolution
  |-- source precedence and conflict detection
  |-- accounting identity validation
  |-- deterministic derivations
  `-- industry-template validation
                |
                v
Validated Financial Packet
  |-- financial statements and metrics
  |-- Revenue Flow artifact
  |-- cash-conversion artifact
  |-- valuation inputs
  `-- coverage and validation report
                |
                v
Codex Business Interpretation
  |-- business model and economic meaning
  |-- structural/cyclical/one-time classification
  |-- investment thesis and break conditions
  `-- next-filing questions
```

All frontend views read persisted artifacts. Generation and repair remain backend jobs.

## Candidate Fact Contract

Every candidate numeric fact uses one contract:

```json
{
  "concept": "revenue",
  "value": 41456000000,
  "unit": "USD",
  "period": {
    "kind": "quarter",
    "start": "2026-03-06",
    "end": "2026-06-04",
    "fiscal_period": "2026-Q3"
  },
  "dimensions": {
    "product": "DRAM"
  },
  "provenance": {
    "source_kind": "sec_xbrl|filing_table|codex_candidate|system_derivation",
    "source_url": "https://www.sec.gov/...",
    "accession_number": "...",
    "source_section": "Note or table name",
    "source_claim_ids": ["claim id"]
  },
  "fact_type": "reported_fact|system_calculation|analytical_assumption",
  "confidence": "verified|candidate|conflicted|rejected"
}
```

Codex-proposed numbers remain `candidate` until the compiler verifies their provenance, period, unit, dimensions, and applicable identities.

## Source Authority

Concept resolution uses one declarative policy, not scattered fallback code:

1. Same-filing SEC inline XBRL fact with correct period and dimensions.
2. Same-filing table value with exact filing provenance.
3. Deterministic derivation from already validated facts using an applicable accounting identity.
4. Validated Codex candidate tied to the same filing and an exact source claim.

Conflicting high-authority values are not silently resolved. The affected concept becomes `conflicted`, records both candidates, and blocks only dependent artifacts.

## Deterministic Validation

The compiler validates applicable identities within configured absolute and relative tolerances:

```text
revenue streams ~= total revenue
revenue - cost of revenue ~= gross profit
gross profit - operating expenses ~= operating income
assets ~= liabilities + equity
operating cash flow - capex ~= free cash flow
component percentage ~= component value / denominator
```

The compiler recalculates derived percentages. A Codex percentage such as `185M / 41.456B = 45%` is rejected and replaced by the deterministic result of approximately `0.45%`.

Periods must not mix quarter, year-to-date, fiscal-year, and TTM values. Units must be normalized before comparison. Negative presentation conventions are normalized by concept policy rather than by company-specific code.

## Financial Templates

The compiler first classifies a filer into one template:

- `standard_corporate`
- `bank`
- `insurance`
- `reit`
- `broker_asset_manager`
- `other_specialized`

Classification uses SEC industry metadata, filing concepts, and validated disclosures. An uncertain classification produces `unsupported_financial_template`; it does not silently use the standard template.

Templates declare required concepts, identities, Revenue Flow topology, valuation-compatible inputs, and optional company-specific KPI namespaces. Templates are industry-level configuration. No template may branch on ticker.

### Standard Corporate Revenue Flow

```text
product/business/geographic revenue streams
                  |
                  v
             total revenue
                  |
                  v
cost of revenue + R&D + sales/marketing + G&A + operating income
```

Both sides must reconcile before the artifact is `ready`. Undisclosed expense splits may use a clearly labeled analytical allocation only when the product requirement permits it; otherwise the artifact remains partial.

### Specialized Templates

Banks, insurers, REITs, and asset managers receive economically appropriate flows. For example, a bank flow centers on interest income, interest expense, net interest income, provisions, non-interest income, operating expenses, and net income rather than gross margin.

## Codex Responsibilities

Codex has two bounded roles.

### Candidate Extraction

Codex may propose facts found in filing tables or narrative disclosures that deterministic XBRL extraction did not resolve. Every proposal must include an exact filing source claim and period. The compiler decides whether it becomes validated.

### Business Interpretation

Codex receives the validated packet and coverage report. It explains:

- where money comes from;
- gross-margin and incremental economics;
- operating and capital intensity;
- cash conversion and balance-sheet capacity;
- structural, cyclical, one-time, and unconfirmed changes;
- moat, competition, investment thesis, and thesis-break conditions;
- concrete next-filing verification questions.

Codex cannot change validated facts, calculate readiness, or directly write Revenue Flow and valuation artifacts.

## Validation And Repair Loop

After initial compilation, the backend emits machine-readable issues:

```json
{
  "artifact": "revenue_flow",
  "field": "operating_income",
  "code": "missing_required_concept",
  "available_claim_ids": ["fact:revenue", "fact:cost_of_revenue"],
  "required_period": "2026-Q3"
}
```

If unresolved issues could be answered from the supplied filing, the backend performs at most one targeted Codex repair call. The repair prompt receives:

- filing identity and relevant original filing evidence;
- validated facts that must not be changed;
- exact missing or conflicting concepts;
- expected candidate-fact schema;
- validation errors from the first pass.

The repair call cannot regenerate the whole report. Its candidates pass through the same compiler. If the second compilation still fails, the affected artifact remains partial or invalid with explicit reasons.

## Artifact Status Model

The top-level filing interpretation no longer hides component failures behind one `ready` value. Each artifact has its own status:

- `ready`
- `partial`
- `missing`
- `conflicted`
- `invalid`
- `not_applicable`
- `unsupported_financial_template`

The quarterly research package exposes at least:

```json
{
  "facts": {"status": "ready"},
  "business_interpretation": {"status": "ready"},
  "revenue_flow": {"status": "partial"},
  "cash_conversion": {"status": "ready"},
  "valuation_inputs": {"status": "ready"},
  "coverage": {
    "missing": [],
    "conflicts": [],
    "repair_attempted": true
  }
}
```

An invalid Revenue Flow does not erase a valid business interpretation or valuation input packet. The UI explains the exact missing concepts and never calls Codex to repair them during rendering.

## Persistence And Versioning

Persist these immutable or versioned records:

- raw filing package;
- candidate fact registry;
- compiled fact packet;
- validation report;
- repair request and repair result;
- derived Revenue Flow and cash-conversion artifacts;
- Codex business interpretation;
- compiler, template, prompt, and model versions.

Recompiling the same accession with a new compiler creates a new artifact version and preserves the prior version for audit and replay.

## Existing Data Migration

All existing active-watchlist filings are recompiled in a backend migration job:

1. Reuse stored raw filings, XBRL facts, source claims, and Codex interpretations.
2. Build candidate facts and compile deterministic artifacts.
3. Invoke one targeted repair only when required evidence cannot otherwise be resolved.
4. Persist a new compiler-versioned package without deleting old records.
5. Switch the read model after the template's required core fact packet validates. Optional artifacts may remain partial and must expose their exact missing dependencies.

Migration never occurs during page reads. Removed watchlist tickers remain excluded from automatic migration and future scheduled updates unless explicitly selected.

## UI Behavior

The filing page displays artifact-level state:

- valid Revenue Flow when both sides reconcile;
- partial flow with exact missing fields when only one side is available;
- `not_applicable` with the selected specialized template when a standard flow is inappropriate;
- source links and derivations for every displayed number;
- repair-attempt status without exposing raw prompt output.

No stale Revenue Flow from an older accession may be shown beneath a newer filing interpretation.

## Testing

### Deterministic Tests

- Unit and period normalization.
- Revenue, gross-profit, operating-income, balance-sheet, and cash-flow identities.
- Percentage recalculation and rejection of factor-100 errors.
- Source authority and conflict handling.
- Artifact dependency isolation and statuses.
- One-repair-call maximum and no repair during reads.
- Compiler idempotency and versioned recompilation.

### Template Tests

- Standard corporate fixture.
- Bank fixture.
- Insurance fixture.
- REIT fixture.
- Unsupported-template behavior.

### Real Filing Acceptance

- MU: DRAM, NAND, and other revenue reconcile to total revenue; the other-product percentage is approximately 0.45%; Revenue Flow either fully reconciles or names the exact missing operating concepts.
- GOOGL: Search/YouTube/Cloud or disclosed business streams reconcile without ticker-specific rules.
- AAPL: product and services revenue use business breakdown rather than geography when disclosed.
- NVDA: validated market-platform or product disclosures, operating uses, and cash conversion remain visible.
- One bank, one insurer, and one REIT prove specialized-template selection.

The full regression suite and browser checks must verify that report reads never invoke Codex.

## Acceptance Criteria

1. No ticker-specific financial fact fallback exists in the new compiler path.
2. Codex numeric output cannot enter a ready artifact without compiler validation and provenance.
3. Artifact readiness is component-level and cannot be inferred from overall Codex success.
4. One targeted repair call is the maximum per filing compilation attempt.
5. Existing active-watchlist filings can be batch recompiled without redownloading or deleting history.
6. MU Revenue Flow failure is diagnosed or repaired by generic rules, including correction of percentage scale errors.
7. Standard and specialized financial templates are selected without ticker branching.
8. Frontend reads remain offline and render explicit partial/conflict/unsupported states.
