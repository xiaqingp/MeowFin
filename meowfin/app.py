from __future__ import annotations

import argparse
import json
import math
import os
import re
import subprocess
import sys
import threading
import time
from datetime import datetime, timezone
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.error import URLError
from urllib.parse import unquote, urlparse
from urllib.request import Request, urlopen

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

import api_endpoints
import forecast_engine
import generation
import fundamental_analysis
import news_intelligence
import persistence
import research_pipeline
import research_api
import research_store
import runtime
import sec_filings
import valuation_engine
from meowfin import financial_candidates, financial_compiler, financial_migration, filing_fact_prompts
from meowfin.financial_templates import TEMPLATE_VERSION
from sources import build_sources, rank_source_candidates, select_included_sources, source_item

ROOT = Path(__file__).resolve().parent
STATIC = ROOT / "static"
DATA = PROJECT_ROOT / "data"
SEC_CACHE = DATA / "cache" / "sec_edgar"
APP_CACHE = ROOT / "data"
DB_PATH = APP_CACHE / "meowfin.db"
PROFILE_DIR = APP_CACHE / "profiles"

WATCHLIST = []
WATCHLIST_PATH = APP_CACHE / "watchlist.json"
USER_AGENT = "MeowFin/0.1 surreal@example.local"
QUOTE_TTL_SECONDS = 60
MARKET_STATS_TTL_SECONDS = 60 * 60
PROFILE_FIELD_MISSING = "待补充"
PROFILE_UNKNOWN_VALUES = {"", "unknown", "none", "null", "n/a", "na", "-"}
REPORT_TTL_SECONDS = 24 * 60 * 60
SEC_TTL_SECONDS = 7 * 24 * 60 * 60
JOBS: dict[str, dict] = {}
JOB_LOCK = threading.Lock()
RUNNING_TICKERS: set[str] = set()


def now_iso() -> str:
    return datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")


def load_dotenv() -> None:
    env_path = PROJECT_ROOT / ".env"
    if not env_path.exists():
        return
    for raw in env_path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


def http_json(url: str, timeout: int = 12) -> dict:
    req = Request(url, headers={"User-Agent": USER_AGENT, "Accept": "application/json"})
    with urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def cache_path(name: str) -> Path:
    APP_CACHE.mkdir(parents=True, exist_ok=True)
    safe = re.sub(r"[^A-Za-z0-9_.-]+", "_", name)
    return APP_CACHE / safe


def profile_path(ticker: str) -> Path:
    PROFILE_DIR.mkdir(parents=True, exist_ok=True)
    safe = re.sub(r"[^A-Za-z0-9_.-]+", "_", ticker.upper())
    return PROFILE_DIR / f"{safe}.json"


def display_company_name(name: str | None, fallback: str) -> str:
    value = (name or fallback).strip()
    if not value:
        return fallback
    if value.upper() != value:
        return value
    titled = value.title()
    suffixes = {
        " Inc.": " Inc.",
        " Llc": " LLC",
        " Ltd.": " Ltd.",
        " Corp.": " Corp.",
        " Co.": " Co.",
        " Plc": " PLC",
        " Nv": " NV",
        " Sa": " SA",
        " Adr": " ADR",
    }
    for old, new in suffixes.items():
        titled = titled.replace(old, new)
    return titled


def read_cache(name: str, ttl: int) -> dict | None:
    path = cache_path(name)
    if not path.exists() or time.time() - path.stat().st_mtime > ttl:
        return None
    return json.loads(path.read_text(encoding="utf-8"))


def write_cache(name: str, data: dict) -> dict:
    cache_path(name).write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    return data


def init_db() -> None:
    persistence.init_db(DB_PATH)
    research_store.init_research_schema(DB_PATH)


def save_report_record(report: dict) -> None:
    persistence.save_report_record(DB_PATH, report)


def load_latest_report_record(ticker: str) -> dict | None:
    return persistence.load_latest_report_record(DB_PATH, ticker)


def load_legacy_latest_report(ticker: str, ttl: int = REPORT_TTL_SECONDS) -> dict | None:
    return read_cache(f"report_{ticker.upper()}.json", ttl)


def load_latest_report(ticker: str) -> dict | None:
    latest = persistence.load_latest_report(DB_PATH, ticker)
    if latest:
        return latest
    legacy = load_legacy_latest_report(ticker)
    if legacy:
        return legacy
    return load_latest_report_record(ticker)


def load_watchlist(path: Path | None = None) -> list[str]:
    if path is not None:
        if not path.exists():
            return WATCHLIST[:]
        try:
            items = json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            return WATCHLIST[:]
        return [str(item).upper() for item in items if str(item).strip()]
    items = persistence.load_watchlist(DB_PATH)
    if items:
        return items
    legacy_path = WATCHLIST_PATH
    if not legacy_path.exists():
        return WATCHLIST[:]
    try:
        items = json.loads(legacy_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return WATCHLIST[:]
    return [str(item).upper() for item in items if str(item).strip()]


def save_watchlist(items: list[str], path: Path | None = None) -> list[str]:
    cleaned = persistence.clean_watchlist(items)
    if path is None:
        return persistence.save_watchlist(DB_PATH, cleaned)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(cleaned, ensure_ascii=False, indent=2), encoding="utf-8")
    return cleaned


def watchlist_items(items: list[str] | None = None) -> list[dict]:
    result = []
    for ticker in items or load_watchlist():
        profile = company_profile(ticker)
        result.append({
            "ticker": ticker,
            "company_name": profile.get("company_name") or ticker,
            "sector": profile.get("sector") or PROFILE_FIELD_MISSING,
            "industry": profile.get("industry") or PROFILE_FIELD_MISSING,
            "profile_status": profile.get("profile_status", "needs_review"),
            "profile_supported": bool(profile.get("profile_supported", True)),
            "unsupported_reason": profile.get("unsupported_reason"),
        })
    return result


def b(value: float | int | None) -> float | None:
    if value is None:
        return None
    return round(float(value) / 1_000_000_000, 2)


def pct(value: float | None) -> float | None:
    if value is None or not math.isfinite(value):
        return None
    return round(value * 100, 1)


def ratio(num: float | None, den: float | None) -> float | None:
    if num is None or den in (None, 0):
        return None
    return num / den


def fact_value(item: dict | float | int | None) -> float | int | None:
    if isinstance(item, dict):
        return item.get("val")
    return item


def derived_fact(value: float | int | None, tag: str, *sources: dict | None) -> dict:
    dated_sources = [source for source in sources if source and source.get("end")]
    latest_source = sorted(dated_sources, key=lambda source: (source.get("end", ""), source.get("filed", "")))[-1] if dated_sources else {}
    return {
        "val": value,
        "tag": tag,
        "end": latest_source.get("end"),
        "filed": latest_source.get("filed"),
    }


def safe_subtract(left: float | int | None, right: float | int | None) -> float | int | None:
    if left is None or right is None:
        return None
    return left - right


def latest_fact(facts: dict, tags: list[str], *, fy_only: bool = False) -> dict | None:
    us = facts.get("facts", {}).get("us-gaap", {})
    rows: list[dict] = []
    for tag in tags:
        units = us.get(tag, {}).get("units", {})
        for unit_rows in units.values():
            for row in unit_rows:
                if fy_only and row.get("fp") != "FY":
                    continue
                if row.get("form") not in {"10-K", "10-Q"}:
                    continue
                if row.get("val") is None:
                    continue
                rows.append({**row, "tag": tag})
    if not rows:
        return None
    return sorted(rows, key=lambda r: (r.get("end", ""), r.get("filed", "")))[-1]


def fact_rows(facts: dict, tags: list[str], *, forms: set[str] | None = None, fp: str | None = None, fy: int | None = None) -> list[dict]:
    us = facts.get("facts", {}).get("us-gaap", {})
    rows: list[dict] = []
    for tag in tags:
        units = us.get(tag, {}).get("units", {})
        for unit_rows in units.values():
            for row in unit_rows:
                if forms and row.get("form") not in forms:
                    continue
                if fp and row.get("fp") != fp:
                    continue
                if fy is not None and row.get("fy") != fy:
                    continue
                if row.get("val") is None:
                    continue
                rows.append({**row, "tag": tag})
    return rows


def latest_ytd_fact(facts: dict, tags: list[str]) -> dict | None:
    rows = []
    for row in fact_rows(facts, tags, forms={"10-Q"}):
        if row.get("fp") not in {"Q1", "Q2", "Q3"}:
            continue
        if not row.get("start") or not row.get("end"):
            continue
        rows.append(row)
    if not rows:
        return None
    latest_end = max(row.get("end", "") for row in rows)
    same_end = [row for row in rows if row.get("end") == latest_end]
    return sorted(same_end, key=lambda r: (r.get("filed", ""), fact_duration_days(r)))[-1]


def fact_duration_days(row: dict) -> int:
    try:
        start = datetime.fromisoformat(row.get("start", ""))
        end = datetime.fromisoformat(row.get("end", ""))
    except ValueError:
        return 0
    return (end - start).days


def comparable_ytd_fact(facts: dict, tags: list[str], current: dict | None) -> dict | None:
    if not current:
        return None
    candidates = fact_rows(facts, tags, forms={"10-Q"}, fp=current.get("fp"), fy=(current.get("fy") or 0) - 1)
    if not candidates:
        return None
    latest_end = max(row.get("end", "") for row in candidates)
    same_end = [row for row in candidates if row.get("end") == latest_end]
    return sorted(same_end, key=lambda r: (r.get("filed", ""), fact_duration_days(r)))[-1]


def ttm_fact(facts: dict, tags: list[str], label: str) -> dict | None:
    annual = latest_fact(facts, tags, fy_only=True)
    current_ytd = latest_ytd_fact(facts, tags)
    prior_ytd = comparable_ytd_fact(facts, tags, current_ytd)
    if not annual or not current_ytd or not prior_ytd:
        return None
    value = fact_value(annual) + fact_value(current_ytd) - fact_value(prior_ytd)
    return derived_fact(value, f"derived:TTM {label} = latest FY + current YTD - prior-year comparable YTD", annual, current_ytd, prior_ytd)


def sec_cache_json(name: str, url: str, ttl: int = SEC_TTL_SECONDS) -> dict:
    SEC_CACHE.mkdir(parents=True, exist_ok=True)
    path = SEC_CACHE / name
    if path.exists() and time.time() - path.stat().st_mtime <= ttl:
        return json.loads(path.read_text(encoding="utf-8"))
    data = http_json(url)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    return data


def sec_cache_text(name: str, url: str, ttl: int = SEC_TTL_SECONDS) -> str:
    SEC_CACHE.mkdir(parents=True, exist_ok=True)
    path = SEC_CACHE / f"{name}.txt"
    if path.exists() and time.time() - path.stat().st_mtime <= ttl:
        return path.read_text(encoding="utf-8", errors="replace")
    req = Request(url, headers={"User-Agent": USER_AGENT, "Accept": "text/html,application/xhtml+xml"})
    with urlopen(req, timeout=30) as response:
        data = response.read().decode("utf-8", errors="replace")
    path.write_text(data, encoding="utf-8")
    return data


def cik_for_ticker(ticker: str) -> str | None:
    ticker = ticker.upper()
    data = sec_cache_json("company_tickers.json", "https://www.sec.gov/files/company_tickers.json")
    for row in data.values():
        if str(row.get("ticker", "")).upper() == ticker:
            return str(row.get("cik_str", "")).zfill(10)
    return None


def load_sec_facts(ticker: str) -> dict | None:
    cik = cik_for_ticker(ticker)
    if not cik:
        return None
    return sec_cache_json(f"companyfacts_{cik}.json", f"https://data.sec.gov/api/xbrl/companyfacts/CIK{cik}.json")


def latest_filing_package(ticker: str, *, allow_large_filing: bool = False) -> dict | None:
    cik = cik_for_ticker(ticker)
    if not cik:
        return None
    return sec_filings.fetch_filing_package(
        ticker.upper(), cik,
        fetch_json=lambda url: sec_cache_json(sec_filings.cache_name(url), url),
        fetch_text=lambda url: sec_cache_text(sec_filings.cache_name(url), url),
        max_filing_text_chars=(sec_filings.MAX_FORCED_FILING_TEXT_CHARS if allow_large_filing else sec_filings.MAX_FILING_TEXT_CHARS),
    )


def company_profile(ticker: str, facts: dict | None = None) -> dict:
    facts = facts or load_sec_facts(ticker) or {}
    name = display_company_name(facts.get("entityName"), ticker.upper())
    persisted = read_profile_seed(ticker)
    if persisted:
        return {
            "company_name": persisted.get("company_name") or name,
            "sector": persisted.get("sector") or PROFILE_FIELD_MISSING,
            "industry": persisted.get("industry") or PROFILE_FIELD_MISSING,
            "business_summary": persisted.get("business_summary", ""),
            "cycle_type": persisted.get("cycle_type", "unknown"),
            "key_drivers": persisted.get("key_drivers", []),
            "peers": persisted.get("peers", []),
            "thesis_breaks": persisted.get("thesis_breaks", []),
            "profile_status": persisted.get("profile_status", "needs_review"),
            "profile_supported": bool(persisted.get("supported", True)),
            "unsupported_reason": persisted.get("unsupported_reason"),
            "profile": persisted,
        }
    if not facts:
        return {
            "company_name": name,
            "sector": "不适用",
            "industry": "不适用",
            "business_summary": "",
            "cycle_type": "unknown",
            "key_drivers": [],
            "peers": [],
            "thesis_breaks": ["没有可用 SEC companyfacts 时不做投资逻辑判断。"],
            "profile_status": "unsupported",
            "profile_supported": False,
            "unsupported_reason": "未找到可用 SEC companyfacts；可能不是可研究的美国上市普通股，或数据源暂不可用。",
        }
    return {
        "company_name": name,
        "sector": PROFILE_FIELD_MISSING,
        "industry": PROFILE_FIELD_MISSING,
        "business_summary": "",
        "cycle_type": "unknown",
        "key_drivers": [],
        "peers": [],
        "thesis_breaks": [
            "收入增长、利润率或自由现金流质量持续恶化。",
            "股本明显稀释或资产负债表风险上升。",
            "核心业务竞争优势被证据性削弱。",
            "价格长期高于正常化合理价值且没有安全边际。",
        ],
        "profile_status": "needs_review",
        "profile_supported": True,
        "unsupported_reason": None,
    }


