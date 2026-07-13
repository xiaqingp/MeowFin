from __future__ import annotations

from pathlib import Path

import forecast_engine
import copy
import research_store
import valuation_engine
import valuation_overlay


PROMPT_1A = "filing_baseline_valuation_assumptions@2.1.0"
PROMPT_1B = "filing_forward_forecast@1.1.0"
MODEL_VERSION = "valuation-v3-compiled-facts"


def two_b_valuation_without_overlays(one_b: dict) -> dict:
    valuation = copy.deepcopy(one_b.get("valuation") or {})
    if not isinstance(valuation.get("mixture"), dict) or not isinstance(valuation.get("fair_value_range"), list):
        raise ValueError("1b has no scenario-mixture valuation to inherit")
    return valuation


def persist_filing_valuations(db_path: Path, baseline: dict, inputs: dict, forecast_raw: dict) -> dict:
    ticker = str(baseline["ticker"]).upper()
    cycle = research_store.open_cycle(db_path, ticker, baseline["accession_number"], baseline["fiscal_period"])
    cutoff = str(forecast_raw.get("information_cutoff") or baseline.get("filed_at") or "")
    assumptions = baseline.get("valuation_assumptions") or {}
    one_a_valuation = valuation_engine.valuation_from_inputs(inputs, assumptions, valuation_kind="1a")
    one_a = research_store.save_snapshot(db_path, {
        "ticker": ticker,
        "cycle_id": cycle["id"],
        "kind": "1a",
        "as_of": baseline.get("filed_at") or cutoff,
        "information_cutoff": cutoff,
        "status": "ready" if one_a_valuation.get("value_status") != "data_insufficient" else "data_insufficient",
        "prompt_version": PROMPT_1A,
        "model_version": MODEL_VERSION,
        "parent_snapshot_ids": [],
        "financial_inputs": inputs,
        "assumptions": assumptions,
        "valuation": one_a_valuation,
        "forecast": {},
        "source_refs": inputs.get("source_refs") or {},
        "limitations": one_a_valuation.get("limitations") or [],
    })
    one_b_result = forecast_engine.build_one_b_valuation(inputs, assumptions, forecast_raw)
    if one_b_result.get("status") != "ready":
        raise ValueError("; ".join(one_b_result.get("limitations") or ["1b forecast failed validation"]))
    one_b = research_store.save_snapshot(db_path, {
        "ticker": ticker,
        "cycle_id": cycle["id"],
        "kind": "1b",
        "as_of": baseline.get("filed_at") or cutoff,
        "information_cutoff": one_b_result["information_cutoff"],
        "target_date": one_b_result["target_dates"]["twelve_month_target_date"],
        "status": "ready",
        "prompt_version": PROMPT_1B,
        "model_version": MODEL_VERSION,
        "parent_snapshot_ids": [one_a["id"]],
        "financial_inputs": inputs,
        "assumptions": assumptions,
        "valuation": one_b_result,
        "forecast": one_b_result,
        "source_refs": inputs.get("source_refs") or {},
        "limitations": one_b_result.get("limitations") or [],
    })
    return {"cycle": cycle, "one_a": one_a, "one_b": one_b}


def build_research_input_sets(one_a: dict, one_b: dict, events: list[dict]) -> dict:
    current = valuation_overlay.apply_event_overlays(one_a.get("financial_inputs") or {}, events, "2a")
    forecast = one_b.get("forecast") or {}
    scenarios = forecast.get("forecast_scenarios") or {}
    base = scenarios.get("base") or {}
    future_inputs = {**(one_b.get("financial_inputs") or {}), **(base.get("financial_input_overrides") or {})}
    predicted = valuation_overlay.apply_event_overlays(future_inputs, events, "2b")
    return {
        "2a": {"parent_snapshot_ids": [one_a["id"]], "financial_inputs": current["inputs"], "overlays": current},
        "2b": {"parent_snapshot_ids": [one_b["id"]], "financial_inputs": predicted["inputs"], "overlays": predicted},
    }


def persist_research_valuations(db_path: Path, one_a: dict, one_b: dict, events: list[dict], information_cutoff: str) -> dict:
    values = build_research_input_sets(one_a, one_b, events)
    output = {}
    for kind, source in values.items():
        assumptions = copy.deepcopy(one_a.get("assumptions") or {})
        if kind == "2b":
            base = ((one_b.get("forecast") or {}).get("forecast_scenarios") or {}).get("base") or {}
            dcf = base.get("dcf_overrides") or {}
            if dcf and assumptions.get("models", {}).get("multistage_dcf", {}).get("scenarios", {}).get("base"):
                assumptions["models"]["multistage_dcf"]["scenarios"]["base"].update(dcf)
        if kind == "2b" and not source["overlays"]["applied"]:
            valuation = two_b_valuation_without_overlays(one_b)
            valuation["valuation_kind"] = "2b"
        else:
            valuation = valuation_engine.valuation_from_inputs(source["financial_inputs"], assumptions, valuation_kind=kind)
        parent = one_a if kind == "2a" else one_b
        output[kind] = research_store.save_snapshot(db_path, {
            "ticker": one_a["ticker"], "cycle_id": one_a["cycle_id"], "kind": kind, "as_of": information_cutoff,
            "information_cutoff": information_cutoff, "target_date": one_b.get("target_date") if kind == "2b" else None,
            "status": "ready" if valuation.get("value_status") != "data_insufficient" else "data_insufficient",
            "prompt_version": "weekly_news_intelligence@1.0.0", "model_version": MODEL_VERSION,
            "parent_snapshot_ids": source["parent_snapshot_ids"], "financial_inputs": source["financial_inputs"],
            "assumptions": assumptions, "valuation": {**valuation, "overlays": source["overlays"]},
            "forecast": one_b.get("forecast") if kind == "2b" else {}, "source_refs": [],
            "limitations": valuation.get("limitations") or [],
        })
    return output
