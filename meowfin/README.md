# MeowFin Value

Local US-stock value-investing research app.

## Run

Optional live-news setup:

```powershell
Copy-Item .env.example .env
notepad .env
```

Set `TAVILY_API_KEY` in `.env` if you want recent news search with body-content filtering.

```powershell
cd C:\Users\surreal\Documents\Finance
python meowfin\app.py --host 0.0.0.0 --port 8091
```

Or double-click:

```text
meowfin\start-meowfin.bat
```

Open:

```text
http://127.0.0.1:8091
```

Tailscale/LAN:

```text
http://<windows-tailscale-ip>:8091
```

## Smoke Check

```powershell
python meowfin\app.py --check
```

Expected:

```text
OK: MeowFin V1 smoke check passed
```

## Offline Generation

Generate the selected ticker with local Codex CLI login state:

```powershell
python meowfin\app.py --generate AAPL
```

Generate every ticker in `meowfin\data\watchlist.json`:

```powershell
python meowfin\app.py --generate-all
```

Optional local scheduler:

```powershell
python meowfin\app.py --scheduler --scheduler-interval-hours 24
```

The web frontend does not call Codex CLI directly. When you click `生成当前` or `生成全部`, the browser sends a job request to the local backend; the backend runs the offline pipeline and the page refreshes after the job finishes.

## Refresh Model

- Quote: cached for 60 seconds.
- Report/fundamentals/news: cached for 24 hours.
- Frontend refreshes quote every 60 seconds without regenerating the report.
- Optional scheduler can refresh full watchlist reports outside the browser.
- `Generate all` and the optional scheduler only use tickers currently in `meowfin\data\watchlist.json`.

## Watchlist Removal

- The default remove action only removes the ticker from the watchlist.
- Existing report, quote, news, profile, snapshot, and SQLite history files are kept.
- Removed tickers do not participate in `Generate all` or future automatic watchlist updates unless added back.

## News Rules

- News titles show `published_at`, not fetch time.
- `fetched_at` is displayed separately in the news section metadata.
- Title-only items are not analyzed.
- If `TAVILY_API_KEY` is set, MeowFin searches recent news and only includes items with usable body content and a published date.
- Official SEC/company releases can remain as thesis evidence even when they are older than the news window.

## Current Scope

- V1 can build SEC-based first-pass value reports for supported US tickers when SEC companyfacts has enough data.
- No K-line, moving average, support/resistance, sniper point, or short-term trading signal.
- No OpenAI API key required.
- Codex CLI generation uses local `codex` login state for offline memo generation.
- News ingestion uses generic SEC/profile/IR/peer/Tavily-backed source construction, but finance-media full-body ingestion is still a later upgrade.
