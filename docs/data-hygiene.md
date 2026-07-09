# MeowFin Data Hygiene

MeowFin uses DB-first persistence for business state. JSON files are still used for raw cache and legacy compatibility.

## SQLite Source Of Truth

Database:

```text
meowfin/data/meowfin.db
```

Business tables:

```text
watchlist       active ticker list and display order
profiles        normalized company profile seeds
latest_reports  latest generated report per ticker
reports         append-only report history
```

Default watchlist removal only marks/removes the ticker from the active watchlist flow. It does not erase profile rows, latest reports, report history, snapshots, or cache files.

## Legacy JSON Fallback

These older files remain readable when SQLite has no row yet:

```text
meowfin/data/watchlist.json
meowfin/data/profiles/{TICKER}.json
meowfin/data/report_{TICKER}.json
```

New default business writes go to SQLite. Explicit test/helper paths can still write JSON files.

## File-Backed Raw Cache

These files are disposable or rebuildable cache:

```text
meowfin/data/quote_{TICKER}.json
meowfin/data/news_{TICKER}.json
meowfin/data/market_stats_{TICKER}.json
data/cache/sec_edgar/*.json
```

SEC companyfacts files can be large and rate-limited to rebuild, so they stay file-backed for now.

## Generation Flow

```text
Generate current/all
  -> read active tickers from SQLite watchlist
  -> refresh quote/news/market raw cache as needed
  -> read SEC raw cache
  -> read profile from SQLite, then legacy JSON fallback
  -> call Codex CLI from backend only
  -> save latest report and report history to SQLite
```

Frontend report reads do not call Codex CLI. They load the latest report from SQLite, then legacy JSON fallback, then return an honest not-generated/data-insufficient state.