def fetch_quote(ticker: str) -> dict:
    ticker = ticker.upper()
    cached = read_cache(f"quote_{ticker}.json", QUOTE_TTL_SECONDS)
    if cached and not str(cached.get("source", "")).startswith("fallback after quote fetch failed"):
        if "market_stats" not in cached:
            cached["market_stats"] = fetch_market_stats(ticker)
            write_cache(f"quote_{ticker}.json", cached)
        return cached
    url = f"https://query1.finance.yahoo.com/v8/finance/chart/{ticker}?range=1d&interval=1m"
    try:
        data = http_json(url)
        result = data["chart"]["result"][0]
        meta = result["meta"]
        quote = {
            "ticker": ticker,
            "price": meta.get("regularMarketPrice") or meta.get("previousClose"),
            "previous_close": meta.get("previousClose"),
            "currency": meta.get("currency", "USD"),
            "market_state": meta.get("marketState"),
            "source": "Yahoo chart API",
            "fetched_at": now_iso(),
        }
    except Exception as exc:
        quote = {
            "ticker": ticker,
            "price": None,
            "previous_close": None,
            "currency": "USD",
            "market_state": "unavailable",
            "source": f"quote unavailable after fetch failed: {type(exc).__name__}",
            "fetched_at": now_iso(),
        }
    quote["market_stats"] = fetch_market_stats(ticker)
    return write_cache(f"quote_{ticker}.json", quote)


def yahoo_raw_value(node: dict | None) -> float | None:
    if not isinstance(node, dict):
        return None
    raw = node.get("raw")
    if isinstance(raw, (int, float)) and math.isfinite(raw):
        return float(raw)
    return None


def fetch_market_stats(ticker: str) -> dict:
    ticker = ticker.upper()
    cached = read_cache(f"market_stats_{ticker}.json", MARKET_STATS_TTL_SECONDS)
    if cached:
        return cached
    url = (
        f"https://query1.finance.yahoo.com/v10/finance/quoteSummary/{ticker}"
        "?modules=defaultKeyStatistics,financialData,summaryDetail,price"
    )
    stats = {
        "trailing_pe": None,
        "forward_pe": None,
        "enterprise_value": None,
        "ebitda": None,
        "ev_to_ebitda": None,
        "market_cap": None,
        "shares": None,
        "source": "Yahoo quoteSummary unavailable",
        "fetched_at": now_iso(),
    }
    try:
        data = http_json(url, timeout=10)
        result = (data.get("quoteSummary", {}).get("result") or [{}])[0]
        key_stats = result.get("defaultKeyStatistics", {})
        financial = result.get("financialData", {})
        price = result.get("price", {})
        summary = result.get("summaryDetail", {})
        enterprise_value = yahoo_raw_value(key_stats.get("enterpriseValue"))
        ebitda = yahoo_raw_value(financial.get("ebitda"))
        ev_to_ebitda = yahoo_raw_value(key_stats.get("enterpriseToEbitda"))
        if ev_to_ebitda is None and enterprise_value is not None and ebitda not in (None, 0):
            ev_to_ebitda = enterprise_value / ebitda
        stats = {
            "trailing_pe": yahoo_raw_value(summary.get("trailingPE")) or yahoo_raw_value(key_stats.get("trailingPE")),
            "forward_pe": yahoo_raw_value(summary.get("forwardPE")) or yahoo_raw_value(key_stats.get("forwardPE")),
            "enterprise_value": enterprise_value,
            "ebitda": ebitda,
            "ev_to_ebitda": None if ev_to_ebitda is None else round(ev_to_ebitda, 2),
            "market_cap": yahoo_raw_value(price.get("marketCap")),
            "shares": yahoo_raw_value(key_stats.get("sharesOutstanding")),
            "source": "Yahoo quoteSummary",
            "fetched_at": now_iso(),
        }
    except Exception as exc:
        stats["source"] = f"Yahoo quoteSummary unavailable: {type(exc).__name__}"
    return write_cache(f"market_stats_{ticker}.json", stats)


def sec_financials(ticker: str) -> dict | None:
    facts = load_sec_facts(ticker)
    if not facts:
        return None
    revenue = latest_fact(facts, ["Revenues", "RevenueFromContractWithCustomerExcludingAssessedTax", "SalesRevenueNet"], fy_only=True)
    operating_income = latest_fact(facts, ["OperatingIncomeLoss"], fy_only=True)
    net_income = latest_fact(facts, ["NetIncomeLoss"], fy_only=True)
    ocf = latest_fact(facts, ["NetCashProvidedByUsedInOperatingActivities"], fy_only=True)
    capex = latest_fact(facts, ["PaymentsToAcquirePropertyPlantAndEquipment"], fy_only=True)
    assets = latest_fact(facts, ["Assets"])
    liabilities = latest_fact(facts, ["Liabilities"])
    equity = latest_fact(facts, ["StockholdersEquity"])
    shares = latest_fact(facts, ["EntityCommonStockSharesOutstanding"])
    eps = latest_fact(facts, ["EarningsPerShareDiluted"], fy_only=True)
    if shares is None and fact_value(net_income) is not None and fact_value(eps) not in (None, 0):
        shares = derived_fact(fact_value(net_income) / fact_value(eps), "derived:net_income / diluted_eps", net_income, eps)
    gross_profit = latest_fact(facts, ["GrossProfit"], fy_only=True)
    cost_of_revenue = latest_fact(facts, ["CostOfRevenue"], fy_only=True)
    if gross_profit is None and fact_value(revenue) is not None and fact_value(cost_of_revenue) is not None:
        gross_profit = derived_fact(fact_value(revenue) - fact_value(cost_of_revenue), "derived:revenue - cost_of_revenue", revenue, cost_of_revenue)
    debt_current = latest_fact(facts, ["DebtCurrent", "ShortTermBorrowings"])
    debt_long = latest_fact(facts, ["LongTermDebt", "LongTermDebtNoncurrent", "LongTermDebtAndFinanceLeaseObligationsNoncurrent"])
    debt_total = latest_fact(facts, ["DebtAndFinanceLeaseObligations", "LongTermDebtAndFinanceLeaseObligations"])
    debt_val = fact_value(debt_total)
    if debt_val is None:
        current_debt = fact_value(debt_current)
        long_debt = fact_value(debt_long)
        debt_val = current_debt + long_debt if current_debt is not None and long_debt is not None else long_debt or current_debt
    debt = derived_fact(debt_val, "derived:debt_from_sec_tags", debt_total, debt_current, debt_long)
    cash = latest_fact(facts, ["CashAndCashEquivalentsAtCarryingValue", "CashCashEquivalentsRestrictedCashAndRestrictedCashEquivalents"])
    invested_capital = None
    if fact_value(equity) is not None and fact_value(debt) is not None and fact_value(cash) is not None:
        invested_capital = fact_value(equity) + fact_value(debt) - fact_value(cash)
    pretax_income = latest_fact(facts, ["IncomeLossFromContinuingOperationsBeforeIncomeTaxesExtraordinaryItemsNoncontrollingInterest", "IncomeLossFromContinuingOperationsBeforeIncomeTaxesMinorityInterestAndIncomeLossFromEquityMethodInvestments"], fy_only=True)
    tax_rate = ratio(safe_subtract(fact_value(pretax_income), fact_value(net_income)), fact_value(pretax_income))
    ttm_net_income = ttm_fact(facts, ["NetIncomeLoss"], "net income")
    ttm_operating_income = ttm_fact(facts, ["OperatingIncomeLoss"], "operating income")
    ttm_depreciation = ttm_fact(facts, ["DepreciationDepletionAndAmortization", "DepreciationDepletionAndAmortizationPropertyPlantAndEquipment"], "depreciation and amortization")
    ttm_ebitda = None
    if fact_value(ttm_operating_income) is not None and fact_value(ttm_depreciation) is not None:
        ttm_ebitda = derived_fact(
            fact_value(ttm_operating_income) + fact_value(ttm_depreciation),
            "derived:TTM operating income + TTM depreciation and amortization",
            ttm_operating_income,
            ttm_depreciation,
        )

    values = {
        "revenue": revenue,
        "cost_of_revenue": cost_of_revenue,
        "gross_profit": gross_profit,
        "operating_income": operating_income,
        "net_income": net_income,
        "operating_cash_flow": ocf,
        "capex": capex,
        "free_cash_flow": derived_fact(safe_subtract(fact_value(ocf), fact_value(capex)), "derived:OCF - Capex", ocf, capex),
        "assets": assets,
        "liabilities": liabilities,
        "equity": equity,
        "shares": shares,
        "eps": eps,
        "debt": debt,
        "cash": cash,
        "invested_capital": derived_fact(invested_capital, "derived:equity + debt - cash", equity, debt, cash),
        "pretax_income": pretax_income,
        "tax_rate": tax_rate,
        "ttm_net_income": ttm_net_income,
        "ttm_operating_income": ttm_operating_income,
        "ttm_depreciation": ttm_depreciation,
        "ttm_ebitda": ttm_ebitda,
    }
    cik = cik_for_ticker(ticker)
    return {
        "ticker": ticker.upper(),
        "cik": cik,
        "entity": facts.get("entityName", ticker.upper()),
        "source_url": f"https://data.sec.gov/api/xbrl/companyfacts/CIK{cik}.json" if cik else "https://data.sec.gov/api/xbrl/companyfacts/",
        "values": values,
    }


def build_metrics(fin: dict, quote: dict) -> list[dict]:
    v = fin["values"]
    revenue = fact_value(v.get("revenue"))
    gross = fact_value(v.get("gross_profit"))
    op = fact_value(v.get("operating_income"))
    net = fact_value(v.get("net_income"))
    fcf = fact_value(v.get("free_cash_flow"))
    assets = fact_value(v.get("assets"))
    equity = fact_value(v.get("equity"))
    debt = fact_value(v.get("debt"))
    invested = fact_value(v.get("invested_capital"))
    shares = fact_value(v.get("shares"))
    price = quote.get("price")
    market_cap = price * shares if price is not None and shares is not None else None
    tax_rate = v.get("tax_rate")
    ebit_after_tax = op * (1 - tax_rate) if op is not None and tax_rate is not None else None
    fcf_yield = pct(ratio(fcf, market_cap))

    return [
        metric("毛利率 Gross Margin", pct(ratio(gross, revenue)), judge_margin(pct(ratio(gross, revenue))), f"Gross Profit / Total Revenue = {b(gross)}B / {b(revenue)}B", v.get("gross_profit"), fin),
        metric("营业利润率 Operating Margin", pct(ratio(op, revenue)), judge_margin(pct(ratio(op, revenue))), f"Operating Income / Total Revenue = {b(op)}B / {b(revenue)}B", v.get("operating_income"), fin),
        metric("净利率 Net Margin", pct(ratio(net, revenue)), judge_margin(pct(ratio(net, revenue))), f"Net Income / Total Revenue = {b(net)}B / {b(revenue)}B", v.get("net_income"), fin),
        metric("ROE", pct(ratio(net, equity)), judge_return(pct(ratio(net, equity))), f"Net Income / Equity = {b(net)}B / {b(equity)}B", v.get("equity"), fin),
        metric("ROIC", pct(ratio(ebit_after_tax, invested)), judge_return(pct(ratio(ebit_after_tax, invested))), f"EBIT after tax / Invested Capital = {b(ebit_after_tax)}B / {b(invested)}B", v.get("invested_capital"), fin),
        metric("FCF Margin", pct(ratio(fcf, revenue)), judge_margin(pct(ratio(fcf, revenue))), f"Free Cash Flow / Revenue = {b(fcf)}B / {b(revenue)}B", v.get("free_cash_flow"), fin),
        metric("债务 / 资产", pct(ratio(debt, assets)), judge_debt(pct(ratio(debt, assets))), f"Total Debt / Assets = {b(debt)}B / {b(assets)}B", v.get("debt"), fin),
        metric("FCF Yield", fcf_yield, judge_fcf_yield(fcf_yield), f"Free Cash Flow / Market Cap = {b(fcf)}B / {b(market_cap)}B", {"tag": "derived:quote_price * SEC_shares"}, fin),
    ]


def judge_margin(value: float | None) -> str:
    if value is None:
        return "数据不足"
    if value >= 30:
        return "强"
    if value >= 15:
        return "中等"
    return "偏弱"


def judge_return(value: float | None) -> str:
    if value is None:
        return "数据不足"
    if value >= 20:
        return "强"
    if value >= 10:
        return "中等"
    return "偏弱"


def judge_debt(value: float | None) -> str:
    if value is None:
        return "数据不足"
    if value <= 25:
        return "低"
    if value <= 50:
        return "可控"
    return "偏高"


def judge_fcf_yield(value: float | None) -> str:
    if value is None:
        return "数据不足"
    if value >= 5:
        return "有吸引力"
    if value >= 3:
        return "一般"
    return "偏低"


def metric(name: str, value: float | None, judgment: str, formula: str, source: dict, fin: dict | None = None) -> dict:
    source = source or {}
    return {
        "name": name,
        "value": None if value is None else f"{value}%",
        "judgment": judgment,
        "formula": formula,
        "source_tag": source.get("tag"),
        "period_end": source.get("end"),
        "filed": source.get("filed"),
        "source_url": (fin or {}).get("source_url", "https://data.sec.gov/api/xbrl/companyfacts/"),
    }


def fetch_tavily_news(ticker: str, profile: dict | None = None) -> list[dict]:
    key = os.environ.get("TAVILY_API_KEY")
    if not key:
        return []
    profile = profile or {}
    company_name = profile.get("company_name") or ticker
    keywords = " ".join((profile.get("key_drivers") or [])[:5])
    industry = profile.get("industry") or ""
    payload = json.dumps({
        "query": f"{ticker} {company_name} {industry} {keywords} earnings financial results guidance valuation latest news",
        "topic": "news",
        "days": 7,
        "max_results": 12,
        "include_raw_content": True,
    }).encode("utf-8")
    req = Request(
        "https://api.tavily.com/search",
        data=payload,
        headers={"Content-Type": "application/json", "Authorization": f"Bearer {key}", "User-Agent": USER_AGENT},
        method="POST",
    )
    try:
        with urlopen(req, timeout=20) as resp:
            data = json.loads(resp.read().decode("utf-8"))
    except (URLError, TimeoutError, OSError, ValueError):
        return []

    items = []
    seen = set()
    for row in data.get("results", []):
        url = row.get("url")
        title = row.get("title")
        published = row.get("published_date") or row.get("published_at")
        body = row.get("raw_content") or row.get("content")
        key_tuple = (title or "").lower()[:80], url
        if not title or not url or key_tuple in seen:
            continue
        seen.add(key_tuple)
        included = bool(published and body and len(body) > 500)
        item = source_item(
            title=title,
            url=url,
            source=row.get("source") or urlparse(url).netloc,
            published_at=published,
            topic="finance",
            summary=body or row.get("content") or "",
            included=included,
            reason="有正文、发布时间和关键事实，纳入 thesis 复核" if included else "缺少发布时间或可用正文，不纳入分析",
        )
        items.append(item)
        if len([x for x in items if x["included"]]) >= 10:
            break
    return items


