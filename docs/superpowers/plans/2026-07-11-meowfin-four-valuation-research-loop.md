# MeowFin Four-Valuation Research Loop Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build immutable 1a/1b/2a/2b valuation cycles, one-prompt weekly News Intelligence, weekly/quarterly reviews, and replay-gated prompt/model improvements on the existing MeowFin filing baseline.

**Architecture:** Keep the existing Python stdlib server, SQLite database, static frontend, filing pipeline, and five-model valuation engine. Add focused research contracts, storage, forecast, news, review, service, and scheduler modules; keep `app.py` as wiring and make every generated result pass validation before an append-only SQLite commit.

**Tech Stack:** Python standard library, SQLite, local Codex CLI with ChatGPT login, Codex live web search, static HTML/CSS/JavaScript, `unittest`.

## Global Constraints

- US stocks and value investing only; no technical/K-line investment signals.
- No `OPENAI_API_KEY`, LiteLLM fallback, paid-source bypass, or frontend LLM invocation.
- Use accessible source bodies; titles/snippets are discovery-only.
- Preserve historical predictions, prompt/model versions, and information cutoffs.
- Backend performs arithmetic and scoring; Codex proposes reasoning and explicit assumptions.
- Existing report, fundamental, watchlist, quote, and generation endpoints remain compatible.
- Existing dirty-worktree changes belong to the user/current project and must not be reverted.

## Execution Order

Execute Task 1 -> Task 2 -> Task 3 -> Task 4 -> Task 7 -> Task 5 -> Task 6 -> Task 8. Task 7 intentionally exposes the four core valuations before weekly scheduler and review automation are enabled.

---

## File Structure

- Create `meowfin/research_contracts.py`: pure constants, identifiers, and validation.
- Create `meowfin/prompting.py`: common prompt envelope, P0 profile prompt, lesson injection, and prompt hashing.
- Create `meowfin/research_store.py`: new research SQLite schema and CRUD.
- Create `meowfin/forecast_engine.py`: 1a/1b/2a/2b input construction and valuation recomputation.
- Create `meowfin/news_intelligence.py`: compact context, one-prompt search contract, source/event normalization.
- Create `meowfin/review_engine.py`: deterministic metrics, review prompt, improvement proposals, replay comparison.
- Create `meowfin/research_service.py`: quarterly/weekly orchestration and UI read model.
- Create `meowfin/scheduler.py`: Monday ET due-key logic and active-watchlist execution.
- Modify `meowfin/valuation_engine.py`: extract `valuation_from_inputs()` without changing existing output.
- Modify `meowfin/generation.py`: optional per-call live web search.
- Modify `meowfin/app.py`: service wiring, job modes, CLI options, scheduler delegation.
- Modify `meowfin/api_endpoints.py`: research/event/review read APIs and weekly/quarterly job APIs.
- Modify `meowfin/static/index.html`, `app.js`, `styles.css`: four-value comparison and Review view.
- Create focused tests under `tests/test_research_*.py`; retain all existing tests.

### Task 1: Research Contracts And Durable Store

**Files:**
- Create: `meowfin/research_contracts.py`
- Create: `meowfin/research_store.py`
- Create: `tests/test_research_contracts_store.py`

**Interfaces:**
- Produces: `validate_probabilities(value: dict) -> dict`, `validate_snapshot(value: dict) -> dict`, `validate_overlay(value: dict) -> dict`, `week_key(value: datetime) -> str`.
- Produces: `init_research_schema(db_path: Path) -> None`, `open_cycle(db_path: Path, ticker: str, accession_number: str, fiscal_period: str) -> dict`, `save_snapshot(db_path: Path, snapshot: dict) -> dict`, `latest_snapshot(db_path: Path, ticker: str, kind: str) -> dict | None`, `save_news_run(db_path: Path, run: dict) -> dict`, `upsert_event_revision(db_path: Path, event: dict, revision: dict) -> dict`, `save_review(db_path: Path, review: dict) -> dict`, `save_improvement_proposal(db_path: Path, proposal: dict) -> dict`, `save_codex_run(db_path: Path, run: dict) -> dict`.

