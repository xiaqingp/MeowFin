from collections import defaultdict

from .financial_contracts import artifact, fact_key, normalize_candidate
from .financial_templates import TEMPLATE_VERSION, classify_template, template_for


COMPILER_VERSION = "financial_compiler@1.0.0"
AUTHORITY = {
    "sec_xbrl": 4,
    "filing_table": 3,
    "system_derivation": 2,
    "codex_candidate": 1,
}

IDENTITIES = (
    ("gross_profit", ("revenue", "cost_of_revenue"), lambda values: values[0] - values[1], "revenue - cost_of_revenue"),
    ("operating_income", ("gross_profit", "total_operating_expenses"), lambda values: values[0] - values[1], "gross_profit - total_operating_expenses"),
    ("free_cash_flow", ("operating_cash_flow", "capex"), lambda values: values[0] - values[1], "operating_cash_flow - capex"),
    ("net_debt", ("total_debt", "cash_and_equivalents"), lambda values: values[0] - values[1], "total_debt - cash_and_equivalents"),
)


def _authority(fact):
    return AUTHORITY.get((fact.get("provenance") or {}).get("source_kind"), 0)


def resolve_facts(candidates):
    grouped = defaultdict(list)
    for candidate in candidates:
        grouped[fact_key(candidate)].append(candidate)

    resolved, alternates, conflicts = [], [], []
    for key, rows in grouped.items():
        top_authority = max(_authority(row) for row in rows)
        top = [row for row in rows if _authority(row) == top_authority]
        values = {row["value"] for row in top}
        kinds = {(row.get("period") or {}).get("kind") for row in top}
        units = {row.get("unit") for row in top}
        if len(values) > 1:
            conflicts.append(
                {
                    "code": "equal_authority_conflict",
                    "fact_key": key,
                    "values": sorted(values),
                    "source_kind": (top[0].get("provenance") or {}).get("source_kind"),
                }
            )
            alternates.extend(rows)
            continue
        if len(kinds) > 1 or len(units) > 1:
            conflicts.append(
                {
                    "code": "period_or_unit_conflict",
                    "fact_key": key,
                    "period_kinds": sorted(str(kind) for kind in kinds),
                    "units": sorted(str(unit) for unit in units),
                }
            )
            alternates.extend(rows)
            continue
        resolved.append(top[0])
        selected_id = id(top[0])
        alternates.extend(row for row in rows if id(row) != selected_id)
    return {"resolved": resolved, "alternates": alternates, "conflicts": conflicts}


def _identity_key(fact):
    period = fact.get("period") or {}
    return (
        period.get("fiscal_period"),
        period.get("kind"),
        tuple(sorted((fact.get("dimensions") or {}).items())),
    )


def _derive_candidates(filing, resolved):
    by_group = defaultdict(dict)
    for fact in resolved:
        by_group[_identity_key(fact)][fact["concept"]] = fact

    derived = []
    for group, facts in by_group.items():
        for target, parents, calculation, formula in IDENTITIES:
            if not all(parent in facts for parent in parents):
                continue
            if target in facts and _authority(facts[target]) >= AUTHORITY["system_derivation"]:
                continue
            parent_facts = [facts[parent] for parent in parents]
            parent_claims = []
            for parent in parent_facts:
                parent_claims.extend((parent.get("provenance") or {}).get("source_claim_ids") or ())
            first = parent_facts[0]
            candidate = normalize_candidate(
                {
                    "concept": target,
                    "value": calculation([parent["value"] for parent in parent_facts]),
                    "unit": first["unit"],
                    "period": dict(first["period"]),
                    "dimensions": dict(first.get("dimensions") or {}),
                    "provenance": {
                        "source_kind": "system_derivation",
                        "source_url": filing.get("source_url"),
                        "accession_number": filing.get("accession_number"),
                        "source_claim_ids": list(dict.fromkeys(parent_claims)),
                    },
                    "fact_type": "system_calculation",
                    "derivation": formula,
                    "parent_concepts": list(parents),
                }
            )
            derived.append(candidate)
            facts[target] = candidate
    return derived


def _validate_identities(resolved):
    by_group = defaultdict(dict)
    for fact in resolved:
        by_group[_identity_key(fact)][fact["concept"]] = fact

    issues = []
    for group, facts in by_group.items():
        for target, parents, calculation, formula in IDENTITIES:
            if target not in facts or not all(parent in facts for parent in parents):
                continue
            expected = calculation([facts[parent]["value"] for parent in parents])
            actual = facts[target]["value"]
            denominator = facts[parents[0]]["value"]
            tolerance = max(abs(denominator) * 0.01, 1.0)
            if abs(actual - expected) > tolerance:
                issues.append(
                    {
                        "code": "identity_mismatch",
                        "field": target,
                        "formula": formula,
                        "actual": actual,
                        "expected": expected,
                        "tolerance": tolerance,
                        "period": {"fiscal_period": group[0], "kind": group[1]},
                        "dimensions": dict(group[2]),
                    }
                )
    return issues