def usable_key_facts(item: dict) -> list[str]:
    facts = [str(fact).strip() for fact in (item.get("key_facts") or []) if str(fact).strip()]
    if not facts:
        return []
    junk_markers = [
        "entering text into the input field",
        "search for symbols",
        "join the community",
        "create your free account",
        "subscribe now",
        "accessibility menu",
        "report ad",
        "skip to main content",
        "exclusive news, data and analytics",
    ]
    usable = []
    for fact in facts:
        lower = fact.lower()
        if any(marker in lower for marker in junk_markers):
            continue
        if len(re.sub(r"[^A-Za-z0-9\u4e00-\u9fff]", "", fact)) < 24:
            continue
        usable.append(fact)
    return usable


def news_items(ticker: str, *, profile: dict | None = None, force_refresh: bool = False) -> dict:
    cached = None if force_refresh else read_cache(f"news_{ticker}.json", REPORT_TTL_SECONDS)
    if cached:
        return cached
    profile = profile or company_profile(ticker)
    cik = cik_for_ticker(ticker)
    fetched = fetch_tavily_news(ticker, profile)
    registry = build_sources(ticker, profile, cik, SEC_CACHE)
    combined = select_news_items(fetched + registry["items"])
    candidate_count = registry.get("summary", {}).get("candidate_count", len(registry["items"])) + len(fetched)
    included_count = len([x for x in combined if x.get("included")])
    result = {
        "window": registry["window"],
        "fetched_at": now_iso(),
        "summary": {
            "candidate_count": candidate_count,
            "included_count": included_count,
            "excluded_count": max(candidate_count - included_count, 0),
        },
        "source_health": registry.get("source_health", []),
        "items": combined,
    }
    return write_cache(f"news_{ticker}.json", result)


def select_news_items(items: list[dict], limit: int = 10) -> list[dict]:
    scored = rank_source_candidates([
        {
            **item,
            "key_facts": usable_key_facts(item),
            "eligible_for_analysis": bool(
                item.get("eligible_for_analysis", item.get("included", False))
                and usable_key_facts(item)
            ),
        }
        for item in items
    ])
    picked = select_included_sources([item for item in scored if item.get("eligible_for_analysis")], limit=limit)
    selected = {item.get("url") for item in picked}
    excluded = []
    for item in scored:
        if item.get("url") in selected:
            continue
        if item.get("included") and not item.get("key_facts"):
            item = {**item, "included": False, "reason": "缺少可追溯关键事实，不纳入正式分析"}
        elif item.get("eligible_for_analysis"):
            item = {**item, "included": False, "reason": f"有可用内容，但本轮综合分 {item['selection_score']} 未进入 Top {limit}；" + "；".join(item.get("selection_reasons", [])[:3])}
        excluded.append(item)
    return picked + excluded

def model_range(values: list[float | None]) -> list[float] | None:
    cleaned = [round(float(value), 2) for value in values if value is not None and math.isfinite(float(value)) and value > 0]
    if not cleaned:
        return None
    return [min(cleaned), max(cleaned)]


def value_signal(price: float | None, result_range: list[float] | None) -> str:
    if price is None or not result_range:
        return "unknown"
    if price <= result_range[0]:
        return "bullish"
    if price <= result_range[1]:
        return "neutral"
    return "bearish"


def format_range_text(result_range: list[float] | None) -> str:
    if not result_range:
        return "数据不足"
    low, high = result_range
    left = "-" if low is None else f"${low}"
    right = "-" if high is None else f"${high}"
    return f"{left} - {right}"


def build_model(
    model_id: str,
    name: str,
    result_range: list[float] | None,
    signal: str,
    summary: str,
    formula: str,
    inputs: dict,
    interpretation: list[str],
    limitations: list[str],
    result_value: float | None = None,
) -> dict:
    return {
        "id": model_id,
        "name": name,
        "result_range": result_range,
        "result_value": None if result_value is None else round(float(result_value), 2),
        "signal": signal,
        "summary": summary,
        "calculation": {"formula": formula, "inputs": inputs},
        "interpretation": interpretation,
        "limitations": limitations,
    }


def dcf_value(base_cash_flow: float, stage1_growth: float, stage2_growth: float, terminal_growth: float, discount_rate: float, years_1: int = 5, years_2: int = 5) -> float | None:
    if base_cash_flow <= 0 or discount_rate <= terminal_growth:
        return None
    pv = 0.0
    for year in range(1, years_1 + 1):
        cash_flow = base_cash_flow * (1 + stage1_growth) ** year
        pv += cash_flow / (1 + discount_rate) ** year
    stage1_final = base_cash_flow * (1 + stage1_growth) ** years_1
    for year in range(1, years_2 + 1):
        cash_flow = stage1_final * (1 + stage2_growth) ** year
        pv += cash_flow / (1 + discount_rate) ** (years_1 + year)
    final_cash_flow = stage1_final * (1 + stage2_growth) ** years_2
    terminal_value = final_cash_flow * (1 + terminal_growth) / (discount_rate - terminal_growth)
    return pv + terminal_value / (1 + discount_rate) ** (years_1 + years_2)


def valuation_inputs(quote: dict, fin: dict) -> dict:
    price = quote.get("price")
    market_stats = quote.get("market_stats") or {}
    v = fin.get("values", {})
    fcf = fact_value(v.get("free_cash_flow"))
    net_income = fact_value(v.get("net_income"))
    ttm_net_income = fact_value(v.get("ttm_net_income"))
    revenue = fact_value(v.get("revenue"))
    equity = fact_value(v.get("equity"))
    shares = fact_value(v.get("shares"))
    debt = fact_value(v.get("debt"))
    cash = fact_value(v.get("cash"))
    market_cap = fact_value(v.get("market_cap"))
    if market_cap is None and price is not None and shares is not None:
        market_cap = price * shares
    eps = fact_value(v.get("eps"))
    if eps is None and net_income is not None and shares not in (None, 0):
        eps = net_income / shares
    ocf = fact_value(v.get("operating_cash_flow"))
    capex = fact_value(v.get("capex"))
    enterprise_value = market_stats.get("enterprise_value")
    if enterprise_value is None and market_cap is not None:
        enterprise_value = market_cap + (debt or 0) - (cash or 0)
    ebitda = market_stats.get("ebitda") or fact_value(v.get("ttm_ebitda"))
    ev_to_ebitda = market_stats.get("ev_to_ebitda")
    if ev_to_ebitda is None and enterprise_value is not None and ebitda not in (None, 0):
        ev_to_ebitda = enterprise_value / ebitda
    trailing_pe = market_stats.get("trailing_pe")
    if trailing_pe is None and market_cap is not None and ttm_net_income not in (None, 0):
        trailing_pe = market_cap / ttm_net_income
    return {
        "price": price,
        "free_cash_flow": fcf,
        "net_income": net_income,
        "ttm_net_income": ttm_net_income,
        "revenue": revenue,
        "equity": equity,
        "shares": shares,
        "market_cap": market_cap,
        "eps": eps,
        "operating_cash_flow": ocf,
        "capex": capex,
        "trailing_pe": None if trailing_pe is None else round(trailing_pe, 1),
        "forward_pe": market_stats.get("forward_pe"),
        "enterprise_value": enterprise_value,
        "ebitda": ebitda,
        "ev_to_ebitda": None if ev_to_ebitda is None else round(ev_to_ebitda, 1),
        "market_stats_source": market_stats.get("source"),
        "ttm_source": "SEC derived TTM: latest FY + current YTD - prior-year comparable YTD" if ttm_net_income is not None else None,
    }


def calculate_conservative_fcf_floor(inputs: dict) -> dict:
    fcf = inputs["free_cash_flow"]
    shares = inputs["shares"]
    result_range = None
    if fcf is not None and shares not in (None, 0) and fcf > 0:
        fcf_per_share = fcf / shares
        result_range = model_range([fcf_per_share * 16, fcf_per_share * 24])
    return build_model(
        "conservative_fcf_floor",
        "Conservative FCF Floor",
        result_range,
        value_signal(inputs["price"], result_range),
        "使用当前自由现金流和低倍数估算保守地板，不作为正常化合理价值。",
        "current FCF per share * 16-24",
        {"free_cash_flow": fcf, "shares": shares, "multiples": [16, 24]},
        [
            "如果 AI 或基础设施 capex 变成长期维护成本，这个模型权重会上升。",
            "这个区间回答的是最保守现金流地板，而不是高质量公司的主合理价值。",
        ],
        [
            "会低估高 ROIC、仍在增长的公司。",
            "不区分 growth capex 和 maintenance capex。",
        ],
    )


def calculate_owner_earnings_value(inputs: dict) -> dict:
    revenue = inputs["revenue"]
    ocf = inputs["operating_cash_flow"]
    capex = inputs["capex"]
    shares = inputs["shares"]
    capex_ratio = ratio(capex, revenue)
    maintenance_capex_ratio = None if capex_ratio is None else min(capex_ratio, 0.12)
    maintenance_capex = revenue * maintenance_capex_ratio if revenue is not None and maintenance_capex_ratio is not None else None
    owner_earnings = ocf - maintenance_capex if ocf is not None and maintenance_capex is not None else None
    ebitda = inputs.get("ebitda")
    bridge = {
        "ebitda": ebitda,
        "operating_cash_flow": ocf,
        "reported_capex": capex,
        "estimated_maintenance_capex": maintenance_capex,
        "owner_earnings": owner_earnings,
        "comment": "EBITDA is shown only as a bridge; Buffett-style owner earnings subtract required reinvestment.",
    }
    result_range = None
    if owner_earnings is not None and owner_earnings > 0 and shares not in (None, 0):
        owner_per_share = owner_earnings / shares
        result_range = model_range([owner_per_share * 22, owner_per_share * 30])
    return build_model(
        "owner_earnings",
        "Owner Earnings / Buffett-style",
        result_range,
        value_signal(inputs["price"], result_range),
        "用经营现金流扣除估算维护性资本开支，估算正常化可分配现金流能力。",
        "owner earnings = operating cash flow - estimated maintenance capex",
        {
            "operating_cash_flow": ocf,
            "revenue": revenue,
            "reported_capex": capex,
            "reported_capex_to_revenue": capex_ratio,
            "maintenance_capex_ratio": maintenance_capex_ratio,
            "estimated_maintenance_capex": maintenance_capex,
            "owner_earnings": owner_earnings,
            "owner_earnings_yield_pct": pct(ratio(owner_earnings, inputs.get("market_cap"))),
            "owner_earnings_multiple": round(ratio(inputs.get("market_cap"), owner_earnings), 1) if ratio(inputs.get("market_cap"), owner_earnings) is not None else None,
            "ebitda": ebitda,
            "ev_to_ebitda": inputs.get("ev_to_ebitda"),
            "ebitda_to_owner_earnings_bridge": bridge,
            "multiples": [22, 30],
        },
        [
            "适合当前 capex 可能包含增长投资的公司。",
            "如果 AI 基础设施投入能转化为未来收入和利润，这个模型比当前 FCF floor 更贴近正常盈利能力。",
        ],
        [
            "维护性资本开支是估算值，不是 SEC 直接披露值。",
            "如果高 capex 变成永久维护成本，这个模型会高估价值。",
        ],
    )


def calculate_multistage_dcf(inputs: dict) -> tuple[dict, dict]:
    fcf = inputs["free_cash_flow"]
    owner = None
    owner_model = calculate_owner_earnings_value(inputs)
    owner_inputs = owner_model["calculation"]["inputs"]
    owner = owner_inputs.get("owner_earnings")
    base_cash_flow = owner if owner is not None and owner > 0 else fcf
    shares = inputs["shares"]
    scenarios = {"bear": None, "base": None, "bull": None}
    if base_cash_flow is not None and base_cash_flow > 0:
        bear_base = max((fcf or base_cash_flow) * 0.9, base_cash_flow * 0.75)
        scenarios = {
            "bear": {
                "value": dcf_value(bear_base, 0.03, 0.02, 0.02, 0.105),
                "assumptions": {"base_cash_flow": bear_base, "stage1_growth": 0.03, "stage2_growth": 0.02, "terminal_growth": 0.02, "discount_rate": 0.105},
            },
            "base": {
                "value": dcf_value(base_cash_flow, 0.08, 0.04, 0.025, 0.095),
                "assumptions": {"base_cash_flow": base_cash_flow, "stage1_growth": 0.08, "stage2_growth": 0.04, "terminal_growth": 0.025, "discount_rate": 0.095},
            },
            "bull": {
                "value": dcf_value(max(base_cash_flow, (inputs["net_income"] or 0) * 0.95), 0.11, 0.05, 0.03, 0.085),
                "assumptions": {"base_cash_flow": max(base_cash_flow, (inputs["net_income"] or 0) * 0.95), "stage1_growth": 0.11, "stage2_growth": 0.05, "terminal_growth": 0.03, "discount_rate": 0.085},
            },
        }
    per_share = {}
    for name, data in scenarios.items():
        value = data.get("value") if isinstance(data, dict) else None
        per_share[name] = None if value is None or shares in (None, 0) else round(value / shares, 2)
    expected_value = None
    if all(isinstance(scenarios[key], dict) and scenarios[key].get("value") for key in ["bear", "base", "bull"]):
        expected_value = scenarios["bear"]["value"] * 0.2 + scenarios["base"]["value"] * 0.6 + scenarios["bull"]["value"] * 0.2
    probability_weighted = None if expected_value is None or shares in (None, 0) else round(expected_value / shares, 2)
    result_range = model_range([per_share["bear"], per_share["bull"]])
    scenario_dcf = {
        "bear": {**scenarios["bear"], "per_share": per_share["bear"]} if isinstance(scenarios["bear"], dict) else None,
        "base": {**scenarios["base"], "per_share": per_share["base"]} if isinstance(scenarios["base"], dict) else None,
        "bull": {**scenarios["bull"], "per_share": per_share["bull"]} if isinstance(scenarios["bull"], dict) else None,
        "probability_weighted_value": probability_weighted,
    }
    model = build_model(
        "multistage_dcf",
        "Multi-stage DCF / Damodaran-style",
        result_range,
        value_signal(inputs["price"], result_range),
        "用 Bear/Base/Bull 三阶段现金流折现，把增长、折现率和终值假设显式拆开。",
        "PV of stage 1 cash flows + stage 2 cash flows + terminal value",
        {"scenario_dcf": scenario_dcf},
        [
            "适合展示当前价格需要哪些增长和折现率假设支持。",
            "概率加权值用于 sanity check，不作为精确目标价。",
        ],
        [
            "对 discount rate 和 terminal growth 非常敏感。",
            "新闻和财报改变增长假设时，结果会显著变化。",
        ],
        result_value=probability_weighted,
    )
    return model, scenario_dcf


