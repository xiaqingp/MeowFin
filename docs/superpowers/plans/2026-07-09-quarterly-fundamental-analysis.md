# Quarterly Fundamental Analysis Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Turn each new 10-Q/10-K into a persistent, source-linked business-economics baseline that drives non-hardcoded valuation assumptions and the approved four-view MeowFin company page.

**Architecture:** Add a small SEC filing module for accession-aware filing packages and a fundamental-analysis module for structured facts, historical context, Sankey reconciliation, Codex interpretation, and valuation-assumption validation. Persist filing packages and interpretations in SQLite, reuse the latest baseline in the existing report pipeline, and keep all LLM work behind backend generation jobs. Reorganize the existing static frontend without adding a framework.

**Tech Stack:** Python 3 standard library, SQLite, SEC submissions/companyfacts/filing HTML, local Codex CLI, `unittest`, static HTML/CSS/JavaScript.

## Global Constraints

- Q1-Q3 are triggered by a new 10-Q; Q4/annual is triggered by a new 10-K.
- SEC accession number plus fiscal period is the idempotency key.
- Official IR transcript/prepared remarks/presentation is optional evidence and never blocks generation.
- No paid provider, unlicensed transcript scraping, technical analysis, position sizing, or personalized allocation advice.
- The frontend only reads persisted data and refreshes quote fields; it never invokes Codex CLI.
- The default historical context is eight quarters plus three annual interpretations.
- All important facts retain period, unit, source URL, and source section or tag.
- No fixed growth rates, multiples, scenario probabilities, maintenance-capex ratios, or universal buy-zone discounts remain in valuation production paths.
- Missing or unvalidated assumptions produce `data_insufficient`; they do not fall back to invented defaults.
- Use existing `generation.run_codex_json_prompt()` and DB-first persistence patterns.

---

## Planned File Structure

| File | Responsibility |
| --- | --- |
| `meowfin/sec_filings.py` | SEC submissions lookup, supported filing selection, filing URL construction, HTML-to-text extraction, accession-scoped XBRL fact selection |
| `meowfin/fundamental_analysis.py` | Filing packet normalization, history context, prompt/schema, Codex result normalization, commitment review, Sankey reconciliation, valuation assumption contract |
| `meowfin/persistence.py` | Filing package, interpretation history, and latest fundamental baseline storage |
| `meowfin/valuation_engine.py` | Explicit-assumption valuation models, model applicability, fundamental vetoes, and price zones |
| `meowfin/app.py` | Network/cache adapters, `ensure_fundamental_baseline()`, report-pipeline integration, CLI and API service wiring |
| `meowfin/api_endpoints.py` | Read-only fundamental latest/history/detail endpoints |
| `meowfin/static/index.html` | Approved Overview/Filing Interpretation/Valuation/Evidence structure |
| `meowfin/static/app.js` | Four-view state, offline fundamental reads, history selection, Sankey rendering |
| `meowfin/static/styles.css` | Light-mode responsive view navigation and report visualization |
| `tests/test_meowfin_fundamentals.py` | Focused M15 backend tests |
| `tests/test_meowfin_milestones.py` | Existing product-level regression and frontend contract checks |
| `meowfin/README.md` | Filing refresh behavior, commands, and limitations |

---

### Task 1: Persist Filing Packages And Fundamental History

**Files:**
- Modify: `meowfin/persistence.py`
- Create: `tests/test_meowfin_fundamentals.py`

**Interfaces:**
- Produces: `save_filing_packet(db_path: Path, packet: dict) -> dict`
- Produces: `load_filing_packet(db_path: Path, ticker: str, accession_number: str) -> dict | None`
- Produces: `save_fundamental_interpretation(db_path: Path, interpretation: dict) -> dict`
- Produces: `load_latest_fundamental_baseline(db_path: Path, ticker: str) -> dict | None`
- Produces: `load_fundamental_history(db_path: Path, ticker: str, limit: int = 12) -> list[dict]`

- [ ] **Step 1: Create the focused test module and write failing SQLite round-trip and idempotency tests**

```python
import tempfile
import unittest
from pathlib import Path
from unittest import mock

class FundamentalPersistenceTests(unittest.TestCase):
    def test_filing_and_interpretation_are_idempotent_by_accession(self):
        import persistence

        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            db = Path(tmp) / "meowfin.db"
            packet = {
                "ticker": "GOOGL",
                "accession_number": "0001652044-26-000043",
                "form": "10-Q",
                "fiscal_period": "2026-Q1",
                "period_end": "2026-03-31",
                "filed_at": "2026-04-29",
                "status": "facts_ready",
                "facts": [{"name": "Revenue", "value": 100, "unit": "USD"}],
                "limitations": [],
            }
            persistence.save_filing_packet(db, packet)
            persistence.save_filing_packet(db, {**packet, "status": "interpreted"})
            loaded = persistence.load_filing_packet(db, "GOOGL", packet["accession_number"])
            self.assertEqual(loaded["status"], "interpreted")

            interpretation = {
                **packet,
                "fundamental_conclusion": "基本面强化。",
                "valuation_assumptions": {"status": "ready"},
                "management_commitments": [],
            }
            persistence.save_fundamental_interpretation(db, interpretation)
            persistence.save_fundamental_interpretation(db, interpretation)
            self.assertEqual(len(persistence.load_fundamental_history(db, "GOOGL")), 1)
            self.assertEqual(
                persistence.load_latest_fundamental_baseline(db, "GOOGL")["accession_number"],
                packet["accession_number"],
            )
```

- [ ] **Step 2: Run the focused test and confirm the missing-table/helper failure**

Run: `python -m unittest tests.test_meowfin_fundamentals.FundamentalPersistenceTests -v`

Expected: FAIL because the new persistence functions do not exist.

- [ ] **Step 3: Add the three minimal SQLite tables**

Add to `init_db()`:

