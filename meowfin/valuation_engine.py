from __future__ import annotations

import math


def b(value: float | int | None) -> float | None:
    if value is None:
        return None
    return round(float(value) / 1_000_000_000, 2)


def pct(value: float | None) -> float | None:
    if value is None or not math.isfinite(value):
        return None
    return round(value * 100, 1)


def ratio(num: float | None, den: float | None) -> float | None:
    if num is None or den in (None, 0):
        return None
    return num / den


def fact_value(item: dict | float | int | None) -> float | int | None:
    if isinstance(item, dict):
        return item.get("val")
    return item
def build_metrics(fin: dict, quote: dict) -> list[dict]:
    v = fin["values"]
    revenue = fact_value(v.get("revenue"))
    gross = fact_value(v.get("gross_profit"))
    op = fact_value(v.get("operating_income"))
    net = fact_value(v.get("net_income"))
    fcf = fact_value(v.get("free_cash_flow"))
    assets = fact_value(v.get("assets"))
    equity = fact_value(v.get("equity"))
    debt = fact_value(v.get("debt"))
    invested = fact_value(v.get("invested_capital"))
    shares = fact_value(v.get("shares"))
    price = quote.get("price")
    market_cap = price * shares if price is not None and shares is not None else None
    tax_rate = v.get("tax_rate")
    ebit_after_tax = op * (1 - tax_rate) if op is not None and tax_rate is not None else None
    fcf_yield = pct(ratio(fcf, market_cap))

    return [
        metric("毛利率 Gross Margin", pct(ratio(gross, revenue)), judge_margin(pct(ratio(gross, revenue))), f"Gross Profit / Total Revenue = {b(gross)}B / {b(revenue)}B", v.get("gross_profit"), fin),
        metric("营业利润率 Operating Margin", pct(ratio(op, revenue)), judge_margin(pct(ratio(op, revenue))), f"Operating Income / Total Revenue = {b(op)}B / {b(revenue)}B", v.get("operating_income"), fin),
        metric("净利率 Net Margin", pct(ratio(net, revenue)), judge_margin(pct(ratio(net, revenue))), f"Net Income / Total Revenue = {b(net)}B / {b(revenue)}B", v.get("net_income"), fin),
        metric("ROE", pct(ratio(net, equity)), judge_return(pct(ratio(net, equity))), f"Net Income / Equity = {b(net)}B / {b(equity)}B", v.get("equity"), fin),
        metric("ROIC", pct(ratio(ebit_after_tax, invested)), judge_return(pct(ratio(ebit_after_tax, invested))), f"EBIT after tax / Invested Capital = {b(ebit_after_tax)}B / {b(invested)}B", v.get("invested_capital"), fin),
        metric("FCF Margin", pct(ratio(fcf, revenue)), judge_margin(pct(ratio(fcf, revenue))), f"Free Cash Flow / Revenue = {b(fcf)}B / {b(revenue)}B", v.get("free_cash_flow"), fin),
        metric("债务 / 资产", pct(ratio(debt, assets)), judge_debt(pct(ratio(debt, assets))), f"Total Debt / Assets = {b(debt)}B / {b(assets)}B", v.get("debt"), fin),
        metric("FCF Yield", fcf_yield, judge_fcf_yield(fcf_yield), f"Free Cash Flow / Market Cap = {b(fcf)}B / {b(market_cap)}B", {"tag": "derived:quote_price * SEC_shares"}, fin),
    ]


def judge_margin(value: float | None) -> str:
    if value is None:
        return "数据不足"
    if value >= 30:
        return "强"
    if value >= 15:
        return "中等"
    return "偏弱"


def judge_return(value: float | None) -> str:
    if value is None:
        return "数据不足"
    if value >= 20:
        return "强"
    if value >= 10:
        return "中等"
    return "偏弱"


def judge_debt(value: float | None) -> str:
    if value is None:
        return "数据不足"
    if value <= 25:
        return "低"
    if value <= 50:
        return "可控"
    return "偏高"


def judge_fcf_yield(value: float | None) -> str:
    if value is None:
        return "数据不足"
    if value >= 5:
        return "有吸引力"
    if value >= 3:
        return "一般"
    return "偏低"


def metric(name: str, value: float | None, judgment: str, formula: str, source: dict, fin: dict | None = None) -> dict:
    source = source or {}
    return {
        "name": name,
        "value": None if value is None else f"{value}%",
        "judgment": judgment,
        "formula": formula,
        "source_tag": source.get("tag"),
        "period_end": source.get("end"),
        "filed": source.get("filed"),
        "source_url": (fin or {}).get("source_url", "https://data.sec.gov/api/xbrl/companyfacts/"),
    }


def model_range(values: list[float | None]) -> list[float] | None:
    cleaned = [round(float(value), 2) for value in values if value is not None and math.isfinite(float(value)) and value > 0]
    if not cleaned:
        return None
    return [min(cleaned), max(cleaned)]


def value_signal(price: float | None, result_range: list[float] | None) -> str:
    if price is None or not result_range:
        return "unknown"
    if price <= result_range[0]:
        return "bullish"
    if price <= result_range[1]:
        return "neutral"
    return "bearish"


def format_range_text(result_range: list[float] | None) -> str:
    if not result_range:
        return "数据不足"
    low, high = result_range
    left = "-" if low is None else f"${low}"
    right = "-" if high is None else f"${high}"
    return f"{left} - {right}"


def build_model(
    model_id: str,
    name: str,
    result_range: list[float] | None,
    signal: str,
    summary: str,
    formula: str,
    inputs: dict,
    interpretation: list[str],
    limitations: list[str],
    result_value: float | None = None,
) -> dict:
    return {
        "id": model_id,
        "name": name,
        "result_range": result_range,
        "result_value": None if result_value is None else round(float(result_value), 2),
        "signal": signal,
        "summary": summary,
        "calculation": {"formula": formula, "inputs": inputs},
        "interpretation": interpretation,
        "limitations": limitations,
    }