def calculate_eps_multiple_check(inputs: dict) -> dict:
    eps = inputs["eps"]
    result_range = model_range([eps * 22, eps * 30]) if eps is not None and eps > 0 else None
    return build_model(
        "eps_multiple",
        "EPS Multiple Sanity Check",
        result_range,
        value_signal(inputs["price"], result_range),
        "用盈利和合理 PE 区间做市场常用 sanity check。",
        "diluted EPS * 22-30",
        {"eps": eps, "multiples": [22, 30]},
        [
            "对高利润率、高 ROIC 公司，比低倍 FCF 更贴近市场定价方式。",
            "用于检查 DCF 或 owner earnings 是否过度保守。",
        ],
        [
            "EPS 不等于现金流。",
            "如果利润率不可持续，会高估价值。",
        ],
    )


def calculate_relative_valuation(inputs: dict) -> dict:
    market_cap = inputs["market_cap"]
    net_income = inputs["net_income"]
    revenue = inputs["revenue"]
    equity = inputs["equity"]
    fcf = inputs["free_cash_flow"]
    enterprise_value = inputs.get("enterprise_value")
    ebitda = inputs.get("ebitda")
    ev_to_ebitda = inputs.get("ev_to_ebitda")
    pe = round(ratio(market_cap, net_income), 1) if ratio(market_cap, net_income) is not None else None
    ps = round(ratio(market_cap, revenue), 1) if ratio(market_cap, revenue) is not None else None
    pb = round(ratio(market_cap, equity), 1) if ratio(market_cap, equity) is not None else None
    ev_to_sales = round(ratio(enterprise_value, revenue), 1) if ratio(enterprise_value, revenue) is not None else None
    fcf_yield = pct(ratio(fcf, market_cap))
    if fcf_yield is None:
        signal = "unknown"
        summary = "相对估值数据不足。"
    elif fcf_yield >= 5:
        signal = "bullish"
        summary = "现金流收益率有吸引力，相对估值不贵。"
    elif fcf_yield >= 3:
        signal = "neutral"
        summary = "现金流收益率一般，需要结合质量和增长判断。"
    else:
        signal = "bearish"
        summary = "FCF Yield 偏低，当前价格已经反映较高乐观预期。"
    return build_model(
        "relative_valuation",
        "Relative Valuation",
        None,
        signal,
        summary,
        "FY PE, TTM PE, Forward PE, EV/EBITDA, EV/Sales, P/S, P/B, FCF yield review",
        {
            "fy_pe": pe,
            "ttm_pe": inputs.get("trailing_pe"),
            "forward_pe": inputs.get("forward_pe"),
            "ev_to_ebitda": ev_to_ebitda,
            "ev_to_sales": ev_to_sales,
            "enterprise_value": enterprise_value,
            "ebitda": ebitda,
            "ps": ps,
            "pb": pb,
            "fcf_yield_pct": fcf_yield,
        },
        [
            "用于判断当前价格是否已经明显不便宜。",
            "可作为 DCF 和 owner earnings 的交叉验证。",
        ],
        [
            "同行选择和市场整体估值会影响判断。",
            "市场整体高估时，相对估值可能集体偏高。",
        ],
    )


def synthesize_valuation_ranges(models: list[dict], scenario_dcf: dict) -> dict:
    by_id = {model["id"]: model for model in models}
    floor = by_id["conservative_fcf_floor"].get("result_range")
    owner_range = by_id["owner_earnings"].get("result_range")
    eps_range = by_id["eps_multiple"].get("result_range")
    dcf_base = (scenario_dcf.get("base") or {}).get("per_share")
    dcf_bull = (scenario_dcf.get("bull") or {}).get("per_share")
    fair = model_range([
        (owner_range or [None])[0],
        (owner_range or [None, None])[-1],
        (eps_range or [None])[0],
        (eps_range or [None, None])[-1],
        dcf_base,
    ])
    optimistic = model_range([
        (eps_range or [None, None])[-1],
        dcf_bull,
    ])
    if fair and optimistic and optimistic[0] < fair[1]:
        optimistic[0] = fair[1]
    return {"conservative_floor_range": floor, "normalized_fair_value_range": fair, "optimistic_value_range": optimistic}


def build_valuation_basis(inputs: dict, ranges: dict, models: list[dict]) -> tuple[dict, str]:
    latest_fy_pe = round(ratio(inputs.get("market_cap"), inputs.get("net_income")), 1) if ratio(inputs.get("market_cap"), inputs.get("net_income")) is not None else None
    owner_model = next((model for model in models if model.get("id") == "owner_earnings"), {})
    owner_inputs = (owner_model.get("calculation") or {}).get("inputs") or {}
    owner_multiple = owner_inputs.get("owner_earnings_multiple")
    normalized_fair = ranges.get("normalized_fair_value_range")
    normalized_mid = sum(normalized_fair) / 2 if normalized_fair else None
    normalized_cycle_pe = round(ratio(normalized_mid, inputs.get("eps")), 1) if ratio(normalized_mid, inputs.get("eps")) is not None else None
    basis = {
        "latest_fy_pe": {
            "value": latest_fy_pe,
            "source": "SEC latest fiscal year net income / EPS",
            "meaning": "上一完整财年的静态盈利估值；对盈利快速变化的周期股会滞后。",
        },
        "ttm_pe": {
            "value": inputs.get("trailing_pe"),
            "source": inputs.get("ttm_source") or inputs.get("market_stats_source") or "market data",
            "meaning": "最近 12 个月盈利口径；用于观察当前利润恢复是否已经进入数字。",
        },
        "forward_pe": {
            "value": inputs.get("forward_pe"),
            "source": inputs.get("market_stats_source") or "analyst estimate",
            "meaning": "未来 12 个月预期盈利口径；这是预测，不是财报事实。",
        },
        "ev_to_ebitda": {
            "value": inputs.get("ev_to_ebitda"),
            "source": inputs.get("market_stats_source") if inputs.get("market_stats_source") == "Yahoo quoteSummary" else "SEC-derived enterprise value and TTM EBITDA",
            "meaning": "企业价值相对 EBITDA；适合资本结构和同行比较，但不能替代 owner earnings。",
        },
        "owner_earnings_multiple": {
            "value": owner_multiple,
            "source": "SEC operating cash flow minus estimated maintenance capex",
            "meaning": "Buffett-style 现金所有者收益倍数；对重资产公司比 EBITDA 更严格。",
        },
        "normalized_cycle_pe": {
            "value": normalized_cycle_pe,
            "source": "derived from owner earnings normalized value",
            "meaning": "用正常化合理价值中点相对最新 FY EPS 做 sanity check；不是精确市场 P/E。",
        },
    }
    explanation = (
        "FY P/E、TTM P/E 和 Forward P/E 可能差很多：FY P/E 使用上一完整财年利润，"
        "TTM P/E 反映最近 12 个月，Forward P/E 反映市场预期。对 MU 这类周期股，"
        "估值判断必须同时看利润恢复原因、EV/EBITDA、owner earnings 和正常化周期盈利。"
    )
    return basis, explanation


def derive_price_zones(price: float | None, fair: list[float] | None, optimistic: list[float] | None) -> tuple[list[dict], str, str, str]:
    if not fair:
        return [], "data_insufficient", "数据不足", "估值数据不足，不能可靠判断安全边际。"
    zones = [
        {"id": "clear_buy_research_zone", "range": [None, round(fair[0] * 0.9, 2)], "label": "明确买入研究区", "action": "可积极研究，安全边际较充足。"},
        {"id": "value_watch_zone", "range": [round(fair[0] * 0.9, 2), round(fair[0] * 1.1, 2)], "label": "重点观察区", "action": "进入合理价值下半区，可结合新闻和财报继续验证。"},
        {"id": "near_fair_but_thin_safety", "range": [round(fair[0] * 1.1, 2), fair[1]], "label": "合理但安全边际变薄", "action": "更适合观察，不适合追高。"},
        {"id": "overvalued_do_not_chase", "range": [fair[1], None], "label": "偏贵/不追高", "action": "高于正常化合理价值，等待更好价格。"},
    ]
    if price is None:
        return zones, "price_unavailable", "价格不可用", "当前价格不可用，无法判断价格位置。"
    optimistic_high = optimistic[1] if optimistic else fair[1]
    if price <= zones[0]["range"][1]:
        return zones, "buy_zone", "进入买入研究区", "当前价低于正常化合理价值下沿并有安全边际。"
    if price <= zones[1]["range"][1]:
        return zones, "near_buy_zone", "重点观察区", "当前价接近正常化合理价值下沿。"
    if price <= fair[1]:
        return zones, "watchlist", "合理区间内", "当前价位于正常化合理价值区间内，但安全边际不厚。"
    if price <= optimistic_high:
        return zones, "overvalued", "偏贵", "当前价高于正常化合理价值，接近乐观情景。"
    return zones, "overvalued", "估值偏贵", "当前价高于乐观情景区间，缺少安全边际。"


def valuation(quote: dict, fin: dict) -> dict:
    inputs = valuation_inputs(quote, fin)
    price = inputs["price"]
    models = [
        calculate_conservative_fcf_floor(inputs),
        calculate_owner_earnings_value(inputs),
    ]
    dcf_model, scenario_dcf = calculate_multistage_dcf(inputs)
    models.extend([
        dcf_model,
        calculate_eps_multiple_check(inputs),
        calculate_relative_valuation(inputs),
    ])
    ranges = synthesize_valuation_ranges(models, scenario_dcf)
    fair = ranges["normalized_fair_value_range"]
    floor = ranges["conservative_floor_range"]
    optimistic = ranges["optimistic_value_range"]
    price_zones, status_code, status_label, price_summary = derive_price_zones(price, fair, optimistic)
    ideal_buy = [None, round(fair[0] * 0.9, 2)] if fair else None
    acceptable_buy = [round(fair[0] * 0.9, 2), round(fair[0] * 1.1, 2)] if fair else None
    margin_to_high = round((fair[1] - price) / fair[1] * 100, 1) if price is not None and fair else None
    distance_to_ideal = round((price - ideal_buy[1]) / price * 100, 1) if price not in (None, 0) and ideal_buy else None
    valuation_ratios = {
        "fcf_yield_pct": pct(ratio(inputs["free_cash_flow"], inputs["market_cap"])),
        "pe": round(ratio(inputs["market_cap"], inputs["net_income"]), 1) if ratio(inputs["market_cap"], inputs["net_income"]) is not None else None,
        "fy_pe": round(ratio(inputs["market_cap"], inputs["net_income"]), 1) if ratio(inputs["market_cap"], inputs["net_income"]) is not None else None,
        "ttm_pe": inputs.get("trailing_pe"),
        "forward_pe": inputs.get("forward_pe"),
        "ev_to_ebitda": inputs.get("ev_to_ebitda"),
        "ps": round(ratio(inputs["market_cap"], inputs["revenue"]), 1) if ratio(inputs["market_cap"], inputs["revenue"]) is not None else None,
        "pb": round(ratio(inputs["market_cap"], inputs["equity"]), 1) if ratio(inputs["market_cap"], inputs["equity"]) is not None else None,
    }
    valuation_basis, valuation_basis_explanation = build_valuation_basis(inputs, ranges, models)
    if not fair:
        conclusion = "估值数据不足，不能可靠判断安全边际。"
        why = ["缺少可用的现金流、盈利或股数数据，系统不会编造合理价值。"]
    else:
        conclusion = f"正常化合理价值区间为 ${fair[0]} - ${fair[1]}；当前结论是：{status_label}。"
        why = [
            "主合理价值来自 Owner Earnings、EPS sanity check 和 DCF 情景交叉验证。",
            f"保守地板区间为 {format_range_text(floor)}，它不是主合理价值，只用于压力测试。",
            f"当前价格位置：{price_summary}",
        ]
    return {
        "current_price": price,
        **ranges,
        "fair_value_range": fair,
        "ideal_buy_range": ideal_buy,
        "acceptable_buy_range": acceptable_buy,
        "margin_of_safety_to_high_fair": margin_to_high,
        "distance_to_ideal_high": distance_to_ideal,
        "status": status_label,
        "status_code": status_code,
        "status_label": status_label,
        "headline": conclusion,
        "price_position": {"zone": status_code, "summary": price_summary},
        "price_zones": price_zones,
        "conclusion": conclusion,
        "why": why,
        "final_judgment": {"decision": "观察，不追高" if status_code == "overvalued" else status_label, "why": why},
        "scenarios": [
            {"name": "保守地板", "range": format_range_text(floor), "reason": "当前 FCF 与低倍数压力测试，不代表正常合理价值。"},
            {"name": "正常化合理价值", "range": format_range_text(fair), "reason": "综合 owner earnings、EPS sanity check 和 DCF base 情景。"},
            {"name": "乐观情景", "range": format_range_text(optimistic), "reason": "AI/Cloud 投资回报和利润率改善时的上行情景。"},
        ],
        "scenario_dcf": scenario_dcf,
        "valuation_models": models,
        "valuation_methods": [{"name": model["name"], "value": model.get("result_value"), "range": model.get("result_range"), "formula": model["calculation"]["formula"], "inputs": model["calculation"]["inputs"]} for model in models],
        "valuation_ratios": valuation_ratios,
        "valuation_basis": valuation_basis,
        "valuation_basis_explanation": valuation_basis_explanation,
    }


def build_impact_summary(news: dict) -> dict:
    summary: dict[str, list[str]] = {}
    for item in news.get("items", []):
        if not item.get("included"):
            continue
        for tag in item.get("impact_tags", []):
            summary.setdefault(tag, []).append(item.get("title", ""))
    return summary

def derive_value_status(val: dict) -> str:
    price = val.get("current_price")
    fair = val.get("fair_value_range") or []
    ideal = val.get("ideal_buy_range") or []
    acceptable = val.get("acceptable_buy_range") or []
    if not price or not fair or not ideal or not acceptable:
        return "data_insufficient"
    if price <= ideal[1]:
        return "buy_zone"
    if price <= acceptable[1]:
        return "near_buy_zone"
    if price > fair[1]:
        return "overvalued"
    return "watchlist"


