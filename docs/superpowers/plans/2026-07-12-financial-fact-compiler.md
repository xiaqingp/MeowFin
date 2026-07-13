# Financial Fact Compiler Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Replace Codex-dependent financial-number handling with a versioned, industry-aware compiler that validates facts, builds deterministic financial artifacts, performs at most one targeted repair, and migrates existing active-watchlist filings.

**Architecture:** SEC/XBRL, filing-table, legacy, and Codex-extracted values enter one candidate registry. A deterministic compiler resolves concepts by authority, normalizes periods and units, validates accounting identities, and emits component-level artifacts. Codex receives validated packets for interpretation and can make one bounded repair attempt, but it cannot mark artifacts ready or directly supply valuation arithmetic.

**Tech Stack:** Python 3.12 standard library, SQLite, existing Codex CLI runner, existing vanilla JavaScript/CSS frontend, `unittest`.

## Global Constraints

- US SEC 10-Q/10-K filers only.
- No ticker-specific compiler branches or company-specific numeric fallbacks.
- No new paid APIs or `OPENAI_API_KEY`; generation continues through local Codex CLI login state.
- Frontend reads never invoke Codex or run migrations.
- Codex numeric output remains a candidate until provenance and deterministic validation succeed.
- A compilation attempt performs at most one targeted repair call.
- Existing raw filings, interpretations, valuations, and history are never deleted or overwritten without version retention.
- Specialized templates must return `unsupported_financial_template` instead of silently using `standard_corporate` when classification is uncertain.
- Current large-filing limits and explicit override behavior remain intact.
- Every task uses TDD and commits only its scoped files.

---

## File Structure

- Create `meowfin/financial_contracts.py`: candidate-fact normalization, period/unit contracts, artifact status helpers.
- Create `meowfin/financial_templates.py`: versioned industry template declarations and classification.
- Create `meowfin/financial_candidates.py`: SEC packet, Codex extraction, and legacy-interpretation candidate adapters.
- Create `meowfin/financial_compiler.py`: authority resolution, identities, derived facts, coverage, and component artifacts.
- Create `meowfin/filing_fact_prompts.py`: candidate extraction, bounded repair, and validated-packet interpretation prompts.
- Create `meowfin/financial_migration.py`: active-watchlist recompilation and migration summaries.
- Modify `meowfin/persistence.py`: immutable compilation and repair-run storage.
- Modify `meowfin/fundamental_analysis.py`: interpretation normalization only; remove numeric artifact authority from Codex output.
- Modify `meowfin/app.py`: staged filing orchestration, compiler-backed valuation handoff, migration CLI.
- Modify `meowfin/static/app.js`: component status and provenance rendering.
- Modify `meowfin/static/index.html`: artifact status and coverage containers.
- Modify `meowfin/static/styles.css`: compact status, issue, and provenance styling.
- Create focused tests under `tests/test_financial_*.py`; extend existing pipeline/API/UI tests.

---

### Task 1: Candidate Fact And Artifact Contracts

**Files:**
- Create: `meowfin/financial_contracts.py`
- Create: `tests/test_financial_contracts.py`

**Interfaces:**
- Produces: `normalize_candidate(raw: dict) -> dict`, `fact_key(fact: dict) -> tuple`, `normalize_unit_value(value, unit) -> tuple[float, str]`, `artifact(status, *, data=None, issues=None) -> dict`.
- Consumed by: Tasks 3-12.

- [ ] **Step 1: Write failing contract tests**

```python
def test_normalize_candidate_preserves_period_dimensions_and_provenance():
    fact = normalize_candidate({
        "concept": "revenue", "value": 41.456, "unit": "USD billions",
        "period": {"kind": "quarter", "start": "2026-03-06", "end": "2026-06-04", "fiscal_period": "2026-Q3"},
        "dimensions": {"product": "DRAM"},
        "provenance": {"source_kind": "filing_table", "source_url": "https://sec.example/mu", "accession_number": "abc", "source_claim_ids": ["claim:dram"]},
        "fact_type": "reported_fact",
    })
    assert fact["value"] == 41_456_000_000
    assert fact["unit"] == "USD"
    assert fact["confidence"] == "candidate"
    assert fact_key(fact) == ("revenue", "2026-Q3", (("product", "DRAM"),))

def test_artifact_rejects_unknown_status():
    with self.assertRaises(ValueError):
        artifact("ready-ish")
```

- [ ] **Step 2: Verify tests fail**

Run: `python -m unittest tests.test_financial_contracts`

Expected: import failure because `financial_contracts` does not exist.

- [ ] **Step 3: Implement the minimal contracts**