def dcf_value(base_cash_flow: float, stage1_growth: float, stage2_growth: float, terminal_growth: float, discount_rate: float, years_1: int = 5, years_2: int = 5) -> float | None:
    if base_cash_flow <= 0 or discount_rate <= terminal_growth:
        return None
    pv = 0.0
    for year in range(1, years_1 + 1):
        cash_flow = base_cash_flow * (1 + stage1_growth) ** year
        pv += cash_flow / (1 + discount_rate) ** year
    stage1_final = base_cash_flow * (1 + stage1_growth) ** years_1
    for year in range(1, years_2 + 1):
        cash_flow = stage1_final * (1 + stage2_growth) ** year
        pv += cash_flow / (1 + discount_rate) ** (years_1 + year)
    final_cash_flow = stage1_final * (1 + stage2_growth) ** years_2
    terminal_value = final_cash_flow * (1 + terminal_growth) / (discount_rate - terminal_growth)
    return pv + terminal_value / (1 + discount_rate) ** (years_1 + years_2)


def valuation_inputs(quote: dict, fin: dict) -> dict:
    price = quote.get("price")
    market_stats = quote.get("market_stats") or {}
    v = fin.get("values", {})
    fcf = fact_value(v.get("free_cash_flow"))
    net_income = fact_value(v.get("net_income"))
    ttm_net_income = fact_value(v.get("ttm_net_income"))
    revenue = fact_value(v.get("revenue"))
    equity = fact_value(v.get("equity"))
    shares = fact_value(v.get("shares"))
    debt = fact_value(v.get("debt"))
    cash = fact_value(v.get("cash"))
    market_cap = fact_value(v.get("market_cap"))
    if market_cap is None and price is not None and shares is not None:
        market_cap = price * shares
    eps = fact_value(v.get("eps"))
    if eps is None and net_income is not None and shares not in (None, 0):
        eps = net_income / shares
    ocf = fact_value(v.get("operating_cash_flow"))
    capex = fact_value(v.get("capex"))
    enterprise_value = market_stats.get("enterprise_value")
    if enterprise_value is None and market_cap is not None:
        enterprise_value = market_cap + (debt or 0) - (cash or 0)
    ebitda = market_stats.get("ebitda") or fact_value(v.get("ttm_ebitda"))
    ev_to_ebitda = market_stats.get("ev_to_ebitda")
    if ev_to_ebitda is None and enterprise_value is not None and ebitda not in (None, 0):
        ev_to_ebitda = enterprise_value / ebitda
    trailing_pe = market_stats.get("trailing_pe")
    if trailing_pe is None and market_cap is not None and ttm_net_income not in (None, 0):
        trailing_pe = market_cap / ttm_net_income
    return {
        "price": price,
        "free_cash_flow": fcf,
        "net_income": net_income,
        "ttm_net_income": ttm_net_income,
        "revenue": revenue,
        "equity": equity,
        "shares": shares,
        "market_cap": market_cap,
        "eps": eps,
        "operating_cash_flow": ocf,
        "capex": capex,
        "trailing_pe": None if trailing_pe is None else round(trailing_pe, 1),
        "forward_pe": market_stats.get("forward_pe"),
        "enterprise_value": enterprise_value,
        "ebitda": ebitda,
        "ev_to_ebitda": None if ev_to_ebitda is None else round(ev_to_ebitda, 1),
        "market_stats_source": market_stats.get("source"),
        "ttm_source": "SEC derived TTM: latest FY + current YTD - prior-year comparable YTD" if ttm_net_income is not None else None,
    }


def calculate_conservative_fcf_floor(inputs: dict) -> dict:
    fcf = inputs["free_cash_flow"]
    shares = inputs["shares"]
    result_range = None
    if fcf is not None and shares not in (None, 0) and fcf > 0:
        fcf_per_share = fcf / shares
        result_range = model_range([fcf_per_share * 16, fcf_per_share * 24])
    return build_model(
        "conservative_fcf_floor",
        "Conservative FCF Floor",
        result_range,
        value_signal(inputs["price"], result_range),
        "使用当前自由现金流和低倍数估算保守地板，不作为正常化合理价值。",
        "current FCF per share * 16-24",
        {"free_cash_flow": fcf, "shares": shares, "multiples": [16, 24]},
        [
            "如果 AI 或基础设施 capex 变成长期维护成本，这个模型权重会上升。",
            "这个区间回答的是最保守现金流地板，而不是高质量公司的主合理价值。",
        ],
        [
            "会低估高 ROIC、仍在增长的公司。",
            "不区分 growth capex 和 maintenance capex。",
        ],
    )


def calculate_owner_earnings_value(inputs: dict) -> dict:
    revenue = inputs["revenue"]
    ocf = inputs["operating_cash_flow"]
    capex = inputs["capex"]
    shares = inputs["shares"]
    capex_ratio = ratio(capex, revenue)
    maintenance_capex_ratio = None if capex_ratio is None else min(capex_ratio, 0.12)
    maintenance_capex = revenue * maintenance_capex_ratio if revenue is not None and maintenance_capex_ratio is not None else None
    owner_earnings = ocf - maintenance_capex if ocf is not None and maintenance_capex is not None else None
    ebitda = inputs.get("ebitda")
    bridge = {
        "ebitda": ebitda,
        "operating_cash_flow": ocf,
        "reported_capex": capex,
        "estimated_maintenance_capex": maintenance_capex,
        "owner_earnings": owner_earnings,
        "comment": "EBITDA is shown only as a bridge; Buffett-style owner earnings subtract required reinvestment.",
    }
    result_range = None
    if owner_earnings is not None and owner_earnings > 0 and shares not in (None, 0):
        owner_per_share = owner_earnings / shares
        result_range = model_range([owner_per_share * 22, owner_per_share * 30])
    return build_model(
        "owner_earnings",
        "Owner Earnings / Buffett-style",
        result_range,
        value_signal(inputs["price"], result_range),
        "用经营现金流扣除估算维护性资本开支，估算正常化可分配现金流能力。",
        "owner earnings = operating cash flow - estimated maintenance capex",
        {
            "operating_cash_flow": ocf,
            "revenue": revenue,
            "reported_capex": capex,
            "reported_capex_to_revenue": capex_ratio,
            "maintenance_capex_ratio": maintenance_capex_ratio,
            "estimated_maintenance_capex": maintenance_capex,
            "owner_earnings": owner_earnings,
            "owner_earnings_yield_pct": pct(ratio(owner_earnings, inputs.get("market_cap"))),
            "owner_earnings_multiple": round(ratio(inputs.get("market_cap"), owner_earnings), 1) if ratio(inputs.get("market_cap"), owner_earnings) is not None else None,
            "ebitda": ebitda,
            "ev_to_ebitda": inputs.get("ev_to_ebitda"),
            "ebitda_to_owner_earnings_bridge": bridge,
            "multiples": [22, 30],
        },
        [
            "适合当前 capex 可能包含增长投资的公司。",
            "如果 AI 基础设施投入能转化为未来收入和利润，这个模型比当前 FCF floor 更贴近正常盈利能力。",
        ],
        [
            "维护性资本开支是估算值，不是 SEC 直接披露值。",
            "如果高 capex 变成永久维护成本，这个模型会高估价值。",
        ],
    )


