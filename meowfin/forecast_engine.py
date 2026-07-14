from __future__ import annotations

import copy

import valuation_engine
from research_contracts import validate_initial_probabilities


SCENARIOS = ("bear", "base", "bull")
FORECAST_INPUTS = {"free_cash_flow", "net_income", "revenue", "operating_cash_flow", "capex", "equity", "shares", "eps"}


def normalize_probability_derivation(value) -> str | None:
    if isinstance(value, str) and value.strip():
        return value.strip()
    if isinstance(value, dict):
        parts = []
        labels = (("supporting_evidence", "支持证据"), ("contrary_evidence", "反向证据"), ("conditions_that_would_change_the_scenario", "改变条件"))
        for key, label in labels:
            text = value.get(key)
            if isinstance(text, str) and text.strip():
                parts.append(f"{label}：{text.strip()}")
        return "；".join(parts) or None
    return None


def mixture_summary(scenarios: dict) -> dict:
    components = []
    for label in SCENARIOS:
        scenario = scenarios.get(label) if isinstance(scenarios, dict) else None
        fair = ((scenario or {}).get("valuation") or {}).get("fair_value_range")
        probability = (scenario or {}).get("probability")
        if not isinstance(probability, (int, float)) or not isinstance(fair, list) or len(fair) != 2 or not all(isinstance(value, (int, float)) for value in fair) or fair[0] >= fair[1]:
            raise ValueError(f"{label} scenario has no valid conditional range")
        components.append((float(probability), float(fair[0]), float(fair[1])))
    if abs(sum(item[0] for item in components) - 1.0) > 0.0001:
        raise ValueError("scenario probabilities must sum to one")

    def cdf(value: float) -> float:
        total = 0.0
        for probability, low, high in components:
            total += probability * (0.0 if value <= low else 1.0 if value >= high else (value - low) / (high - low))
        return total

    def quantile(target: float) -> float:
        low, high = min(item[1] for item in components), max(item[2] for item in components)
        for _ in range(80):
            middle = (low + high) / 2
            if cdf(middle) < target:
                low = middle
            else:
                high = middle
        return round((low + high) / 2, 2)

    mean = sum(probability * (low + high) / 2 for probability, low, high in components)
    return {"assumption": "uniform_within_scenario", "p10": quantile(0.10), "p50": quantile(0.50), "p90": quantile(0.90), "mean": round(mean, 2)}


def build_filing_forecast_prompt(filing_context: dict) -> str:
    return """You are P3, filing_forward_forecast. Return JSON only. Create a frozen 1b forecast from the supplied filing interpretation and 1a assumptions. Set the top-level status to exactly \"ready\"; do not use aliases such as frozen_1b_forecast. Do not use web search or future facts. Required JSON: {status, information_cutoff, next_quarter_target_date, six_month_target_date, twelve_month_target_date, scenarios:{bear:{probability, probability_derivation, financial_input_overrides, dcf_overrides:{base_cash_flow,stage1_growth,stage2_growth,terminal_growth,discount_rate}},base:{...},bull:{...}}}. Each scenario must alter at least one of operating_cash_flow, net_income, eps, revenue, capex, or free_cash_flow and provide a complete DCF override. Probabilities must be 0.05 increments and sum to 1. Each probability_derivation must name supporting evidence, contrary evidence, and conditions that would change the scenario. Do not invent a target price. Write Chinese in derivation fields.\nCONTEXT JSON:\n""" + __import__("json").dumps(filing_context, ensure_ascii=False)