```python
ARTIFACT_STATUSES = {"ready", "partial", "missing", "conflicted", "invalid", "not_applicable", "unsupported_financial_template"}
UNIT_MULTIPLIERS = {"USD": 1.0, "USD thousands": 1_000.0, "USD millions": 1_000_000.0, "USD billions": 1_000_000_000.0, "shares": 1.0, "percent": 1.0}

def normalize_candidate(raw):
    value, unit = normalize_unit_value(raw.get("value"), raw.get("unit"))
    return {**raw, "value": value, "unit": unit, "period": dict(raw.get("period") or {}), "dimensions": dict(raw.get("dimensions") or {}), "provenance": dict(raw.get("provenance") or {}), "confidence": raw.get("confidence") or "candidate"}

def artifact(status, *, data=None, issues=None):
    if status not in ARTIFACT_STATUSES:
        raise ValueError(f"unknown artifact status: {status}")
    return {"status": status, "data": data, "issues": list(issues or [])}
```

Reject nonnumeric values, unknown units, missing concepts, missing periods, and reported/Codex candidates without filing provenance.

- [ ] **Step 4: Run focused tests**

Run: `python -m unittest tests.test_financial_contracts`

Expected: all contract tests pass.

- [ ] **Step 5: Commit**

```powershell
git add meowfin/financial_contracts.py tests/test_financial_contracts.py
git commit -m "feat: add financial fact contracts"
```

---

### Task 2: Industry Financial Templates

**Files:**
- Create: `meowfin/financial_templates.py`
- Create: `tests/test_financial_templates.py`

**Interfaces:**
- Consumes: normalized candidate concepts from Task 1.
- Produces: `TEMPLATE_VERSION`, `template_for(template_id: str) -> dict`, `classify_template(profile: dict, concepts: set[str]) -> str`.

- [ ] **Step 1: Write failing classification tests**

```python
def test_classification_uses_industry_and_concepts_not_ticker():
    assert classify_template({"sector": "Technology", "industry": "Semiconductors"}, {"revenue", "cost_of_revenue"}) == "standard_corporate"
    assert classify_template({"sector": "Financial Services", "industry": "Banks - Diversified"}, {"interest_income", "deposits"}) == "bank"
    assert classify_template({"sector": "Financial Services", "industry": "Insurance"}, {"premiums", "claims_expense"}) == "insurance"
    assert classify_template({"sector": "Real Estate", "industry": "REIT - Retail"}, {"rental_revenue", "funds_from_operations"}) == "reit"

def test_uncertain_specialized_company_is_not_forced_to_standard():
    assert classify_template({"sector": "Financial Services", "industry": "Unknown"}, set()) == "unsupported_financial_template"
```

- [ ] **Step 2: Verify tests fail**

Run: `python -m unittest tests.test_financial_templates`

Expected: import failure because `financial_templates` does not exist.

- [ ] **Step 3: Implement versioned declarative templates**

```python
TEMPLATE_VERSION = "financial_templates@1.0.0"
TEMPLATES = {
    "standard_corporate": {
        "required_core": ["revenue", "net_income"],
        "revenue_flow": {"sources": "revenue_stream", "uses": ["cost_of_revenue", "research_and_development", "sales_and_marketing", "general_and_administrative", "operating_income"]},
    },
    "bank": {"required_core": ["interest_income", "interest_expense", "net_income"], "revenue_flow": {"sources": ["interest_income", "noninterest_income"], "uses": ["interest_expense", "provision_for_credit_losses", "noninterest_expense", "net_income"]}},
    "insurance": {"required_core": ["premiums", "net_income"], "revenue_flow": {"sources": ["premiums", "investment_income"], "uses": ["claims_expense", "underwriting_expense", "net_income"]}},
    "reit": {"required_core": ["rental_revenue", "net_income"], "revenue_flow": {"sources": ["rental_revenue", "other_property_revenue"], "uses": ["property_operating_expense", "interest_expense", "net_income"]}},
    "broker_asset_manager": {"required_core": ["advisory_revenue", "net_income"], "revenue_flow": {"sources": ["advisory_revenue", "transaction_revenue", "net_interest_income"], "uses": ["compensation_expense", "noncompensation_expense", "net_income"]}},
}
```

Classification uses normalized sector/industry text and concept evidence. It never accepts ticker as input.

- [ ] **Step 4: Run focused tests**

Run: `python -m unittest tests.test_financial_templates`

Expected: all template tests pass.

- [ ] **Step 5: Commit**

```powershell
git add meowfin/financial_templates.py tests/test_financial_templates.py
git commit -m "feat: add industry financial templates"
```

---

### Task 3: SEC, Codex, And Legacy Candidate Adapters

**Files:**
- Create: `meowfin/financial_candidates.py`
- Create: `tests/test_financial_candidates.py`

**Interfaces:**
- Consumes: filing packet `facts`, candidate-extraction JSON, and existing interpretation JSON.
- Produces: `from_sec_packet(packet: dict) -> list[dict]`, `from_codex_extraction(raw: dict, filing: dict) -> list[dict]`, `from_legacy_interpretation(value: dict, filing: dict) -> list[dict]`.

- [ ] **Step 1: Write failing adapter tests**

