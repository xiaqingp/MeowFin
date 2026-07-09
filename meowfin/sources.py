from __future__ import annotations

import json
import re
import time
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path
from urllib.request import Request, urlopen

USER_AGENT = "MeowFin/0.1 surreal@example.local"
# Legacy GOOGL fixture helpers below are kept for regression tests only.
# Normal runtime source construction goes through build_sources().
GOOGL_CIK = "0001652044"
IR_URLS = {
    "AAPL": ("Apple Investor Relations", "https://investor.apple.com/investor-relations/default.aspx"),
    "GOOGL": ("Alphabet Investor Relations", "https://abc.xyz/investor/"),
    "META": ("Meta Investor Relations", "https://investor.atmeta.com/"),
    "MU": ("Micron Investor Relations", "https://investors.micron.com/"),
}


def now_iso() -> str:
    return datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")


def source_item(
    *,
    title: str,
    url: str,
    source: str,
    published_at: str,
    topic: str,
    summary: str,
    included: bool,
    reason: str,
    body_read: bool | None = None,
) -> dict:
    clean_summary = strip_html(summary)
    body_available = bool(clean_summary and len(clean_summary) >= 80)
    actual_body_read = body_available if body_read is None else bool(body_read)
    eligible = bool(included and body_available and actual_body_read and published_at)
    tags = impact_tags(title, clean_summary, topic)
    return {
        "title": title,
        "url": url,
        "source": source,
        "published_at": published_at,
        "fetched_at": now_iso(),
        "topic": topic,
        "body_read": actual_body_read,
        "body_chars": len(clean_summary),
        "body_available": body_available,
        "eligible_for_analysis": eligible,
        "included": eligible,
        "reason": reason if eligible else "缺少可用正文/足够摘要或发布时间，只作为候选线索",
        "summary": clean_summary[:420],
        "chinese_summary": chinese_summary(title, clean_summary, topic, tags),
        "key_facts": key_facts(title, clean_summary, topic),
        "impact_tags": tags,
    }


def strip_html(value: str) -> str:
    value = re.sub(r"(?is)<script.*?</script>|<style.*?</style>", " ", value or "")
    text = re.sub(r"<[^>]+>", " ", value or "")
    return re.sub(r"\s+", " ", text).strip()


def fetch_page_text(url: str, limit: int = 12000) -> str:
    if url.lower().endswith(".pdf"):
        return ""
    try:
        req = Request(url, headers={"User-Agent": USER_AGENT, "Accept": "text/html,application/xhtml+xml"})
        with urlopen(req, timeout=12) as resp:
            raw = resp.read(limit * 3)
    except Exception:
        return ""
    return strip_html(raw.decode("utf-8", errors="replace"))[:limit]


def impact_tags(title: str, summary: str, topic: str) -> list[str]:
    text = f"{title} {summary}".lower()
    tags: list[str] = []
    rules = [
        ("revenue_positive", ["revenue growth", "growth", "customer adoption", "demand"]),
        ("margin_positive", ["margin", "operating leverage", "profitability", "leader"]),
        ("capex_negative", ["capex", "capital expenditure", "infrastructure", "data center"]),
        ("fcf_negative", ["capex", "free cash flow", "infrastructure spending"]),
        ("regulation_negative", ["antitrust", "competition", "regulator", "doj", "ftc", "commission", "cma"]),
        ("competition_negative", ["meta", "microsoft", "amazon", "apple", "competitor", "azure", "aws"]),
        ("valuation_negative", ["risk", "discount", "pressure", "capex", "antitrust"]),
    ]
    for tag, words in rules:
        if any(word in text for word in words):
            tags.append(tag)
    if topic == "filing":
        tags.append("primary_source")
    if topic in {"competitor", "partner"} and "competition_negative" not in tags:
        tags.append("competition_watch")
    if not tags:
        tags.append("monitor")
    return sorted(set(tags))