- [ ] **Step 1: Write failing contract and SQLite tests**

```python
def test_probability_contract_requires_ancestry_and_total_one():
    value = {"before": {"bear": .25, "base": .5, "bull": .25}, "delta": {"bear": .05, "base": -.05, "bull": 0}, "after": {"bear": .3, "base": .45, "bull": .25}}
    assert validate_probabilities(value)["status"] == "ready"

def test_snapshots_are_append_only_and_keep_versions(tmp_path):
    db = tmp_path / "meowfin.db"
    cycle = open_cycle(db, "GOOGL", "accession-1", "2026-Q1")
    first = save_snapshot(db, snapshot_fixture(cycle["id"], "2a", "2026-07-06"))
    second = save_snapshot(db, snapshot_fixture(cycle["id"], "2a", "2026-07-13"))
    assert first["id"] != second["id"]
    assert latest_snapshot(db, "GOOGL", "2a")["id"] == second["id"]
```

- [ ] **Step 2: Run tests and verify missing modules fail**

Run: `python -m unittest tests.test_research_contracts_store -v`

Expected: import failure for `research_contracts` or `research_store`.

- [ ] **Step 3: Implement validators and schema**

```python
VALUATION_KINDS = frozenset({"1a", "1b", "2a", "2b"})
EVIDENCE_STATES = frozenset({"noise", "observation", "credible_evidence", "financially_confirmed", "disconfirmed", "expired"})
OVERLAY_PATHS = frozenset({
    "financial_inputs.revenue", "financial_inputs.free_cash_flow", "financial_inputs.eps",
    "models.multistage_dcf.scenarios.bear.stage1_growth",
    "models.multistage_dcf.scenarios.base.stage1_growth",
    "models.multistage_dcf.scenarios.bull.stage1_growth",
    "models.owner_earnings.maintenance_capex",
})

def validate_probabilities(value: dict) -> dict:
    before, delta, after = (value.get(key) for key in ("before", "delta", "after"))
    labels = {"bear", "base", "bull"}
    errors = []
    if any(not isinstance(node, dict) or set(node) != labels for node in (before, delta, after)):
        errors.append("probability labels must be bear/base/bull")
    else:
        for label in labels:
            if abs((before[label] + delta[label]) - after[label]) > .0001:
                errors.append(f"{label} ancestry mismatch")
        if abs(sum(after.values()) - 1.0) > .0001:
            errors.append("after probabilities must sum to one")
    return {"status": "ready" if not errors else "invalid", "errors": errors}
```

Create the normalized tables and indexes specified in `coho_meowfin/TechDesign.md`; JSON payloads use `ensure_ascii=False`, timestamps are ISO-8601, and every insert/update runs inside one SQLite transaction.

- [ ] **Step 4: Run focused and existing persistence tests**

Run: `python -m unittest tests.test_research_contracts_store tests.test_meowfin_fundamentals.FundamentalFoundationTests.test_persistence_is_idempotent_by_accession -v`

Expected: PASS.

- [ ] **Step 5: Commit the independent storage foundation**

```powershell
git add meowfin/research_contracts.py meowfin/research_store.py tests/test_research_contracts_store.py
git commit -m "feat: add versioned research storage"
```

### Task 2: Shared Valuation Calculator And 1a/1b

**Files:**
- Modify: `meowfin/valuation_engine.py`
- Create: `meowfin/forecast_engine.py`
- Modify: `meowfin/fundamental_analysis.py`
- Create: `meowfin/prompting.py`
- Modify: `meowfin/app.py`
- Create: `tests/test_research_forecasts.py`