def enrich_valuation(val: dict, impact_summary: dict | None = None) -> dict:
    impact_summary = impact_summary or {}
    val["value_status"] = derive_value_status(val)
    val["risk_adjustments"] = derive_risk_adjustments(impact_summary)
    return val


def derive_risk_adjustments(impact_summary: dict) -> list[str]:
    adjustments = []
    if impact_summary.get("capex_negative") or impact_summary.get("fcf_negative"):
        adjustments.append("AI/capex 证据提高 FCF 折价要求。")
    if impact_summary.get("regulation_negative"):
        adjustments.append("监管证据提高长期确定性折价。")
    if impact_summary.get("competition_negative"):
        adjustments.append("竞争对手证据要求复核广告、Cloud 和 AI 竞争格局。")
    return adjustments


def data_confidence(news: dict) -> dict:
    included = [item for item in news.get("items", []) if item.get("included")]
    primary = [
        item for item in included
        if item.get("source") == "SEC EDGAR"
        or str(item.get("source", "")).endswith("Investor Relations")
        or item.get("source") == "MeowFin Profile"
        or item.get("topic") in {"filing", "earnings"}
    ]
    body_read = [item for item in included if item.get("body_read")]
    score = min(100, 40 + len(primary) * 6 + len(body_read) * 3)
    return {
        "score": score,
        "level": "high" if score >= 80 else "medium" if score >= 60 else "low",
        "included_sources": len(included),
        "primary_sources": len(primary),
        "body_read_sources": len(body_read),
    }


build_metrics = valuation_engine.build_metrics
valuation = valuation_engine.valuation
enrich_valuation = valuation_engine.enrich_valuation


def _compilation_issues(compiled: dict) -> list[dict]:
    coverage = compiled.get("coverage") or {}
    issues = [
        *list(coverage.get("missing") or ()),
        *list(coverage.get("conflicts") or ()),
        *list(coverage.get("invalid") or ()),
    ]
    for rows in (coverage.get("artifacts") or {}).values():
        issues.extend(rows or ())
    unique = {}
    for issue in issues:
        if isinstance(issue, dict):
            key = (issue.get("code"), issue.get("field"), str(issue.get("fact_key")))
            unique[key] = issue
    return list(unique.values())


def _targeted_repair_evidence(packet: dict, issues: list[dict]) -> list[dict]:
    terms = set()
    for issue in issues:
        field = str(issue.get("field") or "").replace("_", " ").lower()
        terms.update(part for part in field.split() if len(part) > 2)
    matches = []
    for section in packet.get("sections") or ():
        if not isinstance(section, dict):
            continue
        haystack = f"{section.get('label', '')} {section.get('text', '')}".lower()
        if terms and any(term in haystack for term in terms):
            matches.append(
                {
                    "section": section.get("label"),
                    "text": section.get("text"),
                }
            )
    if not matches and packet.get("sections"):
        section = packet["sections"][0]
        matches.append({"section": section.get("label"), "text": section.get("text")})
    return matches[:4]


def _compilation_status(compiled: dict) -> str:
    statuses = [
        (compiled.get("facts_artifact") or {}).get("status"),
        (compiled.get("revenue_flow") or {}).get("status"),
        (compiled.get("cash_conversion") or {}).get("status"),
        (compiled.get("financial_metrics") or {}).get("status"),
    ]
    if any(status in {"invalid", "conflicted", "unsupported_financial_template"} for status in statuses):
        return next(status for status in statuses if status in {"invalid", "conflicted", "unsupported_financial_template"})
    if any(status in {"partial", "missing"} for status in statuses):
        return "partial"
    return "ready"


def compile_filing_financials(
    ticker: str,
    packet: dict,
    profile: dict,
    *,
    runner,
    legacy: dict | None = None,
    allow_repair: bool = True,
    db_path: Path | None = None,
) -> dict:
    ticker = ticker.upper()
    target_db = db_path or DB_PATH
    packet = {**packet, "ticker": ticker}
    persistence.save_filing_packet(target_db, packet)
    filing = {
        key: packet.get(key)
        for key in (
            "ticker",
            "accession_number",
            "form",
            "fiscal_period",
            "period_end",
            "filed_at",
            "source_url",
        )
    }
    context = fundamental_analysis.build_fundamental_context(
        packet,
        persistence.load_fundamental_history(target_db, ticker, limit=16),
        profile,
        [],
        {},
    )
    extraction_raw = runner(
        filing_fact_prompts.build_candidate_extraction_prompt(context),
        timeout=600,
        label="Codex CLI filing fact extraction",
    )
    extraction = {"candidate_facts": [], "limitations": []}
    if extraction_raw.get("ok"):
        extraction = filing_fact_prompts.normalize_candidate_extraction(
            extraction_raw.get("data") or {}, filing
        )
    else:
        extraction["limitations"].append(
            extraction_raw.get("error", "Codex CLI filing fact extraction failed")
        )

    candidates = [
        *financial_candidates.from_sec_packet(packet),
        *extraction["candidate_facts"],
    ]
    if legacy:
        candidates.extend(financial_candidates.from_legacy_interpretation(legacy, filing))

    history = persistence.financial_compilation_history(
        target_db, ticker, packet["accession_number"]
    )
    revision = max((item["revision"] for item in history), default=0) + 1
    compiled = financial_compiler.compile_financial_packet(filing, profile, candidates)
    saved = persistence.save_financial_compilation(
        target_db,
        {
            "ticker": ticker,
            "accession_number": packet["accession_number"],
            "compiler_version": compiled["compiler_version"],
            "template_version": compiled["template_version"],
            "revision": revision,
            "status": _compilation_status(compiled),
            "candidate_facts": candidates,
            "packet": compiled,
            "validation": compiled.get("coverage") or {},
        },
    )

    issues = _compilation_issues(compiled)
    repair_attempted = False
    prior_repairs = persistence.filing_repair_runs(
        target_db, ticker, packet["accession_number"]
    )
    repair_evidence = _targeted_repair_evidence(packet, issues)
    if allow_repair and issues and repair_evidence and not prior_repairs:
        repair_attempted = True
        repair_context = {
            "filing": filing,
            "locked_validated_facts": compiled.get("resolved_facts") or [],
            "repair_evidence": repair_evidence,
        }
        repair_raw = runner(
            filing_fact_prompts.build_repair_prompt(repair_context, issues),
            timeout=300,
            label="Codex CLI filing fact repair",
        )
        repair_result = None
        repair_error = None
        repair_status = "failed"
        if repair_raw.get("ok"):
            try:
                repair_result = filing_fact_prompts.normalize_repair_result(
                    repair_raw.get("data") or {}, filing
                )
                repair_status = "ready"
            except ValueError as exc:
                repair_error = str(exc)
        else:
            repair_error = repair_raw.get("error", "Codex CLI filing fact repair failed")
        persistence.save_filing_repair_run(
            target_db,
            {
                "ticker": ticker,
                "accession_number": packet["accession_number"],
                "attempt": 1,
                "prompt_version": filing_fact_prompts.REPAIR_PROMPT_VERSION,
                "status": repair_status,
                "request": {
                    "issues": issues,
                    "locked_validated_facts": compiled.get("resolved_facts") or [],
                    "targeted_filing_evidence": repair_evidence,
                },
                "result": repair_result,
                "error": repair_error,
            },
        )
        if repair_result is not None:
            candidates.extend(repair_result["candidate_facts"])
        compiled = financial_compiler.compile_financial_packet(filing, profile, candidates)
        revision += 1
        saved = persistence.save_financial_compilation(
            target_db,
            {
                "ticker": ticker,
                "accession_number": packet["accession_number"],
                "compiler_version": compiled["compiler_version"],
                "template_version": compiled["template_version"],
                "revision": revision,
                "status": _compilation_status(compiled),
                "candidate_facts": candidates,
                "packet": compiled,
                "validation": compiled.get("coverage") or {},
            },
        )

    interpretation_raw = runner(
        fundamental_analysis.build_business_interpretation_prompt(context, compiled),
        timeout=600,
        label="Codex CLI quarterly business interpretation",
    )
    if not interpretation_raw.get("ok"):
        return {
            "ticker": ticker,
            "status": "failed",
            "limitations": [
                interpretation_raw.get("error", "Codex CLI business interpretation failed")
            ],
            "compilation": saved,
            **{
                key: compiled[key]
                for key in ("revenue_flow", "cash_conversion", "financial_metrics")
            },
        }
    result = fundamental_analysis.normalize_business_interpretation(
        interpretation_raw.get("data") or {}, context, compiled
    )
    result.update(
        {
            "fact_prompt_version": filing_fact_prompts.EXTRACTION_PROMPT_VERSION,
            "business_prompt_version": fundamental_analysis.BUSINESS_INTERPRETATION_PROMPT_VERSION,
            "compilation_id": saved["id"],
            "repair_attempted": repair_attempted,
        }
    )
    persistence.save_fundamental_interpretation(
        target_db,
        result,
        update_latest=(compiled.get("facts_artifact") or {}).get("status") == "ready",
    )
    return result


def ensure_fundamental_baseline(ticker: str, *, force: bool = False, allow_large_filing: bool = False, runner=None) -> dict:
    ticker = ticker.upper()
    runner = runner or run_codex_json_prompt
    packet = latest_filing_package(ticker, allow_large_filing=allow_large_filing)
    if not packet:
        return {"ticker": ticker, "status": "data_insufficient", "limitations": ["No supported 10-Q/10-K filing found."]}
    persistence.save_filing_packet(DB_PATH, packet)
    existing = persistence.load_latest_fundamental_baseline(DB_PATH, ticker)
    same_accession = existing and existing.get("accession_number") == packet.get("accession_number")
    if same_accession and packet.get("status") == "content_too_large" and not force:
        return existing
    latest_compilation = persistence.latest_financial_compilation(
        DB_PATH, ticker, packet.get("accession_number")
    )
    current_versions = (
        latest_compilation
        and existing
        and latest_compilation.get("compiler_version") == financial_compiler.COMPILER_VERSION
        and latest_compilation.get("template_version") == TEMPLATE_VERSION
        and existing.get("schema_version") == "fundamental-ui-v2"
        and existing.get("fact_prompt_version") == filing_fact_prompts.EXTRACTION_PROMPT_VERSION
        and existing.get("business_prompt_version")
        == fundamental_analysis.BUSINESS_INTERPRETATION_PROMPT_VERSION
    )
    if same_accession and current_versions and not force:
        return existing
    if packet.get("status") == "content_too_large":
        return {"ticker": ticker, "accession_number": packet.get("accession_number"), "status": "data_insufficient", "limitations": packet.get("limitations", [])}
    profile = company_profile(ticker)
    return compile_filing_financials(
        ticker,
        packet,
        profile,
        runner=runner,
        legacy=existing if same_accession else None,
    )


def market_valuation_inputs(ticker: str) -> dict:
    quote = fetch_quote(ticker)
    stats = quote.get("market_stats") or {}
    quote_ref = {"source": quote.get("source"), "as_of": quote.get("fetched_at")}
    stats_ref = {"source": stats.get("source"), "as_of": stats.get("fetched_at")}
    return {
        "price": quote.get("price"),
        "shares": stats.get("shares"),
        "market_cap": stats.get("market_cap"),
        "enterprise_value": stats.get("enterprise_value"),
        "forward_pe": stats.get("forward_pe"),
        "trailing_pe": stats.get("trailing_pe"),
        "ebitda": stats.get("ebitda"),
        "ev_to_ebitda": stats.get("ev_to_ebitda"),
        "source": stats.get("source"),
        "as_of": stats.get("fetched_at") or quote.get("fetched_at"),
        "source_refs": {
            "price": quote_ref,
            **{
                key: stats_ref
                for key in (
                    "shares",
                    "market_cap",
                    "enterprise_value",
                    "forward_pe",
                    "trailing_pe",
                    "ebitda",
                    "ev_to_ebitda",
                )
            },
        },
    }


def ensure_first_baseline_valuation(ticker: str, *, runner=None) -> dict:
    ticker = ticker.upper()
    runner = runner or run_codex_json_prompt
    baseline = persistence.load_latest_fundamental_baseline(DB_PATH, ticker)
    if not baseline or baseline.get("status") != "ready":
        return {"status": "data_insufficient", "limitations": ["No ready fundamental baseline is available."]}
    compilation = persistence.latest_financial_compilation(
        DB_PATH, ticker, baseline.get("accession_number")
    )
    if not compilation:
        return {"status": "data_insufficient", "limitations": ["No validated financial compilation is available."]}
    inputs = financial_compiler.compiled_valuation_inputs(
        compilation.get("packet") or {}, market_valuation_inputs(ticker)
    )
    baseline_for_valuation = {**baseline, "source_claims": fundamental_analysis.valuation_context_claims(baseline, inputs)}
    raw = runner(fundamental_analysis.build_first_baseline_valuation_prompt(baseline_for_valuation, inputs), timeout=180, label="Codex CLI first-baseline valuation")
    if not raw.get("ok"):
        return {"status": "failed", "limitations": [raw.get("error", "Codex CLI valuation failed")]}
    assumptions = fundamental_analysis.normalize_first_baseline_valuation(raw.get("data") or {}, baseline_for_valuation)
    validation = valuation_engine.validate_assumptions(assumptions, require_dcf_probabilities=False)
    if validation.get("status") != "ready":
        return {"status": "data_insufficient", "limitations": validation.get("limitations", [])}
    updated = {**baseline_for_valuation, "valuation_assumptions": assumptions, "limitations": [item for item in baseline.get("limitations", []) if "估值假设" not in item]}
    persistence.save_fundamental_interpretation(DB_PATH, updated)
    return updated


def read_fundamental(ticker: str, accession_number: str | None = None) -> dict:
    ticker = ticker.upper()
    value = (
        persistence.load_fundamental_interpretation(DB_PATH, ticker, accession_number)
        if accession_number else persistence.load_latest_fundamental_baseline(DB_PATH, ticker)
    )
    if value:
        if value.get("schema_version") != "fundamental-ui-v2":
            value = fundamental_analysis.canonicalize_fundamental_interpretation(value)
        value["history"] = [
            {key: item.get(key) for key in ("accession_number", "form", "fiscal_period", "period_end", "filed_at", "generated_at", "status")}
            for item in persistence.load_fundamental_history(DB_PATH, ticker)
        ]
        return value
    packet = persistence.load_latest_filing_packet(DB_PATH, ticker)
    if packet and packet.get("status") == "content_too_large":
        return {key: packet.get(key) for key in ("ticker", "accession_number", "form", "fiscal_period", "period_end", "filed_at", "source_url", "filing_text_chars", "max_filing_text_chars", "force_allowed", "status", "limitations")}
    return {"ticker": ticker, "status": "not_generated", "limitations": ["尚未生成季度财报解读。"]}