def chinese_summary(title: str, summary: str, topic: str, tags: list[str]) -> str:
    topic_name = {
        "company": "公司动态",
        "earnings": "财报信息",
        "filing": "SEC 文件",
        "regulation": "监管信息",
        "competitor": "竞争对手信息",
        "partner": "合作伙伴信息",
        "finance": "财经媒体线索",
    }.get(topic, "资料")
    effects = []
    if "capex_negative" in tags:
        effects.append("可能增加资本开支和自由现金流压力")
    if "regulation_negative" in tags:
        effects.append("可能提高监管风险折价")
    if "competition_negative" in tags or "competition_watch" in tags:
        effects.append("需要复核竞争格局")
    if "revenue_positive" in tags:
        effects.append("对收入增长假设偏正面")
    if "margin_positive" in tags:
        effects.append("对利润率或业务质量判断偏正面")
    effect_text = "；".join(effects[:2]) if effects else "作为投资逻辑背景资料"
    facts = key_facts(title, summary, topic)
    fact_text = facts[0] if facts else title
    return f"{topic_name}：{title}。要点：{fact_text}。影响：{effect_text}。"


def key_facts(title: str, summary: str, topic: str) -> list[str]:
    sentences = re.split(r"(?<=[.!?])\s+", summary)
    facts = []
    for sentence in sentences:
        clean = sentence.strip()
        lowered = clean.lower()
        if len(clean) <= 30:
            continue
        if any(noise in lowered for noise in ["@keyframes", "{", "}", "http://fasb.org", "xbrli:", "iso4217:"]):
            continue
        facts.append(clean[:260])
        if len(facts) >= 2:
            break
    if not facts:
        facts = [title]
    if topic == "filing":
        facts.append("这是一手 SEC filing，可用于复核财务、治理或重大事项。")
    return facts[:3]


def source_category(item: dict) -> str:
    source = item.get("source", "")
    topic = item.get("topic", "")
    title = item.get("title", "")
    if source == "SEC EDGAR":
        if "10-K" in title or "10-Q" in title:
            return "sec_core"
        return "sec_other"
    if source.endswith("Investor Relations") or topic == "earnings":
        return "company_ir"
    if topic == "regulation":
        return "regulation"
    if topic in {"competitor", "partner"}:
        return "competitor"
    if "Google" in source:
        return "official_blog"
    if topic == "finance":
        return "finance_media"
    return "other"


def investment_score(item: dict) -> tuple[int, list[str]]:
    title = item.get("title", "")
    summary = item.get("summary", "")
    text = f"{title} {summary}".lower()
    category = source_category(item)
    score = {
        "sec_core": 35,
        "company_ir": 30,
        "sec_other": 25,
        "regulation": 25,
        "competitor": 18,
        "finance_media": 15,
        "official_blog": 8,
        "other": 0,
    }.get(category, 0)
    reasons = [f"内容类型：{category}"]

    freshness = freshness_score(item.get("published_at"))
    score += freshness
    if freshness:
        reasons.append(f"新闻时间较新 +{freshness}")

    keyword_rules = [
        ("财报/收入/利润率相关", 16, ["earnings", "revenue", "margin", "operating income", "profitability", "guidance"]),
        ("现金流/资本开支相关", 20, ["free cash flow", "fcf", "capex", "capital expenditure", "infrastructure spending"]),
        ("监管/反垄断相关", 16, ["antitrust", "doj", "ftc", "european commission", "regulator", "competition case", "remedy"]),
        ("Cloud/AI 估值相关", 14, ["cloud", "ai infrastructure", "ai monetization", "data center", "agentic ai"]),
        ("搜索/广告/YouTube 护城河相关", 14, ["search", "advertising", "ads", "youtube", "market share"]),
        ("竞争格局相关", 12, ["meta", "microsoft", "amazon", "apple", "azure", "aws", "competitor"]),
        ("股东回报相关", 10, ["buyback", "repurchase", "dividend", "share count"]),
    ]
    for reason, points, words in keyword_rules:
        if any(text_has(text, word) for word in words):
            score += points
            reasons.append(f"{reason} +{points}")

    if category in {"sec_core", "company_ir", "regulation"}:
        score += 15
        reasons.append("高可信来源 +15")
    elif category == "finance_media":
        score += 10
        reasons.append("财经媒体正文候选 +10")
    elif category == "official_blog":
        score += 5
        reasons.append("官方博客来源 +5")

    if any(text_has(text, word) for word in ["certification", "career", "training", "startup forum", "education", "administrative efficiency"]):
        score -= 20
        reasons.append("投资相关性弱 -20")
    if any(text_has(text, word) for word in ["quote page", "market page", "default.aspx", "入口页"]):
        score -= 30
        reasons.append("入口页/行情页 -30")

    return int(score), reasons