**Interfaces:**
- Consumes: research snapshot/store contracts from Task 1.
- Produces: `valuation_from_inputs(inputs: dict, assumptions: dict | None, *, valuation_kind: str = "1a") -> dict`.
- Produces: `build_1a_snapshot(baseline: dict, market_inputs: dict, *, prompt_version: str, model_version: str) -> dict`.
- Produces: `build_1b_prompt(baseline: dict, history: list[dict], market_inputs: dict, target_dates: dict) -> str`, `normalize_1b_forecast(raw: dict, baseline: dict) -> dict`, `build_1b_snapshot(one_a: dict, forecast: dict, *, prompt_version: str, model_version: str) -> dict`.

- [ ] **Step 1: Write failing calculator-equivalence and cutoff tests**

```python
def test_valuation_from_inputs_matches_existing_wrapper():
    assumptions = supported_assumptions()
    wrapped = valuation_engine.valuation(QUOTE, FIN, assumptions)
    direct = valuation_engine.valuation_from_inputs(valuation_engine.valuation_inputs(QUOTE, FIN), assumptions, valuation_kind="1a")
    assert direct["fair_value_range"] == wrapped["fair_value_range"]
    assert direct["scenario_dcf"]["probability_weighted_value"] is None

def test_1b_requires_target_dates_and_initial_probability_rationale():
    result = forecast_engine.normalize_1b_forecast(RAW_1B, BASELINE)
    assert result["status"] == "ready"
    assert result["scenario_probabilities"]["derivation"]
    assert result["information_cutoff"] == BASELINE["filed_at"]
```

- [ ] **Step 2: Run focused tests to verify failure**

Run: `python -m unittest tests.test_research_forecasts -v`

Expected: missing `valuation_from_inputs`/`forecast_engine` failures.

- [ ] **Step 3: Extract the shared calculator and implement 1a/1b contracts**

```python
def valuation_from_inputs(inputs: dict, assumptions: dict | None = None, *, valuation_kind: str = "1a") -> dict:
    checked = validate_assumptions(assumptions, require_probabilities=valuation_kind != "1a")
    if checked["status"] != "ready":
        return insufficient_valuation(inputs, checked["limitations"])
    return run_explicit_models(inputs, assumptions)

def valuation(quote: dict, fin: dict, assumptions: dict | None = None) -> dict:
    return valuation_from_inputs(valuation_inputs(quote, fin), assumptions, valuation_kind="1a")
```

Implement the common P0-P6 prompt envelope and move the P0 profile builder out of `app.py`. Update P1/P2 to the catalog contracts in `TechDesign.md`. The P3/1b JSON contract must contain filing-cutoff target dates, projected financial inputs, scenario assumptions, initial probabilities, supporting/contrary evidence, required conditions, and claim ids. Reject output that references a source after the information cutoff.

- [ ] **Step 4: Run valuation and fundamental regressions**

Run: `python -m unittest tests.test_research_forecasts tests.test_meowfin_fundamentals -v`

Expected: PASS and existing valuation output unchanged.

- [ ] **Step 5: Commit the filing-cycle forecast layer**

```powershell
git add meowfin/valuation_engine.py meowfin/forecast_engine.py meowfin/fundamental_analysis.py meowfin/prompting.py meowfin/app.py tests/test_research_forecasts.py
git commit -m "feat: add filing baseline and forecast snapshots"
```

### Task 3: One-Prompt Codex News Intelligence

**Files:**
- Modify: `meowfin/generation.py`
- Create: `meowfin/news_intelligence.py`
- Create: `tests/test_news_intelligence.py`

**Interfaces:**
- Produces: `run_codex_json_prompt(prompt: str, *, timeout: int, project_root: Path, popen_session_kwargs, label: str = "Codex CLI", web_search: bool = False) -> dict`.
- Produces: `build_research_map(baseline: dict, prior_events: list[dict]) -> dict`, `build_news_prompt(context: dict) -> str`, `normalize_news_run(raw: dict, context: dict) -> dict`, `merge_event_revisions(prior: list[dict], current: list[dict]) -> list[dict]`.