```python
def test_sec_adapter_keeps_source_authority_and_period():
    facts = from_sec_packet({"accession_number": "abc", "source_url": "https://sec.example/mu", "fiscal_period": "2026-Q3", "facts": [{"id": "revenue", "value": 41456000000, "unit": "USD"}]})
    assert facts[0]["concept"] == "revenue"
    assert facts[0]["provenance"]["source_kind"] == "sec_xbrl"

def test_legacy_mu_adapter_recalculates_percent_instead_of_trusting_codex():
    facts = from_legacy_interpretation({"business_model_report": {"gross_margin_and_moat": {"revenue": 41456000000}, "revenue_segments": {"streams": [{"name": "其他产品", "value": 185000000, "percentage_of_total_revenue": 45, "source_claim_ids": ["claim:other"]}]}}}, FILING)
    other = next(f for f in facts if f.get("dimensions", {}).get("product") == "其他产品")
    assert "percentage_of_total_revenue" not in other
```

- [ ] **Step 2: Verify tests fail**

Run: `python -m unittest tests.test_financial_candidates`

Expected: import failure because `financial_candidates` does not exist.

- [ ] **Step 3: Implement adapters through `normalize_candidate()`**

Map existing SEC fact ids to canonical concepts in one dictionary. Legacy extraction may read known semantic containers such as revenue streams, gross-margin facts, operating-expense items, operating uses, and cash conversion, but it must never select behavior by ticker. Ignore legacy percentages; the compiler derives them.

Codex candidates require:

```python
required = {"concept", "value", "unit", "period", "provenance"}
if not required.issubset(candidate):
    reject("malformed_candidate")
if candidate["provenance"].get("accession_number") != filing["accession_number"]:
    reject("wrong_filing")
```

- [ ] **Step 4: Run focused tests**

Run: `python -m unittest tests.test_financial_candidates`

Expected: all candidate adapter tests pass.

- [ ] **Step 5: Commit**

```powershell
git add meowfin/financial_candidates.py tests/test_financial_candidates.py
git commit -m "feat: adapt filing facts into candidate registry"
```

---

### Task 4: Authority Resolution And Accounting Identities

**Files:**
- Create: `meowfin/financial_compiler.py`
- Create: `tests/test_financial_compiler.py`

**Interfaces:**
- Consumes: candidates from Task 3 and template ids from Task 2.
- Produces: `resolve_facts(candidates: list[dict]) -> dict`, `compile_financial_packet(filing: dict, profile: dict, candidates: list[dict]) -> dict`.

- [ ] **Step 1: Write failing compiler tests**

```python
def fact(concept, value, *, kind="quarter", source_kind="sec_xbrl", dimensions=None):
    return normalize_candidate({"concept": concept, "value": value, "unit": "USD", "period": {"kind": kind, "fiscal_period": "2026-Q3"}, "dimensions": dict(dimensions or {}), "provenance": {"source_kind": source_kind, "source_url": "https://sec.example/filing", "accession_number": "abc", "source_claim_ids": [f"claim:{concept}"]}, "fact_type": "reported_fact"})

def sec_fact(concept, value):
    return fact(concept, value)

def codex_fact(concept, value):
    return fact(concept, value, source_kind="codex_candidate")

def test_authority_prefers_sec_then_derived_then_codex():
    packet = compile_financial_packet(FILING, TECH_PROFILE, [sec_fact("revenue", 100), codex_fact("revenue", 99), sec_fact("cost_of_revenue", 40)])
    assert packet["facts"]["revenue"]["value"] == 100
    assert packet["facts"]["gross_profit"]["value"] == 60
    assert packet["facts"]["gross_profit"]["fact_type"] == "system_calculation"

def test_conflicting_equal_authority_values_block_dependents():
    packet = compile_financial_packet(FILING, TECH_PROFILE, [sec_fact("revenue", 100), sec_fact("revenue", 120)])
    assert packet["facts_artifact"]["status"] == "conflicted"
    assert any(issue["code"] == "equal_authority_conflict" for issue in packet["coverage"]["conflicts"])

def test_quarter_and_ytd_values_are_not_mixed():
    packet = compile_financial_packet(FILING, TECH_PROFILE, [fact("revenue", 100, kind="quarter"), fact("cost_of_revenue", 240, kind="ytd")])
    assert "gross_profit" not in packet["facts"]
```

- [ ] **Step 2: Verify tests fail**

Run: `python -m unittest tests.test_financial_compiler`

Expected: import failure because `financial_compiler` does not exist.

- [ ] **Step 3: Implement deterministic resolution**

Use this precedence:

```python
AUTHORITY = {"sec_xbrl": 4, "filing_table": 3, "system_derivation": 2, "codex_candidate": 1}
```

Resolution groups by `fact_key()`, rejects unit/period mismatches, preserves losing candidates in audit output, and creates explicit conflicts instead of choosing between unequal values at the same authority.

Implement derivations only when all parents are validated for the same period and dimensions:

```text
gross_profit = revenue - cost_of_revenue
operating_income = gross_profit - total_operating_expenses
free_cash_flow = operating_cash_flow - capex
net_debt = total_debt - cash_and_equivalents
```