def calculate_multistage_dcf(inputs: dict) -> tuple[dict, dict]:
    fcf = inputs["free_cash_flow"]
    owner = None
    owner_model = calculate_owner_earnings_value(inputs)
    owner_inputs = owner_model["calculation"]["inputs"]
    owner = owner_inputs.get("owner_earnings")
    base_cash_flow = owner if owner is not None and owner > 0 else fcf
    shares = inputs["shares"]
    scenarios = {"bear": None, "base": None, "bull": None}
    if base_cash_flow is not None and base_cash_flow > 0:
        bear_base = max((fcf or base_cash_flow) * 0.9, base_cash_flow * 0.75)
        scenarios = {
            "bear": {
                "value": dcf_value(bear_base, 0.03, 0.02, 0.02, 0.105),
                "assumptions": {"base_cash_flow": bear_base, "stage1_growth": 0.03, "stage2_growth": 0.02, "terminal_growth": 0.02, "discount_rate": 0.105},
            },
            "base": {
                "value": dcf_value(base_cash_flow, 0.08, 0.04, 0.025, 0.095),
                "assumptions": {"base_cash_flow": base_cash_flow, "stage1_growth": 0.08, "stage2_growth": 0.04, "terminal_growth": 0.025, "discount_rate": 0.095},
            },
            "bull": {
                "value": dcf_value(max(base_cash_flow, (inputs["net_income"] or 0) * 0.95), 0.11, 0.05, 0.03, 0.085),
                "assumptions": {"base_cash_flow": max(base_cash_flow, (inputs["net_income"] or 0) * 0.95), "stage1_growth": 0.11, "stage2_growth": 0.05, "terminal_growth": 0.03, "discount_rate": 0.085},
            },
        }
    per_share = {}
    for name, data in scenarios.items():
        value = data.get("value") if isinstance(data, dict) else None
        per_share[name] = None if value is None or shares in (None, 0) else round(value / shares, 2)
    expected_value = None
    if all(isinstance(scenarios[key], dict) and scenarios[key].get("value") for key in ["bear", "base", "bull"]):
        expected_value = scenarios["bear"]["value"] * 0.2 + scenarios["base"]["value"] * 0.6 + scenarios["bull"]["value"] * 0.2
    probability_weighted = None if expected_value is None or shares in (None, 0) else round(expected_value / shares, 2)
    result_range = model_range([per_share["bear"], per_share["bull"]])
    scenario_dcf = {
        "bear": {**scenarios["bear"], "per_share": per_share["bear"]} if isinstance(scenarios["bear"], dict) else None,
        "base": {**scenarios["base"], "per_share": per_share["base"]} if isinstance(scenarios["base"], dict) else None,
        "bull": {**scenarios["bull"], "per_share": per_share["bull"]} if isinstance(scenarios["bull"], dict) else None,
        "probability_weighted_value": probability_weighted,
    }
    model = build_model(
        "multistage_dcf",
        "Multi-stage DCF / Damodaran-style",
        result_range,
        value_signal(inputs["price"], result_range),
        "用 Bear/Base/Bull 三阶段现金流折现，把增长、折现率和终值假设显式拆开。",
        "PV of stage 1 cash flows + stage 2 cash flows + terminal value",
        {"scenario_dcf": scenario_dcf},
        [
            "适合展示当前价格需要哪些增长和折现率假设支持。",
            "概率加权值用于 sanity check，不作为精确目标价。",
        ],
        [
            "对 discount rate 和 terminal growth 非常敏感。",
            "新闻和财报改变增长假设时，结果会显著变化。",
        ],
        result_value=probability_weighted,
    )
    return model, scenario_dcf


def calculate_eps_multiple_check(inputs: dict) -> dict:
    eps = inputs["eps"]
    result_range = model_range([eps * 22, eps * 30]) if eps is not None and eps > 0 else None
    return build_model(
        "eps_multiple",
        "EPS Multiple Sanity Check",
        result_range,
        value_signal(inputs["price"], result_range),
        "用盈利和合理 PE 区间做市场常用 sanity check。",
        "diluted EPS * 22-30",
        {"eps": eps, "multiples": [22, 30]},
        [
            "对高利润率、高 ROIC 公司，比低倍 FCF 更贴近市场定价方式。",
            "用于检查 DCF 或 owner earnings 是否过度保守。",
        ],
        [
            "EPS 不等于现金流。",
            "如果利润率不可持续，会高估价值。",
        ],
    )


