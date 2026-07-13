# Codex-Synthesized News Evidence Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Allow source-linked Codex news synthesis without full article bodies to create traceable events and validated overlays for both 2a and 2b.

**Architecture:** Extend the existing News Intelligence normalization contract with an explicit `evidence_access_state`. Persist that state with sources/events, let the existing deterministic overlay engine consume eligible synthesized proposals, and expose the state through the existing research API and Evidence UI. No second crawler or valuation path is introduced.

**Tech Stack:** Python 3.12, SQLite, unittest, vanilla JavaScript, Codex CLI standalone web search.

## Global Constraints

- `codex_synthesized` must never be represented as verified full text.
- Synthesized evidence may affect both 2a and 2b only through allowlisted, auditable overlays.
- Every included event keeps source URL, publisher, publication time, Chinese summary, causal mechanism, and confirmation/disconfirmation conditions.
- Deterministic backend code performs all valuation arithmetic.
- Duplicate weekly runs must not apply the same event twice.

---

### Task 1: Normalize Synthesized Evidence

**Files:**
- Modify: `meowfin/news_intelligence.py`
- Test: `tests/test_news_intelligence.py`

**Interfaces:**
- Consumes: raw P4 payload from `run_codex_json_prompt()`.
- Produces: `normalize_news_intelligence(raw) -> dict` with source and event `evidence_access_state` values.

- [ ] **Step 1: Write failing normalization tests**

```python
def test_unread_source_with_complete_codex_synthesis_creates_synthesized_event(self):
    raw = raw_news(body_read=False)
    normalized = news_intelligence.normalize_news_intelligence(raw)
    assert normalized["events"][0]["evidence_access_state"] == "codex_synthesized"

def test_unread_source_without_summary_or_impact_remains_discovery_only(self):
    raw = raw_news(body_read=False)
    raw["events"][0]["chinese_summary"] = ""
    assert news_intelligence.normalize_news_intelligence(raw)["events"] == []
```

- [ ] **Step 2: Verify tests fail**

Run: `python -m unittest tests.test_news_intelligence`

Expected: failure because unread sources currently become empty output or plain observations without an access state.

- [ ] **Step 3: Implement the evidence-access contract**

```python
access_state = "full_text_verified" if body_sources else "codex_synthesized"
if not event.get("chinese_summary") or not impact.get("mechanism") or not urls:
    continue
event_out["evidence_access_state"] = access_state
for source in selected_sources:
    source["evidence_access_state"] = (
        "full_text_verified" if source["body_read"] else "codex_synthesized"
    )
```

Update the P4 prompt to state that inaccessible sources may support `codex_synthesized` events and 2a/2b overlay proposals, while precise unsupported figures remain prohibited.

- [ ] **Step 4: Verify normalization tests pass**

Run: `python -m unittest tests.test_news_intelligence`

Expected: all News Intelligence tests pass.

- [ ] **Step 5: Commit**

```powershell
git add meowfin/news_intelligence.py tests/test_news_intelligence.py
git commit -m "feat: retain codex synthesized news evidence"
```

### Task 2: Permit Auditable 2a And 2b Overlays

**Files:**
- Modify: `meowfin/valuation_overlay.py`
- Modify: `meowfin/research_pipeline.py`
- Test: `tests/test_valuation_overlays.py`
- Test: `tests/test_research_forecasts.py`

**Interfaces:**
- Consumes: normalized events containing `evidence_access_state` and `proposed_overlays`.
- Produces: validated overlay records containing `before`, `delta`, `after`, `event_key`, `source_urls`, and `evidence_access_state`.

- [ ] **Step 1: Write failing overlay tests**

```python
def test_synthesized_event_can_adjust_both_research_layers():
    event = synthesized_event(overlays=[
        {"target_kind": "2a", "assumption_path": "financial_inputs.free_cash_flow", "before": 100, "delta": -5, "after": 95},
        {"target_kind": "2b", "assumption_path": "financial_inputs.free_cash_flow", "before": 120, "delta": -10, "after": 110},
    ])
    assert apply_event_overlays({"free_cash_flow": 100}, [event], "2a")["inputs"]["free_cash_flow"] == 95
    assert apply_event_overlays({"free_cash_flow": 120}, [event], "2b")["inputs"]["free_cash_flow"] == 110

def test_overlay_rejects_inconsistent_arithmetic():
    event = synthesized_event(overlays=[{"target_kind": "2a", "assumption_path": "financial_inputs.free_cash_flow", "before": 100, "delta": -5, "after": 80}])
    assert apply_event_overlays({"free_cash_flow": 100}, [event], "2a")["applied"] == []
```

- [ ] **Step 2: Verify overlay tests fail**

Run: `python -m unittest tests.test_valuation_overlays tests.test_research_forecasts`

Expected: synthesized evidence is not currently eligible for 2a.

- [ ] **Step 3: Implement validation and provenance**