- [ ] **Step 1: Write failing command, paywall, and deduplication tests**

```python
def test_search_flag_is_opt_in():
    command = build_codex_command("codex.cmd", Path("out.json"), web_search=True)
    assert command[1:3] == ["--search", "exec"]

def test_inaccessible_source_cannot_support_overlay():
    result = normalize_news_run(RAW_WITH_PAYWALL_ONLY, CONTEXT)
    assert result["economic_events"][0]["overlay_proposals"] == []

def test_second_article_updates_same_event():
    revisions = merge_event_revisions([PRIOR_EVENT], [NEW_EVIDENCE_SAME_EVENT])
    assert len(revisions) == 1
    assert revisions[0]["prior_status"] == "observation"
```

- [ ] **Step 2: Run tests and verify failure**

Run: `python -m unittest tests.test_news_intelligence -v`

Expected: missing command helper/news module failures.

- [ ] **Step 3: Add search command construction and strict news contract**

```python
def build_codex_command(codex: str, final_path: Path, *, web_search: bool) -> list[str]:
    return [codex, *(["--search"] if web_search else []), "exec", "--skip-git-repo-check", "--sandbox", "read-only", "--color", "never", "--ephemeral", "--output-last-message", str(final_path), "-"]
```

The prompt must include prior event state, source-access rules, prompt-injection refusal, maximum 10 economic events, Chinese included summaries, no excluded translation, impact paths, allowed overlay paths, and probability ancestry. Normalization downgrades unverifiable paywalled `full_text` claims to partial.

- [ ] **Step 4: Run focused tests and a fake-runner integration**

Run: `python -m unittest tests.test_news_intelligence -v`

Expected: PASS; test command contains `--search` only when requested.

- [ ] **Step 5: Commit News Intelligence**

```powershell
git add meowfin/generation.py meowfin/news_intelligence.py tests/test_news_intelligence.py
git commit -m "feat: add Codex news intelligence"
```

### Task 4: 2a/2b Overlay Valuation

**Files:**
- Modify: `meowfin/forecast_engine.py`
- Create: `meowfin/research_service.py`
- Create: `tests/test_weekly_research.py`

**Interfaces:**
- Consumes: 1a/1b snapshots, normalized event revisions, overlay validators, shared calculator.
- Produces: `resolve_effective_overlays(base: dict, overlays: list[dict], *, target_kind: str) -> dict`, `build_2a_snapshot(one_a: dict, one_b: dict, overlays: list[dict], market_inputs: dict) -> dict`, `build_2b_snapshot(one_a: dict, one_b: dict, overlays: list[dict], market_inputs: dict) -> dict`, `run_weekly_cycle(ticker: str, *, cutoff: datetime, runner, force_revision: bool = False) -> dict`.

- [ ] **Step 1: Write failing ancestry and no-double-counting tests**

```python
def test_2a_recomputes_from_1a_and_credible_overlay():
    snapshot = build_2a_snapshot(ONE_A, ONE_B, [CREDIBLE_CAPEX_EVENT], MARKET)
    assert snapshot["parent_snapshot_ids"] == [ONE_A["id"], ONE_B["id"]]
    assert snapshot["assumptions"]["models"]["owner_earnings"]["maintenance_capex"] == 105

def test_duplicate_articles_do_not_stack_same_capex_change():
    effective = resolve_effective_overlays(BASE, [CAPEX_OVERLAY_A, CAPEX_OVERLAY_B], target_kind="2a")
    assert effective["models"]["owner_earnings"]["maintenance_capex"] == 105

def test_observation_changes_2b_condition_only():
    assert build_2a_snapshot(ONE_A, ONE_B, [OBSERVATION], MARKET)["active_overlays"] == []
    assert build_2b_snapshot(ONE_A, ONE_B, [OBSERVATION], MARKET)["conditional_scenarios"]
```