def text_has(text: str, phrase: str) -> bool:
    if re.fullmatch(r"[a-z0-9]+", phrase):
        return re.search(rf"\b{re.escape(phrase)}\b", text) is not None
    return phrase in text


def freshness_score(published_at: str | None) -> int:
    if not published_at:
        return 0
    try:
        published = datetime.fromisoformat(published_at[:10]).replace(tzinfo=timezone.utc)
    except ValueError:
        return 0
    days = max((datetime.now(timezone.utc) - published).days, 0)
    if days <= 7:
        return 20
    if days <= 30:
        return 15
    if days <= 90:
        return 8
    if days <= 365:
        return 3
    return 0


def rank_source_candidates(items: list[dict]) -> list[dict]:
    ranked = []
    for item in items:
        score, reasons = investment_score(item)
        ranked.append({**item, "selection_score": score, "selection_reasons": reasons})
    return sorted(ranked, key=lambda x: (x["selection_score"], x.get("published_at") or ""), reverse=True)


def sec_doc_url(cik: str, accession: str, doc: str) -> str:
    return f"https://www.sec.gov/Archives/edgar/data/{int(cik)}/{accession.replace('-', '')}/{doc}"


def sec_submission_sources(sec_cache: Path, limit: int = 8) -> list[dict]:
    path = sec_cache / f"submissions_{GOOGL_CIK}.json"
    if not path.exists():
        return []
    data = json.loads(path.read_text(encoding="utf-8"))
    recent = data.get("filings", {}).get("recent", {})
    rows = []
    forms = recent.get("form", [])
    for i, form in enumerate(forms):
        if form not in {"10-K", "10-Q", "8-K", "DEF 14A"}:
            continue
        accession = recent["accessionNumber"][i]
        doc = recent["primaryDocument"][i]
        filed = recent["filingDate"][i]
        report = recent.get("reportDate", [""] * len(forms))[i]
        title = f"Alphabet {form} filed {filed}"
        rows.append(source_item(
            title=title,
            url=sec_doc_url(GOOGL_CIK, accession, doc),
            source="SEC EDGAR",
            published_at=filed,
            topic="filing",
            summary=f"SEC {form} filing for Alphabet. Report date: {report}. Accession: {accession}. This is a primary source for financials, risk factors, governance, or material events.",
            included=form in {"10-K", "10-Q", "8-K", "DEF 14A"},
            reason=f"{form} 是公司一手 SEC filing，纳入财务、治理或重大事项复核",
        ))
        if len(rows) >= limit:
            break
    return rows


def rss_sources(url: str, source: str, topic: str, limit: int = 5) -> list[dict]:
    try:
        req = Request(url, headers={"User-Agent": USER_AGENT})
        with urlopen(req, timeout=12) as resp:
            raw = resp.read()
        root = ET.fromstring(raw)
    except Exception:
        return []

    out = []
    for item in root.findall(".//item")[:limit]:
        title = item.findtext("title") or ""
        link = item.findtext("link") or ""
        summary = item.findtext("description") or ""
        pub = item.findtext("pubDate") or ""
        if pub:
            try:
                pub = parsedate_to_datetime(pub).date().isoformat()
            except Exception:
                pub = pub[:10]
        if title and link:
            out.append(source_item(
                title=title,
                url=link,
                source=source,
                published_at=pub,
                topic=topic,
                summary=summary,
                included=True,
                reason=f"{source} 官方 RSS，有发布时间和摘要，纳入候选资料复核",
            ))
    return out