```python
conn.execute("""
    CREATE TABLE IF NOT EXISTS filing_packages (
        ticker TEXT NOT NULL,
        accession_number TEXT NOT NULL,
        form TEXT NOT NULL,
        fiscal_period TEXT NOT NULL,
        period_end TEXT,
        filed_at TEXT NOT NULL,
        status TEXT NOT NULL,
        packet_json TEXT NOT NULL,
        updated_at TEXT NOT NULL,
        PRIMARY KEY (ticker, accession_number)
    )
""")
conn.execute("""
    CREATE TABLE IF NOT EXISTS fundamental_interpretations (
        ticker TEXT NOT NULL,
        accession_number TEXT NOT NULL,
        fiscal_period TEXT NOT NULL,
        filed_at TEXT NOT NULL,
        interpretation_json TEXT NOT NULL,
        generated_at TEXT NOT NULL,
        PRIMARY KEY (ticker, accession_number)
    )
""")
conn.execute("""
    CREATE TABLE IF NOT EXISTS latest_fundamental_baselines (
        ticker TEXT PRIMARY KEY,
        accession_number TEXT NOT NULL,
        baseline_json TEXT NOT NULL,
        updated_at TEXT NOT NULL
    )
""")
```

Implement upserts using the existing `json.dumps(..., ensure_ascii=False)` and `json_loads()` helpers. `load_fundamental_history()` must order by `filed_at DESC, generated_at DESC` and apply the SQL `LIMIT` argument.

- [ ] **Step 4: Run persistence tests and the existing persistence regression**

Run: `python -m unittest tests.test_meowfin_fundamentals.FundamentalPersistenceTests tests.test_meowfin_milestones.MeowFinPersistenceModuleTests -v`

Expected: PASS.

- [ ] **Step 5: Commit**

```powershell
git add meowfin/persistence.py tests/test_meowfin_fundamentals.py
git commit -m "Persist quarterly fundamental baselines"
```

---

### Task 2: Detect And Fetch The Correct SEC Filing

**Files:**
- Create: `meowfin/sec_filings.py`
- Modify: `tests/test_meowfin_fundamentals.py`
- Modify: `meowfin/app.py`

**Interfaces:**
- Consumes: existing `cik_for_ticker()`, SEC JSON cache, and SEC User-Agent policy.
- Produces: `select_latest_supported_filing(submissions: dict) -> dict | None`
- Produces: `filing_document_url(cik: str, accession_number: str, primary_document: str) -> str`
- Produces: `html_to_filing_text(html: str) -> str`
- Produces: `extract_filing_sections(text: str, form: str) -> list[dict]`
- Produces: `accession_facts(companyfacts: dict, accession_number: str) -> list[dict]`
- Produces: `fetch_filing_package(ticker: str, cik: str, *, fetch_json, fetch_text) -> dict | None`

- [ ] **Step 1: Write failing filing-selection tests**

```python
class SecFilingTests(unittest.TestCase):
    def test_latest_supported_filing_selects_10k_and_ignores_8k(self):
        import sec_filings

        submissions = {"filings": {"recent": {
            "form": ["8-K", "10-K", "10-Q"],
            "accessionNumber": ["a", "b", "c"],
            "filingDate": ["2026-02-01", "2026-01-30", "2025-10-30"],
            "reportDate": ["2026-02-01", "2025-12-31", "2025-09-30"],
            "primaryDocument": ["a.htm", "b.htm", "c.htm"],
        }}}
        filing = sec_filings.select_latest_supported_filing(submissions)
        self.assertEqual(filing["form"], "10-K")
        self.assertEqual(filing["period_end"], "2025-12-31")

    def test_fiscal_period_uses_accession_fp_not_calendar_month(self):
        import sec_filings

        rows = [{"accn": "wanted", "fy": 2026, "fp": "Q2", "form": "10-Q", "end": "2025-12-27"}]
        self.assertEqual(sec_filings.fiscal_period_for_filing("10-Q", "2025-12-27", rows), "2026-Q2")

    def test_accession_facts_keep_provenance(self):
        import sec_filings

        facts = {"facts": {"us-gaap": {"Revenues": {"units": {"USD": [
            {"accn": "wanted", "form": "10-Q", "end": "2026-03-31", "val": 10},
            {"accn": "other", "form": "10-K", "end": "2025-12-31", "val": 30},
        ]}}}}}
        rows = sec_filings.accession_facts(facts, "wanted")
        self.assertEqual(rows[0]["name"], "Revenues")
        self.assertEqual(rows[0]["unit"], "USD")
        self.assertEqual(rows[0]["source_tag"], "us-gaap:Revenues")
```

- [ ] **Step 2: Run tests and confirm module import failure**

Run: `python -m unittest tests.test_meowfin_fundamentals.SecFilingTests -v`

Expected: FAIL with `ModuleNotFoundError: sec_filings`.

- [ ] **Step 3: Implement supported filing selection and URL construction**

```python
SUPPORTED_FORMS = {"10-Q", "10-K"}

def fiscal_period_for_filing(form: str, report_date: str, accession_rows: list[dict]) -> str:
    if form == "10-K":
        fy = next((row.get("fy") for row in accession_rows if row.get("fy")), None)
        return f"{fy or report_date[:4]}-FY"
    row = next((row for row in accession_rows if row.get("fp") in {"Q1", "Q2", "Q3"}), None)
    return f"{row['fy']}-{row['fp']}" if row and row.get("fy") else report_date

def filing_document_url(cik: str, accession_number: str, primary_document: str) -> str:
    accession = accession_number.replace("-", "")
    return f"https://www.sec.gov/Archives/edgar/data/{int(cik)}/{accession}/{primary_document}"
```

`select_latest_supported_filing()` must zip equal-length `recent` arrays, keep only 10-Q/10-K, sort by `(filingDate, accessionNumber)` descending, and return normalized metadata including `form`, `accession_number`, `filed_at`, `period_end`, and `primary_document`. `fetch_filing_package()` assigns `fiscal_period` only after matching the accession to companyfacts `fp/fy`; it must never infer a fiscal quarter from calendar month.

- [ ] **Step 4: Implement filing package fetch with injected network functions**

`fetch_filing_package()` must request:

```text
https://data.sec.gov/submissions/CIK{cik}.json
https://data.sec.gov/api/xbrl/companyfacts/CIK{cik}.json
https://www.sec.gov/Archives/edgar/data/{cik_without_leading_zeroes}/{accession_without_dashes}/{primary_document}
```

