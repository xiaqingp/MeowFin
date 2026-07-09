# Valuation Basis Upgrade Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add explicit FY, TTM, forward, EV/EBITDA, and owner-earnings valuation basis so MeowFin does not misread a single stale P/E as the full valuation story.

**Architecture:** Keep the current single-file backend for this prototype pass. Extend `valuation_inputs()`, `calculate_owner_earnings_value()`, `calculate_relative_valuation()`, and `valuation()` with a `valuation_basis` object and richer model inputs; update the static frontend to render the comparison before model details.

**Tech Stack:** Python standard library backend, static HTML/CSS/JS frontend, unittest.

## Global Constraints

- Do not make Yahoo the sole source of truth; use it as market/estimate cross-check.
- Label FY P/E, TTM P/E, Forward P/E, EV/EBITDA, and normalized P/E separately.
- Owner Earnings remains Buffett-style cash owner earnings; EBITDA is a bridge/sanity check, not the model's primary valuation formula.
- News explains why estimates and valuation basis changed; it does not replace financial calculations.

---

### Task 1: Backend Valuation Basis

**Files:**
- Modify: `meowfin/app.py`
- Test: `tests/test_meowfin_milestones.py`

**Interfaces:**
- Consumes: `valuation(quote: dict, fin: dict) -> dict`
- Produces: `valuation()["valuation_basis"]`, relative valuation EV inputs, owner earnings EBITDA bridge inputs

- [ ] Add failing tests for `valuation_basis` containing `latest_fy_pe`, `ttm_pe`, `forward_pe`, `ev_to_ebitda`, and `normalized_cycle_pe`.
- [ ] Add failing tests that `owner_earnings` model inputs include `ebitda`, `ev_to_ebitda`, and an `ebitda_to_owner_earnings_bridge`.
- [ ] Implement `market_stats` extraction from `quote`.
- [ ] Add optional Yahoo market stats fetch and attach it to `fetch_quote()`.
- [ ] Run `python tests\test_meowfin_milestones.py`.

### Task 2: Frontend Valuation Basis Card

**Files:**
- Modify: `meowfin/static/index.html`
- Modify: `meowfin/static/app.js`
- Test: `tests/test_meowfin_milestones.py`

**Interfaces:**
- Consumes: `report.valuation.valuation_basis`
- Produces: `#valuationBasisDetails` HTML section

- [ ] Add failing frontend structure tests for `valuationBasisDetails`.
- [ ] Render valuation basis rows before detailed model cards.
- [ ] Show explanation text for why FY P/E can differ from TTM/forward P/E.
- [ ] Run JS syntax check with `node --check meowfin\static\app.js`.

### Task 3: MU Smoke Test

**Files:**
- Modify: generated cache only

**Interfaces:**
- Consumes: `/api/jobs/generate/MU`
- Produces: refreshed `meowfin/data/report_MU.json`

- [ ] Restart the local server on `127.0.0.1:8091`.
- [ ] Generate MU.
- [ ] Verify the report shows separate FY P/E, TTM P/E, Forward P/E, and EV/EBITDA.