```python
eligible = event.get("evidence_access_state") in {"full_text_verified", "codex_synthesized"}
valid_math = abs((before + delta) - after) <= max(0.01, abs(after) * 1e-9)
if eligible and valid_math and assumption_path in ALLOWED_OVERLAY_PATHS:
    applied.append({
        **proposal,
        "event_key": event["event_key"],
        "source_urls": list(event.get("source_urls") or []),
        "evidence_access_state": event["evidence_access_state"],
    })
```

Keep event-key/path deduplication in the overlay result so repeat weekly runs cannot compound the same revision.

- [ ] **Step 4: Verify overlay and forecast tests pass**

Run: `python -m unittest tests.test_valuation_overlays tests.test_research_forecasts`

Expected: all tests pass and 2a/2b arithmetic remains deterministic.

- [ ] **Step 5: Commit**

```powershell
git add meowfin/valuation_overlay.py meowfin/research_pipeline.py tests/test_valuation_overlays.py tests/test_research_forecasts.py
git commit -m "feat: apply synthesized evidence overlays"
```

### Task 3: Expose And Render Evidence Quality

**Files:**
- Modify: `meowfin/research_api.py`
- Modify: `meowfin/static/app.js`
- Modify: `meowfin/static/styles.css`
- Test: `tests/test_research_api.py`
- Test: `tests/test_research_ui.py`

**Interfaces:**
- Consumes: persisted event/source access states and overlay provenance.
- Produces: API event fields and visible `Codex 综合` or `正文已验证` badges.

- [ ] **Step 1: Write failing API/UI tests**

```python
def test_api_exposes_synthesized_access_state(self):
    event = read_research(db, "NVDA")["events"]["observations"][0]
    assert event["evidence_access_state"] == "codex_synthesized"

def test_ui_has_distinct_evidence_quality_badges(self):
    script = APP_JS.read_text(encoding="utf-8")
    assert "Codex 综合" in script
    assert "正文已验证" in script
```

- [ ] **Step 2: Verify API/UI tests fail**

Run: `python -m unittest tests.test_research_api tests.test_research_ui`

Expected: access state and badges are absent.

- [ ] **Step 3: Implement API readback and badges**

```javascript
function evidenceAccessPill(state) {
  return state === "full_text_verified"
    ? '<span class="evidence-access verified">正文已验证</span>'
    : '<span class="evidence-access synthesized">Codex 综合</span>';
}
```

Render the badge beside the event state and keep publication time, original URL, mechanism, and overlay before/delta/after visible.

- [ ] **Step 4: Verify API/UI tests pass**

Run: `python -m unittest tests.test_research_api tests.test_research_ui`

Expected: all API/UI tests pass.

- [ ] **Step 5: Commit**

```powershell
git add meowfin/research_api.py meowfin/static/app.js meowfin/static/styles.css tests/test_research_api.py tests/test_research_ui.py
git commit -m "feat: show synthesized evidence provenance"
```

### Task 4: Full Regression And Real NVDA Regeneration

**Files:**
- Modify: `coho_meowfin/Lessons.md`
- Verify: persisted NVDA research records in `meowfin/data/meowfin.db`

**Interfaces:**
- Consumes: completed Tasks 1-3.
- Produces: fresh NVDA News Intelligence, events, and recomputed 2a/2b snapshots.

- [ ] **Step 1: Run static and full automated verification**

```powershell
node --check meowfin/static/app.js
python -m unittest discover -s tests
```

Expected: zero failures.

- [ ] **Step 2: Restart the local service and trigger NVDA**

```powershell
$listener = Get-NetTCPConnection -LocalPort 8091 -State Listen -ErrorAction SilentlyContinue
if ($listener) { Stop-Process -Id $listener.OwningProcess -Force }
Start-Process python -ArgumentList 'meowfin/app.py','--host','0.0.0.0','--port','8091' -WorkingDirectory 'C:\Users\surreal\Documents\Finance' -WindowStyle Hidden
Invoke-RestMethod -Method Post http://127.0.0.1:8091/api/jobs/generate/NVDA
```

Expected: job completes with `offline_status=ready`.

- [ ] **Step 3: Verify persisted NVDA evidence and valuations**

```python
research = read_research(DB_PATH, "NVDA")
assert research["news_intelligence"]["status"] == "ready"
assert research["events"]["credible"] or research["events"]["observations"]
assert research["valuations"]["2a"]["status"] == "ready"
assert research["valuations"]["2b"]["status"] == "ready"
```

Expected: at least one source-linked synthesized event is visible; any valid overlay records its arithmetic and provenance.

- [ ] **Step 4: Verify the actual browser page**

Open `http://127.0.0.1:8091/?ticker=NVDA&view=evidence` and confirm event order, `Codex 综合` badges, publication dates, source links, and 2a/2b overlay explanations. Confirm frontend rendering does not invoke Codex CLI.

- [ ] **Step 5: Record the lesson and commit**

```powershell
git add coho_meowfin/Lessons.md
git commit -m "docs: record synthesized evidence rollout"
```