Use `html.parser.HTMLParser` to remove scripts/styles and preserve headings, table cells, and paragraphs as newline-delimited text. Return no more than 350,000 normalized characters and record `filing_text_truncated: true` when truncated. Raw filing HTML remains in the existing file-backed SEC cache; business metadata/facts go to SQLite.

`extract_filing_sections()` must retain section labels and bounded text for:

- 10-Q: Financial Statements/Notes, MD&A, Segment Information, and Risk Factors;
- 10-K: Business, Risk Factors, MD&A, Financial Statements/Notes, and Segment Information.

The combined Codex filing excerpt budget is 120,000 characters. Prefer Segment Information and MD&A when trimming, record omitted sections in limitations, and never send the unbounded filing document to Codex.

- [ ] **Step 5: Wire SEC text caching in `app.py` without changing report behavior**

Add `sec_cache_text(name: str, url: str, ttl: int = SEC_TTL_SECONDS) -> str` beside `sec_cache_json()` and a wrapper:

```python
def latest_filing_package(ticker: str) -> dict | None:
    cik = cik_for_ticker(ticker)
    if not cik:
        return None
    return sec_filings.fetch_filing_package(
        ticker.upper(),
        cik,
        fetch_json=lambda url: sec_cache_json(sec_filings.cache_name(url), url),
        fetch_text=lambda url: sec_cache_text(sec_filings.cache_name(url), url),
    )
```

- [ ] **Step 6: Run focused tests and Python syntax check**

Run: `python -m unittest tests.test_meowfin_fundamentals.SecFilingTests -v`

Run: `python -m py_compile meowfin\sec_filings.py meowfin\app.py`

Expected: PASS.

- [ ] **Step 7: Commit**

```powershell
git add meowfin/sec_filings.py meowfin/app.py tests/test_meowfin_fundamentals.py
git commit -m "Fetch accession-aware SEC filings"
```

---

### Task 3: Build Structured Filing Facts, History, And Sankey Data

**Files:**
- Create: `meowfin/fundamental_analysis.py`
- Modify: `tests/test_meowfin_fundamentals.py`

**Interfaces:**
- Consumes: normalized filing package and persisted interpretation history.
- Produces: `standard_facts(packet: dict) -> list[dict]`
- Produces: `derive_fourth_quarter_fact(annual: dict | None, nine_month_ytd: dict | None) -> dict | None`
- Produces: `build_history_context(history: list[dict]) -> dict`
- Produces: `reconcile_sankey(segments: list[dict], uses: list[dict], *, total_revenue: float, tolerance: float = 0.01) -> dict`
- Produces: `build_fundamental_context(packet: dict, history: list[dict], profile: dict, optional_ir: list[dict]) -> dict`

- [ ] **Step 1: Write failing fact, history-window, and Sankey tests**

```python
class FundamentalFactTests(unittest.TestCase):
    def test_history_window_is_eight_quarters_and_three_annuals(self):
        import fundamental_analysis

        history = [
            {"form": "10-Q", "filed_at": f"2025-{month:02d}-01", "accession_number": f"q{month}"}
            for month in range(1, 11)
        ] + [
            {"form": "10-K", "filed_at": f"{year}-12-31", "accession_number": f"k{year}"}
            for year in range(2021, 2026)
        ]
        context = fundamental_analysis.build_history_context(history)
        self.assertEqual(len(context["quarters"]), 8)
        self.assertEqual(len(context["annuals"]), 3)

    def test_sankey_reconciles_or_returns_insufficient_data(self):
        import fundamental_analysis

        ok = fundamental_analysis.reconcile_sankey(
            [{"name": "Ads", "value": 60}, {"name": "Cloud", "value": 40}],
            [{"name": "Cost of revenue", "value": 40}, {"name": "R&D", "value": 20}, {"name": "Operating income", "value": 40}],
            total_revenue=100,
        )
        self.assertEqual(ok["status"], "ready")
        self.assertEqual(sum(flow["value"] for flow in ok["flows"] if flow["target"] == "Total revenue"), 100)

        bad = fundamental_analysis.reconcile_sankey(
            [{"name": "Ads", "value": 50}],
            [{"name": "Operating income", "value": 40}],
            total_revenue=100,
        )
        self.assertEqual(bad["status"], "data_insufficient")
        self.assertTrue(bad["limitations"])

    def test_10k_derives_q4_only_from_annual_minus_comparable_nine_month_ytd(self):
        import fundamental_analysis

        q4 = fundamental_analysis.derive_fourth_quarter_fact(
            {"value": 100, "period_start": "2025-01-01", "period_end": "2025-12-31", "source_claim_id": "fy"},
            {"value": 72, "period_start": "2025-01-01", "period_end": "2025-09-30", "source_claim_id": "q3"},
        )
        self.assertEqual(q4["value"], 28)
        self.assertEqual(q4["fact_type"], "system_calculation")
        self.assertEqual(q4["source_claim_ids"], ["fy", "q3"])
```

- [ ] **Step 2: Run tests and confirm module import failure**

Run: `python -m unittest tests.test_meowfin_fundamentals.FundamentalFactTests -v`

Expected: FAIL with `ModuleNotFoundError: fundamental_analysis`.

- [ ] **Step 3: Implement normalized fact selection**

Map accession-scoped XBRL tags into canonical fact IDs with tag fallbacks:

```python
FACT_TAGS = {
    "revenue": ("Revenues", "RevenueFromContractWithCustomerExcludingAssessedTax", "SalesRevenueNet"),
    "cost_of_revenue": ("CostOfRevenue", "CostOfGoodsAndServicesSold"),
    "gross_profit": ("GrossProfit",),
    "research_and_development": ("ResearchAndDevelopmentExpense",),
    "sales_and_marketing": ("SellingAndMarketingExpense",),
    "general_and_administrative": ("GeneralAndAdministrativeExpense",),
    "operating_income": ("OperatingIncomeLoss",),
    "net_income": ("NetIncomeLoss",),
    "operating_cash_flow": ("NetCashProvidedByUsedInOperatingActivities",),
    "capex": ("PaymentsToAcquirePropertyPlantAndEquipment",),
    "stock_compensation": ("ShareBasedCompensation", "AllocatedShareBasedCompensationExpense"),
}
```