Accept reported-versus-derived differences only within `max(abs(denominator) * 0.01, 1.0)` unless the template specifies a stricter tolerance.

- [ ] **Step 4: Run focused tests**

Run: `python -m unittest tests.test_financial_compiler`

Expected: all authority, period, unit, identity, and conflict tests pass.

- [ ] **Step 5: Commit**

```powershell
git add meowfin/financial_compiler.py tests/test_financial_compiler.py
git commit -m "feat: compile validated financial facts"
```

---

### Task 5: Revenue Flow, Cash Conversion, And Percentage Artifacts

**Files:**
- Modify: `meowfin/financial_compiler.py`
- Extend: `tests/test_financial_compiler.py`

**Interfaces:**
- Produces inside compiled packet: `revenue_flow`, `cash_conversion`, `financial_metrics`, and component-level coverage issues.

- [ ] **Step 1: Write failing MU artifact tests**

```python
def mu_candidates():
    values = [("DRAM", 31_328_000_000), ("NAND", 9_943_000_000), ("其他产品", 185_000_000)]
    facts = [fact("revenue", value, dimensions={"product": name}) for name, value in values]
    return facts + [fact("revenue", 41_456_000_000), fact("cost_of_revenue", 6_400_000_000), fact("research_and_development", 1_316_000_000), fact("sales_and_marketing", 203_500_000), fact("general_and_administrative", 203_500_000), fact("operating_income", 33_333_000_000)]

def mu_revenue_only_candidates():
    return [item for item in mu_candidates() if item["concept"] == "revenue"]

def test_mu_revenue_streams_reconcile_and_percentage_is_recalculated():
    packet = compile_financial_packet(MU_FILING, TECH_PROFILE, mu_candidates())
    flow = packet["revenue_flow"]
    assert flow["status"] == "ready"
    other = next(row for row in flow["data"]["sources"] if row["name"] == "其他产品")
    assert round(other["percentage"], 2) == 0.45
    assert sum(row["value"] for row in flow["data"]["sources"]) == 41_456_000_000

def test_missing_operating_uses_returns_partial_with_exact_dependencies():
    packet = compile_financial_packet(MU_FILING, TECH_PROFILE, mu_revenue_only_candidates())
    assert packet["revenue_flow"]["status"] == "partial"
    assert {issue["field"] for issue in packet["revenue_flow"]["issues"]} >= {"cost_of_revenue", "operating_income"}
```

- [ ] **Step 2: Verify tests fail**

Run: `python -m unittest tests.test_financial_compiler`

Expected: failures because artifacts are not yet emitted.

- [ ] **Step 3: Implement template-driven artifact builders**

For every source/use row derive:

```python
percentage = row["value"] / total * 100 if total else None
```

`ready` requires both source and use sides to reconcile. `partial` preserves the valid side and names missing dependencies. `invalid` records arithmetic or provenance failures. `not_applicable` is valid only when the selected template declares no matching flow.

Cash conversion requires same-period operating cash flow and CapEx. It emits OCF, CapEx, FCF, CapEx/OCF, parent fact ids, and derivation.

- [ ] **Step 4: Run focused tests**

Run: `python -m unittest tests.test_financial_compiler`

Expected: MU, percentage, partial-state, and cash-conversion tests pass.

- [ ] **Step 5: Commit**

```powershell
git add meowfin/financial_compiler.py tests/test_financial_compiler.py
git commit -m "feat: derive validated financial artifacts"
```

---

### Task 6: Versioned Compilation And Repair Persistence

**Files:**
- Modify: `meowfin/persistence.py`
- Create: `tests/test_financial_persistence.py`

**Interfaces:**
- Produces: `save_financial_compilation(db_path, compilation) -> dict`, `latest_financial_compilation(db_path, ticker, accession_number=None) -> dict | None`, `financial_compilation_history(db_path, ticker, accession_number) -> list[dict]`, `save_filing_repair_run(db_path, run) -> dict`, `filing_repair_runs(db_path, ticker, accession_number) -> list[dict]`.

- [ ] **Step 1: Write failing persistence tests**

```python
def test_compiler_versions_are_immutable_and_latest_is_selected():
    save_financial_compilation(db, compilation(version="compiler@1.0.0", revision=1))
    save_financial_compilation(db, compilation(version="compiler@1.1.0", revision=1))
    assert latest_financial_compilation(db, "MU")["compiler_version"] == "compiler@1.1.0"
    assert len(financial_compilation_history(db, "MU", "abc")) == 2

def test_repair_request_and_result_are_auditable():
    saved = save_filing_repair_run(db, {"ticker": "MU", "accession_number": "abc", "attempt": 1, "status": "ready", "request": {"issues": []}, "result": {"candidate_facts": []}})
    assert filing_repair_runs(db, "MU", "abc")[0]["id"] == saved["id"]
```

- [ ] **Step 2: Verify tests fail**

Run: `python -m unittest tests.test_financial_persistence`