def calculate_relative_valuation(inputs: dict) -> dict:
    market_cap = inputs["market_cap"]
    net_income = inputs["net_income"]
    revenue = inputs["revenue"]
    equity = inputs["equity"]
    fcf = inputs["free_cash_flow"]
    enterprise_value = inputs.get("enterprise_value")
    ebitda = inputs.get("ebitda")
    ev_to_ebitda = inputs.get("ev_to_ebitda")
    pe = round(ratio(market_cap, net_income), 1) if ratio(market_cap, net_income) is not None else None
    ps = round(ratio(market_cap, revenue), 1) if ratio(market_cap, revenue) is not None else None
    pb = round(ratio(market_cap, equity), 1) if ratio(market_cap, equity) is not None else None
    ev_to_sales = round(ratio(enterprise_value, revenue), 1) if ratio(enterprise_value, revenue) is not None else None
    fcf_yield = pct(ratio(fcf, market_cap))
    if fcf_yield is None:
        signal = "unknown"
        summary = "相对估值数据不足。"
    elif fcf_yield >= 5:
        signal = "bullish"
        summary = "现金流收益率有吸引力，相对估值不贵。"
    elif fcf_yield >= 3:
        signal = "neutral"
        summary = "现金流收益率一般，需要结合质量和增长判断。"
    else:
        signal = "bearish"
        summary = "FCF Yield 偏低，当前价格已经反映较高乐观预期。"
    return build_model(
        "relative_valuation",
        "Relative Valuation",
        None,
        signal,
        summary,
        "FY PE, TTM PE, Forward PE, EV/EBITDA, EV/Sales, P/S, P/B, FCF yield review",
        {
            "fy_pe": pe,
            "ttm_pe": inputs.get("trailing_pe"),
            "forward_pe": inputs.get("forward_pe"),
            "ev_to_ebitda": ev_to_ebitda,
            "ev_to_sales": ev_to_sales,
            "enterprise_value": enterprise_value,
            "ebitda": ebitda,
            "ps": ps,
            "pb": pb,
            "fcf_yield_pct": fcf_yield,
        },
        [
            "用于判断当前价格是否已经明显不便宜。",
            "可作为 DCF 和 owner earnings 的交叉验证。",
        ],
        [
            "同行选择和市场整体估值会影响判断。",
            "市场整体高估时，相对估值可能集体偏高。",
        ],
    )


def synthesize_valuation_ranges(models: list[dict], scenario_dcf: dict) -> dict:
    by_id = {model["id"]: model for model in models}
    floor = by_id["conservative_fcf_floor"].get("result_range")
    owner_range = by_id["owner_earnings"].get("result_range")
    eps_range = by_id["eps_multiple"].get("result_range")
    dcf_base = (scenario_dcf.get("base") or {}).get("per_share")
    dcf_bull = (scenario_dcf.get("bull") or {}).get("per_share")
    fair = model_range([
        (owner_range or [None])[0],
        (owner_range or [None, None])[-1],
        (eps_range or [None])[0],
        (eps_range or [None, None])[-1],
        dcf_base,
    ])
    optimistic = model_range([
        (eps_range or [None, None])[-1],
        dcf_bull,
    ])
    if fair and optimistic and optimistic[0] < fair[1]:
        optimistic[0] = fair[1]
    return {"conservative_floor_range": floor, "normalized_fair_value_range": fair, "optimistic_value_range": optimistic}


def build_valuation_basis(inputs: dict, ranges: dict, models: list[dict]) -> tuple[dict, str]:
    latest_fy_pe = round(ratio(inputs.get("market_cap"), inputs.get("net_income")), 1) if ratio(inputs.get("market_cap"), inputs.get("net_income")) is not None else None
    owner_model = next((model for model in models if model.get("id") == "owner_earnings"), {})
    owner_inputs = (owner_model.get("calculation") or {}).get("inputs") or {}
    owner_multiple = owner_inputs.get("owner_earnings_multiple")
    normalized_fair = ranges.get("normalized_fair_value_range")
    normalized_mid = sum(normalized_fair) / 2 if normalized_fair else None
    normalized_cycle_pe = round(ratio(normalized_mid, inputs.get("eps")), 1) if ratio(normalized_mid, inputs.get("eps")) is not None else None
    basis = {
        "latest_fy_pe": {
            "value": latest_fy_pe,
            "source": "SEC latest fiscal year net income / EPS",
            "meaning": "上一完整财年的静态盈利估值；对盈利快速变化的周期股会滞后。",
        },
        "ttm_pe": {
            "value": inputs.get("trailing_pe"),
            "source": inputs.get("ttm_source") or inputs.get("market_stats_source") or "market data",
            "meaning": "最近 12 个月盈利口径；用于观察当前利润恢复是否已经进入数字。",
        },
        "forward_pe": {
            "value": inputs.get("forward_pe"),
            "source": inputs.get("market_stats_source") or "analyst estimate",
            "meaning": "未来 12 个月预期盈利口径；这是预测，不是财报事实。",
        },
        "ev_to_ebitda": {
            "value": inputs.get("ev_to_ebitda"),
            "source": inputs.get("market_stats_source") if inputs.get("market_stats_source") == "Yahoo quoteSummary" else "SEC-derived enterprise value and TTM EBITDA",
            "meaning": "企业价值相对 EBITDA；适合资本结构和同行比较，但不能替代 owner earnings。",
        },
        "owner_earnings_multiple": {
            "value": owner_multiple,
            "source": "SEC operating cash flow minus estimated maintenance capex",
            "meaning": "Buffett-style 现金所有者收益倍数；对重资产公司比 EBITDA 更严格。",
        },
        "normalized_cycle_pe": {
            "value": normalized_cycle_pe,
            "source": "derived from owner earnings normalized value",
            "meaning": "用正常化合理价值中点相对最新 FY EPS 做 sanity check；不是精确市场 P/E。",
        },
    }
    explanation = (
        "FY P/E、TTM P/E 和 Forward P/E 可能差很多：FY P/E 使用上一完整财年利润，"
        "TTM P/E 反映最近 12 个月，Forward P/E 反映市场预期。对 MU 这类周期股，"
        "估值判断必须同时看利润恢复原因、EV/EBITDA、owner earnings 和正常化周期盈利。"
    )
    return basis, explanation


