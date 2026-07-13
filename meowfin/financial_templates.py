TEMPLATE_VERSION = "financial_templates@1.0.0"

TEMPLATES = {
    "standard_corporate": {
        "required_core": ["revenue", "net_income"],
        "revenue_flow": {
            "source_dimension": "revenue_stream",
            "uses": [
                "cost_of_revenue",
                "research_and_development",
                "sales_and_marketing",
                "general_and_administrative",
                "operating_income",
            ],
        },
    },
    "bank": {
        "required_core": ["interest_income", "interest_expense", "net_income"],
        "revenue_flow": {
            "sources": ["interest_income", "noninterest_income"],
            "uses": [
                "interest_expense",
                "provision_for_credit_losses",
                "noninterest_expense",
                "net_income",
            ],
        },
    },
    "insurance": {
        "required_core": ["premiums", "net_income"],
        "revenue_flow": {
            "sources": ["premiums", "investment_income"],
            "uses": ["claims_expense", "underwriting_expense", "net_income"],
        },
    },
    "reit": {
        "required_core": ["rental_revenue", "net_income"],
        "revenue_flow": {
            "sources": ["rental_revenue", "other_property_revenue"],
            "uses": ["property_operating_expense", "interest_expense", "net_income"],
        },
    },
    "broker_asset_manager": {
        "required_core": ["advisory_revenue", "net_income"],
        "revenue_flow": {
            "sources": ["advisory_revenue", "transaction_revenue", "net_interest_income"],
            "uses": ["compensation_expense", "noncompensation_expense", "net_income"],
        },
    },
}


def template_for(template_id):
    try:
        return TEMPLATES[template_id]
    except KeyError as exc:
        raise ValueError(f"unknown financial template: {template_id}") from exc


def classify_template(profile, concepts):
    sector = str(profile.get("sector") or "").lower()
    industry = str(profile.get("industry") or "").lower()
    text = f"{sector} {industry}"
    concepts = set(concepts or ())

    if "insurance" in text or {"premiums", "claims_expense"} <= concepts:
        return "insurance"
    if "reit" in text or {"rental_revenue", "funds_from_operations"} <= concepts:
        return "reit"
    if any(term in text for term in ("asset management", "broker", "capital markets")) or (
        "advisory_revenue" in concepts
        and concepts & {"assets_under_management", "transaction_revenue"}
    ):
        return "broker_asset_manager"
    if "bank" in text or {"interest_income", "deposits"} <= concepts:
        return "bank"
    if "financial" in sector:
        return "unsupported_financial_template"
    return "standard_corporate"