def normalize_filing_forecast(raw: dict) -> dict:
    if not isinstance(raw, dict):
        return {"status": "data_insufficient", "limitations": ["P3 没有返回可用的财报预测。"]}
    raw = copy.deepcopy(raw)
    if "ready" in str(raw.get("status") or "").lower():
        raw["status"] = "ready"
    if raw.get("status") != "ready":
        return {"status": "data_insufficient", "limitations": ["P3 returned no usable filing forecast."]}
    if isinstance(raw.get("forecast_scenarios"), dict):
        raw.setdefault("scenarios", {label: {"probability": item.get("probability"), "probability_derivation": item.get("probability_derivation"), "financial_input_overrides": item.get("financial_input_overrides"), "dcf_overrides": item.get("dcf_overrides")} for label, item in raw["forecast_scenarios"].items() if isinstance(item, dict)})
    if isinstance(raw.get("target_dates"), dict):
        raw.setdefault("next_quarter_target_date", raw["target_dates"].get("next_quarter_target_date"))
        raw.setdefault("six_month_target_date", raw["target_dates"].get("six_month_target_date"))
        raw.setdefault("twelve_month_target_date", raw["target_dates"].get("twelve_month_target_date"))
    required = ("information_cutoff", "next_quarter_target_date", "six_month_target_date", "twelve_month_target_date")
    if any(not isinstance(raw.get(name), str) or not raw[name].strip() for name in required):
        return {"status": "data_insufficient", "limitations": ["P3 缺少信息截止日或预测目标日期。"]}
    scenarios = raw.get("scenarios")
    if not isinstance(scenarios, dict) or set(scenarios) != set(SCENARIOS):
        return {"status": "data_insufficient", "limitations": ["P3 必须提供 bear/base/bull 三种情景。"]}
    probabilities = {}
    cleaned = {}
    for label in SCENARIOS:
        item = scenarios[label]
        derivation = normalize_probability_derivation(item.get("probability_derivation")) if isinstance(item, dict) else None
        if not isinstance(item, dict) or not derivation:
            return {"status": "data_insufficient", "limitations": [f"P3 {label} 情景缺少概率推导。"]}
        overrides = item.get("financial_input_overrides")
        dcf = item.get("dcf_overrides")
        if not isinstance(overrides, dict) or not overrides or any(key not in FORECAST_INPUTS or not isinstance(value, (int, float)) for key, value in overrides.items()):
            return {"status": "data_insufficient", "limitations": [f"P3 {label} 情景的财务输入无效。"]}
        required_dcf = ("base_cash_flow", "stage1_growth", "stage2_growth", "terminal_growth", "discount_rate")
        if not isinstance(dcf, dict) or any(not isinstance(dcf.get(key), (int, float)) for key in required_dcf) or dcf["base_cash_flow"] <= 0 or dcf["discount_rate"] <= dcf["terminal_growth"]:
            return {"status": "data_insufficient", "limitations": [f"P3 {label} 情景缺少有效 DCF 前瞻假设。"]}
        probabilities[label] = item.get("probability")
        cleaned[label] = {"probability": item.get("probability"), "probability_derivation": derivation, "financial_input_overrides": overrides, "dcf_overrides": {key: dcf[key] for key in required_dcf}}
    checked = validate_initial_probabilities(probabilities)
    if checked["status"] != "ready":
        return {"status": "data_insufficient", "limitations": checked["errors"]}
    return {"status": "ready", **{name: raw[name] for name in required}, "scenarios": cleaned, "limitations": list(raw.get("limitations") or [])}


def build_one_b_valuation(inputs: dict, baseline_assumptions: dict, forecast: dict) -> dict:
    normalized = normalize_filing_forecast(forecast)
    if normalized["status"] != "ready":
        return normalized
    scenario_values = {}
    weighted_value = 0.0
    total_probability = 0.0
    for label in SCENARIOS:
        scenario = normalized["scenarios"][label]
        scenario_inputs = {**inputs, **scenario["financial_input_overrides"]}
        scenario_assumptions = copy.deepcopy(baseline_assumptions)
        scenario_assumptions["models"]["multistage_dcf"]["scenarios"]["base"].update(scenario["dcf_overrides"])
        valuation = valuation_engine.valuation_from_inputs(scenario_inputs, scenario_assumptions, valuation_kind="1b")
        fair = valuation.get("fair_value_range") or []
        midpoint = round((fair[0] + fair[1]) / 2, 2) if len(fair) == 2 else None
        if midpoint is not None:
            weighted_value += midpoint * scenario["probability"]
            total_probability += scenario["probability"]
        scenario_values[label] = {"probability": scenario["probability"], "probability_derivation": scenario["probability_derivation"], "financial_input_overrides": scenario["financial_input_overrides"], "dcf_overrides": scenario["dcf_overrides"], "valuation": valuation, "fair_value_midpoint": midpoint}
    try:
        mixture = mixture_summary(scenario_values)
    except ValueError as exc:
        return {"status": "data_insufficient", "limitations": [str(exc)]}
    return {"status": "ready", "valuation_kind": "1b", "information_cutoff": normalized["information_cutoff"], "target_dates": {name: normalized[name] for name in ("next_quarter_target_date", "six_month_target_date", "twelve_month_target_date")}, "forecast_scenarios": scenario_values, "fair_value_range": [mixture["p10"], mixture["p90"]], "mixture": mixture, "forecast_weighted_value": mixture["mean"], "limitations": normalized["limitations"]}