- [ ] **Step 2: Run focused tests to verify failure**

Run: `python -m unittest tests.test_weekly_research -v`

Expected: missing overlay/service implementation failures.

- [ ] **Step 3: Implement overlay resolution and weekly transaction**

Resolve one active value per allowlisted path by event status/revision time. Build 2a from 1a plus credible overlays; build 2b from 1b plus credible overlays and observation conditions. Call `valuation_from_inputs()` for each output and persist snapshots only after both validate.

- [ ] **Step 4: Run first-run and second-run integration tests**

Run: `python -m unittest tests.test_weekly_research tests.test_news_intelligence -v`

Expected: PASS; the second run revises events and preserves the first snapshots.

- [ ] **Step 5: Commit the weekly valuation service**

```powershell
git add meowfin/forecast_engine.py meowfin/research_service.py tests/test_weekly_research.py
git commit -m "feat: add weekly research valuations"
```

### Task 5: Weekly Scheduler And Job Integration

**Files:**
- Create: `meowfin/scheduler.py`
- Modify: `meowfin/app.py`
- Modify: `meowfin/api_endpoints.py`
- Create: `tests/test_research_scheduler.py`

**Interfaces:**
- Produces: `weekly_due_key(now: datetime) -> str | None`, `run_due_watchlist(now: datetime, tickers: list[str], service) -> list[dict]`.
- Extends jobs with mode `research`, `weekly`, or `quarterly`.

- [ ] **Step 1: Write failing timezone, idempotency, and job-mode tests**

```python
def test_weekly_key_starts_after_monday_1630_et():
    assert weekly_due_key(datetime(2026, 7, 13, 20, 29, tzinfo=timezone.utc)) is None
    assert weekly_due_key(datetime(2026, 7, 13, 20, 31, tzinfo=timezone.utc)) == "2026-W29"

def test_completed_week_is_not_run_twice():
    assert run_due_watchlist(NOW, ["GOOGL"], fake_service_with_completed_week()) == []
```

- [ ] **Step 2: Run scheduler tests and verify failure**

Run: `python -m unittest tests.test_research_scheduler -v`

Expected: missing scheduler and job-mode failures.

- [ ] **Step 3: Implement ET scheduler and thin application wiring**

Use `ZoneInfo("America/New_York")`, Monday 16:30 ET, active SQLite watchlist, and successful-week idempotency. Existing `--generate` remains an alias for `--research`; add `--weekly`, `--quarterly`, and diagnostic `--force-revision` without moving domain logic into `app.py`.

- [ ] **Step 4: Run scheduler/API/job regressions**

Run: `python -m unittest tests.test_research_scheduler tests.test_meowfin_milestones -v`

Expected: PASS; existing endpoints remain compatible.

- [ ] **Step 5: Commit scheduler and job wiring**

```powershell
git add meowfin/scheduler.py meowfin/app.py meowfin/api_endpoints.py tests/test_research_scheduler.py
git commit -m "feat: schedule weekly research cycles"
```

### Task 6: Quarterly Review And Improvement Governance

**Files:**
- Create: `meowfin/review_engine.py`
- Modify: `meowfin/research_service.py`
- Modify: `meowfin/app.py`
- Modify: `meowfin/api_endpoints.py`
- Modify: `meowfin/static/index.html`
- Modify: `meowfin/static/app.js`
- Modify: `meowfin/static/styles.css`
- Create: `tests/test_research_reviews.py`

**Interfaces:**
- Produces: `score_snapshot(snapshot: dict, actuals: dict) -> dict`, `compare_incremental(one_b: dict, two_a: dict, two_b: dict, actuals: dict) -> dict`, `build_review_prompt(review_input: dict) -> str`, `normalize_improvement_proposals(raw: dict, review_input: dict) -> list[dict]`, `replay_candidate(candidate: dict, frozen_context: dict, sources: list[dict]) -> dict`, `replay_historical_cycle(ticker: str, from_period: str, to_period: str, runner) -> dict`.