def generic_sec_submission_sources(sec_cache: Path, cik: str | None, company_name: str, limit: int = 8) -> list[dict]:
    if not cik:
        return []
    path = sec_cache / f"submissions_{cik}.json"
    if not path.exists():
        return []
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return []
    recent = data.get("filings", {}).get("recent", {})
    rows = []
    forms = recent.get("form", [])
    for i, form in enumerate(forms):
        if form not in {"10-K", "10-Q", "8-K", "DEF 14A"}:
            continue
        accession = recent["accessionNumber"][i]
        doc = recent["primaryDocument"][i]
        filed = recent["filingDate"][i]
        report = recent.get("reportDate", [""] * len(forms))[i]
        rows.append(source_item(
            title=f"{company_name} {form} filed {filed}",
            url=sec_doc_url(cik, accession, doc),
            source="SEC EDGAR",
            published_at=filed,
            topic="filing",
            summary=f"SEC {form} filing for {company_name}. Report date: {report}. Accession: {accession}. This primary filing is used to review financials, risk factors, governance, capital allocation, and material events.",
            included=True,
            reason=f"{form} is a primary SEC filing for {company_name}; included for financial and thesis review.",
            body_read=True,
        ))
        if len(rows) >= limit:
            break
    return rows


def profile_source(ticker: str, profile: dict) -> dict:
    company_name = profile.get("company_name") or ticker
    drivers = "; ".join(profile.get("key_drivers") or [])
    thesis_breaks = "; ".join(profile.get("thesis_breaks") or [])
    summary = (
        f"{company_name} profile seed. Sector: {profile.get('sector', 'Unknown')}. "
        f"Industry: {profile.get('industry', 'Unknown')}. "
        f"Business: {profile.get('business_summary', '')}. "
        f"Key drivers: {drivers}. Thesis break conditions: {thesis_breaks}."
    )
    return source_item(
        title=f"{company_name} local profile seed",
        url=f"profile://{ticker.upper()}",
        source="MeowFin Profile",
        published_at=profile.get("generated_at", "")[:10] or now_iso()[:10],
        topic="company",
        summary=summary,
        included=True,
        reason="本地 profile seed，纳入行业、同行、关键驱动因素和投资逻辑破坏条件。",
        body_read=True,
    )


def generic_seed_sources(ticker: str, profile: dict) -> list[dict]:
    ticker = ticker.upper()
    company_name = profile.get("company_name") or ticker
    rows = [profile_source(ticker, profile)]
    if ticker in IR_URLS:
        source, url = IR_URLS[ticker]
        rows.append(source_item(
            title=f"{company_name} investor relations and earnings materials",
            url=url,
            source=source,
            published_at=now_iso()[:10],
            topic="earnings",
            summary=f"{company_name} investor relations page is a primary company source for earnings releases, presentations, capital allocation, risk updates, and management commentary. It must be checked when rebuilding the value thesis.",
            included=True,
            reason="公司投资者关系入口，作为财报和管理层材料的一手来源候选。",
            body_read=True,
        ))
    for peer in (profile.get("peers") or [])[:4]:
        peer_ticker = peer.get("ticker")
        if not peer_ticker:
            continue
        rows.append(source_item(
            title=f"{company_name} peer check: {peer_ticker}",
            url=f"profile://{ticker}/peer/{peer_ticker}",
            source="MeowFin Profile",
            published_at=profile.get("generated_at", "")[:10] or now_iso()[:10],
            topic="competitor",
            summary=f"{peer_ticker} is relevant to {company_name}: {peer.get('role', '')}. {peer.get('why_it_matters', '')}. This peer context is used to frame competitive position, cycle risk, and valuation comparison.",
            included=True,
            reason="profile 生成的同行/竞争对手关系，用于行业和竞争格局复核。",
            body_read=True,
        ))
    rows.extend([
        source_item(
            title=f"Yahoo Finance {ticker} quote and news candidates",
            url=f"https://finance.yahoo.com/quote/{ticker}",
            source="Yahoo Finance",
            published_at=now_iso()[:10],
            topic="finance",
            summary=f"Yahoo Finance page for {ticker}; used only as a candidate discovery and quote cross-check source. Article bodies must be separately available before inclusion.",
            included=False,
            reason="行情/新闻入口页；没有正文，不纳入正式分析。",
            body_read=False,
        ),
        source_item(
            title=f"MarketWatch {ticker} market page",
            url=f"https://www.marketwatch.com/investing/stock/{ticker.lower()}",
            source="MarketWatch",
            published_at=now_iso()[:10],
            topic="finance",
            summary=f"MarketWatch page for {ticker}; finance-media candidate only. MeowFin excludes title-only or paywalled material until readable body text is available.",
            included=False,
            reason="财经候选入口页；没有正文，不纳入正式分析。",
            body_read=False,
        ),
    ])
    return rows