Prefer exact accession, requested period end, matching form, and USD/unit-appropriate facts. Keep `source_tag`, `source_url`, `period_start`, `period_end`, `filed_at`, `form`, and `derivation`. Do not silently combine YTD and single-quarter values.

For a 10-K, keep annual facts as the baseline and derive a Q4-only flow value only when the same metric has a comparable nine-month YTD fact for the same fiscal year and unit. Label every derived Q4 value `system_calculation: FY - Q3 YTD`; otherwise leave Q4 unavailable.

- [ ] **Step 4: Implement history and Sankey reconciliation**

`reconcile_sankey()` must:

1. reject negative or missing flows;
2. require segment sum and operating-use sum to be within `max(abs(total_revenue) * tolerance, 1.0)`;
3. add explicit `Other / Eliminations` only when the supplied facts contain that value;
4. emit source-target-value-unit-period records;
5. keep OCF, CapEx, and FCF in `cash_conversion`, never as continuation from operating income.

- [ ] **Step 5: Run focused tests**

Run: `python -m unittest tests.test_meowfin_fundamentals.FundamentalFactTests -v`

Expected: PASS.

- [ ] **Step 6: Commit**

```powershell
git add meowfin/fundamental_analysis.py tests/test_meowfin_fundamentals.py
git commit -m "Build quarterly filing fact context"
```

---

### Task 4: Generate And Validate The Quarterly Fundamental Interpretation

**Files:**
- Modify: `meowfin/fundamental_analysis.py`
- Modify: `meowfin/app.py`
- Modify: `tests/test_meowfin_fundamentals.py`

**Interfaces:**
- Consumes: `build_fundamental_context(...)` and `generation.run_codex_json_prompt(...)`.
- Produces: `build_fundamental_prompt(context: dict) -> str`
- Produces: `normalize_fundamental_interpretation(raw: dict, context: dict) -> dict`
- Produces: `generate_fundamental_interpretation(context: dict, runner) -> dict`
- Produces: `official_ir_materials(source_bundle: dict) -> list[dict]`
- Produces: `ensure_fundamental_baseline(ticker: str, *, force: bool = False, runner=run_codex_json_prompt) -> dict`

- [ ] **Step 1: Write failing prompt, normalization, and idempotency tests**

```python
class FundamentalInterpretationTests(unittest.TestCase):
    def test_prompt_requires_business_causality_history_and_fact_types(self):
        import fundamental_analysis

        prompt = fundamental_analysis.build_fundamental_prompt({
            "filing": {"form": "10-Q", "accession_number": "abc", "fiscal_period": "2026-Q1"},
            "facts": [], "history": {}, "profile": {}, "optional_ir": [],
        })
        self.assertIn("钱从哪里来", prompt)
        self.assertIn("结构性、周期性、一次性、未确认", prompt)
        self.assertIn("reported_fact|system_calculation|analytical_inference", prompt)
        self.assertIn("management_commitments", prompt)
        self.assertNotIn("K线", prompt)

    def test_normalizer_rejects_unproven_numeric_assumptions(self):
        import fundamental_analysis

        result = fundamental_analysis.normalize_fundamental_interpretation(
            {"valuation_assumptions": {"dcf": {"base": {"stage1_growth": 0.20}}}},
            {"facts": [], "filing": {"ticker": "GOOGL", "accession_number": "abc"}},
        )
        self.assertEqual(result["valuation_assumptions"]["status"], "data_insufficient")
        self.assertTrue(result["limitations"])
```

- [ ] **Step 2: Run tests and confirm failure**

Run: `python -m unittest tests.test_meowfin_fundamentals.FundamentalInterpretationTests -v`

Expected: FAIL because prompt and normalization functions are missing.

- [ ] **Step 3: Define the strict Codex JSON contract**

The prompt must request these top-level keys:

```json
{
  "fundamental_conclusion": {"status": "strengthened|unchanged|weakened|data_insufficient", "one_sentence": "中文", "why": ["中文"]},
  "business_economics": {"money_sources": [], "cost_to_sustain": [], "future_engines": [], "causal_model": []},
  "reported_segments": [],
  "operating_uses": [],
  "company_specific_kpis": [],
  "change_classifications": [],
  "management_commitments": [],
  "moat_and_competition": {},
  "risks_and_verification": {},
  "valuation_assumptions": {"status": "ready|data_insufficient", "models": {}, "required_margin_of_safety": null},
  "source_claims": []
}
```

Every numeric valuation assumption must contain `value`, `unit`, `reason`, `source_claim_ids`, `confidence`, and `as_of`. Model inputs without at least one valid source claim are removed by normalization.

- [ ] **Step 4: Implement source-claim and enum validation**

Normalization must:

- retain only claims whose source URL and filing accession occur in context;
- label facts as `reported_fact`, `system_calculation`, or `analytical_inference`;
- restrict change classification to `structural`, `cyclical`, `one_time`, `unconfirmed`;
- restrict commitment outcome to `delivered`, `partially_delivered`, `missed`, `not_yet_testable`;
- downgrade unsupported numeric model inputs to `data_insufficient`;
- preserve Chinese explanations and explicit limitations;
- attach `ticker`, `accession_number`, `form`, `fiscal_period`, and `generated_at` from trusted context, not model output.
- run `reconcile_sankey()` on model-extracted `reported_segments` and `operating_uses`; only persist Sankey bands when they reconcile to accession-scoped total revenue and every flow cites the filing source.
- copy the validated claim subset referenced by valuation inputs into `valuation_assumptions["source_claims"]` so the valuation engine can validate assumptions without trusting unrelated model output.

- [ ] **Step 5: Implement idempotent baseline generation in `app.py`**

