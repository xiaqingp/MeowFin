# MeowFin Multi-model Valuation Design

## Goal

Upgrade MeowFin from a single-range valuation display to a US stock value-investing valuation system centered on normalized fair value. The first formal implementation target is GOOGL.

The product should answer:

- What is the normalized fair value range?
- Where is the current price relative to conservative floor, normalized fair value, and optimistic value?
- Which valuation models support or challenge the conclusion?
- Why is the conclusion reasonable?
- What price ranges correspond to buy, watch, or avoid actions?

The frontend must not call Codex CLI or run real-time analysis. Codex CLI analysis remains an offline generation step.

## Product Decision

The main valuation number is:

```text
Normalized fair value range
```

The page must not use the conservative depressed-FCF floor as the main fair value. For GOOGL, the old low range should be presented as a conservative floor, not as normal fair value.

## Backend Shape

Keep the existing `/api/report/{ticker}` endpoint and preserve legacy fields for compatibility. Add richer valuation fields under `report["valuation"]`.

Target structure:

```json
{
  "valuation": {
    "current_price": 361.92,
    "normalized_fair_value_range": [210, 300],
    "conservative_floor_range": [95, 145],
    "optimistic_value_range": [300, 325],
    "ideal_buy_range": [180, 230],
    "acceptable_buy_range": [230, 285],
    "status": "overvalued",
    "status_label": "估值偏贵",
    "headline": "好公司，但当前价格高于正常化合理价值区间。",
    "price_position": {
      "zone": "above_optimistic",
      "summary": "当前价高于乐观情景区间，缺少安全边际。"
    },
    "valuation_models": [],
    "scenario_dcf": {},
    "final_judgment": {
      "decision": "观察，不追高",
      "why": []
    }
  }
}
```

Legacy fields retained:

```text
fair_value_range
ideal_buy_range
acceptable_buy_range
scenarios
valuation_methods
valuation_ratios
value_status
```

`fair_value_range` should map to `normalized_fair_value_range` after the upgrade, not the conservative FCF floor.

## Valuation Models

The backend should produce exactly five model entries for the first version. Each model must include result, formula, inputs, explanation, and limitations. The UI should show all five by default.

### 1. Conservative FCF Floor

Purpose: conservative downside floor.

Formula:

```text
current FCF per share * 16-24
```

Interpretation:

- Uses current FCF after elevated AI capex.
- Useful as a floor if elevated capex becomes permanent maintenance capex.
- Not the main fair value for high-quality growth companies.

Limitations:

- Can materially understate value for high-ROIC growth businesses.
- Does not distinguish growth capex from maintenance capex.

### 2. Owner Earnings / Buffett-style

Purpose: estimate normalized distributable cash power.

Formula:

```text
owner earnings = operating cash flow - estimated maintenance capex
value range = owner earnings per share * owner earnings multiple range
```

Initial maintenance capex estimate:

```text
maintenance capex = revenue * normalized maintenance capex ratio
```

For GOOGL first pass, use historical capex/revenue to estimate a maintenance ratio and clearly expose the ratio as an assumption.

Interpretation:

- Better suited than raw FCF when current capex includes growth investment.
- Important for AI infrastructure investment periods.

Limitations:

- Maintenance capex is estimated, not directly reported by SEC.
- If AI infrastructure capex becomes recurring maintenance, this model can overstate value.

### 3. Multi-stage DCF / Damodaran-style

Purpose: connect story, growth, risk, and value.

Structure:

```text
Stage 1: higher growth
Stage 2: transition growth
Terminal: stable growth
Discount: risk-adjusted rate
```

Output:

```text
bear value
base value
bull value
probability weighted value
assumptions for each scenario
```

Interpretation:

- Shows how growth and discount assumptions drive valuation.
- Makes uncertainty explicit instead of hiding it in one number.

Limitations:

- Sensitive to discount rate and terminal growth.
- Should be presented as a scenario model, not a precise target price.

### 4. EPS Multiple Sanity Check

Purpose: market-style sanity check.

Formula:

```text
EPS * reasonable PE range
```

Interpretation:

- Useful for profitable high-quality companies.
- Helps avoid too-low FCF valuations during capex investment periods.

Limitations:

