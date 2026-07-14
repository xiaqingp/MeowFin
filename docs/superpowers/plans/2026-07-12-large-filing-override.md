# Large Filing Override Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add an explicit, backend-only override for filings between 240,001 and 450,000 normalized characters and display active Codex runtime model metadata.

**Architecture:** Keep the SEC fetcher as the sole source of filing text. Carry oversized filing metadata through the fundamental read API, attach an `allow_large_filing` flag only to an explicit generation job, and preserve the existing no-overwrite failure behavior. Read model metadata from the local Codex configuration through a small generation-module helper.

**Tech Stack:** Python standard library, SQLite-backed existing application state, static HTML/CSS/JavaScript, local Codex CLI.

## Global Constraints

- Default filing limit remains exactly `240,000` characters.
- Explicit override ceiling is exactly `450,000` characters.
- Never truncate, section-select, or invoke Codex from frontend code.
- Do not add OpenAI API key fallback.
- Failed forced runs retain prior ready interpretation.

---

### Task 1: Large-filing policy and metadata

**Files:**
- Modify: `meowfin/sec_filings.py`
- Modify: `tests/test_meowfin_fundamentals.py`

**Interfaces:**
- Produces `fetch_filing_package(..., max_filing_text_chars=240000)`.
- `content_too_large` payload includes `filing_text_chars`, `max_filing_text_chars`, and `force_allowed`.

- [ ] **Step 1: Write failing tests**

```python
packet = sec_filings.fetch_filing_package("META", "1", fetch_json=fake_json, fetch_text=lambda _: "x" * 300_000)
self.assertTrue(packet["force_allowed"])
self.assertEqual(packet["max_filing_text_chars"], 240_000)
```

- [ ] **Step 2: Run test to verify it fails**

Run: `python -m unittest tests.test_meowfin_fundamentals -v`

- [ ] **Step 3: Implement policy metadata and override argument**

```python
def fetch_filing_package(..., max_filing_text_chars: int = MAX_FILING_TEXT_CHARS):
    if len(filing_text) > max_filing_text_chars:
        return {"status": "content_too_large", "force_allowed": len(filing_text) <= MAX_FORCED_FILING_TEXT_CHARS, ...}
```

- [ ] **Step 4: Run test to verify it passes**

Run: `python -m unittest tests.test_meowfin_fundamentals -v`

### Task 2: Backend override job and runtime metadata

**Files:**
- Modify: `meowfin/generation.py`
- Modify: `meowfin/app.py`
- Modify: `meowfin/api_endpoints.py`
- Modify: `tests/test_research_generation_job.py`

**Interfaces:**
- Produces `generation.codex_runtime_metadata() -> dict`.
- Adds `create_generation_job(tickers, allow_large_filing=False, mode="full")`.
- Adds `POST /api/jobs/generate-large-filing/{ticker}` and `GET /api/runtime`.

- [ ] **Step 1: Write failing API/job tests**

```python
data, status = api_endpoints.handle_post("/api/jobs/generate-large-filing/META", services)
self.assertEqual(status, 202)
self.assertTrue(data["allow_large_filing"])
```

- [ ] **Step 2: Run test to verify it fails**

Run: `python -m unittest tests.test_research_generation_job tests.test_meowfin_milestones -v`

- [ ] **Step 3: Implement flag propagation and config reader**

```python
baseline = ensure_fundamental_baseline(ticker, force=True, allow_large_filing=True) if job["mode"] == "large_filing_only" else ensure_filing_research_snapshots(ticker)
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `python -m unittest tests.test_research_generation_job tests.test_meowfin_milestones -v`

### Task 3: Filing warning and model display

**Files:**
- Modify: `meowfin/static/index.html`
- Modify: `meowfin/static/app.js`
- Modify: `meowfin/static/styles.css`
- Modify: `tests/test_meowfin_milestones.py`

**Interfaces:**
- `renderFiling()` renders oversized filing metadata and force button.
- Frontend posts only to `/api/jobs/generate-large-filing/{ticker}`.

- [ ] **Step 1: Write failing UI contract test**

```python
self.assertIn('id="largeFilingWarning"', html)
self.assertIn('/api/jobs/generate-large-filing/', js)
self.assertIn('生成模型', js)
```

- [ ] **Step 2: Run test to verify it fails**

Run: `python -m unittest tests.test_meowfin_milestones -v`

- [ ] **Step 3: Implement warning card, force action, and runtime metadata rendering**

```javascript
if (fundamental.status === "content_too_large") {
  showLargeFilingWarning(fundamental);
}
```

- [ ] **Step 4: Verify UI contract and syntax**

Run: `python -m unittest tests.test_meowfin_milestones -v; node --check meowfin/static/app.js`

### Task 4: Configure and validate requested model

**Files:**
- Modify: `%USERPROFILE%/.codex/config.toml`

- [ ] **Step 1: Save current model configuration for rollback**

```powershell
Copy-Item $env:USERPROFILE\.codex\config.toml $env:TEMP\meowfin-codex-config-backup.toml
```

- [ ] **Step 2: Set `model = "gpt-5.6-sol"`**

- [ ] **Step 3: Run a minimal real CLI request**

Run: `codex exec --skip-git-repo-check --sandbox read-only --ephemeral - "Return exactly: OK"`

- [ ] **Step 4: Restore backup if the model is rejected; otherwise retain config**

### Task 5: META end-to-end verification

**Files:**
- Modify: `coho_meowfin/Lessons.md`
- Modify: `coho_meowfin/Milestones.md`

- [ ] **Step 1: Run full regression**

Run: `python -m unittest discover -s tests -q; python -m py_compile meowfin/app.py meowfin/sec_filings.py meowfin/generation.py; node --check meowfin/static/app.js`

- [ ] **Step 2: Restart local server on port 8091**

- [ ] **Step 3: Verify META warning API and POST a forced job**

Run: `Invoke-RestMethod http://127.0.0.1:8091/api/fundamentals/META`

- [ ] **Step 4: Record result and preservation behavior in Coho docs**