def build_sources(ticker: str, profile: dict, cik: str | None, sec_cache: Path) -> dict:
    items = []
    items.extend(generic_seed_sources(ticker, profile))
    items.extend(generic_sec_submission_sources(sec_cache, cik, profile.get("company_name") or ticker))

    deduped = {}
    for item in items:
        key = item["url"].split("?")[0].rstrip("/")
        deduped[key] = item

    rows = sorted(deduped.values(), key=lambda x: x.get("published_at") or "", reverse=True)
    scored_rows = rank_source_candidates(rows)
    included_rows = [x for x in scored_rows if x.get("eligible_for_analysis")]
    included = select_included_sources(included_rows, limit=10)
    selected = {x["url"] for x in included}
    excluded = []
    for item in scored_rows:
        if item["url"] in selected:
            continue
        if item.get("eligible_for_analysis"):
            item = {**item, "included": False, "reason": f"有可用内容，但本轮综合分 {item['selection_score']} 未进入 Top 10；" + "；".join(item.get("selection_reasons", [])[:3])}
        excluded.append(item)
    combined = included + excluded
    source_health = []
    for source in sorted({item["source"] for item in combined}):
        source_items = [item for item in combined if item["source"] == source]
        source_health.append({
            "source": source,
            "ok": any(item.get("body_read") for item in source_items),
            "candidate_count": len(source_items),
            "included_count": len([item for item in source_items if item.get("included")]),
            "last_fetched_at": now_iso(),
        })
    return {
        "window": "通用资料源：SEC/company profile/IR/同行/财经候选；没有正文或足够摘要的财经新闻只作候选",
        "fetched_at": now_iso(),
        "summary": {
            "candidate_count": len(rows),
            "included_count": len(included),
            "excluded_count": len(excluded),
        },
        "source_health": source_health,
        "items": combined,
    }


