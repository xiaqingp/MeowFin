# Scenario Mixture Valuation Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Replace midpoint min/max aggregation with a deterministic probability-mixture P10-P90 range for 1b and 2b.

**Architecture:** Add a pure distribution helper to `forecast_engine.py`, use it when building forecast valuation output, persist the resulting quantiles in snapshots, and render them in the existing workbench. Each scenario range is treated as a uniform conditional distribution and mixed by scenario probability.

**Tech Stack:** Python standard library, existing SQLite snapshots, vanilla JavaScript.

## Global Constraints

- No new dependency.
- Backend performs all arithmetic; frontend only renders persisted output.
- Preserve original scenario ranges and probabilities.
- Label P10-P90 as a scenario-mixture interval, not a calibrated confidence interval.

---

### Task 1: Deterministic mixture quantiles

**Files:**
- Modify: `meowfin/forecast_engine.py`
- Modify: `tests/test_research_forecasts.py`

**Interfaces:**
- Produces: `mixture_summary(scenarios: dict) -> dict`

- [ ] Write a failing test asserting GOOGL-like ranges produce P10 131.05, P50 192.62, P90 243.52 and mean 189.73.
- [ ] Run `python -m unittest tests.test_research_forecasts -v` and confirm failure.
- [ ] Implement a closed-form uniform CDF plus bisection quantile solver.
- [ ] Use the helper in `build_one_b_valuation()` and reject invalid distributions.
- [ ] Run the focused tests and confirm pass.

### Task 2: Persist and render corrected semantics

**Files:**
- Modify: `meowfin/research_pipeline.py`
- Modify: `meowfin/static/app.js`
- Modify: `tests/test_research_ui.py`

**Interfaces:**
- Consumes: `valuation["mixture"]` with `p10`, `p50`, `p90`, `mean`, and `assumption`.

- [ ] Add a failing UI contract test for P10-P90 and assumption labels.
- [ ] Render P10-P90 as the primary 1b/2b range and show P50/mean in details.
- [ ] Recompute GOOGL snapshots from persisted scenario inputs without a new search run.
- [ ] Run full Python, JavaScript, HTTP, and mobile-browser verification.
