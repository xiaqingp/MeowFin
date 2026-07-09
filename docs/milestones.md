# MeowFin Milestones

Last updated: 2026-07-08

Historical note: this file reflects the earlier GOOGL-first prototype plan. The current project baseline and execution state now live in `coho_meowfin/`.

## Current Status

- Milestone 1: Completed for the GOOGL prototype.
- Milestone 2: Completed as a first-pass snapshot/history system.
- Milestone 3: Mostly completed. Watchlist, quote refresh, and honest non-GOOGL handling work; full value reports for arbitrary tickers are still future work.
- Milestone 4: Completed as a first-pass deterministic value engine for GOOGL.
- Milestone 5: Completed. Codex CLI memo generation works through local npm `codex.cmd`, using logged-in local state and no OpenAI API key fallback.
- Milestone 6: Not started.

## Milestone 1: Sources And Evidence Layer

Goal: the system must know exactly which materials it read, which materials it excluded, and why.

Implemented:

- GOOGL source registry with company IR, SEC EDGAR, regulators, competitor/partner IR, Google RSS/blog candidates, and finance-media candidates.
- Every source item has `source`, `url`, `published_at`, `fetched_at`, `topic`, `body_read`, `body_chars`, `body_available`, `included`, `reason`, `summary`, `chinese_summary`, `key_facts`, and `impact_tags`.
- Title-only / body-missing items are excluded from formal analysis.
- Candidate/included/excluded counts are exposed to the UI.
- Included sources are capped at 10 for the first version.
- Evidence compression is rule-based, not model-based.
- Source health is exposed.
- Page distinguishes included vs excluded sources.

Current limits:

- Full-body extraction is basic HTML text extraction; PDFs are not parsed yet.
- Some primary-source seed items may rely on official summaries when body extraction fails.
- Finance media remains mostly candidate-only until full text can be read without paywall/title-only shortcuts.
- This layer is currently GOOGL-focused.

## Milestone 2: History And Review

Goal: support “compared with the last analysis” instead of pretending every run is independent.

Implemented:

- Report snapshots are saved under `meowfin/data/snapshots/{ticker}`.
- Snapshot stores generated time, valuation summary, source summary, and included source titles/tags.
- Next analysis compares included source changes and value status changes.
- First run explicitly says it is the initial thesis.
- Later runs show changed/new/removed evidence when available.
- Default review triggers are included.

Current limits:

- History comparison is still coarse; it compares source inclusion and value status, not every metric delta.
- Biweekly/monthly scheduled review is Milestone 6.

## Milestone 3: Dynamic Ticker And Watchlist

Goal: manage a local US-stock watchlist while keeping quote refresh separate from heavier analysis refresh.

Implemented:

- Add ticker from the search box.
- Persist watchlist in `meowfin/data/watchlist.json`.
- Click ticker to load the report page.
- Delete endpoint exists.
- Quote endpoint caches for 60 seconds.
- Frontend auto-refreshes quote every 60 seconds.
- Source/news/fundamentals/memo are manual only.
- Non-GOOGL tickers return an honest `data_insufficient` report with live/available quote instead of crashing or inventing valuation.

Current limits:

- Full value report is only implemented for GOOGL.
- AAPL/MSFT/AMZN/META/NVDA still need generic SEC companyfacts + IR/news pipeline.
- Non-GOOGL reports intentionally do not compute fair value, buy zone, peers, or metrics yet.

## Milestone 4: Value Analysis Engine

Goal: final conclusion must be driven by financial quality, valuation, safety margin, and evidence impact, not technical analysis.

Implemented for GOOGL:

- Financial metrics table with value, judgment, formula, period, tag, and original SEC URL.
- Fixed first-pass fair value range, ideal buy range, and acceptable buy range.
- `value_status` derivation: `buy_zone`, `near_buy_zone`, `watchlist`, `overvalued`, `data_insufficient`.
- Data confidence score based on included/primary/body-read sources.
- Evidence impact tags roll into risk adjustments.
- Thesis break conditions are explicit.
- UI and backend contain `no_technical_analysis: true`.
- Smoke check rejects K-line terms such as `k线`, `均线`, `支撑位`, `阻力位`, and `狙击点`.

Current limits:

- GOOGL valuation is still a first-pass deterministic model, not a full DCF.
- Generic company-quality/growth scoring is not implemented.
- Non-GOOGL does not calculate valuation until its data package exists.

## Milestone 5: Codex CLI Chinese Memo

Goal: generate a Chinese value-investing memo through local Codex CLI login state, not OpenAI Platform API key or LiteLLM.

Implemented:

- Reused the daily_stock_analysis Codex CLI pattern:
  - `codex exec`
  - `--skip-git-repo-check`
  - `--sandbox read-only`
  - `--color never`
  - `--ephemeral`
  - `--output-last-message`
  - prompt through stdin
- Does not use `OPENAI_API_KEY`.
- Does not use LiteLLM.
- Does not fallback to OpenAI API.
- Memo context sends compressed evidence extracts, not full article bodies.
- Each evidence extract includes `published_at`, `source`, `topic`, `title`, `url`, `chinese_summary`, `key_facts`, and `impact_tags`.
- Handles missing executable, login/auth, timeout, and process errors explicitly.
- On this machine, npm Codex CLI is installed at `C:\Users\surreal\AppData\Roaming\npm\codex.cmd`.
- MeowFin child env prepends `C:\Program Files\nodejs` and the npm global directory so `codex.cmd` can find `node`.
- Verified real GOOGL memo generation returned a Chinese memo.

Current limits:

- If the local Codex login expires, user must run `codex login` in a shell where npm Codex CLI works.
- Windows Store/AppX Codex executable in `C:\Program Files\WindowsApps\...` still fails with `Access is denied`; MeowFin now avoids it by preferring npm `codex.cmd`.

## Milestone 6: Daily Local Product

Goal: make the tool comfortable for daily use.

Not started:

- One-click refresh all watchlist.
- Source health dashboard polish.
- Settings page.
- Stable Tailscale startup script for this new app.
- Export Markdown/HTML.
- Value opportunity overview across watchlist.
- Scheduled source refresh.
- Memo cache invalidation based on new evidence.
- Generic multi-ticker full value pipeline.

## Verification

Current verification commands:

```powershell
python tests\test_meowfin_milestones.py
python meowfin\app.py --check
```

Current Codex CLI smoke:

```powershell
python -c "import sys,json; sys.path.insert(0,r'C:\Users\surreal\Documents\Finance\meowfin'); import app; app.load_dotenv(); r=app.build_report('GOOGL', force_refresh=True, save_snapshot=False); m=app.generate_codex_memo(r, timeout=90); print(json.dumps({'ok':m.get('ok'), 'memo_len':len(m.get('memo') or '')}, ensure_ascii=False, indent=2))"
```