```python
def ensure_fundamental_baseline(ticker: str, *, force: bool = False, runner=run_codex_json_prompt) -> dict:
    packet = latest_filing_package(ticker)
    if not packet:
        return {"ticker": ticker.upper(), "status": "data_insufficient", "limitations": ["No supported 10-Q/10-K filing found."]}
    existing = persistence.load_latest_fundamental_baseline(DB_PATH, ticker)
    if existing and existing.get("accession_number") == packet["accession_number"] and not force:
        return existing
    history = persistence.load_fundamental_history(DB_PATH, ticker, limit=16)
    profile = company_profile(ticker)
    source_bundle = news_items(ticker, profile=profile, force_refresh=False)
    optional_ir = fundamental_analysis.official_ir_materials(source_bundle)
    context = fundamental_analysis.build_fundamental_context(packet, history, profile, optional_ir)
    result = fundamental_analysis.generate_fundamental_interpretation(context, runner)
    if result.get("status") == "ready":
        persistence.save_filing_packet(DB_PATH, {**packet, "status": "interpreted"})
        persistence.save_fundamental_interpretation(DB_PATH, result)
    return result
```

Do not mark the accession interpreted when Codex fails, JSON validation fails, or required facts do not reconcile.

`official_ir_materials()` may include only body-read company IR transcript, prepared-remarks, or investor-presentation items with an official company domain and a publication date relevant to the filing. Missing materials add a limitation but do not change status to failed. Third-party transcript sources are excluded from this baseline context.

- [ ] **Step 6: Run focused tests and Codex helper regressions**

Run: `python -m unittest tests.test_meowfin_fundamentals.FundamentalInterpretationTests tests.test_meowfin_milestones.MeowFinGenerationModuleTests -v`

Expected: PASS.

- [ ] **Step 7: Commit**

```powershell
git add meowfin/fundamental_analysis.py meowfin/app.py tests/test_meowfin_fundamentals.py
git commit -m "Generate quarterly fundamental interpretations"
```

---

### Task 5: Replace Hardcoded Valuation Assumptions With The Fundamental Contract

**Files:**
- Modify: `meowfin/valuation_engine.py`
- Modify: `tests/test_meowfin_fundamentals.py`
- Modify: `tests/test_meowfin_milestones.py`

**Interfaces:**
- Consumes: `fundamental_baseline["valuation_assumptions"]`.
- Produces: `valuation(quote: dict, fin: dict, assumptions: dict | None = None) -> dict`
- Produces: `validate_assumptions(assumptions: dict | None) -> dict`
- Produces: `derive_price_zones(price: float | None, fair: list[float] | None, required_margin_of_safety: dict | None) -> tuple[list[dict], str, str, str]`

- [ ] **Step 1: Write failing no-hardcoded-default and explicit-assumption tests**

```python
class FundamentalValuationTests(unittest.TestCase):
    def test_valuation_without_fundamental_assumptions_is_insufficient(self):
        import valuation_engine

        result = valuation_engine.valuation(
            {"price": 100, "market_stats": {}},
            {"values": {"free_cash_flow": {"val": 1000}, "shares": {"val": 10}}},
            assumptions=None,
        )
        self.assertEqual(result["value_status"], "data_insufficient")
        self.assertFalse(result["valuation_models"])

    def test_models_use_explicit_sourced_assumptions(self):
        import valuation_engine

        assumptions = {
            "status": "ready",
            "required_margin_of_safety": {"ideal_discount": 0.25, "acceptable_discount": 0.12, "source_claim_ids": ["c1"]},
            "models": {
                "multistage_dcf": {"applicable": True, "scenarios": {
                    "bear": {"base_cash_flow": 700, "stage1_growth": 0.02, "stage2_growth": 0.01, "terminal_growth": 0.01, "discount_rate": 0.11, "probability": 0.25},
                    "base": {"base_cash_flow": 1000, "stage1_growth": 0.07, "stage2_growth": 0.03, "terminal_growth": 0.02, "discount_rate": 0.09, "probability": 0.50},
                    "bull": {"base_cash_flow": 1100, "stage1_growth": 0.10, "stage2_growth": 0.04, "terminal_growth": 0.025, "discount_rate": 0.085, "probability": 0.25}
                }, "source_claim_ids": ["c1"]}
            },
            "source_claims": [{"id": "c1"}],
        }
        result = valuation_engine.valuation(
            {"price": 100, "market_stats": {}},
            {"values": {"free_cash_flow": {"val": 1000}, "shares": {"val": 10}}},
            assumptions=assumptions,
        )
        dcf = next(model for model in result["valuation_models"] if model["id"] == "multistage_dcf")
        self.assertEqual(dcf["calculation"]["inputs"]["scenario_dcf"]["base"]["assumptions"]["stage1_growth"], 0.07)
        self.assertEqual(result["assumption_source"], "quarterly_fundamental_baseline")
```

- [ ] **Step 2: Run tests and confirm current hardcoded behavior fails them**

Run: `python -m unittest tests.test_meowfin_fundamentals.FundamentalValuationTests -v`

Expected: FAIL because `valuation()` does not accept `assumptions` and currently creates fixed model inputs.

- [ ] **Step 3: Make every model consume explicit assumptions**

Change model signatures to accept their model-specific assumption object. Remove production defaults:

- FCF floor multiples `16-24`;
- owner-earnings maintenance CapEx cap `0.12` and multiples `22-30`;
- DCF growth, terminal growth, discount rates, and `0.2/0.6/0.2` probabilities;
- EPS multiples `22-30`;
- buy-zone multipliers `0.9/1.1`.

When a model is marked `applicable: false`, return a model card with `signal: "not_applicable"`, no numeric range, and the supplied reason. When required assumptions or claim IDs are missing, omit that model from synthesized fair value and add a limitation.

`valuation()` itself returns `value_status` for both ready and insufficient paths. Keep `enrich_valuation()` as a compatibility wrapper for current callers, but it must not fabricate assumptions or override fundamental vetoes.

- [ ] **Step 4: Validate scenario probabilities and model inputs**

`validate_assumptions()` must reject:

- missing `source_claim_ids`;
- probabilities that do not sum to `1.0` within `0.001`;
- non-positive discount rates or cash flows;
- terminal growth greater than or equal to discount rate;
- inverted multiple or margin-of-safety ranges;
- model status `ready` with no applicable model.

It should return `{"status": "data_insufficient", "limitations": [...]}` instead of raising into the UI path.