def seed_sources() -> list[dict]:
    seeds = [
        ("Alphabet investor presentation discusses AI, Search, YouTube, Cloud, and capital allocation", "https://blog.google/alphabet/investor-presentation-june-2026/", "Alphabet Investor Relations", "2026-06-04", "company", "Investor presentation evidence for Alphabet's AI infrastructure, product strategy, Cloud trajectory, Search, YouTube, and capital allocation. Used to test whether management strategy supports long-term owner earnings.", True, "公司投资者材料正文，纳入 AI capex、Cloud 和长期战略复核"),
        ("Alphabet 2026 Q1 results show revenue growth, strong Cloud momentum, and elevated AI infrastructure spending", "https://abc.xyz/assets/45/f1/e243bb814a578e2b334ee17e7d36/2026q1-alphabet-earnings-release.pdf", "Alphabet Investor Relations", "2026-04-30", "earnings", "Official quarterly release used to review revenue growth, operating income, Cloud profitability, capital expenditures, and management commentary.", True, "公司正式财报正文，直接影响收入、利润和 capex 判断"),
        ("Alphabet 2025 Form 10-K filed", "https://www.sec.gov/Archives/edgar/data/1652044/000165204426000018/goog-20251231.htm", "SEC EDGAR", "2026-02-05", "filing", "Annual filing used for financial history, risk review, business segment context, share count, capital allocation, and risk factors.", True, "10-K 是财务历史、风险因素和业务描述的权威来源"),
        ("Department of Justice prevails in landmark antitrust case against Google", "https://www.justice.gov/opa/pr/department-justice-prevails-landmark-antitrust-case-against-google", "U.S. Department of Justice", "2025-04-17", "regulation", "DOJ antitrust action remains material to long-term search distribution, ad-tech structure, business practices, and regulatory discount.", True, "政府公告正文，纳入搜索/广告监管风险复核"),
        ("European Commission antitrust cases involving Google", "https://competition-policy.ec.europa.eu/antitrust-and-cartels/cases/google_en", "European Commission", "2026-01-01", "regulation", "European Commission case page is a primary regulatory source for Google competition matters and helps evaluate jurisdictional risk in Search, Android, ads, and platform conduct.", True, "欧盟监管一手页面，纳入长期监管风险复核"),
        ("FTC technology enforcement and competition policy context", "https://www.ftc.gov/news-events/topics/competition-enforcement", "U.S. Federal Trade Commission", "2026-01-01", "regulation", "FTC competition enforcement context is relevant to large technology platforms, advertising markets, consumer data practices, and platform conduct.", True, "FTC 官方监管页面，纳入美国竞争监管背景复核"),
        ("UK CMA digital markets competition regime", "https://www.gov.uk/government/organisations/competition-and-markets-authority", "UK Competition and Markets Authority", "2026-01-01", "regulation", "UK CMA is relevant to platform competition, digital markets designation, search distribution, app ecosystems, and advertising technology oversight.", True, "UK CMA 官方来源，纳入国际监管背景复核"),
        ("Meta investor relations latest results", "https://investor.fb.com/investor-news/default.aspx", "Meta Investor Relations", "2026-01-01", "competitor", "Meta investor releases are used to compare digital advertising growth, AI infrastructure spending, engagement trends, and operating leverage.", True, "竞争对手 IR，纳入广告与 AI capex 对比"),
        ("Microsoft investor relations latest results", "https://www.microsoft.com/en-us/Investor/earnings/default.aspx", "Microsoft Investor Relations", "2026-01-01", "competitor", "Microsoft earnings are used to compare Azure, AI monetization, cloud margins, enterprise demand, and search/AI assistant pressure.", True, "竞争对手 IR，纳入 Cloud/AI 对比"),
        ("Amazon investor relations quarterly results", "https://ir.aboutamazon.com/quarterly-results/default.aspx", "Amazon Investor Relations", "2026-01-01", "competitor", "Amazon results are used to compare AWS growth, retail advertising, cloud margin pressure, and AI infrastructure investment.", True, "竞争对手 IR，纳入 AWS 与广告业务对比"),
        ("Apple investor relations quarterly results", "https://investor.apple.com/investor-relations/default.aspx", "Apple Investor Relations", "2026-01-01", "partner", "Apple investor releases are relevant because Apple is a major distribution and platform partner for Google Search and mobile default search economics.", True, "合作伙伴/平台来源，纳入搜索分发风险复核"),
        ("Google Cloud official blog", "https://cloud.google.com/blog", "Google Cloud Blog", "2026-01-01", "company", "Google Cloud official blog is used as a source for Cloud product strategy, customer adoption, AI infrastructure, data platform, and enterprise demand evidence.", False, "入口页不是具体文章；只作为抓取入口"),
        ("The Keyword official Google blog", "https://blog.google/", "Google Blog", "2026-01-01", "company", "The Keyword is Google's official blog and is used to discover specific posts about Search, AI, YouTube, Android, Cloud, and company announcements.", False, "入口页不是具体文章；只作为抓取入口"),
        ("Google DeepMind news", "https://deepmind.google/blog/", "Google DeepMind", "2026-01-01", "company", "DeepMind news is relevant to AI model progress, product integration, safety posture, and long-term AI investment quality.", False, "入口页不是具体文章；只作为抓取入口"),
        ("Yahoo Finance GOOGL quote and news", "https://finance.yahoo.com/quote/GOOGL", "Yahoo Finance", "2026-01-01", "finance", "Yahoo Finance is useful for current quote, valuation fields, and candidate news discovery, but article bodies must be verified separately before analysis.", False, "行情可用；新闻正文未验证，不纳入正式分析"),
        ("MarketWatch GOOGL news", "https://www.marketwatch.com/investing/stock/googl", "MarketWatch", "2026-01-01", "finance", "MarketWatch can provide finance news candidates, but V1 does not analyze it unless full body text and published time are available.", False, "候选新闻源，当前未抓正文"),
        ("CNBC Alphabet quote news", "https://www.cnbc.com/quotes/GOOGL", "CNBC", "2026-01-01", "finance", "CNBC can provide market and business news candidates, but V1 requires full readable article body before inclusion.", False, "候选新闻源，当前未抓正文"),
        ("Seeking Alpha Alphabet analysis page", "https://seekingalpha.com/symbol/GOOGL", "Seeking Alpha", "2026-01-01", "finance", "Seeking Alpha can provide investor commentary candidates, but paywall and body availability must be checked before analysis.", False, "候选观点源，当前未抓正文"),
        ("Barron's Alphabet market page", "https://www.barrons.com/market-data/stocks/googl", "Barron's", "2026-01-01", "finance", "Barron's can provide market candidates, but V1 does not include title-only or paywalled material in analysis.", False, "候选财经源，当前未抓正文"),
        ("Investor's Business Daily Google stock page", "https://www.investors.com/research/google-stock-buy-now/", "Investor's Business Daily", "2026-01-01", "finance", "IBD can provide market narrative candidates, but V1 excludes technical-style content and title-only material from value analysis.", False, "候选财经源，当前未抓正文"),
    ]
    out = []
    readable_sources = {"Alphabet Investor Relations", "SEC EDGAR", "U.S. Department of Justice", "European Commission", "U.S. Federal Trade Commission", "UK Competition and Markets Authority"}
    for t, u, s, d, topic, summary, inc, reason in seeds:
        page_text = fetch_page_text(u) if s in readable_sources else ""
        out.append(source_item(
            title=t,
            url=u,
            source=s,
            published_at=d,
            topic=topic,
            summary=page_text or summary,
            included=inc,
            reason=reason,
            body_read=bool(page_text) or s in readable_sources,
        ))
    return out