- [ ] **Step 1: Write failing metric and no-future-leakage tests**

```python
def test_numeric_and_interval_metrics_are_backend_computed():
    metrics = score_snapshot(FORECAST, ACTUALS)
    assert metrics["revenue"]["absolute_percentage_error"] == 0.05
    assert metrics["price_range"]["covered"] is True

def test_replay_rejects_source_after_cutoff():
    result = replay_candidate(CANDIDATE, FROZEN_CONTEXT, sources=[LATE_SOURCE])
    assert result["status"] == "invalid_cutoff"
```

- [ ] **Step 2: Run review tests and verify failure**

Run: `python -m unittest tests.test_research_reviews -v`

Expected: missing review module failures.

- [ ] **Step 3: Implement deterministic scoring and proposal lifecycle**

Compute numeric errors before the Codex call. The review prompt receives predictions, actuals, and immutable backend metrics and returns explanation plus proposed prompt/model patches. Save proposals as `proposed`; replay produces evaluation results; explicit promotion changes version status but never rewrites old snapshots. Add `/api/reviews/{ticker}` and replace the M22 Review placeholder with weekly/quarterly scorecards and inactive proposal presentation. Add `--replay-quarter TICKER --from-period PERIOD --to-period PERIOD` for controlled historical validation.

- [ ] **Step 4: Run quarterly and replay integration tests**

Run: `python -m unittest tests.test_research_reviews tests.test_weekly_research -v`

Expected: PASS; candidate improvements remain inactive by default.

- [ ] **Step 5: Commit review and learning governance**

```powershell
git add meowfin/review_engine.py meowfin/research_service.py meowfin/app.py meowfin/api_endpoints.py meowfin/static/index.html meowfin/static/app.js meowfin/static/styles.css tests/test_research_reviews.py
git commit -m "feat: review forecasts and propose model improvements"
```

### Task 7: Research APIs And Core Five-View UI

**Files:**
- Modify: `meowfin/api_endpoints.py`
- Modify: `meowfin/app.py`
- Modify: `meowfin/static/index.html`
- Modify: `meowfin/static/app.js`
- Modify: `meowfin/static/styles.css`
- Create: `tests/test_research_api_ui.py`

**Interfaces:**
- Produces read APIs `/api/research/{ticker}` and `/api/events/{ticker}`.
- Produces a UI read model with `valuations.1a/1b/2a/2b`, changes, event groups, freshness, and a stable `review_status:not_generated` placeholder until Task 6.

- [ ] **Step 1: Write failing API and DOM contract tests**

```python
def test_research_api_is_read_only():
    payload, status = handle_get("/api/research/GOOGL", {"read_research": lambda ticker: RESEARCH})
    assert status == 200
    assert set(payload["valuations"]) == {"1a", "1b", "2a", "2b"}

def test_ui_has_four_values_and_review_view():
    html = INDEX.read_text(encoding="utf-8")
    assert 'data-view="review"' in html
    assert 'id="valuationComparison"' in html
    assert 'id="reviewView"' in html
```

- [ ] **Step 2: Run API/UI tests and verify failure**

Run: `python -m unittest tests.test_research_api_ui -v`

Expected: missing route/DOM failures.

- [ ] **Step 3: Implement read model, routes, and UI**

Keep the homepage watchlist overview. In company view, show four concise valuation panels with cutoff/version labels, then changes and event maturity. Add a Review tab with an honest not-generated state; Task 6 replaces it with scorecards and inactive improvement proposals. All fetches are GET reads except explicit backend job buttons.

- [ ] **Step 4: Run frontend and API verification**

Run: `python -m unittest tests.test_research_api_ui tests.test_meowfin_milestones -v`

Run: `node --check meowfin/static/app.js`

Expected: PASS.

- [ ] **Step 5: Commit API/UI changes**