- [ ] **Step 5: Derive purchase zones from explicit margin-of-safety assumptions**

For fair range `[low, high]` and explicit discounts:

```python
ideal_high = round(low * (1 - ideal_discount), 2)
acceptable_high = round(low * (1 - acceptable_discount), 2)
```

Require `0 <= acceptable_discount < ideal_discount < 1`. Keep `thesis_broken`, `not_researchable`, and `data_insufficient` as hard vetoes before price-zone status.

- [ ] **Step 6: Update legacy valuation tests with explicit fixtures**

Add this reusable fixture to `tests/test_meowfin_fundamentals.py` and pass it in tests that expect model outputs:

```python
def supported_assumptions():
    claim = {"id": "filing-claim", "source_url": "https://www.sec.gov/Archives/example", "as_of": "2026-03-31"}
    return {
        "status": "ready",
        "source_claims": [claim],
        "required_margin_of_safety": {"ideal_discount": 0.25, "acceptable_discount": 0.12, "source_claim_ids": [claim["id"]]},
        "models": {
            "conservative_fcf_floor": {"applicable": True, "multiples": [14, 18], "source_claim_ids": [claim["id"]]},
            "owner_earnings": {"applicable": True, "maintenance_capex": 300, "multiples": [18, 24], "source_claim_ids": [claim["id"]]},
            "multistage_dcf": {"applicable": True, "scenarios": {
                "bear": {"base_cash_flow": 700, "stage1_growth": 0.02, "stage2_growth": 0.01, "terminal_growth": 0.01, "discount_rate": 0.11, "probability": 0.25},
                "base": {"base_cash_flow": 1000, "stage1_growth": 0.07, "stage2_growth": 0.03, "terminal_growth": 0.02, "discount_rate": 0.09, "probability": 0.50},
                "bull": {"base_cash_flow": 1100, "stage1_growth": 0.10, "stage2_growth": 0.04, "terminal_growth": 0.025, "discount_rate": 0.085, "probability": 0.25}
            }, "source_claim_ids": [claim["id"]]},
            "eps_multiple": {"applicable": True, "multiples": [18, 25], "source_claim_ids": [claim["id"]]},
            "relative_valuation": {"applicable": True, "source_claim_ids": [claim["id"]]},
        },
    }
```

Add a source scan assertion:

```python
source = (ROOT / "meowfin" / "valuation_engine.py").read_text(encoding="utf-8")
self.assertNotIn("* 0.9", source)
self.assertNotIn("[22, 30]", source)
self.assertNotIn("0.2 + scenarios", source)
```

- [ ] **Step 7: Run valuation and full regression tests**

Run: `python -m unittest tests.test_meowfin_fundamentals.FundamentalValuationTests tests.test_meowfin_milestones -v`

Expected: PASS.

- [ ] **Step 8: Commit**

```powershell
git add meowfin/valuation_engine.py tests/test_meowfin_fundamentals.py tests/test_meowfin_milestones.py
git commit -m "Drive valuation from fundamental assumptions"
```

---

### Task 6: Integrate Fundamental Baselines Into Generation And Read-only APIs

**Files:**
- Modify: `meowfin/app.py`
- Modify: `meowfin/api_endpoints.py`
- Modify: `tests/test_meowfin_fundamentals.py`
- Modify: `tests/test_meowfin_milestones.py`

**Interfaces:**
- Consumes: `ensure_fundamental_baseline()` and explicit-assumption `valuation()`.
- Produces: report fields `fundamental_baseline`, `fundamental_history_summary`, and `valuation.assumption_source`.
- Produces: `validate_current_overlay(base_assumptions: dict, overlay: dict, evidence: list[dict]) -> dict`
- Produces: `apply_current_overlay(base_assumptions: dict, overlay: dict, evidence: list[dict]) -> dict`
- Produces: `read_fundamental(ticker: str, accession_number: str | None = None) -> dict`
- Produces: `GET /api/fundamentals/{ticker}`.
- Produces: `GET /api/fundamentals/{ticker}/{accession_number}`.

- [ ] **Step 1: Write failing pipeline and API tests**

```python
class FundamentalPipelineTests(unittest.TestCase):
    def test_report_generation_reuses_same_accession_baseline(self):
        baseline = {"ticker": "GOOGL", "accession_number": "abc", "status": "ready", "valuation_assumptions": {"status": "ready"}}
        with mock.patch.object(meowfin_app, "ensure_fundamental_baseline", return_value=baseline) as ensure, \
             mock.patch.object(meowfin_app, "fetch_quote", return_value={"price": 100}), \
             mock.patch.object(meowfin_app, "sec_financials", return_value={"values": {}}), \
             mock.patch.object(meowfin_app, "company_profile", return_value={"company_name": "Alphabet", "sector": "Tech", "industry": "Internet", "profile_status": "ready", "profile_supported": True, "peers": [], "thesis_breaks": []}), \
             mock.patch.object(meowfin_app, "load_sec_facts", return_value={}), \
             mock.patch.object(meowfin_app, "news_items", return_value={"items": [], "summary": {}}), \
             mock.patch.object(meowfin_app, "valuation", return_value={"value_status": "watchlist"}) as value:
            report = meowfin_app.build_report("GOOGL", force_refresh=True, generate_memo=False)
        self.assertEqual(report["fundamental_baseline"]["accession_number"], "abc")
        value.assert_called()
        self.assertEqual(value.call_args.args[2], baseline["valuation_assumptions"])
        ensure.assert_called_once()

    def test_fundamental_api_is_read_only(self):
        import api_endpoints

        data, status = api_endpoints.handle_get("/api/fundamentals/GOOGL", {
            "read_fundamental": lambda ticker, accession=None: {"ticker": ticker, "accession_number": accession or "latest"}
        })
        self.assertEqual(status, 200)
        self.assertEqual(data["accession_number"], "latest")

    def test_current_overlay_can_only_change_sourced_existing_paths(self):
        import fundamental_analysis

        base = supported_assumptions()
        overlay = {"status": "changed", "changes": [{
            "path": "models.multistage_dcf.scenarios.base.stage1_growth",
            "value": 0.065,
            "reason": "Cloud demand evidence changes scenario confidence.",
            "source_urls": ["https://example.com/full-body-news"],
        }]}
        effective = fundamental_analysis.apply_current_overlay(
            base,
            overlay,
            [{"url": "https://example.com/full-body-news", "included": True, "body_read": True}],
        )
        self.assertEqual(effective["models"]["multistage_dcf"]["scenarios"]["base"]["stage1_growth"], 0.065)

        rejected = fundamental_analysis.apply_current_overlay(
            base,
            {"status": "changed", "changes": [{"path": "models.unknown.multiple", "value": 99, "source_urls": ["https://bad"]}]},
            [],
        )
        self.assertEqual(rejected, base)
```