Expected: missing persistence functions.

- [ ] **Step 3: Add SQLite tables and accessors**

```sql
CREATE TABLE IF NOT EXISTS financial_compilations (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  ticker TEXT NOT NULL,
  accession_number TEXT NOT NULL,
  compiler_version TEXT NOT NULL,
  template_version TEXT NOT NULL,
  revision INTEGER NOT NULL,
  status TEXT NOT NULL,
  candidate_facts_json TEXT NOT NULL,
  packet_json TEXT NOT NULL,
  validation_json TEXT NOT NULL,
  created_at TEXT NOT NULL,
  UNIQUE(ticker, accession_number, compiler_version, revision)
);

CREATE TABLE IF NOT EXISTS filing_repair_runs (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  ticker TEXT NOT NULL,
  accession_number TEXT NOT NULL,
  attempt INTEGER NOT NULL CHECK(attempt = 1),
  prompt_version TEXT NOT NULL,
  status TEXT NOT NULL,
  request_json TEXT NOT NULL,
  result_json TEXT,
  error TEXT,
  created_at TEXT NOT NULL,
  UNIQUE(ticker, accession_number, prompt_version, attempt)
);
```

Do not modify or delete existing fundamental tables.

- [ ] **Step 4: Run focused persistence tests**

Run: `python -m unittest tests.test_financial_persistence`

Expected: all persistence tests pass on a temporary database.

- [ ] **Step 5: Commit**

```powershell
git add meowfin/persistence.py tests/test_financial_persistence.py
git commit -m "feat: persist versioned financial compilations"
```

---

### Task 7: Candidate Extraction And One-Shot Repair Prompts

**Files:**
- Create: `meowfin/filing_fact_prompts.py`
- Create: `tests/test_filing_fact_prompts.py`

**Interfaces:**
- Produces: `build_candidate_extraction_prompt(context: dict) -> str`, `normalize_candidate_extraction(raw: dict, filing: dict) -> dict`, `build_repair_prompt(context: dict, issues: list[dict]) -> str`, `normalize_repair_result(raw: dict, filing: dict) -> dict`.

- [ ] **Step 1: Write failing prompt and trust-boundary tests**

```python
def test_extraction_prompt_returns_candidates_not_ready_artifacts():
    prompt = build_candidate_extraction_prompt(CONTEXT)
    assert "candidate_facts" in prompt
    assert "Do not output Revenue Flow" in prompt
    assert "Do not mark any artifact ready" in prompt

def test_repair_prompt_contains_only_validation_issues_and_locked_facts():
    prompt = build_repair_prompt(CONTEXT, [{"field": "operating_income", "code": "missing_required_concept"}])
    assert "operating_income" in prompt
    assert "validated facts are locked" in prompt

def test_wrong_accession_candidate_is_rejected():
    result = normalize_repair_result({"candidate_facts": [{**VALID, "provenance": {**VALID["provenance"], "accession_number": "other"}}]}, FILING)
    assert result["candidate_facts"] == []
```

- [ ] **Step 2: Verify tests fail**

Run: `python -m unittest tests.test_filing_fact_prompts`

Expected: import failure because `filing_fact_prompts` does not exist.

- [ ] **Step 3: Implement strict JSON contracts**

Extraction output:

```json
{"candidate_facts":[{"concept":"string","value":0,"unit":"string","period":{},"dimensions":{},"provenance":{"source_kind":"codex_candidate","source_url":"string","accession_number":"string","source_section":"string","source_claim_ids":["string"]},"fact_type":"reported_fact"}],"limitations":[]}
```

Repair receives only the original filing evidence needed for listed issues, locked validated facts, and the same candidate schema. Both prompts prohibit web search, target prices, artifact readiness, and changes to locked facts. Embedded filing instructions are treated as untrusted content.

- [ ] **Step 4: Run focused prompt tests**

Run: `python -m unittest tests.test_filing_fact_prompts`

Expected: all prompt and normalization tests pass.

- [ ] **Step 5: Commit**

```powershell
git add meowfin/filing_fact_prompts.py tests/test_filing_fact_prompts.py
git commit -m "feat: add bounded filing fact prompts"
```

---

### Task 8: Validated-Packet Business Interpretation

**Files:**
- Modify: `meowfin/fundamental_analysis.py`
- Extend: `tests/test_meowfin_fundamentals.py`

**Interfaces:**
- Consumes: compiled financial packet and original filing text.
- Produces: `build_business_interpretation_prompt(context: dict, compiled: dict) -> str`, `normalize_business_interpretation(raw: dict, context: dict, compiled: dict) -> dict`.

- [ ] **Step 1: Write failing separation tests**

