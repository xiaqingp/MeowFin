# Multi-model Valuation Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Replace MeowFin's single-range valuation with a normalized fair value system backed by five explicit valuation models and a frontend valuation map.

**Architecture:** Keep the current single-file backend shape for this pass, but refactor `valuation()` into focused helper functions inside `meowfin/app.py`. Preserve `/api/report/{ticker}` and legacy valuation fields while adding `normalized_fair_value_range`, `conservative_floor_range`, `optimistic_value_range`, `valuation_models`, `scenario_dcf`, `price_zones`, and `final_judgment`. Update the static frontend to make normalized fair value the main number and show all five model details expanded.

**Tech Stack:** Python 3.12 standard library backend, static HTML/CSS/JavaScript frontend, `unittest` tests in `tests/test_meowfin_milestones.py`.

## Global Constraints

- The main valuation number is `normalized_fair_value_range`.
- `conservative_floor_range` must not be displayed as the main fair value.
- `fair_value_range` maps to `normalized_fair_value_range` for compatibility.
- The frontend must not call Codex CLI or generate analysis in real time.
- Show all five valuation models expanded by default.
- First implementation target is GOOGL.
- Do not add K-line or technical analysis.
- Do not treat Berkshire purchases as direct valuation evidence.

---

### Task 1: Backend Multi-model Valuation

**Files:**
- Modify: `C:\Users\surreal\Documents\Finance\meowfin\app.py`
- Test: `C:\Users\surreal\Documents\Finance\tests\test_meowfin_milestones.py`

**Interfaces:**
- Consumes: `fetch_quote(ticker: str) -> dict`, `sec_financials() -> dict`, `fact_value(item) -> float | int | None`, `ratio()`, `pct()`.
- Produces: `valuation(quote: dict, fin: dict) -> dict` with five valuation model entries and new range fields.

- [ ] Add tests asserting `valuation()` returns `valuation_models` with ids `conservative_fcf_floor`, `owner_earnings`, `multistage_dcf`, `eps_multiple`, `relative_valuation`.
- [ ] Add tests asserting `fair_value_range == normalized_fair_value_range` and `fair_value_range != conservative_floor_range`.
- [ ] Add helper functions in `app.py`: `build_financial_history`, `calculate_conservative_fcf_floor`, `calculate_owner_earnings_value`, `calculate_multistage_dcf`, `calculate_eps_multiple_check`, `calculate_relative_valuation`, `synthesize_valuation_ranges`, `derive_price_zones`.
- [ ] Replace current `valuation()` internals with the helper pipeline.
- [ ] Run: `python tests\test_meowfin_milestones.py`.

### Task 2: Offline Analysis Context

**Files:**
- Modify: `C:\Users\surreal\Documents\Finance\meowfin\app.py`
- Test: `C:\Users\surreal\Documents\Finance\tests\test_meowfin_milestones.py`

**Interfaces:**
- Consumes: new `report["valuation"]["valuation_models"]`.
- Produces: Codex CLI prompt context that can explain all five models in Chinese.

- [ ] Update `build_memo_context()` so `valuation_models`, `scenario_dcf`, `price_zones`, and `final_judgment` are included in the prompt context.
- [ ] Update the prompt text to require explanations of all five models, why normalized fair value differs from conservative floor, and why a single target price is not precise truth.
- [ ] Add a test that `build_memo_context(report)["valuation"]["valuation_models"]` contains five entries for a sample report.
- [ ] Run: `python tests\test_meowfin_milestones.py`.

### Task 3: Frontend Valuation Map and Details

**Files:**
- Modify: `C:\Users\surreal\Documents\Finance\meowfin\static\index.html`
- Modify: `C:\Users\surreal\Documents\Finance\meowfin\static\app.js`
- Modify: `C:\Users\surreal\Documents\Finance\meowfin\static\styles.css`
- Test: `C:\Users\surreal\Documents\Finance\tests\test_meowfin_milestones.py`

**Interfaces:**
- Consumes: `report.valuation.normalized_fair_value_range`, `conservative_floor_range`, `optimistic_value_range`, `valuation_models`, `price_zones`, `final_judgment`.
- Produces: static page with normalized fair value as main number, a valuation map, and all five model details expanded.

- [ ] Replace the old fair value tile label with `正常化合理价值`.
- [ ] Add `#valueMap`, `#valuationModelDetails`, and `#priceZoneDetails` containers.
- [ ] Implement JS render helpers: `renderValueMap(valuation)`, `renderValuationModels(valuation)`, `renderPriceZones(valuation)`.
- [ ] Ensure the five model names render by default without user clicks.
- [ ] Add tests that static HTML/JS contain `估值判断细节`, `Conservative FCF Floor`, `Owner Earnings`, `Multi-stage DCF`, `EPS Multiple`, and `Relative Valuation`.
- [ ] Run: `python tests\test_meowfin_milestones.py`.

### Task 4: Regenerate and Smoke Test GOOGL

**Files:**
- Generated: `C:\Users\surreal\Documents\Finance\meowfin\data\report_GOOGL.json`

**Interfaces:**
- Consumes: updated backend and frontend.
- Produces: refreshed offline report and running local server.

- [ ] Run: `python meowfin\app.py --check`.
- [ ] Run: `python meowfin\app.py --generate GOOGL`.
- [ ] Restart server on port `8091`.
- [ ] Verify: `Invoke-RestMethod http://127.0.0.1:8091/api/report/GOOGL` returns `offline_status=ready`, five valuation models, and normalized fair value fields.
- [ ] Verify in browser/API that the frontend has no `/api/memo` or `/api/refresh` calls.