- [ ] **Step 2: Run tests and confirm failures**

Run: `python -m unittest tests.test_meowfin_fundamentals.FundamentalPipelineTests -v`

Expected: FAIL because report and API routes do not include fundamentals.

- [ ] **Step 3: Update the backend generation order**

For `build_report(..., generate_memo=True)`:

```text
load latest supported filing
-> reuse or generate fundamental baseline
-> load SEC financials and quote
-> collect post-filing news
-> generate and validate a source-backed current-evidence overlay
-> merge the overlay with baseline assumptions into effective assumptions
-> call valuation(quote, fin, effective_assumptions)
-> assemble the final verdict from the persisted baseline explanation, one-pass overlay reasoning, and deterministic calculated price position
-> persist report
```

`force_refresh=True` refreshes current quote/news/report inputs. It does not force regeneration of a fundamental interpretation when the latest SEC accession matches the persisted baseline.

For `read_report_for_ui()`:

- read the persisted report and baseline only;
- refresh quote and recalculate valuation only when validated persisted assumptions exist;
- never call `ensure_fundamental_baseline()` or Codex CLI;
- return honest `fundamental_status` when no baseline exists.

- [ ] **Step 4: Extend current memo context rather than generating a second duplicate report**

Add to `build_memo_context()`:

```python
"fundamental_baseline": report.get("fundamental_baseline"),
"valuation_assumption_source": report.get("valuation", {}).get("assumption_source"),
```

The current memo becomes a single current-evidence reasoning pass. It explains post-filing changes and why they matter, but it must not repeat the full quarterly interpretation or invent a price verdict before valuation is recalculated. Extend its strict JSON schema with:

```json
{
  "valuation_overlay": {
    "status": "unchanged|changed|data_insufficient",
    "changes": [{"path": "models.multistage_dcf.scenarios.base.probability", "value": 0.45, "reason": "中文", "source_urls": ["https://..."]}]
  }
}
```

Add `validate_current_overlay(base_assumptions, overlay, evidence_extracts)` and `apply_current_overlay(...)` to `fundamental_analysis.py`. Only allow paths already present in the baseline contract, require every `source_url` to match included body-read evidence, revalidate probability sums and model constraints after merge, and preserve the baseline when validation fails. Persist both `baseline_valuation_assumptions` and `effective_valuation_assumptions` so the UI can explain what changed.

- [ ] **Step 5: Add read-only fundamental endpoints and service wiring**

Parse `/api/fundamentals/{ticker}` as latest and `/api/fundamentals/{ticker}/{accession}` as historical detail. Add only `read_fundamental` to `Handler.api_services()`. POST routes remain unchanged; generation continues through existing job endpoints.

- [ ] **Step 6: Run focused and full backend regression**

Run: `python -m unittest tests.test_meowfin_fundamentals.FundamentalPipelineTests tests.test_meowfin_milestones -v`

Run: `python -m py_compile meowfin\app.py meowfin\api_endpoints.py meowfin\fundamental_analysis.py meowfin\sec_filings.py meowfin\persistence.py meowfin\valuation_engine.py`

Expected: PASS.

- [ ] **Step 7: Commit**

```powershell
git add meowfin/app.py meowfin/api_endpoints.py tests/test_meowfin_fundamentals.py tests/test_meowfin_milestones.py
git commit -m "Integrate filing baselines into report generation"
```

---

### Task 7: Build The Approved Four-view Company Page

**Files:**
- Modify: `meowfin/static/index.html`
- Modify: `meowfin/static/app.js`
- Modify: `meowfin/static/styles.css`
- Modify: `tests/test_meowfin_milestones.py`

**Interfaces:**
- Consumes: existing `/api/report/{ticker}` plus read-only `/api/fundamentals/{ticker}` detail payloads.
- Produces: client state `activeCompanyView = "overview" | "filing" | "valuation" | "evidence"`.
- Produces: `renderOverview(report)`, `renderFilingView(report, fundamental)`, `renderValuationView(report)`, `renderEvidenceView(report, fundamental)`, and `renderSankey(sankey)`.

- [ ] **Step 1: Write failing static page-contract tests**

```python
def test_selected_company_uses_four_owned_views(self):
    html = (ROOT / "meowfin" / "static" / "index.html").read_text(encoding="utf-8")
    js = (ROOT / "meowfin" / "static" / "app.js").read_text(encoding="utf-8")
    for view in ["overviewView", "filingView", "valuationView", "evidenceView"]:
        self.assertIn(f'id="{view}"', html)
    self.assertIn("renderSankey", js)
    self.assertIn("/api/fundamentals/", js)
    self.assertNotIn("/api/memo/", js)
```

- [ ] **Step 2: Run the page-contract test and confirm failure**

Run: `python -m unittest tests.test_meowfin_milestones.MeowFinMilestoneTests.test_selected_company_uses_four_owned_views -v`

Expected: FAIL because the four view containers do not exist.

- [ ] **Step 3: Replace the single long `reportView` with owned views**

Keep the current sidebar, home view, title, quote refresh, generation actions, and delete behavior. Add a company-view tab list immediately below the selected-company header:

```html
<nav id="companyTabs" class="company-tabs" aria-label="个股研究视图">
  <button data-view="overview" class="active">总览</button>
  <button data-view="filing">财报解读</button>
  <button data-view="valuation">估值</button>
  <button data-view="evidence">证据</button>
</nav>
```