def _same_group(fact, base):
    return _identity_key(fact) == _identity_key(base)


def _same_period(fact, base):
    fact_period = fact.get("period") or {}
    base_period = base.get("period") or {}
    return (
        fact_period.get("fiscal_period") == base_period.get("fiscal_period")
        and fact_period.get("kind") == base_period.get("kind")
    )


def _find_fact(resolved, concept, base):
    return next(
        (
            fact
            for fact in resolved
            if fact["concept"] == concept
            and not (fact.get("dimensions") or {})
            and _same_group(fact, base)
        ),
        None,
    )


def _row(fact, name, total):
    return {
        "name": name,
        "concept": fact["concept"],
        "value": fact["value"],
        "unit": fact["unit"],
        "percentage": fact["value"] / total * 100 if total else None,
        "provenance": dict(fact.get("provenance") or {}),
    }


def _build_revenue_flow(template_id, resolved, facts):
    if template_id == "unsupported_financial_template":
        return artifact("unsupported_financial_template")
    flow = template_for(template_id).get("revenue_flow")
    if not flow:
        return artifact("not_applicable")

    total_fact = facts.get("revenue")
    if template_id != "standard_corporate":
        source_facts = [facts.get(concept) for concept in flow.get("sources", ())]
        source_facts = [fact for fact in source_facts if fact]
        if not total_fact and source_facts:
            total_fact = max(source_facts, key=lambda fact: abs(fact["value"]))
    if not total_fact:
        return artifact(
            "missing",
            data={"total_revenue": None, "sources": [], "uses": []},
            issues=[{"code": "missing_required_concept", "field": "revenue"}],
        )

    total = total_fact["value"]
    tolerance = max(abs(total) * 0.01, 1.0)
    issues = []
    if template_id == "standard_corporate":
        source_facts = [
            fact
            for fact in resolved
            if fact["concept"] == "revenue"
            and fact.get("dimensions")
            and _same_period(fact, total_fact)
        ]
        sources = [
            _row(fact, str(next(iter(fact["dimensions"].values()))), total)
            for fact in source_facts
        ]
    else:
        sources = [
            _row(fact, fact["concept"], total)
            for fact in source_facts
            if _same_period(fact, total_fact)
        ]

    if not sources:
        issues.append({"code": "missing_revenue_breakdown", "field": "revenue_streams"})
    elif abs(sum(row["value"] for row in sources) - total) > tolerance:
        issues.append(
            {
                "code": "source_reconciliation_failed",
                "field": "revenue_streams",
                "actual": sum(row["value"] for row in sources),
                "expected": total,
                "tolerance": tolerance,
            }
        )

    uses = []
    for concept in flow.get("uses", ()):
        fact = _find_fact(resolved, concept, total_fact)
        if fact:
            uses.append(_row(fact, concept, total))
        else:
            issues.append({"code": "missing_required_concept", "field": concept})
    if len(uses) == len(flow.get("uses", ())) and abs(sum(row["value"] for row in uses) - total) > tolerance:
        issues.append(
            {
                "code": "use_reconciliation_failed",
                "field": "operating_uses",
                "actual": sum(row["value"] for row in uses),
                "expected": total,
                "tolerance": tolerance,
            }
        )

    reconciliation_failed = any(issue["code"].endswith("reconciliation_failed") for issue in issues)
    status = "invalid" if reconciliation_failed else "partial" if issues else "ready"
    return artifact(
        status,
        data={
            "total_revenue": total,
            "unit": total_fact["unit"],
            "sources": sources,
            "uses": uses,
            "tolerance": tolerance,
            "total_provenance": dict(total_fact.get("provenance") or {}),
        },
        issues=issues,
    )