- EPS is not cash flow.
- Can overstate value if margins are unsustainable.

### 5. Relative Valuation

Purpose: determine whether the current price looks cheap, fair, or expensive versus market context.

Initial metrics:

```text
PE
P/S
P/B
FCF yield
owner earnings yield
```

First version may use available ratios and qualitative comparison. Later versions can add historical median and peer median.

Interpretation:

- Shows whether the stock is obviously cheap or already pricing in optimism.
- Can incorporate Berkshire purchase price as a sanity check, not as valuation proof.

Limitations:

- Peer choice matters.
- If the whole market is expensive, relative valuation can be misleading.

## Range Synthesis

The final valuation output should distinguish:

```text
Conservative floor range
Normalized fair value range
Optimistic value range
```

For the first version:

- Conservative floor comes from Conservative FCF Floor.
- Normalized fair value should be synthesized primarily from Owner Earnings, EPS sanity check, and DCF base/bull context.
- Optimistic value should be bounded by DCF bull and high-end EPS sanity check.

The system should prefer honest ranges over single-point target prices.

## Price Zones

Generate user-facing price action zones:

```text
clear_buy_research_zone
value_watch_zone
near_fair_but_thin_safety
overvalued_do_not_chase
```

For the UI, render these as explicit ranges:

```text
<$210: 明确买入研究区
$210-$250: 有安全边际，重点研究
$250-$300: 合理区间，安全边际变薄
$300-$325: 乐观情景区，谨慎
>$325: 不追高
```

Exact thresholds must be derived from the valuation model output, not copied as static text.

## Frontend Design

The frontend remains a static single-page app using existing `index.html`, `app.js`, and `styles.css`.

### First Screen

Show:

```text
Current price
Normalized fair value range
Valuation status
Decision
One-sentence conclusion
```

Do not show conservative floor as the main fair value.

### Value Map

Replace the current simple tiles with a horizontal valuation map:

```text
Conservative floor | Normalized fair value | Optimistic value | Current price
```

The map should make it visually obvious if current price is above the optimistic range.

### Valuation Details

Add a section named:

```text
估值判断细节
```

Show all five models expanded by default. Each model displays:

- result range or result value
- signal
- summary
- formula
- key inputs
- interpretation
- limitations

Desktop can use a structured grid. Mobile stacks the models vertically. No click is required to see the model details in the first version.

### Existing Sections

Keep:

- company quality metrics
- industry/peers
- evidence/new information review
- included/excluded news

But valuation should be visually separate and no longer mixed into generic text blocks.

## Offline Analysis Prompt

Update the Codex CLI prompt context to include the new valuation fields.

The prompt must require:

- Explain all five valuation models in Chinese.
- Explain why normalized fair value differs from conservative FCF floor.
- Explain current price position versus each major range.
- Do not present a single target price as precise truth.
- Do not use K-line or technical analysis.
- Do not invent valuation numbers missing from backend data.

## Testing

Add or update tests for:

1. `valuation()` returns five model entries.
2. `normalized_fair_value_range` is present.
3. `conservative_floor_range` is not equal to `normalized_fair_value_range`.
4. `fair_value_range` maps to `normalized_fair_value_range` for backward compatibility.
5. DCF output includes bear/base/bull and probability weighted value.
6. Owner earnings model exposes maintenance capex assumptions.
7. Frontend contains `估值判断细节`.
8. Frontend renders all five model names.
9. `/api/report/GOOGL` returns `offline_status=ready` after offline generation.

## Non-goals

- Do not add real multi-agent LLM personalities in this version.
- Do not add technical/K-line recommendations.
- Do not make the frontend call Codex CLI.
- Do not expand to all tickers in this pass beyond preserving the existing non-GOOGL unsupported behavior.
- Do not treat Berkshire purchases as direct valuation evidence.

## Implementation Notes

For this pass, keep valuation helpers in `meowfin/app.py` but split the current `valuation()` logic into focused helper functions:

```text
build_financial_history()
calculate_conservative_fcf_floor()
calculate_owner_earnings_value()
calculate_multistage_dcf()
calculate_eps_multiple_check()
calculate_relative_valuation()
synthesize_valuation_ranges()
derive_price_zones()
```

After GOOGL works, this can be moved into a dedicated valuation module.