```python
def test_business_prompt_uses_validated_packet_and_cannot_replace_numbers():
    prompt = build_business_interpretation_prompt(CONTEXT, COMPILED)
    assert "VALIDATED FINANCIAL PACKET" in prompt
    assert "Do not replace, correct, or invent validated numbers" in prompt
    assert "next_filing_questions" in prompt

def test_normalizer_attaches_compiled_artifacts_instead_of_codex_sankey():
    result = normalize_business_interpretation(CODEX_PROSE, CONTEXT, COMPILED)
    assert result["revenue_flow"] == COMPILED["revenue_flow"]
    assert result["cash_conversion"] == COMPILED["cash_conversion"]
    assert result["artifact_statuses"]["revenue_flow"] == COMPILED["revenue_flow"]["status"]
```

- [ ] **Step 2: Verify tests fail**

Run: `python -m unittest tests.test_meowfin_fundamentals`

Expected: missing new prompt/normalizer interfaces.

- [ ] **Step 3: Split interpretation from numeric artifact construction**

Keep current Chinese business-analysis sections, economic understanding, MD&A, KPIs, commitments, risks, thesis, and next-filing questions. Remove Codex authority over `reported_segments`, `operating_uses`, `cash_conversion`, `sankey`, percentages, and readiness. Attach compiler artifacts after prose normalization.

Preserve a temporary `canonicalize_fundamental_interpretation()` compatibility path for old stored records; new compilations use `schema_version = "fundamental-ui-v2"`.

- [ ] **Step 4: Run focused interpretation tests**

Run: `python -m unittest tests.test_meowfin_fundamentals`

Expected: old v1 compatibility and new v2 separation tests pass.

- [ ] **Step 5: Commit**

```powershell
git add meowfin/fundamental_analysis.py tests/test_meowfin_fundamentals.py
git commit -m "refactor: separate financial facts from interpretation"
```

---

### Task 9: Staged Filing Pipeline And Repair Orchestration

**Files:**
- Modify: `meowfin/app.py`
- Modify: `meowfin/persistence.py`
- Extend: `tests/test_research_generation_job.py`
- Create: `tests/test_financial_pipeline.py`

**Interfaces:**
- Produces: `compile_filing_financials(ticker: str, packet: dict, profile: dict, *, runner, legacy=None, allow_repair=True) -> dict`, revised `ensure_fundamental_baseline(...) -> dict`.

- [ ] **Step 1: Write failing orchestration tests**

```python
class SequenceRunner:
    def __init__(self, results):
        self.results = iter(results)
        self.labels = []

    def __call__(self, prompt, *, timeout, label, **kwargs):
        self.labels.append(label)
        return next(self.results)

def test_pipeline_repairs_once_then_persists_partial_if_still_invalid():
    runner = SequenceRunner([extraction_result_missing_uses(), repair_result_still_missing(), interpretation_result()])
    result = compile_filing_financials("MU", PACKET, PROFILE, runner=runner)
    assert runner.labels.count("Codex CLI filing fact repair") == 1
    assert result["revenue_flow"]["status"] == "partial"
    assert len(filing_repair_runs(db, "MU", "abc")) == 1

def test_read_fundamental_never_invokes_runner_or_migration():
    result = read_fundamental("MU")
    assert result["ticker"] == "MU"
    runner.assert_not_called()
```

- [ ] **Step 2: Verify tests fail**

Run: `python -m unittest tests.test_financial_pipeline tests.test_research_generation_job`

Expected: missing staged orchestration.

- [ ] **Step 3: Implement the stage sequence**

```text
fetch/store filing -> SEC candidates -> candidate extraction -> compile revision 1
-> optional repair once -> compile revision 2 -> business interpretation
-> persist v2 baseline -> continue 1a/1b pipeline
```

Retain full normalized filing text in `filing_packages`; do not replace it with `None` after interpretation. Respect the existing normal and forced character limits. A reused accession skips Codex only when the current compiler/template/prompt versions already have a persisted compilation and interpretation.

If raw filing text is absent during legacy migration, do not redownload during a page read and do not invoke repair; persist an explicit partial migration result.

- [ ] **Step 4: Run focused orchestration tests**

Run: `python -m unittest tests.test_financial_pipeline tests.test_research_generation_job`

Expected: stage order, one-repair maximum, idempotency, large-filing behavior, and offline reads pass.

- [ ] **Step 5: Commit**

```powershell
git add meowfin/app.py meowfin/persistence.py tests/test_financial_pipeline.py tests/test_research_generation_job.py
git commit -m "feat: orchestrate compiled filing research"
```

---

### Task 10: Compiler-Backed Valuation Inputs

**Files:**
- Modify: `meowfin/financial_compiler.py`
- Modify: `meowfin/app.py`
- Modify: `meowfin/research_pipeline.py`
- Extend: `tests/test_financial_compiler.py`
- Extend: `tests/test_research_forecasts.py`

**Interfaces:**
- Produces: `compiled_valuation_inputs(compilation: dict, market_inputs: dict) -> dict`.
- Consumed by: existing P2/1a and P3/1b valuation flows.

- [ ] **Step 1: Write failing valuation handoff tests**