def current_baseline_for_generation(ticker: str, *, allow_large_filing: bool = False) -> dict:
    baseline = ensure_fundamental_baseline(ticker, allow_large_filing=allow_large_filing)
    if baseline.get("status") != "ready":
        return baseline
    if (baseline.get("valuation_assumptions") or {}).get("status") != "ready":
        baseline = ensure_first_baseline_valuation(ticker)
    return baseline


def ensure_filing_research_snapshots(ticker: str, *, allow_large_filing: bool = False, runner=None) -> dict:
    ticker = ticker.upper()
    runner = runner or run_codex_json_prompt
    baseline = current_baseline_for_generation(ticker, allow_large_filing=allow_large_filing)
    if baseline.get("status") != "ready":
        return baseline
    cycle = research_store.open_cycle(DB_PATH, ticker, baseline["accession_number"], baseline["fiscal_period"])
    existing_one_a = research_store.latest_snapshot(DB_PATH, ticker, "1a")
    existing_one_b = research_store.latest_snapshot(DB_PATH, ticker, "1b")
    versions_current = (
        existing_one_a
        and existing_one_b
        and existing_one_a.get("prompt_version") == research_pipeline.PROMPT_1A
        and existing_one_b.get("prompt_version") == research_pipeline.PROMPT_1B
        and existing_one_a.get("model_version") == research_pipeline.MODEL_VERSION
        and existing_one_b.get("model_version") == research_pipeline.MODEL_VERSION
    )
    if versions_current and existing_one_a.get("cycle_id") == cycle["id"] and existing_one_b.get("cycle_id") == cycle["id"]:
        return {"ticker": ticker, "status": "ready", "cycle": cycle, "one_a": existing_one_a, "one_b": existing_one_b, "reused": True}
    compilation = persistence.latest_financial_compilation(
        DB_PATH, ticker, baseline.get("accession_number")
    )
    if not compilation:
        return {"ticker": ticker, "status": "data_insufficient", "limitations": ["No validated financial compilation is available."]}
    inputs = financial_compiler.compiled_valuation_inputs(
        compilation.get("packet") or {}, market_valuation_inputs(ticker)
    )
    context = {
        "filing": {key: baseline.get(key) for key in ("ticker", "accession_number", "form", "fiscal_period", "period_end", "filed_at")},
        "fundamental_conclusion": baseline.get("fundamental_conclusion"),
        "economic_understanding": baseline.get("economic_understanding"),
        "valuation_assumptions": baseline.get("valuation_assumptions"),
        "financial_inputs": inputs,
    }
    raw = runner(forecast_engine.build_filing_forecast_prompt(context), timeout=300, label="Codex CLI filing forecast")
    if not raw.get("ok"):
        return {"ticker": ticker, "status": "failed", "limitations": [raw.get("error", "Codex CLI filing forecast failed")]}
    try:
        return {"ticker": ticker, "status": "ready", **research_pipeline.persist_filing_valuations(DB_PATH, baseline, inputs, raw.get("data") or {})}
    except ValueError as exc:
        return {"ticker": ticker, "status": "data_insufficient", "limitations": [str(exc)]}


def ensure_news_intelligence(ticker: str, *, runner=None, week_key: str | None = None) -> dict:
    ticker = ticker.upper()
    runner = runner or run_codex_json_prompt
    baseline = persistence.load_latest_fundamental_baseline(DB_PATH, ticker) or {}
    one_a = research_store.latest_snapshot(DB_PATH, ticker, "1a")
    if not one_a:
        filing = ensure_filing_research_snapshots(ticker, runner=runner)
        if filing.get("status") != "ready":
            return filing
        one_a = filing["one_a"]
        baseline = persistence.load_latest_fundamental_baseline(DB_PATH, ticker) or {}
    cycle = research_store.open_cycle(DB_PATH, ticker, baseline.get("accession_number"), baseline.get("fiscal_period"))
    context = {"ticker": ticker, "company_profile": company_profile(ticker), "filing": {key: baseline.get(key) for key in ("accession_number", "form", "fiscal_period", "filed_at")}, "business_model": baseline.get("business_model_report"), "economic_understanding": baseline.get("economic_understanding"), "one_a": one_a.get("valuation"), "quote": fetch_quote(ticker)}
    raw = runner(news_intelligence.build_news_intelligence_prompt(context), timeout=600, label="Codex CLI News Intelligence", web_search=True)
    if not raw.get("ok"):
        return {"ticker": ticker, "status": "failed", "limitations": [raw.get("error", "Codex CLI news intelligence failed")]}
    key = week_key or datetime.now().astimezone().isocalendar()
    if not isinstance(key, str):
        key = f"{key.year}-W{key.week:02d}"
    saved = news_intelligence.persist_news_intelligence(DB_PATH, cycle, key, raw.get("data") or {})
    if saved["normalized"].get("status") != "ready":
        return {"ticker": ticker, "status": "data_insufficient", **saved}
    one_b = research_store.latest_snapshot(DB_PATH, ticker, "1b")
    valuations = research_pipeline.persist_research_valuations(DB_PATH, one_a, one_b, saved["events"], saved["normalized"]["information_cutoff"]) if one_b else {}
    return {"ticker": ticker, "status": "ready", **saved, "valuations": valuations}


def build_memo_context(report: dict) -> dict:
    evidence = []
    excluded = []
    for item in report.get("news", {}).get("items", []):
        if item.get("included") and len(evidence) < 10:
            evidence.append({
                "published_at": item.get("published_at"),
                "source": item.get("source"),
                "topic": item.get("topic"),
                "title": item.get("title"),
                "url": item.get("url"),
                "key_facts": item.get("key_facts", []),
                "impact_tags": item.get("impact_tags", []),
                "reason": item.get("reason"),
                "selection_score": item.get("selection_score"),
                "selection_reasons": item.get("selection_reasons", []),
            })
        elif not item.get("included") and len(excluded) < 20:
            excluded.append({
                "published_at": item.get("published_at"),
                "source": item.get("source"),
                "topic": item.get("topic"),
                "title": item.get("title"),
                "url": item.get("url"),
                "reason": item.get("reason"),
            })
    return {
        "ticker": report["ticker"],
        "company_name": report["company_name"],
        "analysis_date": report["generated_at"],
        "quote": report["quote"],
        "valuation": report["valuation"],
        "metrics": report["metrics"],
        "evidence_extracts": evidence,
        "excluded_sources": excluded,
        "history": report.get("history"),
        "thesis_breaks": report.get("thesis_breaks", []),
    }


def build_memo_prompt(context: dict) -> str:
    return (
        "你是一个美股价值投资研究助手。只根据下面 JSON 输出严格 JSON，不要 Markdown，不要代码块。"
        "所有 summary、why、impact_on_analysis 必须用自然中文；除公司名、产品名、ticker 外不要保留英文原句。"
        "不要编造数字；每个关键判断必须能追溯到 metrics、valuation 或 evidence_extracts 的 source/url；不要使用 K 线或技术分析。"
        "每一条 included_evidence_summaries 必须对应 evidence_extracts 的一条资料，并且必须结合该资料的 source、topic、key_facts、impact_tags、selection_reasons 写出具体中文总结。"
        "不能只写通用模板，例如“可能增加资本开支和自由现金流压力；需要复核竞争格局”这种可套到任何新闻的句子。"
        "impact_on_analysis 不能只写“已纳入价值判断复核”；影响必须说明它改变或强化了哪一类判断，例如增长质量、利润率、自由现金流、监管风险、竞争格局、估值假设或投资逻辑破坏条件。"
        "最终判断必须同时给出结论和为什么：先说明这是不是值得长期研究的公司，再说明当前价格相对正常化合理价值和安全边际是否理性。"
        "必须解释 valuation.valuation_models 里的五个估值模型分别说明什么；必须说明 normalized_fair_value_range 为什么不同于 conservative_floor_range；"
        "必须解释 valuation.valuation_basis 里的 FY P/E、TTM P/E、Forward P/E、EV/EBITDA 和 owner earnings multiple 的口径差异；"
        "如果 FY P/E 和 TTM P/E 差异很大，必须说明这是利润周期变化、TTM 恢复或数据口径导致，不能只引用单一 P/E 下结论；"
        "必须说明 current_price 相对保守地板、正常化合理价值和乐观情景的位置；不要把任何单一估值数字说成精确目标价。"
        "未纳入来源只放进 excluded_sources，并且只保留 title/source/published_at/url/reason，不要翻译，不要总结。\n\n"
        "输出 JSON schema:\n"
        "{"
        "\"final_verdict\":{\"status\":\"overvalued|watchlist|near_buy_zone|buy_zone|data_insufficient\",\"one_sentence\":\"中文\",\"decision\":\"中文\",\"why\":[\"中文\"]},"
        "\"long_term_research_value\":{\"rating\":\"not_researchable|worth_tracking|watchlist\",\"summary\":\"中文\",\"reasons\":[\"中文\"]},"
        "\"business_model\":{\"summary\":\"中文\",\"moat\":[\"中文\"],\"weaknesses\":[\"中文\"],\"trend\":\"stable|improving|deteriorating|unknown\"},"
        "\"financial_quality\":{\"summary\":\"中文\",\"metrics\":[{\"name\":\"中文\",\"value\":\"数字或原值\",\"interpretation\":\"中文\",\"source_url\":\"url\"}]},"
        "\"growth_quality\":{\"summary\":\"中文\",\"positive_signals\":[\"中文\"],\"negative_signals\":[\"中文\"]},"
        "\"valuation\":{\"summary\":\"中文\",\"key_assumptions\":[\"中文\"],\"sensitive_assumptions\":[\"中文\"]},"
        "\"margin_of_safety\":{\"status\":\"strong|moderate|thin|none|unknown\",\"summary\":\"中文\"},"
        "\"price_action_for_value_investor\":{\"below_ideal_buy\":\"中文\",\"acceptable_buy\":\"中文\",\"fair_value\":\"中文\",\"above_fair_value\":\"中文\"},"
        "\"thesis_break_conditions\":[\"中文\"],"
        "\"new_evidence_impact\":{\"changed_conclusion\":false,\"summary\":\"中文\",\"impacts\":[{\"source_title\":\"原始标题\",\"impact\":\"中文\"}]},"
        "\"compared_with_previous\":{\"status\":\"first_run|compared\",\"summary\":\"中文\",\"changes\":[\"中文\"]},"
        "\"included_evidence_summaries\":[{\"title\":\"原始标题\",\"source\":\"source\",\"published_at\":\"date\",\"url\":\"url\",\"chinese_summary\":\"真正中文总结\",\"impact_on_analysis\":\"中文\"}],"
        "\"excluded_sources\":[{\"title\":\"原始标题\",\"source\":\"source\",\"published_at\":\"date\",\"url\":\"url\",\"reason\":\"中文或原始理由\"}],"
        "\"data_limitations\":[\"中文\"]"
        "}\n\n"
        + json.dumps(context, ensure_ascii=False)
    )


def generate_codex_memo(report: dict, timeout: int = 180) -> dict:
    context = build_memo_context(report)
    prompt = build_memo_prompt(context)
    result = run_codex_json_prompt(prompt, timeout=timeout, label="Codex CLI memo")
    if not result.get("ok"):
        return result
    return {"ok": True, "analysis": normalize_value_analysis(result["data"], context), "command": result.get("command")}


def parse_json_object(text: str) -> dict | None:
    return generation.parse_json_object(text)


def clean_profile_text(value: object, *, fallback: str = PROFILE_FIELD_MISSING) -> str:
    text = str(value or "").strip()
    if text.lower() in PROFILE_UNKNOWN_VALUES:
        return fallback
    return text


def normalize_profile_seed(ticker: str, company_name: str, profile: dict) -> dict:
    ticker = ticker.upper()
    peers = profile.get("peers") if isinstance(profile.get("peers"), list) else []
    normalized_peers = []
    for peer in peers[:8]:
        if not isinstance(peer, dict):
            continue
        peer_ticker = str(peer.get("ticker") or "").strip()
        if not peer_ticker:
            continue
        role = clean_profile_text(peer.get("role"), fallback="同行/竞争对手")
        why = clean_profile_text(peer.get("why_it_matters"), fallback="用于业务质量、竞争格局和估值对比。")
        normalized_peers.append({
            "ticker": peer_ticker.upper(),
            "role": role,
            "why_it_matters": why,
        })
    sector = clean_profile_text(profile.get("sector"))
    industry = clean_profile_text(profile.get("industry"))
    supported = bool(profile.get("supported", True))
    explicit_status = str(profile.get("profile_status") or "").strip()
    needs_review = bool(profile.get("needs_review", True))
    if not supported:
        profile_status = "unsupported"
    elif explicit_status in {"ready", "needs_review", "unsupported"}:
        profile_status = explicit_status
    elif sector == PROFILE_FIELD_MISSING or industry == PROFILE_FIELD_MISSING or needs_review:
        profile_status = "needs_review"
    else:
        profile_status = "ready"
    thesis_breaks = [str(item).strip() for item in (profile.get("thesis_breaks") or [])[:10] if str(item).strip()]
    return {
        "ticker": ticker,
        "company_name": str(profile.get("company_name") or company_name or ticker),
        "sector": sector,
        "industry": industry,
        "business_summary": str(profile.get("business_summary") or ""),
        "cycle_type": str(profile.get("cycle_type") or "unknown"),
        "key_drivers": [str(item) for item in (profile.get("key_drivers") or [])[:10]],
        "peers": normalized_peers,
        "thesis_breaks": thesis_breaks,
        "confidence": str(profile.get("confidence") or "low"),
        "needs_review": profile_status != "ready",
        "supported": supported,
        "profile_status": profile_status,
        "unsupported_reason": str(profile.get("unsupported_reason") or "") if profile_status == "unsupported" else None,
        "generated_by": profile.get("generated_by") or "codex_cli",
        "generated_at": profile.get("generated_at") or now_iso(),
    }


def read_profile_seed(ticker: str, path: Path | None = None) -> dict | None:
    if path is None:
        persisted = persistence.load_profile(DB_PATH, ticker)
        if persisted:
            return normalize_profile_seed(ticker, persisted.get("company_name") or ticker.upper(), persisted)
        path = profile_path(ticker)
    if not path.exists():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
    return normalize_profile_seed(ticker, data.get("company_name") or ticker.upper(), data)


