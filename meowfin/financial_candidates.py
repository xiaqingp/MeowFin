from datetime import date

from .financial_contracts import normalize_candidate


SEC_CONCEPTS = {
    "Revenues": "revenue",
    "RevenueFromContractWithCustomerExcludingAssessedTax": "revenue",
    "SalesRevenueNet": "revenue",
    "CostOfRevenue": "cost_of_revenue",
    "CostOfGoodsAndServicesSold": "cost_of_revenue",
    "GrossProfit": "gross_profit",
    "ResearchAndDevelopmentExpense": "research_and_development",
    "SellingAndMarketingExpense": "sales_and_marketing",
    "GeneralAndAdministrativeExpense": "general_and_administrative",
    "OperatingIncomeLoss": "operating_income",
    "NetIncomeLoss": "net_income",
    "NetCashProvidedByUsedInOperatingActivities": "operating_cash_flow",
    "PaymentsToAcquirePropertyPlantAndEquipment": "capex",
    "CashAndCashEquivalentsAtCarryingValue": "cash_and_equivalents",
    "LongTermDebtAndFinanceLeaseObligationsCurrent": "total_debt",
    "LongTermDebtCurrent": "total_debt",
    "LongTermDebt": "total_debt",
    "StockholdersEquity": "shareholder_equity",
}

CANONICAL_CONCEPTS = {
    "revenue",
    "cost_of_revenue",
    "gross_profit",
    "research_and_development",
    "sales_and_marketing",
    "general_and_administrative",
    "total_operating_expenses",
    "operating_income",
    "net_income",
    "operating_cash_flow",
    "capex",
    "free_cash_flow",
    "cash_and_equivalents",
    "total_debt",
    "shareholder_equity",
}

USE_CONCEPTS = {
    "cost of revenue": "cost_of_revenue",
    "cost of sales": "cost_of_revenue",
    "r&d": "research_and_development",
    "research and development": "research_and_development",
    "sales and marketing": "sales_and_marketing",
    "s&m": "sales_and_marketing",
    "general and administrative": "general_and_administrative",
    "g&a": "general_and_administrative",
    "operating income": "operating_income",
    "营业成本": "cost_of_revenue",
    "研发": "research_and_development",
    "销售与营销": "sales_and_marketing",
    "管理费用": "general_and_administrative",
    "营业利润": "operating_income",
}

CODEX_CONCEPT_ALIASES = {
    "net_sales": "revenue",
    "total_net_sales": "revenue",
    "total_revenue": "revenue",
    "total_cost_of_sales": "cost_of_revenue",
    "gross_margin": "gross_profit",
    "research_and_development_expense": "research_and_development",
    "operating_income_loss": "operating_income",
    "net_income_loss": "net_income",
    "net_cash_from_operating_activities": "operating_cash_flow",
    "capital_expenditures": "capex",
}


def _period(filing, row=None):
    row = row or {}
    kind = row.get("period_kind")
    start, end = row.get("period_start"), row.get("period_end") or filing.get("period_end")
    if not kind:
        if not start:
            kind = "instant"
        elif filing.get("form") == "10-K":
            kind = "annual"
        elif start and end:
            try:
                kind = "ytd" if (date.fromisoformat(end) - date.fromisoformat(start)).days > 120 else "quarter"
            except ValueError:
                kind = "quarter"
        else:
            kind = "quarter"
    return {
        "kind": kind,
        "start": start,
        "end": end,
        "fiscal_period": filing.get("fiscal_period"),
    }


def _provenance(filing, source_kind, claim_ids=None, row=None):
    row = row or {}
    claim_ids = list(claim_ids or ())
    if not claim_ids and (row.get("source_claim_id") or row.get("source_tag")):
        claim_ids = [row.get("source_claim_id") or row.get("source_tag")]
    return {
        "source_kind": source_kind,
        "source_url": filing.get("source_url"),
        "accession_number": filing.get("accession_number"),
        "source_claim_ids": claim_ids,
        **({"source_tag": row["source_tag"]} if row.get("source_tag") else {}),
    }


