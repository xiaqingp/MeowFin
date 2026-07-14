# Scenario Mixture Valuation Design

## Decision

For 1b and 2b, interpret each bear/base/bull fair-value range as a conditional uniform distribution. Combine the three conditional distributions using their persisted scenario probabilities.

The primary forecast range is the mixed distribution's P10-P90 interval. Also persist and display P50 and the probability-weighted mean. Keep each original scenario range and probability visible. Do not label P10-P90 as a historically calibrated confidence interval; label it "情景混合 P10-P90" until review history supports calibration.

For the current GOOGL scenarios, the expected output is approximately P10 `$131.05`, P50 `$192.62`, P90 `$243.52`, and mean `$189.73`.

## Boundaries

- Backend arithmetic is deterministic and contains no Codex calculation.
- Invalid ranges, negative probabilities, or probabilities that do not sum to one return data insufficient.
- 1a and 2a remain current-value model ranges and are not converted to mixture distributions.
- No Monte Carlo dependency is introduced; quantiles are solved by deterministic bisection over the closed-form mixture CDF.

## UI

The 1b/2b primary range shows P10-P90. Detail shows P50, mean, scenario probabilities, and original conditional ranges. The label explicitly states the uniform-within-scenario assumption.

## Verification

Unit tests cover the known GOOGL numbers, invalid contracts, and distinct quantiles. Browser verification covers mobile rendering of the corrected 1b range.