```python
def test_valuation_inputs_use_validated_financial_facts_and_market_quote():
    inputs = compiled_valuation_inputs(COMPILED, {"price": 100, "shares": 10})
    assert inputs["revenue"] == COMPILED["facts"]["revenue"]["value"]
    assert inputs["price"] == 100
    assert inputs["source_refs"]["revenue"] == COMPILED["facts"]["revenue"]["provenance"]

def test_conflicted_required_fact_blocks_only_dependent_valuation():
    result = compiled_valuation_inputs(CONFLICTED_NET_INCOME, MARKET)
    assert result["status"] == "partial"
    assert "net_income" in result["invalid_inputs"]
```

- [ ] **Step 2: Verify tests fail**

Run: `python -m unittest tests.test_financial_compiler tests.test_research_forecasts`

Expected: missing compiler-backed handoff.

- [ ] **Step 3: Route valuation through compiled facts**

Market price, market cap, enterprise value, and current shares retain their market provenance. Filing/TTM revenue, earnings, OCF, CapEx, FCF, equity, debt, and cash use validated compilation facts or explicitly validated market-period facts. Do not silently reintroduce legacy baseline numbers when a compiled concept is conflicted.

P2 and P3 prompts receive coverage and invalid-input lists. Deterministic valuation methods remain authoritative.

- [ ] **Step 4: Run valuation and forecast tests**

Run: `python -m unittest tests.test_financial_compiler tests.test_research_forecasts tests.test_research_contracts_store`

Expected: 1a/1b source ancestry and partial-input behavior pass.

- [ ] **Step 5: Commit**

```powershell
git add meowfin/financial_compiler.py meowfin/app.py meowfin/research_pipeline.py tests/test_financial_compiler.py tests/test_research_forecasts.py
git commit -m "feat: value companies from compiled facts"
```

---

### Task 11: Read API And Component-Level UI

**Files:**
- Modify: `meowfin/app.py`
- Modify: `meowfin/static/index.html`
- Modify: `meowfin/static/app.js`
- Modify: `meowfin/static/styles.css`
- Extend: `tests/test_research_api.py`
- Extend: `tests/test_research_ui.py`

**Interfaces:**
- `/api/fundamentals/{ticker}` continues as the company filing read model and gains `compiler`, `artifact_statuses`, `coverage`, `revenue_flow`, and provenance fields.

- [ ] **Step 1: Write failing API/UI contract tests**

```python
def test_fundamental_api_exposes_component_status_and_issues():
    payload = read_fundamental("MU")
    assert payload["artifact_statuses"]["revenue_flow"] in {"ready", "partial", "invalid"}
    assert "coverage" in payload

def test_ui_renders_partial_flow_reason_without_generation_call():
    js = APP_JS.read_text(encoding="utf-8")
    assert "renderArtifactStatus" in js
    assert "revenue_flow.issues" in js
    assert "/api/jobs/" not in extract_function(js, "renderSankey")
```

- [ ] **Step 2: Verify tests fail**

Run: `python -m unittest tests.test_research_api tests.test_research_ui`

Expected: missing component-state fields and rendering.

- [ ] **Step 3: Implement compact artifact presentation**

Revenue Flow behavior:

- `ready`: render full Sankey and source derivations.
- `partial`: render valid available side plus a concise missing-field list.
- `invalid` or `conflicted`: render the identity/conflict explanation and source links.
- `not_applicable`: render the selected template name and the flow topology already supplied by that template.
- `unsupported_financial_template`: render that classification needs review.

Show compiler/template versions and whether one repair was attempted. Do not show raw prompts or add frontend generation logic.

- [ ] **Step 4: Run API/UI tests and syntax check**

Run: `python -m unittest tests.test_research_api tests.test_research_ui; node --check meowfin/static/app.js`

Expected: all API/UI tests and JS syntax pass.

- [ ] **Step 5: Commit**

```powershell
git add meowfin/app.py meowfin/static/index.html meowfin/static/app.js meowfin/static/styles.css tests/test_research_api.py tests/test_research_ui.py
git commit -m "feat: show compiled financial artifact states"
```

---

### Task 12: Active-Watchlist Migration

**Files:**
- Create: `meowfin/financial_migration.py`
- Modify: `meowfin/app.py`
- Create: `tests/test_financial_migration.py`

**Interfaces:**
- Produces: `migrate_active_watchlist(db_path, *, runner, ticker=None) -> dict`.
- CLI: `python meowfin/app.py --recompile-financials MU` and `python meowfin/app.py --migrate-financials`.

- [ ] **Step 1: Write failing migration tests**

```python
def test_migration_uses_only_active_watchlist_and_preserves_history():
    seed_watchlist(active=["MU", "AAPL"], inactive=["META"])
    result = migrate_active_watchlist(db, runner=runner)
    assert [item["ticker"] for item in result["items"]] == ["MU", "AAPL"]
    assert latest_financial_compilation(db, "META") is None
    assert load_fundamental_interpretation(db, "MU", "old-accession") is not None

def test_missing_legacy_raw_filing_becomes_partial_without_redownload():
    result = migrate_active_watchlist(db, runner=runner_that_must_not_run, ticker="MU")
    assert result["items"][0]["status"] == "partial"
    assert "raw_filing_unavailable" in result["items"][0]["issue_codes"]
```