def _candidate(filing, concept, value, unit="USD", *, source_kind, row=None, dimensions=None, claim_ids=None):
    return normalize_candidate(
        {
            "concept": concept,
            "value": abs(value) if concept in USE_CONCEPTS.values() or concept == "capex" else value,
            "unit": unit or "USD",
            "period": _period(filing, row),
            "dimensions": dict(dimensions or {}),
            "provenance": _provenance(filing, source_kind, claim_ids, row),
            "fact_type": "reported_fact",
        }
    )


def from_sec_packet(packet):
    facts = []
    for row in packet.get("facts") or ():
        raw_concept = row.get("id") or row.get("name")
        concept = raw_concept if raw_concept in CANONICAL_CONCEPTS else SEC_CONCEPTS.get(raw_concept)
        if not concept:
            continue
        try:
            facts.append(
                _candidate(
                    packet,
                    concept,
                    row.get("value"),
                    row.get("unit") or "USD",
                    source_kind="sec_xbrl",
                    row=row,
                )
            )
        except ValueError:
            continue
    return facts


def from_codex_extraction(raw, filing):
    facts = []
    required = {"concept", "value", "unit", "period", "provenance"}
    for candidate in raw.get("candidate_facts") or ():
        if not isinstance(candidate, dict) or not required.issubset(candidate):
            continue
        provenance = dict(candidate.get("provenance") or {})
        if provenance.get("accession_number") != filing.get("accession_number"):
            continue
        try:
            concept = str(candidate.get("concept") or "").strip().lower()
            if concept.endswith("_revenue") and candidate.get("dimensions"):
                concept = "revenue"
            facts.append(
                normalize_candidate(
                    {
                        **candidate,
                        "concept": CODEX_CONCEPT_ALIASES.get(concept, concept),
                        "provenance": {**provenance, "source_kind": "codex_candidate"},
                    }
                )
            )
        except ValueError:
            continue
    return facts


def from_legacy_interpretation(value, filing):
    facts = []
    report = value.get("business_model_report") or {}
    gross = report.get("gross_margin_and_moat") or {}
    for concept in ("revenue", "cost_of_revenue", "gross_profit"):
        if isinstance(gross.get(concept), (int, float)):
            facts.append(
                _candidate(
                    filing,
                    concept,
                    gross[concept],
                    source_kind="filing_table",
                    claim_ids=gross.get("source_claim_ids"),
                )
            )

    streams = (report.get("revenue_segments") or {}).get("streams") or ()
    for stream in streams:
        if not isinstance(stream, dict) or not isinstance(stream.get("value"), (int, float)):
            continue
        name = str(stream.get("name") or "").strip()
        if not name:
            continue
        facts.append(
            _candidate(
                filing,
                "revenue",
                stream["value"],
                stream.get("unit") or "USD",
                source_kind="filing_table",
                dimensions={"product": name},
                claim_ids=stream.get("source_claim_ids"),
            )
        )

    expense_items = (report.get("operating_expenses") or {}).get("items") or ()
    for item in list(expense_items) + list(value.get("operating_uses") or ()):
        if not isinstance(item, dict) or not isinstance(item.get("value"), (int, float)):
            continue
        concept = USE_CONCEPTS.get(str(item.get("name") or "").strip().lower())
        if concept:
            facts.append(
                _candidate(
                    filing,
                    concept,
                    item["value"],
                    item.get("unit") or "USD",
                    source_kind="filing_table",
                    claim_ids=item.get("source_claim_ids"),
                )
            )

    cash = value.get("cash_conversion") or {}
    cash_aliases = {
        "operating_cash_flow": ("operating_cash_flow", "经营现金流"),
        "capex": ("capex", "资本开支"),
        "free_cash_flow": ("free_cash_flow", "free_cash_flow_proxy", "自由现金流代理"),
    }
    for concept, aliases in cash_aliases.items():
        item = next((cash.get(alias) for alias in aliases if cash.get(alias) is not None), None)
        if isinstance(item, (int, float)):
            item = {"value": item}
        if isinstance(item, dict) and isinstance(item.get("value"), (int, float)):
            facts.append(
                _candidate(
                    filing,
                    concept,
                    item["value"],
                    item.get("unit") or "USD",
                    source_kind="filing_table",
                    claim_ids=item.get("source_claim_ids"),
                )
            )
    return facts
