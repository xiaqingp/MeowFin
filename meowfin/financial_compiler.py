from collections import defaultdict

from .financial_contracts import artifact, fact_key, normalize_candidate
from .financial_templates import TEMPLATE_VERSION, classify_template, template_for


COMPILER_VERSION = "financial_compiler@1.1.0"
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
        period.get("start"),
        period.get("end"),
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
                        "concepts": [target, *parents],
                        "formula": formula,
                        "actual": actual,
                        "expected": expected,
                        "tolerance": tolerance,
                        "period": {"fiscal_period": group[0], "kind": group[1], "start": group[2], "end": group[3]},
                        "dimensions": dict(group[4]),
                    }
                )
    return issues


def _same_group(fact, base):
    return _identity_key(fact) == _identity_key(base)


def _same_period(fact, base):
    fact_period = fact.get("period") or {}
    base_period = base.get("period") or {}
    if fact_period.get("fiscal_period") != base_period.get("fiscal_period"):
        return False
    if fact_period.get("kind") != base_period.get("kind"):
        return False
    for key in ("start", "end"):
        if fact_period.get(key) and base_period.get(key) and fact_period[key] != base_period[key]:
            return False
    return True


BALANCE_SHEET_CONCEPTS = {
    "cash_and_equivalents",
    "total_debt",
    "shareholder_equity",
    "net_debt",
}
CASH_FLOW_CONCEPTS = {"operating_cash_flow", "capex", "free_cash_flow"}


def _select_current_facts(resolved, filing):
    period_end = filing.get("period_end")
    current = [
        fact
        for fact in resolved
        if not (fact.get("dimensions") or {})
        and (fact.get("period") or {}).get("fiscal_period") == filing.get("fiscal_period")
        and (
            not period_end
            or not (fact.get("period") or {}).get("end")
            or (fact.get("period") or {}).get("end") == period_end
        )
    ]
    grouped = defaultdict(list)
    for fact in current:
        grouped[fact["concept"]].append(fact)
    selected = {}
    for concept, rows in grouped.items():
        if concept in BALANCE_SHEET_CONCEPTS:
            preferred_kind = "instant"
        elif concept in CASH_FLOW_CONCEPTS and filing.get("form") == "10-Q":
            preferred_kind = "ytd"
        else:
            preferred_kind = "annual" if filing.get("form") == "10-K" else "quarter"
        preferred = [row for row in rows if (row.get("period") or {}).get("kind") == preferred_kind]
        pool = preferred or rows
        selected[concept] = max(
            pool,
            key=lambda row: (
                _authority(row),
                str((row.get("period") or {}).get("start") or ""),
            ),
        )
    return selected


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


def _source_taxonomy(facts, total, tolerance):
    groups = defaultdict(list)
    for fact in facts:
        dimensions = fact.get("dimensions") or {}
        groups[tuple(sorted(dimensions))].append(fact)
    priority = {
        "segment": 0,
        "revenue_type": 1,
        "product": 2,
        "product_category": 3,
        "market_platform": 4,
        "reportable_segment": 8,
        "geography": 9,
        "customer_headquarters_location": 10,
    }
    reconciling = []
    for keys, rows in groups.items():
        difference = abs(sum(row["value"] for row in rows) - total)
        if difference <= tolerance:
            reconciling.append(
                (
                    len(rows),
                    min((priority.get(key, 6) for key in keys), default=6),
                    difference,
                    rows,
                )
            )
    if reconciling:
        return min(reconciling, key=lambda item: item[:3])[3]
    if not groups:
        return []
    return min(
        groups.values(),
        key=lambda rows: abs(sum(row["value"] for row in rows) - total),
    )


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
        source_candidates = [
            fact
            for fact in resolved
            if fact["concept"] == "revenue"
            and fact.get("dimensions")
            and _same_period(fact, total_fact)
        ]
        source_facts = _source_taxonomy(source_candidates, total, tolerance)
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
        and (not filing.get("period_end") or not group[3] or group[3] == filing.get("period_end"))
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

    facts = _select_current_facts(resolution["resolved"], filing)
    concepts = set(facts)
    template_id = classify_template(profile, concepts)
    if template_id == "unsupported_financial_template":
        required_core = []
    else:
        required_core = template_for(template_id)["required_core"]
    missing = [concept for concept in required_core if concept not in concepts]

    def blocks_core(issue):
        key = issue.get("fact_key") or ()
        concept = issue.get("field") or (key[0] if key else None)
        involved = set(issue.get("concepts") or ())
        if concept:
            involved.add(concept)
        if not involved.intersection(required_core):
            return False
        issue_period = issue.get("period") or {}
        issue_end = issue_period.get("end") or (key[4] if len(key) > 4 else None)
        return not filing.get("period_end") or not issue_end or issue_end == filing.get("period_end")

    core_conflicts = [issue for issue in resolution["conflicts"] if blocks_core(issue)]
    core_invalid = [issue for issue in invalid if blocks_core(issue)]

    coverage = {
        "missing": [
            {"code": "missing_required_concept", "field": concept} for concept in missing
        ],
        "conflicts": resolution["conflicts"],
        "invalid": invalid,
    }
    if template_id == "unsupported_financial_template":
        facts_artifact = artifact("unsupported_financial_template", issues=[])
    elif core_conflicts:
        facts_artifact = artifact("conflicted", issues=core_conflicts)
    elif core_invalid:
        facts_artifact = artifact("invalid", issues=core_invalid)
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