Move existing model/basis/scenario DOM into `valuationView`; move SEC/news/source-health DOM into `evidenceView`; keep only decision, price map, latest filing changes, and post-filing effect summary in `overviewView`.

- [ ] **Step 4: Implement client-only view switching**

```javascript
let activeCompanyView = "overview";

function showCompanyView(view) {
  activeCompanyView = view;
  document.querySelectorAll("[data-company-view]").forEach(node => {
    node.classList.toggle("hidden", node.dataset.companyView !== view);
  });
  document.querySelectorAll("#companyTabs [data-view]").forEach(button => {
    button.classList.toggle("active", button.dataset.view === view);
  });
}
```

Selecting a ticker resets to Overview. Switching views does not issue a POST request and does not start a job.

- [ ] **Step 5: Render the filing view and historical selector**

`renderFilingView()` renders:

- latest filing period/status;
- fundamental conclusion and changes;
- business-economics three-question summary;
- company-specific KPI table;
- management commitment outcomes;
- risks and next verification items;
- history buttons whose click performs only `GET /api/fundamentals/{ticker}/{accession}`.

No “generating” placeholder appears during ordinary tab switches. Missing data uses persisted `data_insufficient` limitations.

- [ ] **Step 6: Render Sankey with native SVG**

Use the validated `source`, `target`, `value` flow array. Compute node and band widths in JavaScript; escape every label and attach a native `<title>` with formatted amount, percentage, period, and source. If `sankey.status !== "ready"`, render the limitations list and no bands.

- [ ] **Step 7: Add responsive light-mode styling**

- Cards remain at 8px radius or less.
- Color identifies valuation and change status; it does not become a one-hue theme.
- Desktop keeps the fixed left watchlist.
- Mobile places the watchlist above content and makes company tabs horizontally scrollable.
- Tables and Sankey use explicit widths/overflow so labels never overlap.

- [ ] **Step 8: Run frontend contracts and syntax checks**

Run: `python -m unittest tests.test_meowfin_milestones -v`

Run: `& 'C:\Program Files\nodejs\node.exe' --check meowfin\static\app.js`

Expected: PASS.

- [ ] **Step 9: Commit**

```powershell
git add meowfin/static/index.html meowfin/static/app.js meowfin/static/styles.css tests/test_meowfin_milestones.py
git commit -m "Add MeowFin fundamental research views"
```

---

### Task 8: Real Filing Smoke, Documentation, And M15 Delivery Record

**Files:**
- Modify: `tests/test_meowfin_fundamentals.py`
- Modify: `meowfin/README.md`
- Modify: `coho_meowfin/Milestones.md`
- Modify: `coho_meowfin/Lessons.md` only if real data exposes a defect or requirement mismatch.

**Interfaces:**
- Consumes: completed end-to-end pipeline.
- Produces: verified GOOGL and MU filing baselines and documented local commands.

- [ ] **Step 1: Run the complete automated suite before real generation**

Run: `python -m unittest tests.test_meowfin_fundamentals tests.test_meowfin_milestones -v`

Run: `python -m py_compile meowfin\app.py meowfin\sec_filings.py meowfin\fundamental_analysis.py meowfin\persistence.py meowfin\valuation_engine.py meowfin\generation.py meowfin\api_endpoints.py`

Run: `& 'C:\Program Files\nodejs\node.exe' --check meowfin\static\app.js`

Expected: all tests and syntax checks pass.

- [ ] **Step 2: Run real filing generation for two different business models**

Run:

```powershell
python meowfin\app.py --generate GOOGL
python meowfin\app.py --generate MU
```

Expected for each:

- latest supported 10-Q/10-K accession is recorded;
- a fundamental baseline is persisted once;
- important claims have filing provenance;
- Sankey is either reconciled or explicitly insufficient;
- valuation uses `assumption_source=quarterly_fundamental_baseline` or honestly reports insufficient assumptions;
- Codex errors refer to CLI login/path/timeout rather than API-key absence.

- [ ] **Step 3: Verify accession idempotency**

Run `python meowfin\app.py --generate GOOGL` a second time without `force` on the fundamental baseline. Query SQLite and assert that the same accession has one interpretation row. The current value report may update, but the quarterly interpretation count must remain unchanged.

- [ ] **Step 4: Run HTTP and browser smoke on an unused local port**

Start: `python meowfin\app.py --host 127.0.0.1 --port 8092`

Verify:

- `/api/watchlist`;
- `/api/report/GOOGL`;
- `/api/fundamentals/GOOGL`;
- homepage watchlist overview;
- selecting GOOGL opens Overview;
- all four views render without overlapping at desktop and mobile widths;
- quote refresh does not change active view or invoke generation;
- Sankey is nonblank when status is ready.

- [ ] **Step 5: Document operation and limitations**

Update `meowfin/README.md` with:

- filing-trigger behavior;
- existing `--generate TICKER` command as the manual trigger;
- quarterly baseline reuse;
- official transcript optionality;
- historical window;
- no fixed valuation fallback;
- data-insufficient behavior;
- frontend four-view structure.

- [ ] **Step 6: Update Coho delivery status with exact evidence**

Mark each M15 task completed only after its test command and real smoke result are recorded. Keep M14 deferred. Add a Lessons entry only for actual issues found during real GOOGL/MU generation.

- [ ] **Step 7: Commit final delivery docs**

```powershell
git add meowfin/README.md coho_meowfin/Milestones.md coho_meowfin/Lessons.md tests/test_meowfin_fundamentals.py
git commit -m "Verify quarterly fundamental analysis"
```

---

## Final Verification Checklist

- [ ] `python -m unittest tests.test_meowfin_fundamentals tests.test_meowfin_milestones -v`
- [ ] Python syntax check passes for every modified backend module.
- [ ] Node syntax check passes for `meowfin/static/app.js`.
- [ ] GOOGL and MU real generations complete or return precise Codex/SEC limitations.
- [ ] Re-running the same accession does not duplicate the quarterly interpretation.
- [ ] No valuation model uses an unproven fixed fallback.
- [ ] Frontend view switches perform no POST and no Codex call.
- [ ] Watchlist home and default removal semantics remain unchanged.
- [ ] M14 remains deferred.