def write_profile_seed(profile: dict, path: Path | None = None) -> dict:
    normalized = normalize_profile_seed(profile.get("ticker") or "", profile.get("company_name") or "", profile)
    if path is None:
        persistence.save_profile(DB_PATH, normalized)
        return normalized
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(normalized, ensure_ascii=False, indent=2), encoding="utf-8")
    return normalized


GENERIC_EVIDENCE_SUMMARIES = {
    "已纳入价值判断复核。",
    "本次离线分析未返回中文总结。",
    "这条资料已纳入分析，但 Codex 未返回可用中文总结。",
}


def cjk_count(text: str) -> int:
    return sum(1 for char in text if "\u4e00" <= char <= "\u9fff")


def is_usable_chinese_summary(text: str | None) -> bool:
    if not text:
        return False
    stripped = str(text).strip()
    if stripped in GENERIC_EVIDENCE_SUMMARIES:
        return False
    repeated = "可能增加资本开支和自由现金流压力；需要复核竞争格局；对收入增长假设偏正面；对利润率或业务质量判断偏正面"
    if repeated in stripped:
        return False
    return cjk_count(stripped) >= 8 and cjk_count(stripped) >= max(8, len(stripped) * 0.25)


def evidence_topic_label(topic: str | None) -> str:
    return {
        "earnings": "财报/经营资料",
        "filing": "SEC filing",
        "company": "公司经营资料",
        "competitor": "竞争格局资料",
        "partner": "合作伙伴资料",
        "regulation": "监管资料",
        "finance": "财经媒体资料",
        "profile": "公司资料",
    }.get(str(topic or "").lower(), "外部资料")


def impact_tag_labels(tags: list[str]) -> list[str]:
    labels = {
        "capex_negative": "资本开支和自由现金流压力",
        "fcf_negative": "自由现金流质量",
        "growth_positive": "收入增长假设",
        "margin_positive": "利润率和业务质量",
        "regulation_negative": "监管风险折价",
        "competition_negative": "竞争格局",
        "valuation_negative": "估值安全边际",
        "primary_source": "一手资料可信度",
        "monitor": "后续复核事项",
    }
    return [labels.get(tag, tag.replace("_", " ")) for tag in tags if tag]


def fallback_evidence_summary(source: dict) -> str:
    labels = impact_tag_labels(source.get("impact_tags", []))
    label_text = "、".join(labels[:3]) if labels else "投资逻辑复核"
    topic = evidence_topic_label(source.get("topic"))
    source_name = source.get("source") or "未知来源"
    date = source.get("published_at") or "未知日期"
    return f"这条来自 {source_name} 的{topic}发布于 {date}，本轮主要用于复核{label_text}，不单独作为买入结论。"


def fallback_evidence_impact(source: dict) -> str:
    labels = impact_tag_labels(source.get("impact_tags", []))
    if not labels:
        return "它只作为背景证据，不能单独改变估值或投资结论。"
    return f"它会影响{('、'.join(labels[:3]))}的判断，需要和财务指标、估值模型一起交叉验证。"


def normalize_value_analysis(analysis: dict, context: dict) -> dict:
    included_by_url = {item.get("url"): item for item in context.get("evidence_extracts", [])}
    normalized_included = []
    for item in analysis.get("included_evidence_summaries", []):
        if not isinstance(item, dict):
            continue
        source = included_by_url.get(item.get("url"), {})
        summary = item.get("chinese_summary")
        impact = item.get("impact_on_analysis")
        normalized_included.append({
            "title": item.get("title") or source.get("title"),
            "source": item.get("source") or source.get("source"),
            "published_at": item.get("published_at") or source.get("published_at"),
            "url": item.get("url") or source.get("url"),
            "chinese_summary": summary if is_usable_chinese_summary(summary) else fallback_evidence_summary(source),
            "impact_on_analysis": impact if is_usable_chinese_summary(impact) else fallback_evidence_impact(source),
        })
    analysis["included_evidence_summaries"] = normalized_included
    analysis["excluded_sources"] = [
        {
            "title": item.get("title"),
            "source": item.get("source"),
            "published_at": item.get("published_at"),
            "url": item.get("url"),
            "reason": item.get("reason"),
        }
        for item in context.get("excluded_sources", [])
    ]
    return analysis


def find_codex_executable() -> str | None:
    return generation.find_codex_executable()


def build_local_cli_env() -> dict[str, str]:
    return generation.build_local_cli_env()


def local_cli_path_entries() -> list[str]:
    return generation.local_cli_path_entries()


def run_codex_json_prompt(prompt: str, *, timeout: int, label: str = "Codex CLI", web_search: bool = False) -> dict:
    return generation.run_codex_json_prompt(
        prompt,
        timeout=timeout,
        label=label,
        project_root=PROJECT_ROOT,
        popen_session_kwargs=popen_session_kwargs,
        web_search=web_search,
    )


def generate_codex_profile_seed(ticker: str, company_name: str, timeout: int = 120) -> dict:
    prompt = (
        "你是一个美股价值投资研究助手。只为下面 ticker 生成公司 profile seed，输出严格 JSON，不要 Markdown。"
        "不要生成任何财务数字、估值、买卖建议或新闻事实；只生成业务分类、同行、关键驱动因素和投资逻辑破坏条件。"
        "如果不确定，confidence 用 low，needs_review 用 true。中文字段用自然中文。\n\n"
        "JSON schema:"
        "{\"ticker\":\"MU\",\"company_name\":\"Micron Technology, Inc.\",\"sector\":\"...\","
        "\"industry\":\"...\",\"business_summary\":\"中文\",\"cycle_type\":\"cyclical|secular_growth|defensive|financial|unknown\","
        "\"key_drivers\":[\"中文\"],\"peers\":[{\"ticker\":\"...\",\"role\":\"中文\",\"why_it_matters\":\"中文\"}],"
        "\"thesis_breaks\":[\"中文\"],\"confidence\":\"high|medium|low\",\"needs_review\":true}\n\n"
        + json.dumps({"ticker": ticker.upper(), "company_name": company_name}, ensure_ascii=False)
    )
    result = run_codex_json_prompt(prompt, timeout=timeout, label="Codex CLI profile seed")
    if not result.get("ok"):
        return result
    return {"ok": True, "profile": normalize_profile_seed(ticker, company_name, result["data"])}


def ensure_profile_seed(ticker: str, *, company_name: str | None = None, path: Path | None = None, generator=generate_codex_profile_seed) -> dict:
    ticker = ticker.upper()
    existing = read_profile_seed(ticker, path)
    if existing:
        return existing
    facts = load_sec_facts(ticker) or {}
    resolved_name = company_name or facts.get("entityName") or ticker
    result = generator(ticker, resolved_name)
    if result.get("ok") and result.get("profile"):
        return write_profile_seed(result["profile"], path)
    fallback = normalize_profile_seed(ticker, resolved_name, {
        "ticker": ticker,
        "company_name": resolved_name,
        "sector": PROFILE_FIELD_MISSING,
        "industry": PROFILE_FIELD_MISSING,
        "business_summary": "",
        "cycle_type": "unknown",
        "key_drivers": [],
        "peers": [],
        "thesis_breaks": [],
        "confidence": "low",
        "needs_review": True,
        "generated_by": "fallback",
    })
    fallback["profile_error"] = result.get("error", "profile generation failed")
    return write_profile_seed(fallback, path)


def popen_session_kwargs() -> dict:
    if os.name == "nt":
        flags = getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
        return {"creationflags": flags} if flags else {}
    return {"start_new_session": True}


def attach_memo(report: dict, memo_generator=generate_codex_memo) -> dict:
    if report.get("value_analysis", {}).get("ok"):
        return report
    result = memo_generator(report)
    report.pop("memo", None)
    report["value_analysis"] = {**result, "generated_at": now_iso()}
    write_cache(f"report_{report['ticker']}.json", report)
    save_report_record(report)
    return report