def compiled_valuation_inputs(compilation, market_inputs):
    facts = compilation.get("facts") or {}
    coverage = compilation.get("coverage") or {}
    invalid_inputs = set()
    for issue in [
        *list(coverage.get("conflicts") or ()),
        *list(coverage.get("invalid") or ()),
    ]:
        field = issue.get("field") if isinstance(issue, dict) else None
        fact_key_value = issue.get("fact_key") if isinstance(issue, dict) else None
        if not field and isinstance(fact_key_value, (list, tuple)) and fact_key_value:
            field = fact_key_value[0]
        if field:
            invalid_inputs.add(str(field))

    concept_map = {
        "revenue": "revenue",
        "net_income": "net_income",
        "operating_cash_flow": "operating_cash_flow",
        "capex": "capex",
        "free_cash_flow": "free_cash_flow",
        "shareholder_equity": "equity",
        "total_debt": "debt",
        "cash_and_equivalents": "cash",
    }
    output = {}
    source_refs = {}
    for concept, output_key in concept_map.items():
        fact = facts.get(concept)
        output[output_key] = None if concept in invalid_inputs or not fact else fact.get("value")
        if fact and concept not in invalid_inputs:
            source_refs[output_key] = dict(fact.get("provenance") or {})

    market_keys = (
        "price",
        "shares",
        "market_cap",
        "enterprise_value",
        "forward_pe",
        "trailing_pe",
        "ebitda",
        "ev_to_ebitda",
    )
    market_refs = market_inputs.get("source_refs") or {}
    default_market_ref = {
        "source": market_inputs.get("source"),
        "as_of": market_inputs.get("as_of"),
    }
    for key in market_keys:
        output[key] = market_inputs.get(key)
        if output[key] is not None:
            source_refs[key] = dict(market_refs.get(key) or default_market_ref)

    period_facts = market_inputs.get("validated_period_facts") or {}
    for key in ("ttm_net_income", "ttm_ebitda"):
        fact = period_facts.get(key) or {}
        output[key] = fact.get("value") if isinstance(fact, dict) else None
        if output[key] is not None:
            source_refs[key] = dict(fact.get("provenance") or {})
    if output.get("ebitda") is None and output.get("ttm_ebitda") is not None:
        output["ebitda"] = output["ttm_ebitda"]
        source_refs["ebitda"] = source_refs["ttm_ebitda"]

    if output.get("market_cap") is None and output.get("price") is not None and output.get("shares") is not None:
        output["market_cap"] = output["price"] * output["shares"]
        source_refs["market_cap"] = {
            "source_kind": "system_derivation",
            "derivation": "price * shares",
            "parent_refs": [source_refs.get("price"), source_refs.get("shares")],
        }
    if output.get("enterprise_value") is None and output.get("market_cap") is not None:
        output["enterprise_value"] = output["market_cap"] + (output.get("debt") or 0) - (output.get("cash") or 0)
        source_refs["enterprise_value"] = {
            "source_kind": "system_derivation",
            "derivation": "market_cap + debt - cash",
            "parent_refs": [
                source_refs.get("market_cap"),
                source_refs.get("debt"),
                source_refs.get("cash"),
            ],
        }
    if output.get("eps") is None and output.get("net_income") is not None and output.get("shares") not in (None, 0):
        output["eps"] = output["net_income"] / output["shares"]
        source_refs["eps"] = {
            "source_kind": "system_derivation",
            "derivation": "net_income / shares",
            "parent_refs": [source_refs.get("net_income"), source_refs.get("shares")],
        }
    if output.get("trailing_pe") is None and output.get("market_cap") is not None and output.get("ttm_net_income") not in (None, 0):
        output["trailing_pe"] = round(output["market_cap"] / output["ttm_net_income"], 1)
        source_refs["trailing_pe"] = {
            "source_kind": "system_derivation",
            "derivation": "market_cap / ttm_net_income",
            "parent_refs": [source_refs.get("market_cap"), source_refs.get("ttm_net_income")],
        }
    if output.get("ev_to_ebitda") is None and output.get("enterprise_value") is not None and output.get("ebitda") not in (None, 0):
        output["ev_to_ebitda"] = round(output["enterprise_value"] / output["ebitda"], 1)
        source_refs["ev_to_ebitda"] = {
            "source_kind": "system_derivation",
            "derivation": "enterprise_value / ebitda",
            "parent_refs": [source_refs.get("enterprise_value"), source_refs.get("ebitda")],
        }

    output.update(
        {
            "status": "partial" if invalid_inputs else "ready",
            "invalid_inputs": sorted(invalid_inputs),
            "missing_inputs": sorted(
                key
                for key in (
                    "revenue",
                    "net_income",
                    "free_cash_flow",
                    "equity",
                    "shares",
                    "price",
                )
                if output.get(key) is None
            ),
            "coverage": coverage,
            "source_refs": source_refs,
            "market_stats_source": market_inputs.get("source"),
            "ttm_source": (source_refs.get("ttm_net_income") or {}).get("source"),
        }
    )
    return output