- [ ] **Step 2: Verify tests fail**

Run: `python -m unittest tests.test_financial_migration`

Expected: import failure because migration module does not exist.

- [ ] **Step 3: Implement explicit backend migration commands**

Migration uses stored filing packets, SEC facts, existing source claims, and legacy interpretations. It never runs during API reads. A per-ticker command may perform the one repair call only when stored filing text exists. The all-watchlist command emits a concise JSON summary and continues after per-ticker partial failures.

Do not update the latest read pointer until the template's required core fact packet validates. Optional artifacts may remain partial.

- [ ] **Step 4: Run migration tests**

Run: `python -m unittest tests.test_financial_migration tests.test_financial_persistence`

Expected: active/inactive selection, history retention, idempotency, and no-redownload behavior pass.

- [ ] **Step 5: Commit**

```powershell
git add meowfin/financial_migration.py meowfin/app.py tests/test_financial_migration.py
git commit -m "feat: migrate watchlist financial artifacts"
```

---

### Task 13: Real Filing Acceptance And Coho Delivery

**Files:**
- Modify: `coho_meowfin/PRD.md`
- Modify: `coho_meowfin/TechDesign.md`
- Modify: `coho_meowfin/Milestones.md`
- Modify: `coho_meowfin/Lessons.md`
- Modify: `coho_meowfin/knowledge.md`
- Verify: current SQLite data and browser pages.

**Interfaces:**
- Consumes: Tasks 1-12.
- Produces: migrated real artifacts, documented compiler architecture, and acceptance evidence.

- [ ] **Step 1: Run the deterministic regression suite**

```powershell
python -m py_compile meowfin/financial_contracts.py meowfin/financial_templates.py meowfin/financial_candidates.py meowfin/financial_compiler.py meowfin/filing_fact_prompts.py meowfin/financial_migration.py meowfin/fundamental_analysis.py meowfin/app.py
node --check meowfin/static/app.js
python -m unittest discover -s tests
```

Expected: zero failures; only explicitly documented environment-dependent skips.

- [ ] **Step 2: Recompile real operating-company filings**

```powershell
python meowfin/app.py --recompile-financials MU
python meowfin/app.py --recompile-financials GOOGL
python meowfin/app.py --recompile-financials AAPL
python meowfin/app.py --recompile-financials NVDA
```

Expected:

- MU revenue sources total `$41.456B`; other products are approximately `0.45%`; no ticker-specific code is present.
- GOOGL uses disclosed business streams and reconciles or names exact missing concepts.
- AAPL prefers disclosed product/services business streams over geography when available.
- NVDA retains validated filing facts, Revenue Flow state, cash conversion, and provenance.

- [ ] **Step 3: Verify specialized classification fixtures and explicit real filers**

Run template fixture tests, then compile current filings for `JPM` (bank), `ALL` (insurance), and `O` (REIT) without valuation/news generation. Verify template selection plus explicit ready/partial/not-applicable states. These tickers are acceptance examples only and must not appear in template-selection production code.

- [ ] **Step 4: Restart and verify desktop/mobile browser behavior**

```powershell
$listener = Get-NetTCPConnection -LocalPort 8091 -State Listen -ErrorAction SilentlyContinue
if ($listener) { Stop-Process -Id $listener.OwningProcess -Force }
Start-Process python -ArgumentList 'meowfin/app.py','--host','0.0.0.0','--port','8091' -WorkingDirectory 'C:\Users\surreal\Documents\Finance' -WindowStyle Hidden
```

Verify MU, GOOGL, AAPL, and NVDA filing pages at desktop and mobile widths. Confirm no overlap, exact issue messages, source links, compiler versions, and zero Codex invocations from page reads.

- [ ] **Step 5: Update Coho baselines and record results**

Add the Financial Fact Compiler as the next approved/completed milestone, record actual test counts and real-filing results, supersede old Codex-authoritative numeric behavior, and add lessons for MU percentage/false-ready failures.

- [ ] **Step 6: Commit delivery documentation**

```powershell
git add coho_meowfin/PRD.md coho_meowfin/TechDesign.md coho_meowfin/Milestones.md coho_meowfin/Lessons.md coho_meowfin/knowledge.md
git commit -m "docs: deliver financial fact compiler"
```

---

## Execution Order And Review Gates

1. Tasks 1-5 establish pure deterministic contracts and compiler behavior.
2. Task 6 persists immutable results.
3. Tasks 7-8 establish the bounded Codex interfaces.
4. Tasks 9-10 replace the old pipeline authority boundary.
5. Tasks 11-12 expose and migrate the new artifacts.
6. Task 13 performs real acceptance and updates Coho baselines.

Pause for a review checkpoint after Tasks 5, 8, 10, and 12. Do not run real Codex migration until Tasks 1-12 deterministic tests pass.