def derive_price_zones(price: float | None, fair: list[float] | None, optimistic: list[float] | None) -> tuple[list[dict], str, str, str]:
    if not fair:
        return [], "data_insufficient", "数据不足", "估值数据不足，不能可靠判断安全边际。"
    zones = [
        {"id": "clear_buy_research_zone", "range": [None, round(fair[0] * 0.9, 2)], "label": "明确买入研究区", "action": "可积极研究，安全边际较充足。"},
        {"id": "value_watch_zone", "range": [round(fair[0] * 0.9, 2), round(fair[0] * 1.1, 2)], "label": "重点观察区", "action": "进入合理价值下半区，可结合新闻和财报继续验证。"},
        {"id": "near_fair_but_thin_safety", "range": [round(fair[0] * 1.1, 2), fair[1]], "label": "合理但安全边际变薄", "action": "更适合观察，不适合追高。"},
        {"id": "overvalued_do_not_chase", "range": [fair[1], None], "label": "偏贵/不追高", "action": "高于正常化合理价值，等待更好价格。"},
    ]
    if price is None:
        return zones, "price_unavailable", "价格不可用", "当前价格不可用，无法判断价格位置。"
    optimistic_high = optimistic[1] if optimistic else fair[1]
    if price <= zones[0]["range"][1]:
        return zones, "buy_zone", "进入买入研究区", "当前价低于正常化合理价值下沿并有安全边际。"
    if price <= zones[1]["range"][1]:
        return zones, "near_buy_zone", "重点观察区", "当前价接近正常化合理价值下沿。"
    if price <= fair[1]:
        return zones, "watchlist", "合理区间内", "当前价位于正常化合理价值区间内，但安全边际不厚。"
    if price <= optimistic_high:
        return zones, "overvalued", "偏贵", "当前价高于正常化合理价值，接近乐观情景。"
    return zones, "overvalued", "估值偏贵", "当前价高于乐观情景区间，缺少安全边际。"


def valuation(quote: dict, fin: dict) -> dict:
    inputs = valuation_inputs(quote, fin)
    price = inputs["price"]
    models = [
        calculate_conservative_fcf_floor(inputs),
        calculate_owner_earnings_value(inputs),
    ]
    dcf_model, scenario_dcf = calculate_multistage_dcf(inputs)
    models.extend([
        dcf_model,
        calculate_eps_multiple_check(inputs),
        calculate_relative_valuation(inputs),
    ])
    ranges = synthesize_valuation_ranges(models, scenario_dcf)
    fair = ranges["normalized_fair_value_range"]
    floor = ranges["conservative_floor_range"]
    optimistic = ranges["optimistic_value_range"]
    price_zones, status_code, status_label, price_summary = derive_price_zones(price, fair, optimistic)
    ideal_buy = [None, round(fair[0] * 0.9, 2)] if fair else None
    acceptable_buy = [round(fair[0] * 0.9, 2), round(fair[0] * 1.1, 2)] if fair else None
    margin_to_high = round((fair[1] - price) / fair[1] * 100, 1) if price is not None and fair else None
    distance_to_ideal = round((price - ideal_buy[1]) / price * 100, 1) if price not in (None, 0) and ideal_buy else None
    valuation_ratios = {
        "fcf_yield_pct": pct(ratio(inputs["free_cash_flow"], inputs["market_cap"])),
        "pe": round(ratio(inputs["market_cap"], inputs["net_income"]), 1) if ratio(inputs["market_cap"], inputs["net_income"]) is not None else None,
        "fy_pe": round(ratio(inputs["market_cap"], inputs["net_income"]), 1) if ratio(inputs["market_cap"], inputs["net_income"]) is not None else None,
        "ttm_pe": inputs.get("trailing_pe"),
        "forward_pe": inputs.get("forward_pe"),
        "ev_to_ebitda": inputs.get("ev_to_ebitda"),
        "ps": round(ratio(inputs["market_cap"], inputs["revenue"]), 1) if ratio(inputs["market_cap"], inputs["revenue"]) is not None else None,
        "pb": round(ratio(inputs["market_cap"], inputs["equity"]), 1) if ratio(inputs["market_cap"], inputs["equity"]) is not None else None,
    }
    valuation_basis, valuation_basis_explanation = build_valuation_basis(inputs, ranges, models)
    if not fair:
        conclusion = "估值数据不足，不能可靠判断安全边际。"
        why = ["缺少可用的现金流、盈利或股数数据，系统不会编造合理价值。"]
    else:
        conclusion = f"正常化合理价值区间为 ${fair[0]} - ${fair[1]}；当前结论是：{status_label}。"
        why = [
            "主合理价值来自 Owner Earnings、EPS sanity check 和 DCF 情景交叉验证。",
            f"保守地板区间为 {format_range_text(floor)}，它不是主合理价值，只用于压力测试。",
            f"当前价格位置：{price_summary}",
        ]
    return {
        "current_price": price,
        **ranges,
        "fair_value_range": fair,
        "ideal_buy_range": ideal_buy,
        "acceptable_buy_range": acceptable_buy,
        "margin_of_safety_to_high_fair": margin_to_high,
        "distance_to_ideal_high": distance_to_ideal,
        "status": status_label,
        "status_code": status_code,
        "status_label": status_label,
        "headline": conclusion,
        "price_position": {"zone": status_code, "summary": price_summary},
        "price_zones": price_zones,
        "conclusion": conclusion,
        "why": why,
        "final_judgment": {"decision": "观察，不追高" if status_code == "overvalued" else status_label, "why": why},
        "scenarios": [
            {"name": "保守地板", "range": format_range_text(floor), "reason": "当前 FCF 与低倍数压力测试，不代表正常合理价值。"},
            {"name": "正常化合理价值", "range": format_range_text(fair), "reason": "综合 owner earnings、EPS sanity check 和 DCF base 情景。"},
            {"name": "乐观情景", "range": format_range_text(optimistic), "reason": "AI/Cloud 投资回报和利润率改善时的上行情景。"},
        ],
        "scenario_dcf": scenario_dcf,
        "valuation_models": models,
        "valuation_methods": [{"name": model["name"], "value": model.get("result_value"), "range": model.get("result_range"), "formula": model["calculation"]["formula"], "inputs": model["calculation"]["inputs"]} for model in models],
        "valuation_ratios": valuation_ratios,
        "valuation_basis": valuation_basis,
        "valuation_basis_explanation": valuation_basis_explanation,
    }


def derive_value_status(val: dict) -> str:
    price = val.get("current_price")
    fair = val.get("fair_value_range") or []
    ideal = val.get("ideal_buy_range") or []
    acceptable = val.get("acceptable_buy_range") or []
    if not price or not fair or not ideal or not acceptable:
        return "data_insufficient"
    if price <= ideal[1]:
        return "buy_zone"
    if price <= acceptable[1]:
        return "near_buy_zone"
    if price > fair[1]:
        return "overvalued"
    return "watchlist"