def _build_cash_conversion(resolved, filing):
    groups = defaultdict(dict)
    for fact in resolved:
        if fact["concept"] in {"operating_cash_flow", "capex", "free_cash_flow"} and not fact.get("dimensions"):
            groups[_identity_key(fact)][fact["concept"]] = fact
    eligible = [
        (group, facts)
        for group, facts in groups.items()
        if group[0] == filing.get("fiscal_period")
    ]
    if not eligible:
        return artifact(
            "missing",
            data={"operating_cash_flow": None, "capex": None, "free_cash_flow": None},
            issues=[
                {"code": "missing_required_concept", "field": "operating_cash_flow"},
                {"code": "missing_required_concept", "field": "capex"},
            ],
        )
    _, facts = max(
        eligible,
        key=lambda item: sum(concept in item[1] for concept in ("operating_cash_flow", "capex")),
    )
    issues = [
        {"code": "missing_required_concept", "field": concept}
        for concept in ("operating_cash_flow", "capex")
        if concept not in facts
    ]
    ocf = facts.get("operating_cash_flow")
    capex = facts.get("capex")
    fcf = facts.get("free_cash_flow")
    data = {
        "operating_cash_flow": ocf["value"] if ocf else None,
        "capex": capex["value"] if capex else None,
        "free_cash_flow": fcf["value"] if ocf and capex and fcf else None,
        "capex_to_ocf_percent": capex["value"] / ocf["value"] * 100 if ocf and ocf["value"] and capex else None,
        "derivation": "operating_cash_flow - capex",
        "parent_facts": {
            concept: dict(fact.get("provenance") or {})
            for concept, fact in facts.items()
            if concept in {"operating_cash_flow", "capex"}
        },
    }
    return artifact("partial" if issues else "ready", data=data, issues=issues)


def _build_financial_metrics(resolved, facts):
    revenue = facts.get("revenue")
    if not revenue or not revenue["value"]:
        return artifact(
            "missing",
            data={},
            issues=[{"code": "missing_required_concept", "field": "revenue"}],
        )
    metrics = {}
    fields = {
        "gross_margin_percent": "gross_profit",
        "operating_margin_percent": "operating_income",
        "net_margin_percent": "net_income",
        "research_and_development_percent": "research_and_development",
        "sales_and_marketing_percent": "sales_and_marketing",
        "general_and_administrative_percent": "general_and_administrative",
    }
    for metric, concept in fields.items():
        fact = _find_fact(resolved, concept, revenue)
        metrics[metric] = fact["value"] / revenue["value"] * 100 if fact else None
    required = ("gross_margin_percent", "operating_margin_percent")
    issues = [
        {"code": "missing_metric_input", "field": fields[metric]}
        for metric in required
        if metrics[metric] is None
    ]
    return artifact("partial" if issues else "ready", data=metrics, issues=issues)


def compile_financial_packet(filing, profile, candidates):
    initial = resolve_facts(candidates)
    derived = _derive_candidates(filing, initial["resolved"])
    resolution = resolve_facts([*candidates, *derived])
    invalid = _validate_identities(resolution["resolved"])

    concepts = {fact["concept"] for fact in resolution["resolved"]}
    template_id = classify_template(profile, concepts)
    if template_id == "unsupported_financial_template":
        required_core = []
    else:
        required_core = template_for(template_id)["required_core"]
    missing = [concept for concept in required_core if concept not in concepts]

    facts = {
        fact["concept"]: fact
        for fact in resolution["resolved"]
        if not (fact.get("dimensions") or {})
        and (fact.get("period") or {}).get("fiscal_period") == filing.get("fiscal_period")
    }
    coverage = {
        "missing": [
            {"code": "missing_required_concept", "field": concept} for concept in missing
        ],
        "conflicts": resolution["conflicts"],
        "invalid": invalid,
    }
    if template_id == "unsupported_financial_template":
        facts_artifact = artifact("unsupported_financial_template", issues=[])
    elif resolution["conflicts"]:
        facts_artifact = artifact("conflicted", issues=resolution["conflicts"])
    elif invalid:
        facts_artifact = artifact("invalid", issues=invalid)
    elif missing:
        facts_artifact = artifact("partial", data=facts, issues=coverage["missing"])
    else:
        facts_artifact = artifact("ready", data=facts)

    revenue_flow = _build_revenue_flow(template_id, resolution["resolved"], facts)
    cash_conversion = _build_cash_conversion(resolution["resolved"], filing)
    financial_metrics = _build_financial_metrics(resolution["resolved"], facts)
    coverage["artifacts"] = {
        "revenue_flow": revenue_flow["issues"],
        "cash_conversion": cash_conversion["issues"],
        "financial_metrics": financial_metrics["issues"],
    }

    return {
        "compiler_version": COMPILER_VERSION,
        "template_version": TEMPLATE_VERSION,
        "template_id": template_id,
        "filing": dict(filing),
        "facts": facts,
        "resolved_facts": resolution["resolved"],
        "alternate_candidates": resolution["alternates"],
        "facts_artifact": facts_artifact,
        "coverage": coverage,
        "revenue_flow": revenue_flow,
        "cash_conversion": cash_conversion,
        "financial_metrics": financial_metrics,
    }
