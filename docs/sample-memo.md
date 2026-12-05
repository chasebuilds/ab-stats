# Decision memo: Checkout redesign (effect scenario, synthetic)

**Verdict: SHIP.** Ship treatment

Primary metric: `conversion`. Control: `control`. alpha = 0.05. Units analyzed: 30,000 (30,000 rows read). Exposure window: 2026-03-02 to 2026-03-15.

## Why

- The primary metric improved: treatment: conversion +9.27% relative (95% CI +2.12% to +16.42%), p = 0.00788 with CUPED.
- Every guardrail (page_load_ms, unsubscribe_rate) is within its allowed degradation.

## Caveats

- Secondary metrics are exploratory (Holm-corrected within their own family) and do not drive the verdict.

## Sample ratio check

Chi-square = 1.555, df = 1, p = 0.2124 (fails below 0.001): **passed**.

| Variant | Units | Expected | Share | Expected share |
|---|---:|---:|---:|---:|
| control | 14,892 | 15,000 | 49.64% | 50.00% |
| treatment | 15,108 | 15,000 | 50.36% | 50.00% |

## Primary metric

| Metric | Variant | Control | Treatment | Relative lift (95% CI) | p | Holm p | CUPED var. cut | P(better) |
|---|---|---:|---:|---|---:|---:|---:|---:|
| conversion | treatment | 0.1003 | 0.1096 | +9.27% (+2.12% to +16.42%) | 0.0079 | 0.0079 | 2.3% | 0.991 |

## Guardrails (non-inferiority)

| Guardrail | Variant | Worsening (95% CI) | Allowed | Status |
|---|---|---|---:|---|
| page_load_ms | treatment | +0.23% (-0.53% to +0.99%) | 3.0% | pass |
| unsubscribe_rate | treatment | -12.73% (-26.68% to +1.22%) | 30.0% | pass |

## Secondary metrics (exploratory)

| Metric | Variant | Control | Treatment | Relative lift (95% CI) | p | Holm p | CUPED var. cut | P(better) |
|---|---|---:|---:|---|---:|---:|---:|---:|
| revenue_per_user | treatment | 4.312 | 4.999 | +15.94% (+6.86% to +25.02%) | 0.0002 | 0.0007 | 3.6% | 1.000 |
| minutes_engaged | treatment | 11.993 | 12.267 | +2.29% (+0.26% to +4.32%) | 0.0256 | 0.0256 | 42.0% | 0.987 |
| click_through_rate | treatment | 0.0797 | 0.0827 | +3.69% (+0.98% to +6.41%) | 0.0066 | 0.0132 | - | 0.997 |

## Effect drift (novelty check)

| Variant | Early-exposed lift | Late-exposed lift | p | Flagged |
|---|---:|---:|---:|---|
| treatment | +11.18% | +5.38% | 0.4334 | no |

## Plan vs actual

Planned: 14,751 control units and 14,751 per treatment to detect a 10.0% relative change from a baseline of 0.1000 (config) with 80% power at alpha = 0.05, about 14 days (2 weeks) of traffic.
- treatment: 14,892 control / 15,108 treatment units; smallest relative change detectable with 80% power at this size: 9.77%.

## Why not peek

Simulated A/A tests at this size (14,892 per arm, baseline 0.1008), 2,000 runs each:

| Looks | False positives, naive | O'Brien-Fleming spending | Bonferroni |
|---:|---:|---:|---:|
| 1 | 5.7% | 5.7% | 5.7% |
| 2 | 8.8% | 5.1% | 4.2% |
| 5 | 14.6% | 6.4% | 3.4% |
| 10 | 20.3% | 5.3% | 2.7% |

## Method notes

- Binary metrics: two-proportion z test (pooled SE for the test, unpooled for the CI). Means: Welch t test. Ratio metrics: delta method on per-unit sums. Relative lift CIs use the delta method.
- CUPED: y - theta * (x - mean x) with theta pooled across arms; the variance cut is 1 - SE(adjusted)^2 / SE(raw)^2.
- Bayesian: Beta(1, 1) prior with Monte Carlo for binary metrics, normal approximation for means and ratios. P(better) respects each metric's direction.
- Guardrails pass when the upper end of the 95% CI of the worsening is below the allowed margin, fail when the lower end is above it.