def derive_risk_adjustments(impact_summary: dict) -> list[str]:
    adjustments = []
    if impact_summary.get("capex_negative") or impact_summary.get("fcf_negative"):
        adjustments.append("AI/capex 证据提高 FCF 折价要求。")
    if impact_summary.get("regulation_negative"):
        adjustments.append("监管证据提高长期确定性折价。")
    if impact_summary.get("competition_negative"):
        adjustments.append("竞争对手证据要求复核广告、Cloud 和 AI 竞争格局。")
    return adjustments


def enrich_valuation(val: dict, impact_summary: dict | None = None) -> dict:
    impact_summary = impact_summary or {}
    val["value_status"] = derive_value_status(val)
    val["risk_adjustments"] = derive_risk_adjustments(impact_summary)
    return val


# T5 contract implementation.  The earlier functions above are retained for
# reading old reports, but production valuation is rebound below so that it
# cannot silently invent assumptions when a quarterly baseline is unavailable.
def validate_assumptions(assumptions: dict | None, require_dcf_probabilities: bool = True) -> dict:
    if not isinstance(assumptions, dict) or assumptions.get("status") != "ready":
        return {"status": "data_insufficient", "limitations": ["没有已验证的季度财报估值假设。"]}
    claims = {str(item.get("id")) for item in assumptions.get("source_claims", []) if isinstance(item, dict) and item.get("id")}
    limitations = []

    def claim_ids(value: dict) -> list[str]:
        ids = value.get("source_claim_ids") if isinstance(value, dict) else None
        if not isinstance(ids, list) or not ids or any(str(item) not in claims for item in ids):
            limitations.append("估值假设缺少可验证的财报来源 claim id。")
            return []
        return [str(item) for item in ids]

    mos = assumptions.get("required_margin_of_safety")
    if not isinstance(mos, dict):
        limitations.append("缺少安全边际假设。")
    else:
        ids = claim_ids(mos)
        ideal = mos.get("ideal_discount")
        acceptable = mos.get("acceptable_discount")
        if not isinstance(ideal, (int, float)) or not isinstance(acceptable, (int, float)) or not (0 <= acceptable < ideal < 1):
            limitations.append("安全边际折扣必须满足 0 <= acceptable < ideal < 1。")
        else:
            mos["source_claim_ids"] = ids

    models = assumptions.get("models")
    if not isinstance(models, dict):
        limitations.append("缺少估值模型假设。")
        models = {}
    applicable = 0
    for model_id, model in models.items():
        if not isinstance(model, dict):
            limitations.append(f"模型 {model_id} 的假设格式无效。")
            continue
        if model.get("applicable") is False:
            continue
        if model.get("applicable") is not True:
            limitations.append(f"模型 {model_id} 未明确标记 applicable。")
            continue
        applicable += 1
        claim_ids(model)
        if model_id in {"conservative_fcf_floor", "eps_multiple"}:
            multiples = model.get("multiples")
            if not isinstance(multiples, list) or len(multiples) != 2 or not all(isinstance(x, (int, float)) and x > 0 for x in multiples) or multiples[0] > multiples[1]:
                limitations.append(f"模型 {model_id} 的倍数区间无效。")
        if model_id == "owner_earnings":
            multiples = model.get("multiples")
            if not isinstance(model.get("maintenance_capex"), (int, float)) or model.get("maintenance_capex") < 0:
                limitations.append("Owner Earnings 缺少非负 maintenance_capex。")
            if not isinstance(multiples, list) or len(multiples) != 2 or not all(isinstance(x, (int, float)) and x > 0 for x in multiples) or multiples[0] > multiples[1]:
                limitations.append("Owner Earnings 倍数区间无效。")
        if model_id == "multistage_dcf":
            scenarios = model.get("scenarios")
            if not isinstance(scenarios, dict) or not {"bear", "base", "bull"}.issubset(scenarios):
                limitations.append("DCF 必须包含 bear/base/bull 三个情景。")
            else:
                probability = 0.0
                has_probabilities = True
                for scenario in scenarios.values():
                    if not isinstance(scenario, dict):
                        limitations.append("DCF 情景格式无效。")
                        continue
                    if isinstance(scenario.get("probability"), (int, float)):
                        probability += float(scenario["probability"])
                    else:
                        has_probabilities = False
                    required = ["base_cash_flow", "stage1_growth", "stage2_growth", "terminal_growth", "discount_rate"]
                    if require_dcf_probabilities:
                        required.append("probability")
                    if any(not isinstance(scenario.get(key), (int, float)) for key in required):
                        limitations.append("DCF 情景缺少数值假设。")
                    elif scenario["base_cash_flow"] <= 0 or scenario["discount_rate"] <= 0 or scenario["discount_rate"] <= scenario["terminal_growth"]:
                        limitations.append("DCF 现金流、折现率或终值增长假设无效。")
                if require_dcf_probabilities and (not has_probabilities or abs(probability - 1.0) > 0.001):
                    limitations.append("DCF 情景概率必须合计为 1。")
    if applicable == 0:
        limitations.append("没有可用的估值模型。")
    return {"status": "ready" if not limitations else "data_insufficient", "limitations": list(dict.fromkeys(limitations))}


def _explicit_model(model_id: str, name: str, inputs: dict, model_assumption: dict | None, value_range: list[float] | None, summary: str, formula: str, interpretation: list[str], limitations: list[str], result_value: float | None = None) -> dict:
    if not isinstance(model_assumption, dict) or model_assumption.get("applicable") is False:
        return build_model(model_id, name, None, "not_applicable", "该模型未被本季度财报基线标记为适用。", formula, {"assumptions": model_assumption}, interpretation, limitations + ["模型未纳入本次综合估值。"], result_value=None)
    return build_model(model_id, name, value_range, value_signal(inputs.get("price"), value_range), summary, formula, {**inputs, "assumptions": model_assumption}, interpretation, limitations, result_value=result_value)