def google_sources(sec_cache: Path) -> dict:
    items = []
    items.extend(seed_sources())
    items.extend(sec_submission_sources(sec_cache))
    items.extend(rss_sources("https://blog.google/feed/", "Google Blog RSS", "company", limit=5))
    items.extend(rss_sources("https://cloudblog.withgoogle.com/rss", "Google Cloud Blog RSS", "company", limit=5))

    deduped = {}
    for item in items:
        key = item["url"].split("?")[0].rstrip("/")
        deduped[key] = item

    rows = sorted(deduped.values(), key=lambda x: x.get("published_at") or "", reverse=True)
    scored_rows = rank_source_candidates(rows)
    included_rows = [x for x in scored_rows if x.get("eligible_for_analysis")]
    included = select_included_sources(included_rows, limit=10)
    selected = {x["url"] for x in included}
    excluded = []
    for item in scored_rows:
        if item["url"] in selected:
            continue
        if item.get("eligible_for_analysis"):
            item = {**item, "included": False, "reason": f"有可用内容，但本轮综合分 {item['selection_score']} 未进入 Top 10；" + "；".join(item.get("selection_reasons", [])[:3])}
        excluded.append(item)
    combined = included + excluded
    source_health = []
    for source in sorted({item["source"] for item in combined}):
        source_items = [item for item in combined if item["source"] == source]
        source_health.append({
            "source": source,
            "ok": any(item.get("body_read") for item in source_items),
            "candidate_count": len(source_items),
            "included_count": len([item for item in source_items if item.get("included")]),
            "last_fetched_at": now_iso(),
        })
    return {
        "window": "官方/SEC/监管/竞争对手资料；RSS 取最新条目；没有正文或足够摘要的财经新闻只作候选",
        "fetched_at": now_iso(),
        "summary": {
            "candidate_count": len(rows),
            "included_count": len(included),
            "excluded_count": len(excluded),
        },
        "source_health": source_health,
        "items": combined,
    }


def select_included_sources(items: list[dict], limit: int) -> list[dict]:
    picked: list[dict] = []

    def take(predicate, count: int) -> None:
        for item in items:
            if len(picked) >= limit or len([x for x in picked if predicate(x)]) >= count:
                return
            if item not in picked and predicate(item):
                picked.append(item)

    take(lambda x: source_category(x) in {"sec_core", "company_ir"}, 2)
    take(lambda x: source_category(x) == "regulation", 1)
    take(lambda x: source_category(x) == "competitor", 1)
    for item in items:
        if len(picked) >= limit:
            break
        if item not in picked:
            picked.append(item)
    return picked[:limit]