```powershell
git add meowfin/api_endpoints.py meowfin/app.py meowfin/static/index.html meowfin/static/app.js meowfin/static/styles.css tests/test_research_api_ui.py
git commit -m "feat: present four valuation research views"
```

### Task 8: GOOGL End-To-End Verification And Delivery

**Files:**
- Create: `tests/test_research_e2e.py`
- Modify: `meowfin/README.md`
- Modify: `coho_meowfin/Milestones.md`
- Modify: `coho_meowfin/knowledge.md`
- Modify: `coho_meowfin/Lessons.md` only for actual implementation defects discovered during execution.

**Interfaces:**
- Consumes every prior task.
- Produces documented local commands, verified GOOGL research records, screenshots, and final milestone evidence.

- [ ] **Step 1: Add deterministic end-to-end fixture test**

Create fixed GOOGL unit fixtures representing an earlier filing, first weekly event set, second weekly revision set, and later filing outcome. These fixtures test edge behavior only. Assert four snapshots, one revised economic event, no duplicate overlay, one quarterly scorecard, and inactive improvement proposals.

- [ ] **Step 2: Run complete deterministic verification**

Run: `python -m unittest tests.test_meowfin_fundamentals tests.test_meowfin_milestones tests.test_research_contracts_store tests.test_research_forecasts tests.test_news_intelligence tests.test_weekly_research tests.test_research_scheduler tests.test_research_reviews tests.test_research_api_ui tests.test_research_e2e -q`

Run: `python -m py_compile meowfin\app.py meowfin\api_endpoints.py meowfin\fundamental_analysis.py meowfin\generation.py meowfin\news_intelligence.py meowfin\persistence.py meowfin\research_contracts.py meowfin\research_service.py meowfin\research_store.py meowfin\review_engine.py meowfin\scheduler.py meowfin\sec_filings.py meowfin\sources.py meowfin\valuation_engine.py`

Run: `node --check meowfin\static\app.js`

Expected: all tests and syntax checks pass.

- [ ] **Step 3: Run real GOOGL first and second weekly smoke**

Run: `python meowfin\app.py --weekly GOOGL`

Run: `python meowfin\app.py --weekly GOOGL --force-revision`

Verify the second revision preserves the first run, updates matching event keys, and does not duplicate active overlays.

- [ ] **Step 4: Run a real historical filing replay**

Run: `python meowfin\app.py --replay-quarter GOOGL --from-period 2025-Q2 --to-period 2025-Q3`

Verify every source and news item is at or before its frozen cutoff, predictions are scored against the real later filing, and generated improvement proposals remain inactive.

- [ ] **Step 5: Verify HTTP and browser behavior**

Start: `python meowfin\app.py --host 0.0.0.0 --port 8091`

Verify `/api/research/GOOGL`, `/api/events/GOOGL`, `/api/reviews/GOOGL`, and the Overview/Valuation/Evidence/Review browser views at desktop and mobile sizes. Save screenshots under `meowfin/data/` and confirm no overlap or frontend Codex call.

- [ ] **Step 6: Update Coho delivery records and commit**

Record exact tests/results in `Milestones.md`, reusable runtime facts in `knowledge.md`, and only genuine mistakes/prevention rules in `Lessons.md`.

```powershell
git add tests/test_research_e2e.py meowfin/README.md coho_meowfin/Milestones.md coho_meowfin/knowledge.md coho_meowfin/Lessons.md
git commit -m "test: verify GOOGL research learning loop"
```

## Final Verification

- Confirm existing report and fundamental APIs still return current data.
- Confirm all four snapshots have different information scopes and stable ancestry.
- Confirm the frontend performs no Codex invocation.
- Confirm one failed Codex/search run leaves the previous current snapshot intact.
- Confirm historical snapshots retain original prompt/model versions after a candidate proposal is created.
- Confirm no generated or source text introduces technical-analysis investment logic.
