from __future__ import annotations

import hashlib
import re
from html.parser import HTMLParser


SUPPORTED_FORMS = {"10-Q", "10-K"}
# The filing is sent to Codex as one coherent document.  Above this limit we
# deliberately stop rather than silently trim context and create a partial view.
MAX_FILING_TEXT_CHARS = 240_000
MAX_FORCED_FILING_TEXT_CHARS = 450_000


def cache_name(url: str) -> str:
    return "sec_filing_" + hashlib.sha256(url.encode("utf-8")).hexdigest()[:24]


def select_latest_supported_filing(submissions: dict) -> dict | None:
    recent = (submissions.get("filings") or {}).get("recent") or {}
    rows = []
    for index, form in enumerate(recent.get("form") or []):
        if form not in SUPPORTED_FORMS:
            continue
        accession = (recent.get("accessionNumber") or [])[index] if index < len(recent.get("accessionNumber") or []) else None
        filed_at = (recent.get("filingDate") or [])[index] if index < len(recent.get("filingDate") or []) else None
        if accession and filed_at:
            rows.append({"form": form, "accession_number": accession, "filed_at": filed_at, "period_end": (recent.get("reportDate") or [None])[index] if index < len(recent.get("reportDate") or []) else None, "primary_document": (recent.get("primaryDocument") or [None])[index] if index < len(recent.get("primaryDocument") or []) else None})
    return max(rows, key=lambda row: (row["filed_at"], row["accession_number"])) if rows else None


def filing_document_url(cik: str, accession_number: str, primary_document: str) -> str:
    return f"https://www.sec.gov/Archives/edgar/data/{int(cik)}/{accession_number.replace('-', '')}/{primary_document}"


def fiscal_period_for_filing(form: str, report_date: str, accession_rows: list[dict]) -> str:
    row = next((item for item in accession_rows if item.get("fy")), None)
    if form == "10-K":
        return f"{row.get('fy') if row else report_date[:4]}-FY"
    quarter = next((item for item in accession_rows if item.get("fp") in {"Q1", "Q2", "Q3"}), None)
    return f"{quarter['fy']}-{quarter['fp']}" if quarter and quarter.get("fy") else report_date


class _TextExtractor(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.parts: list[str] = []
        self.skip = 0

    def handle_starttag(self, tag, attrs):
        if tag in {"script", "style", "noscript"}:
            self.skip += 1
        elif tag in {"p", "div", "tr", "li", "h1", "h2", "h3", "h4", "br", "td", "th"}:
            self.parts.append("\n")

    def handle_endtag(self, tag):
        if tag in {"script", "style", "noscript"} and self.skip:
            self.skip -= 1
        elif tag in {"p", "div", "tr", "li", "h1", "h2", "h3", "h4", "td", "th"}:
            self.parts.append("\n")

    def handle_data(self, data):
        if not self.skip:
            self.parts.append(data)


def html_to_filing_text(html: str) -> str:
    parser = _TextExtractor()
    parser.feed(html)
    return re.sub(r"\n{3,}", "\n\n", re.sub(r"[ \t]+", " ", "".join(parser.parts))).strip()


def _section_matches(form: str) -> list[tuple[str, str]]:
    common = [("MD&A", r"item\s+2\.?\s+management.{0,80}discussion|item\s+7\.?\s+management.{0,80}discussion"), ("Segment Information", r"segment\s+(?:information|reporting)"), ("Financial Statements and Notes", r"financial\s+statements|notes\s+to\s+(?:the\s+)?financial")]
    return ([ ("Business", r"item\s+1\.?\s+business"), ("Risk Factors", r"item\s+1a\.?\s+risk\s+factors") ] if form == "10-K" else [("Risk Factors", r"item\s+1a\.?\s+risk\s+factors")]) + common


def extract_filing_sections(text: str, form: str) -> list[dict]:
    matches = []
    for label, pattern in _section_matches(form):
        found = re.search(pattern, text, flags=re.I)
        if found:
            matches.append((found.start(), label))
    matches.sort()
    sections = []
    for index, (start, label) in enumerate(matches):
        end = matches[index + 1][0] if index + 1 < len(matches) else min(len(text), start + 80_000)
        body = text[start:end].strip()
        if body:
            sections.append({"label": label, "text": body[:80_000]})
    return sections


def accession_facts(companyfacts: dict, accession_number: str) -> list[dict]:
    facts = []
    for taxonomy, tags in (companyfacts.get("facts") or {}).items():
        for name, definition in tags.items():
            for unit, rows in (definition.get("units") or {}).items():
                for row in rows:
                    if row.get("accn") == accession_number and row.get("form") in SUPPORTED_FORMS:
                        facts.append({"name": name, "unit": unit, "value": row.get("val"), "period_start": row.get("start"), "period_end": row.get("end"), "filed_at": row.get("filed"), "form": row.get("form"), "fy": row.get("fy"), "fp": row.get("fp"), "source_tag": f"{taxonomy}:{name}", "accession_number": accession_number})
    return facts


def fetch_filing_package(ticker: str, cik: str, *, fetch_json, fetch_text, max_filing_text_chars: int = MAX_FILING_TEXT_CHARS) -> dict | None:
    max_filing_text_chars = min(max_filing_text_chars, MAX_FORCED_FILING_TEXT_CHARS)
    padded = str(int(cik)).zfill(10)
    submissions = fetch_json(f"https://data.sec.gov/submissions/CIK{padded}.json")
    filing = select_latest_supported_filing(submissions)
    if not filing or not filing.get("primary_document"):
        return None
    facts_json = fetch_json(f"https://data.sec.gov/api/xbrl/companyfacts/CIK{padded}.json")
    facts = accession_facts(facts_json, filing["accession_number"])
    filing["fiscal_period"] = fiscal_period_for_filing(filing["form"], filing.get("period_end") or filing["filed_at"], facts)
    url = filing_document_url(cik, filing["accession_number"], filing["primary_document"])
    filing_text = html_to_filing_text(fetch_text(url))
    if len(filing_text) > max_filing_text_chars:
        return {"ticker": ticker.upper(), **filing, "source_url": url, "facts": facts, "sections": [], "filing_text_chars": len(filing_text), "max_filing_text_chars": max_filing_text_chars, "force_allowed": len(filing_text) <= MAX_FORCED_FILING_TEXT_CHARS, "filing_text_truncated": False, "status": "content_too_large", "limitations": [f"原始 filing 规范化后为 {len(filing_text):,} 字符，超过 {max_filing_text_chars:,} 字符的单文档 Codex 上限；未生成部分解读。"]}
    return {"ticker": ticker.upper(), **filing, "source_url": url, "facts": facts, "filing_text": filing_text, "sections": extract_filing_sections(filing_text, filing["form"]), "filing_text_chars": len(filing_text), "filing_text_truncated": False, "status": "facts_ready", "limitations": []}