def latest_snapshot(ticker: str) -> dict | None:
    path = APP_CACHE / "snapshots" / ticker
    if not path.exists():
        return None
    files = sorted(path.glob("*.json"))
    if not files:
        return None
    try:
        return json.loads(files[-1].read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None


def build_history(ticker: str, valuation_data: dict, news: dict, profile: dict | None = None) -> dict:
    previous = latest_snapshot(ticker)
    current_titles = {item["title"] for item in news.get("items", []) if item.get("included")}
    if not previous:
        return {
            "status": "first_run",
            "summary": "这是新 MeowFin 系统的第一次正式价值分析；后续 snapshot 会用于比较上次结论。",
            "previous_conclusion": None,
            "changes": [
                "已建立初始 thesis：高质量公司需要同时满足合理价格和安全边际。",
                "后续每次分析会比较估值区间、风险项、证据和 thesis 状态是否变化。",
            ],
            "next_review_triggers": default_review_triggers(profile),
        }
    previous_titles = {item.get("title", "") for item in previous.get("included_sources", [])}
    added = sorted(current_titles - previous_titles)[:5]
    removed = sorted(previous_titles - current_titles)[:5]
    changes = []
    if previous.get("valuation", {}).get("value_status") != valuation_data.get("value_status"):
        changes.append(f"估值状态从 {previous.get('valuation', {}).get('value_status')} 变为 {valuation_data.get('value_status')}。")
    if added:
        changes.append("新增纳入资料：" + "；".join(added))
    if removed:
        changes.append("不再纳入资料：" + "；".join(removed))
    if not changes:
        changes.append("相比上次 snapshot，核心估值状态和纳入资料没有明显变化。")
    return {
        "status": "compared",
        "summary": "已与上次 snapshot 比较。",
        "previous_conclusion": previous.get("valuation", {}).get("conclusion"),
        "changes": changes,
        "next_review_triggers": default_review_triggers(profile),
    }


def default_review_triggers(profile: dict | None = None) -> list[str]:
    profile = profile or {}
    triggers = [
        "新 10-Q / 10-K / earnings release 发布。",
        "价格进入可接受买入区。",
    ]
    for driver in (profile.get("key_drivers") or [])[:3]:
        triggers.append(f"{driver} 出现明显变化。")
    for condition in (profile.get("thesis_breaks") or [])[:2]:
        triggers.append(f"投资逻辑破坏条件需要复核：{condition}")
    if len(triggers) <= 2:
        triggers.extend([
            "收入增长、利润率或自由现金流质量明显偏离当前假设。",
            "竞争格局、监管环境或资本配置出现重大变化。",
        ])
    return triggers


def empty_news(ticker: str) -> dict:
    return {
        "window": f"{ticker} 的资料抓取尚未接入；当前只刷新 quote，不用标题或旧新闻做分析。",
        "fetched_at": now_iso(),
        "summary": {"candidate_count": 0, "included_count": 0, "excluded_count": 0},
        "source_health": [],
        "items": [],
    }


def data_insufficient_report(ticker: str, quote: dict) -> dict:
    news = empty_news(ticker)
    profile = company_profile(ticker)
    val = {
        "current_price": quote.get("price"),
        "fair_value_range": None,
        "ideal_buy_range": None,
        "acceptable_buy_range": None,
        "margin_of_safety_to_high_fair": None,
        "distance_to_ideal_high": None,
        "status": "数据不足",
        "value_status": "data_insufficient",
        "conclusion": "当前只拿到了实时/延迟行情，还没有足够 SEC、财报正文和公司资料，不能可靠判断合理价值或买入区。",
        "why": [
            "缺少可用价格、SEC companyfacts、股数、现金流或盈利数据。",
            "系统不会因为 ticker 已加入观察清单就编造估值。",
            "需要该 ticker 的 SEC companyfacts 和基础财务字段足够完整后才能生成价值结论。",
        ],
        "scenarios": [],
        "risk_adjustments": [],
    }
    return {
        "ticker": ticker,
        "company_name": profile.get("company_name") or ticker,
        "sector": profile.get("sector") or PROFILE_FIELD_MISSING,
        "industry": profile.get("industry") or PROFILE_FIELD_MISSING,
        "profile_status": profile.get("profile_status", "needs_review"),
        "profile_supported": bool(profile.get("profile_supported", True)),
        "unsupported_reason": profile.get("unsupported_reason"),
        "generated_at": now_iso(),
        "quote": quote,
        "valuation": val,
        "metrics": [],
        "peers": profile.get("peers", []),
        "news": news,
        "impact_summary": {},
        "data_confidence": data_confidence(news),
        "history": build_history(ticker, val, news, profile),
        "thesis_breaks": profile.get("thesis_breaks") or ["资料不足时不做投资逻辑判断。"],
        "no_technical_analysis": True,
    }


def generation_unavailable_error(report: dict) -> str:
    valuation_data = report.get("valuation") or {}
    why = [str(item) for item in valuation_data.get("why", []) if item]
    if why:
        return "数据不足：" + "；".join(why[:3])
    if not report.get("quote", {}).get("price"):
        return "数据不足：未拿到可用价格，不能计算合理价值和安全边际。"
    if not report.get("metrics"):
        return "数据不足：缺少可用 SEC companyfacts、股数、现金流或盈利数据，不能生成价值分析。"
    return "数据不足：估值模型没有足够输入，不能可靠生成价值分析。"


def mark_generation_unavailable(report: dict, *, save_snapshot: bool = False) -> dict:
    report["value_analysis"] = {
        "ok": False,
        "error": generation_unavailable_error(report),
        "generated_at": now_iso(),
    }
    report["offline_status"] = "data_insufficient"
    report["offline_message"] = report["value_analysis"]["error"]
    write_cache(f"report_{report['ticker']}.json", report)
    save_report_record(report)
    if save_snapshot:
        save_report_snapshot(report)
    return report


def save_report_snapshot(report: dict) -> None:
    path = APP_CACHE / "snapshots" / report["ticker"]
    path.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    payload = {
        "ticker": report["ticker"],
        "generated_at": report["generated_at"],
        "valuation": report["valuation"],
        "news_summary": report["news"].get("summary"),
        "included_sources": [
            {"title": x["title"], "published_at": x["published_at"], "impact_tags": x.get("impact_tags", [])}
            for x in report["news"]["items"]
            if x.get("included")
        ],
    }
    (path / f"{stamp}.json").write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")


def build_report(
    ticker: str,
    *,
    force_refresh: bool = False,
    save_snapshot: bool = True,
    generate_memo: bool = False,
    memo_generator=generate_codex_memo,
) -> dict:
    ticker = ticker.upper()
    cached = None if force_refresh else load_latest_report(ticker)
    quote = fetch_quote(ticker)
    if cached:
        cached["quote"] = quote
        fin = sec_financials(ticker)
        if fin:
            cached["valuation"] = enrich_valuation(valuation(quote, fin), cached.get("impact_summary"))
        if generate_memo:
            cached = attach_memo(cached, memo_generator)
            write_cache(f"report_{ticker}.json", cached)
        return cached
    fin = sec_financials(ticker)
    if not fin:
        report = data_insufficient_report(ticker, quote)
        if generate_memo:
            return mark_generation_unavailable(report, save_snapshot=save_snapshot)
        return report
    profile = company_profile(ticker, facts=load_sec_facts(ticker))
    news = news_items(ticker, profile=profile, force_refresh=force_refresh)
    impact_summary = build_impact_summary(news)
    val = enrich_valuation(valuation(quote, fin), impact_summary)
    if val.get("value_status") == "data_insufficient":
        report = data_insufficient_report(ticker, quote)
        report["company_name"] = profile["company_name"]
        report["sector"] = profile["sector"]
        report["industry"] = profile["industry"]
        report["profile_status"] = profile.get("profile_status", "needs_review")
        report["profile_supported"] = bool(profile.get("profile_supported", True))
        report["unsupported_reason"] = profile.get("unsupported_reason")
        report["valuation"] = val
        report["metrics"] = build_metrics(fin, quote)
        report["news"] = news
        report["peers"] = profile["peers"]
        report["thesis_breaks"] = profile["thesis_breaks"]
        report["history"] = build_history(ticker, val, news, profile)
        if generate_memo:
            return mark_generation_unavailable(report, save_snapshot=save_snapshot)
        return report
    report = {
        "ticker": ticker,
        "company_name": profile["company_name"],
        "sector": profile["sector"],
        "industry": profile["industry"],
        "profile_status": profile.get("profile_status", "needs_review"),
        "profile_supported": bool(profile.get("profile_supported", True)),
        "unsupported_reason": profile.get("unsupported_reason"),
        "generated_at": now_iso(),
        "quote": quote,
        "valuation": val,
        "metrics": build_metrics(fin, quote),
        "peers": profile["peers"],
        "news": news,
        "impact_summary": impact_summary,
        "data_confidence": data_confidence(news),
        "history": build_history(ticker, val, news, profile),
        "thesis_breaks": profile["thesis_breaks"],
        "no_technical_analysis": True,
    }
    if not force_refresh and not generate_memo:
        write_cache(f"report_{ticker}.json", report)
    if generate_memo:
        report = attach_memo(report, memo_generator)
        write_cache(f"report_{ticker}.json", report)
        save_report_record(report)
    if save_snapshot:
        save_report_snapshot(report)
    if not generate_memo:
        save_report_record(report)
    return report


def read_report_for_ui(ticker: str) -> dict:
    ticker = ticker.upper()
    quote = fetch_quote(ticker)
    cached = load_latest_report(ticker)
    if not cached:
        report = data_insufficient_report(ticker, quote)
        report["offline_status"] = "not_generated"
        report["offline_message"] = f"{ticker} 尚未离线生成完整价值分析。请先在后台运行：python meowfin/app.py --generate {ticker}"
        return report
    cached["quote"] = quote
    fin = sec_financials(ticker)
    if fin:
        cached["valuation"] = enrich_valuation(valuation(quote, fin), cached.get("impact_summary"))
    stale_error = str(cached.get("value_analysis", {}).get("error") or "")
    filing_ready = read_fundamental(ticker).get("status") == "ready"
    if filing_ready and "单文档 Codex 上限" in stale_error:
        cached["offline_status"] = "filing_ready"
        cached["offline_message"] = "完整财报解读已生成；如需 1a/1b/2a/2b，请运行更新完整研究。"
    elif cached.get("value_analysis", {}).get("ok"):
        cached["offline_status"] = "ready"
    elif cached.get("valuation", {}).get("value_status") == "data_insufficient":
        cached["offline_status"] = "data_insufficient"
    else:
        cached["offline_status"] = "analysis_missing"
    if cached["offline_status"] == "data_insufficient":
        cached["offline_message"] = cached.get("value_analysis", {}).get("error") or generation_unavailable_error(cached)
    elif cached["offline_status"] == "analysis_missing":
        cached["offline_message"] = f"{ticker} 报告缓存存在，但结构化价值分析尚未离线生成。请运行：python meowfin/app.py --generate {ticker}"
    return cached


def read_research(ticker: str) -> dict:
    return research_api.read_research(DB_PATH, ticker)

class Handler(SimpleHTTPRequestHandler):
    def translate_path(self, path: str) -> str:
        path = urlparse(path).path
        if path == "/":
            return str(STATIC / "index.html")
        return str(STATIC / unquote(path.lstrip("/")))

    def send_json(self, data: dict | list, status: int = 200) -> None:
        raw = json.dumps(data, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def api_services(self) -> dict:
        return {
            "watchlist_items": watchlist_items,
            "fetch_quote": fetch_quote,
            "get_generation_job": get_generation_job,
            "read_report_for_ui": read_report_for_ui,
            "read_research": read_research,
            "read_fundamental": read_fundamental,
            "codex_runtime_metadata": generation.codex_runtime_metadata,
            "load_watchlist": load_watchlist,
            "ensure_profile_seed": ensure_profile_seed,
            "save_watchlist": save_watchlist,
            "create_generation_job": create_generation_job,
        }

    def do_GET(self) -> None:
        path = urlparse(self.path).path
        response = api_endpoints.handle_get(path, self.api_services())
        if response:
            data, status = response
            return self.send_json(data, status)
        return super().do_GET()

    def do_POST(self) -> None:
        path = urlparse(self.path).path
        data, status = api_endpoints.handle_post(path, self.api_services())
        return self.send_json(data, status)

    def do_DELETE(self) -> None:
        path = urlparse(self.path).path
        data, status = api_endpoints.handle_delete(path, self.api_services())
        return self.send_json(data, status)


def check() -> None:
    smoke_ticker = (load_watchlist() or ["AAPL"])[0]
    report = build_report(smoke_ticker)
    assert report["ticker"] == smoke_ticker
    assert report["quote"]["price"]
    assert report["metrics"]
    assert report["news"]["items"]
    assert report["news"]["summary"]["candidate_count"] > 0
    assert 0 < report["news"]["summary"]["included_count"] <= 10
    assert all("published_at" in item for item in report["news"]["items"])
    assert report["no_technical_analysis"] is True
    text = json.dumps(report, ensure_ascii=False).lower()
    forbidden = ["k线", "均线", "支撑位", "阻力位", "狙击点"]
    assert not any(word.lower() in text for word in forbidden)
    print("OK: MeowFin V1 smoke check passed")


def generate_all_watchlist() -> list[dict]:
    results = []
    for ticker in load_watchlist():
        try:
            report = build_report(ticker, force_refresh=True, save_snapshot=True, generate_memo=True)
            results.append({"ticker": ticker, "ok": bool(report.get("value_analysis", {}).get("ok")), "status": report.get("valuation", {}).get("value_status")})
        except Exception as exc:
            results.append({"ticker": ticker, "ok": False, "error": f"{type(exc).__name__}: {exc}"})
    return results


def public_job(job: dict | None) -> dict | None:
    if not job:
        return None
    return {key: value for key, value in job.items() if key != "thread"}


def create_generation_job(tickers: list[str], *, allow_large_filing: bool = False, mode: str = "full") -> dict:
    cleaned = []
    for ticker in tickers:
        item = str(ticker).upper().strip()
        if item and item not in cleaned:
            cleaned.append(item)
    if not cleaned:
        raise ValueError("no tickers")
    with JOB_LOCK:
        busy = [ticker for ticker in cleaned if ticker in RUNNING_TICKERS]
        if busy:
            existing = next((job for job in JOBS.values() if job.get("status") in {"queued", "running"} and any(t in job.get("tickers", []) for t in busy)), None)
            if existing:
                return public_job(existing)
        job_id = datetime.now(timezone.utc).strftime("%Y%m%d%H%M%S") + "-" + "-".join(cleaned[:2])
        job = {
            "id": job_id,
            "tickers": cleaned,
            "allow_large_filing": bool(allow_large_filing),
            "mode": mode,
            "status": "queued",
            "created_at": now_iso(),
            "started_at": None,
            "finished_at": None,
            "current_ticker": None,
            "results": [],
            "error": None,
        }
        JOBS[job_id] = job
        RUNNING_TICKERS.update(cleaned)
    thread = threading.Thread(target=run_generation_job, args=(job_id,), daemon=True)
    with JOB_LOCK:
        JOBS[job_id]["thread"] = thread
    thread.start()
    return public_job(job)


def run_generation_job(job_id: str) -> None:
    with JOB_LOCK:
        job = JOBS[job_id]
        job["status"] = "running"
        job["started_at"] = now_iso()
        tickers = list(job["tickers"])
    try:
        for ticker in tickers:
            with JOB_LOCK:
                job["current_ticker"] = ticker
            try:
                if job.get("mode") == "large_filing_only":
                    filing = ensure_fundamental_baseline(ticker, force=True, allow_large_filing=True)
                    weekly = {"status": "ready", "limitations": []}
                else:
                    filing_kwargs = {"allow_large_filing": True} if job.get("allow_large_filing") else {}
                    filing = ensure_filing_research_snapshots(ticker, **filing_kwargs)
                    weekly = ensure_news_intelligence(ticker) if filing.get("status") == "ready" else {"status": "data_insufficient", "limitations": filing.get("limitations", [])}
                report = build_report(ticker, force_refresh=True, save_snapshot=True, generate_memo=False)
                report["fundamental_baseline"] = read_fundamental(ticker)
                report["fundamental_history_summary"] = read_fundamental(ticker).get("history", [])
                report["value_analysis"] = {
                    "ok": filing.get("status") == "ready" and weekly.get("status") == "ready",
                    "generated_at": now_iso(),
                    "error": "; ".join(filing.get("limitations", []) + weekly.get("limitations", [])) if filing.get("status") != "ready" or weekly.get("status") != "ready" else None,
                }
                save_report_record(report)
                item = {
                    "ticker": ticker,
                    "ok": report["value_analysis"]["ok"],
                    "offline_status": "ready" if report["value_analysis"]["ok"] else "analysis_missing",
                    "value_status": ((weekly.get("valuations") or {}).get("2a") or {}).get("valuation", {}).get("value_status"),
                }
                if not item["ok"]:
                    item["error"] = (report.get("value_analysis") or {}).get("error") or generation_unavailable_error(report)
            except Exception as exc:
                item = {"ticker": ticker, "ok": False, "error": f"{type(exc).__name__}: {exc}"}
            with JOB_LOCK:
                job["results"].append(item)
        with JOB_LOCK:
            job["status"] = "complete" if all(result.get("ok") for result in job["results"]) else "failed"
            job["finished_at"] = now_iso()
            job["current_ticker"] = None
    except Exception as exc:
        with JOB_LOCK:
            job["status"] = "failed"
            job["error"] = f"{type(exc).__name__}: {exc}"
            job["finished_at"] = now_iso()
    finally:
        with JOB_LOCK:
            for ticker in tickers:
                RUNNING_TICKERS.discard(ticker)


def get_generation_job(job_id: str) -> dict | None:
    with JOB_LOCK:
        return public_job(JOBS.get(job_id))


def scheduler_loop(interval_hours: float) -> None:
    seconds = max(60, int(interval_hours * 3600))
    print(f"MeowFin scheduler running every {round(seconds / 3600, 2)} hours. Ctrl+C to stop.")
    while True:
        print(json.dumps({"generated_at": now_iso(), "results": generate_all_watchlist()}, ensure_ascii=False, indent=2))
        time.sleep(seconds)


def main() -> None:
    runtime.configure_utf8_stdout(sys.stdout)
    load_dotenv()
    parser = argparse.ArgumentParser()
    parser.add_argument("--host", default=os.environ.get("HOST", "0.0.0.0"))
    parser.add_argument("--port", type=int, default=int(os.environ.get("PORT", "8090")))
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--generate", help="Offline-generate full cached value analysis for a ticker, e.g. AAPL")
    parser.add_argument("--generate-all", action="store_true", help="Offline-generate full cached value analysis for every watchlist ticker")
    parser.add_argument("--quarterly", help="Generate and persist 1a/1b filing research for a ticker")
    parser.add_argument("--weekly", help="Run one manual News Intelligence and 2a/2b research cycle")
    parser.add_argument("--recompile-financials", help="Recompile stored financial artifacts for one ticker")
    parser.add_argument("--migrate-financials", action="store_true", help="Migrate stored financial artifacts for active watchlist tickers")
    parser.add_argument("--scheduler", action="store_true", help="Run local watchlist generation loop")
    parser.add_argument("--scheduler-interval-hours", type=float, default=24.0)
    args = parser.parse_args()
    if args.check:
        check()
        return
    if args.generate:
        baseline = current_baseline_for_generation(args.generate)
        if baseline.get("status") == "ready":
            print(f"OK: quarterly fundamental baseline generated for {baseline['ticker']}")
        else:
            print(json.dumps(baseline, ensure_ascii=False, indent=2))
            raise SystemExit(1)
        return
    if args.generate_all:
        print(json.dumps({"results": generate_all_watchlist()}, ensure_ascii=False, indent=2))
        return
    if args.quarterly:
        result = ensure_filing_research_snapshots(args.quarterly)
        print(json.dumps(result, ensure_ascii=False, indent=2))
        if result.get("status") != "ready":
            raise SystemExit(1)
        return
    if args.weekly:
        result = ensure_news_intelligence(args.weekly)
        print(json.dumps(result, ensure_ascii=False, indent=2))
        if result.get("status") != "ready":
            raise SystemExit(1)
        return
    if args.recompile_financials or args.migrate_financials:
        result = financial_migration.migrate_active_watchlist(
            DB_PATH,
            runner=run_codex_json_prompt,
            ticker=args.recompile_financials,
            _compile=compile_filing_financials,
            _profile_loader=company_profile,
        )
        print(json.dumps(result, ensure_ascii=False, indent=2))
        if result.get("failed"):
            raise SystemExit(1)
        return
    if args.scheduler:
        scheduler_loop(args.scheduler_interval_hours)
        return
    httpd = ThreadingHTTPServer((args.host, args.port), Handler)
    print(f"MeowFin running at http://127.0.0.1:{args.port}")
    print(f"Tailscale/LAN: http://<this-computer-ip>:{args.port}")
    httpd.serve_forever()


if __name__ == "__main__":
    main()