def _explicit_fcf(inputs: dict, assumption: dict) -> dict:
    fcf, shares = inputs.get("free_cash_flow"), inputs.get("shares")
    multiples = assumption.get("multiples") if isinstance(assumption, dict) else None
    result = model_range([fcf / shares * float(m) for m in multiples] if fcf and shares and multiples else None)
    return _explicit_model("conservative_fcf_floor", "Conservative FCF Floor", inputs, assumption, result, "用财报基线明确给出的 FCF 倍数估算现金流地板。", "current FCF per share * sourced multiple range", ["这是压力测试地板，不是默认合理价值。"], ["不区分增长性资本开支与维护性资本开支。"])


def _explicit_owner(inputs: dict, assumption: dict) -> dict:
    ocf, maintenance, shares = inputs.get("operating_cash_flow"), assumption.get("maintenance_capex") if isinstance(assumption, dict) else None, inputs.get("shares")
    multiples = assumption.get("multiples") if isinstance(assumption, dict) else None
    owner = ocf - maintenance if isinstance(ocf, (int, float)) and isinstance(maintenance, (int, float)) else None
    result = model_range([owner / shares * float(m) for m in multiples] if owner and owner > 0 and shares and multiples else None)
    extra = {"owner_earnings": owner, "reported_capex": inputs.get("capex"), "maintenance_capex": maintenance, "ev_to_ebitda": inputs.get("ev_to_ebitda")}
    model = _explicit_model("owner_earnings", "Owner Earnings / Buffett-style", {**inputs, **extra}, assumption, result, "经营现金流扣除财报基线定义的维护性资本开支，估算可分配现金流。", "(operating cash flow - sourced maintenance capex) * sourced multiple", ["比 EBITDA 更接近股东可获得的现金。"], ["维护性资本开支必须由财报基线解释，不能用隐藏比例替代。"])
    model["calculation"]["inputs"].update(extra)
    return model


def _explicit_dcf(inputs: dict, assumption: dict, include_probabilities: bool = False) -> tuple[dict, dict]:
    scenarios = assumption.get("scenarios") if isinstance(assumption, dict) else {}
    scenario_dcf = {}
    for label in ("bear", "base", "bull"):
        item = scenarios.get(label) if isinstance(scenarios, dict) else None
        value = dcf_value(item["base_cash_flow"], item["stage1_growth"], item["stage2_growth"], item["terminal_growth"], item["discount_rate"]) if isinstance(item, dict) else None
        per_share = value / inputs["shares"] if value is not None and inputs.get("shares") not in (None, 0) else None
        scenario_dcf[label] = {"value": value, "per_share": None if per_share is None else round(per_share, 2), "assumptions": item}
    values = [item.get("per_share") for item in scenario_dcf.values()]
    probabilities_ready = all(isinstance((scenarios.get(label) or {}).get("probability"), (int, float)) for label in scenario_dcf)
    weighted = None
    if include_probabilities and probabilities_ready:
        weighted = sum(scenario_dcf[label]["per_share"] * scenarios[label]["probability"] for label in scenario_dcf if scenario_dcf[label].get("per_share") is not None)
    scenario_dcf["probability_weighted_value"] = None if weighted is None else round(weighted, 2)
    summary = "使用季度财报基线明确提供的现金流、增长和折现率情景。"
    if include_probabilities:
        summary = "使用季度财报基线明确提供的现金流、增长、折现率和概率情景。"
    model = _explicit_model("multistage_dcf", "Multi-stage DCF / Damodaran-style", inputs, assumption, model_range(values), summary, "PV of sourced bear/base/bull cash-flow scenarios", ["用于检查当前价格需要哪些经营假设支持。"], ["对折现率和终值增长高度敏感。"], result_value=weighted)
    model["calculation"]["inputs"] = {"scenario_dcf": scenario_dcf}
    return model, scenario_dcf


def _explicit_eps(inputs: dict, assumption: dict) -> dict:
    eps, multiples = inputs.get("eps"), assumption.get("multiples") if isinstance(assumption, dict) else None
    result = model_range([eps * float(m) for m in multiples] if eps and eps > 0 and multiples else None)
    return _explicit_model("eps_multiple", "EPS Multiple Sanity Check", inputs, assumption, result, "用财报基线认可的 EPS 倍数做盈利估值交叉检查。", "diluted EPS * sourced multiple range", ["EPS 是盈利口径，不等于现金流。"], ["盈利周期性或利润率下降会使该模型偏高。"])


def _explicit_relative(inputs: dict, assumption: dict) -> dict:
    if not isinstance(assumption, dict) or assumption.get("applicable") is False:
        return _explicit_model("relative_valuation", "Relative Valuation", inputs, assumption, None, "相对估值未纳入。", "sourced current ratios", [], ["本季度基线未标记相对估值适用。"])
    market_cap, revenue = inputs.get("market_cap"), inputs.get("revenue")
    equity, fcf = inputs.get("equity"), inputs.get("free_cash_flow")
    enterprise_value = inputs.get("enterprise_value")
    multiples = {
        "fy_pe": ratio(market_cap, inputs.get("net_income")),
        "ttm_pe": inputs.get("trailing_pe"),
        "forward_pe": inputs.get("forward_pe"),
        "ev_to_ebitda": inputs.get("ev_to_ebitda"),
        "ev_to_sales": ratio(enterprise_value, revenue),
        "ps": ratio(market_cap, revenue),
        "pb": ratio(market_cap, equity),
        "fcf_yield_pct": pct(ratio(fcf, market_cap)),
    }
    thresholds = assumption.get("fcf_yield_thresholds")
    signal, summary = "unknown", "相对估值数据不足。"
    if isinstance(thresholds, list) and len(thresholds) == 2 and multiples["fcf_yield_pct"] is not None:
        attractive, neutral = float(thresholds[0]), float(thresholds[1])
        # Assumptions may arrive as decimal yields (0.04) while displayed
        # current FCF yield is a percentage (4.0). Normalize at the boundary.
        if max(abs(attractive), abs(neutral)) <= 1:
            attractive, neutral = attractive * 100, neutral * 100
        if attractive < neutral:
            attractive, neutral = neutral, attractive
        if multiples["fcf_yield_pct"] >= attractive:
            signal, summary = "bullish", "现金流收益率达到财报基线定义的吸引力阈值。"
        elif multiples["fcf_yield_pct"] >= neutral:
            signal, summary = "neutral", "现金流收益率处于财报基线定义的中间区间。"
        else:
            signal, summary = "bearish", "现金流收益率低于财报基线定义的吸引力阈值。"
    result = build_model("relative_valuation", "Relative Valuation", None, signal, summary, "Sourced FY/TTM/Forward PE, EV/EBITDA, EV/Sales, P/S, P/B and FCF yield", {**multiples, "enterprise_value": enterprise_value, "assumptions": assumption}, ["用于检查综合估值是否明显偏离当前经营数据。"], ["同行选择和市场整体估值会影响判断。", "相对估值不能替代 Owner Earnings。"])
    return result


