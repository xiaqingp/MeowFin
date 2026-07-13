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
    }
