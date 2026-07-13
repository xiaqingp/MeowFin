from numbers import Real


ARTIFACT_STATUSES = {
    "ready",
    "partial",
    "missing",
    "conflicted",
    "invalid",
    "not_applicable",
    "unsupported_financial_template",
}

UNIT_MULTIPLIERS = {
    "USD": (1, "USD"),
    "USD thousands": (1_000, "USD"),
    "USD millions": (1_000_000, "USD"),
    "USD billions": (1_000_000_000, "USD"),
    "shares": (1, "shares"),
    "percent": (1, "percent"),
}

FILING_SOURCE_KINDS = {"sec_xbrl", "filing_table", "codex_candidate"}


def normalize_unit_value(value, unit):
    if isinstance(value, bool) or not isinstance(value, Real):
        raise ValueError("fact value must be numeric")
    if unit not in UNIT_MULTIPLIERS:
        raise ValueError(f"unknown fact unit: {unit}")
    multiplier, normalized_unit = UNIT_MULTIPLIERS[unit]
    normalized = value * multiplier
    if isinstance(normalized, float) and normalized.is_integer():
        normalized = int(normalized)
    return normalized, normalized_unit


def normalize_candidate(raw):
    concept = str(raw.get("concept") or "").strip()
    if not concept:
        raise ValueError("fact concept is required")

    period = dict(raw.get("period") or {})
    if not period.get("fiscal_period"):
        raise ValueError("fact fiscal period is required")

    provenance = dict(raw.get("provenance") or {})
    source_kind = provenance.get("source_kind")
    if source_kind in FILING_SOURCE_KINDS and (
        not provenance.get("source_url") or not provenance.get("accession_number")
    ):
        raise ValueError("filing provenance requires source URL and accession number")
    if raw.get("fact_type") == "reported_fact" and not source_kind:
        raise ValueError("reported fact source kind is required")

    value, unit = normalize_unit_value(raw.get("value"), raw.get("unit"))
    return {
        **raw,
        "concept": concept,
        "value": value,
        "unit": unit,
        "period": period,
        "dimensions": dict(raw.get("dimensions") or {}),
        "provenance": provenance,
        "confidence": raw.get("confidence") or "candidate",
    }


def fact_key(fact):
    period = fact["period"]
    return (
        fact["concept"],
        period["fiscal_period"],
        period.get("kind"),
        period.get("start"),
        period.get("end"),
        tuple(sorted((fact.get("dimensions") or {}).items())),
    )


def artifact(status, *, data=None, issues=None):
    if status not in ARTIFACT_STATUSES:
        raise ValueError(f"unknown artifact status: {status}")
    return {"status": status, "data": data, "issues": list(issues or [])}