def derive_price_zones(price: float | None, fair: list[float] | None, required_margin_of_safety: dict | None) -> tuple[list[dict], str, str, str]:
    if not fair or not isinstance(required_margin_of_safety, dict):
        return [], "data_insufficient", "数据不足", "估值数据不足，不能可靠判断安全边际。"
    ideal_discount = required_margin_of_safety.get("ideal_discount")
    acceptable_discount = required_margin_of_safety.get("acceptable_discount")
    if not isinstance(ideal_discount, (int, float)) or not isinstance(acceptable_discount, (int, float)) or not (0 <= acceptable_discount < ideal_discount < 1):
        return [], "data_insufficient", "数据不足", "安全边际假设未通过验证。"
    ideal_high = round(fair[0] * (1 - ideal_discount), 2)
    acceptable_high = round(fair[0] * (1 - acceptable_discount), 2)
    zones = [
        {"id": "clear_buy_research_zone", "range": [None, ideal_high], "label": "明确买入研究区", "action": "满足财报基线要求的理想安全边际。"},
        {"id": "value_watch_zone", "range": [ideal_high, acceptable_high], "label": "接近买入区", "action": "安全边际仍存在，但低于理想区。"},
        {"id": "fair_value_zone", "range": [acceptable_high, fair[1]], "label": "合理但安全边际变薄", "action": "更适合观察，不适合追高。"},
        {"id": "overvalued_do_not_chase", "range": [fair[1], None], "label": "偏贵/不追高", "action": "高于正常化合理价值。"},
    ]
    if price is None:
        return zones, "price_unavailable", "价格不可用", "当前价格不可用，无法判断价格位置。"
    if price <= ideal_high:
        return zones, "buy_zone", "进入买入研究区", "当前价格达到财报基线要求的理想安全边际。"
    if price <= acceptable_high:
        return zones, "near_buy_zone", "接近买入区", "当前价格接近可接受买入价。"
    if price <= fair[1]:
        return zones, "watchlist", "合理区间内", "当前价格进入合理价值区间，但安全边际不厚。"
    return zones, "overvalued", "偏贵/不追高", "当前价格高于正常化合理价值。"


def valuation_from_inputs(inputs: dict, assumptions: dict | None, valuation_kind: str = "1a") -> dict:
    checked = validate_assumptions(assumptions, require_dcf_probabilities=False)
    if checked["status"] != "ready":
        return {"current_price": inputs.get("price"), "value_status": "data_insufficient", "status_code": "data_insufficient", "status": "数据不足", "status_label": "数据不足", "headline": "估值数据不足，不能可靠判断安全边际。", "conclusion": "估值数据不足，不能可靠判断安全边际。", "why": checked["limitations"], "valuation_models": [], "valuation_methods": [], "price_zones": [], "limitations": checked["limitations"], "assumption_source": "quarterly_fundamental_baseline_required"}
    models = []
    models.append(_explicit_fcf(inputs, assumptions["models"].get("conservative_fcf_floor")))
    models.append(_explicit_owner(inputs, assumptions["models"].get("owner_earnings")))
    dcf_model, scenario_dcf = _explicit_dcf(inputs, assumptions["models"].get("multistage_dcf"), include_probabilities=False) if assumptions["models"].get("multistage_dcf", {}).get("applicable") else (_explicit_model("multistage_dcf", "Multi-stage DCF / Damodaran-style", inputs, assumptions["models"].get("multistage_dcf"), None, "DCF 未纳入。", "sourced DCF assumptions", [], ["本季度基线未标记 DCF 适用。"]), {})
    models.append(dcf_model)
    models.append(_explicit_eps(inputs, assumptions["models"].get("eps_multiple")))
    models.append(_explicit_relative(inputs, assumptions["models"].get("relative_valuation")))
    ranges = synthesize_valuation_ranges(models, scenario_dcf)
    fair = ranges.get("normalized_fair_value_range")
    zones, code, label, summary = derive_price_zones(inputs.get("price"), fair, assumptions.get("required_margin_of_safety"))
    ideal = [None, zones[0]["range"][1]] if zones else None
    acceptable = [zones[0]["range"][1], zones[1]["range"][1]] if len(zones) > 1 else None
    why = ["综合结果只使用季度财报基线中带来源的模型假设。", f"当前价格位置：{summary}"]
    return {"current_price": inputs.get("price"), **ranges, "fair_value_range": fair, "ideal_buy_range": ideal, "acceptable_buy_range": acceptable, "status": label, "status_code": code, "status_label": label, "value_status": code, "headline": f"正常化合理价值区间为 {format_range_text(fair)}；当前结论是：{label}。", "conclusion": f"正常化合理价值区间为 {format_range_text(fair)}；当前结论是：{label}。", "why": why, "final_judgment": {"decision": label, "why": why}, "price_position": {"zone": code, "summary": summary}, "price_zones": zones, "scenario_dcf": scenario_dcf, "valuation_models": models, "valuation_methods": [{"name": m["name"], "value": m.get("result_value"), "range": m.get("result_range"), "formula": m["calculation"]["formula"], "inputs": m["calculation"]["inputs"]} for m in models], "assumption_source": "quarterly_fundamental_baseline", "valuation_kind": valuation_kind, "limitations": []}


def valuation(quote: dict, fin: dict, assumptions: dict | None = None) -> dict:
    return valuation_from_inputs(valuation_inputs(quote, fin), assumptions, valuation_kind="1a")




