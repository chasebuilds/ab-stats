# ab-stats

A/B test planner and analyzer for product and marketing analysts. Give it a per-user or per-session CSV or xlsx and a small
TOML config; it checks the split, runs the right test for each metric, applies CUPED and Holm, checks guardrails, reads
the result the Bayesian way too, and writes a decision memo with a plain verdict: **ship**, **don't ship**,
**inconclusive**, or **blocked** (when the sample ratio check fails).

numpy is the only runtime dependency. The normal, Student t and chi-square distribution functions are implemented in
`src/ab_stats/dist.py` and checked against scipy in the tests (scipy is a dev-only dependency).

> **About the data.** Every dataset in this repo, the screenshots, `examples/` and `docs/` is synthetic, made by
> `ab-stats generate`. No real users, companies or experiments are involved.

![Decision memo view of the HTML report](docs/overview.png)

| Dark theme | Phone width | SRM blocks the verdict |
|---|---|---|
| ![Dark theme](docs/overview-dark.png) | ![Phone width](docs/mobile.png) | ![SRM blocked](docs/srm-blocked.png) |

More views: [metrics and CUPED](docs/metrics.png), [guardrails](docs/guardrails.png),
[effect drift on a novelty scenario](docs/checks-novelty.png), [Bayesian read](docs/bayesian.png),
[planning and peeking](docs/planning.png). The full sample report is [docs/sample-report.html](docs/sample-report.html)
(open it locally; it is one self-contained file) and its memo is [docs/sample-memo.md](docs/sample-memo.md).

## What it does

| Area | What you get |
|---|---|
| Planning | Sample size per arm for proportions and means (two-sided), MDE for a given n, runtime from daily traffic, unequal splits, Bonferroni split of alpha across several treatments |
| SRM | Chi-square goodness of fit against the configured split; failure (default p < 0.001) blocks the verdict |
| Frequentist | Two-proportion z test, Welch t test, delta-method ratio metrics on per-unit sums, absolute and relative lift CIs (delta method for relative) |
| CUPED | Pre-period covariate adjustment with pooled theta; reports the variance cut actually achieved |
| Bayesian | Beta-binomial for conversion (seeded Monte Carlo: posterior lift, P(B > A), expected loss), normal approximation for means and ratios |
| Multiple comparisons | Holm over (primary metric x treatments) for the decision, separately over secondary metrics |
| Guardrails | Non-inferiority against a relative allowed degradation, pass / fail / inconclusive |
| Effect drift | Early vs late exposure cohorts on the primary metric (novelty check) |
| Peeking | A/A simulation of repeated looks, plus O'Brien-Fleming-type alpha spending or Bonferroni-across-looks boundaries |
| Outputs | `results.json`, `metrics.csv`, `guardrails.csv`, `srm.csv`, `memo.md`, `report.html` (frosted glass, light and dark, no external URLs) |

## Quickstart

```bash
pip install -e ".[xlsx]"          # numpy + openpyxl; add ,dev for pytest, ruff and scipy

# 1. Plan: 10% baseline, +10% relative MDE, 4,000 eligible users a day
ab-stats plan --baseline 0.10 --mde 0.10 --daily-traffic 4000
#   control: 14,751   per treatment: 14,751   total (all arms): 29,502
#   runtime: 8 days at 4,000 units/day; round up to 2 full week(s)

# 2. Make a synthetic experiment (data CSV + config TOML + true effects JSON)
ab-stats generate --scenario effect --seed 7 --out out/demo

# 3. Analyze it
ab-stats analyze --config out/demo/effect.toml --out out/demo/report
#   SHIP: Ship treatment
#     - The primary metric improved: treatment: conversion +9.27% relative (95% CI +2.12% to +16.42%), p = 0.00788 with CUPED.
#     - Every guardrail (page_load_ms, unsubscribe_rate) is within its allowed degradation.

# 4. See what peeking does
ab-stats simulate-peeking --looks 1 5 10 --n 10000 --baseline 0.10 --effect 0.10

# 5. Evaluate the tool on synthetic experiments with known effects
ab-stats eval --seeds 1 2 3
```

`examples/` holds a small committed sample (3,000 users, plus the same users as 8,565 session rows) and configs for
both grains. At that size the test is underpowered on purpose: the memo comes out **inconclusive** because the
unsubscribe guardrail cannot be shown to be safe, and the observed conversion lift (+33.5%) is far above the true +10%,
which is what a lucky small-sample win looks like.

```bash
ab-stats analyze --config examples/experiment.toml --out out/example
ab-stats analyze --config examples/experiment-sessions.toml --out out/example-sessions   # same numbers, session rows
```

Other `generate` scenarios: `null`, `srm` (5% of treatment lost to a logging bug), `novelty`, `guardrail-fail`,
`three-arm`. `--grain session` writes one row per session.

## Input

One row per unit (user) or per session. Rows are rolled up to one row per unit: binary metrics take the max, other
metrics the sum (override with `agg = "mean" | "min" | "first"`), covariates the first value, exposure time the
earliest. A unit seen in more than one variant is dropped and counted; rows with a variant label not in the config are
dropped and counted. Exposure time can be ISO 8601 (`2026-03-02T14:05:00`, `Z` or offset allowed) or epoch seconds.

```toml
[experiment]
name = "Checkout redesign"
data = "sample-users.csv"      # relative to this file; or pass the data path on the command line
unit = "user_id"
variant = "variant"
exposure = "exposure_time"     # optional; needed for the drift check
control = "control"
alpha = 0.05
power = 0.8
srm_alpha = 0.001
cuped = true
seed = 7                       # Monte Carlo seed (Bayesian draws, peeking panel)

[variants]                     # expected split; shares are normalized
control = 0.5
treatment = 0.5

[planning]
baseline = 0.10                # optional; observed control value otherwise
mde = 0.10
mde_type = "relative"          # or "absolute"
daily_traffic = 214

[sequential]
looks = 1                      # > 1 turns on boundaries; analyze --look k for interim looks
method = "obf"                 # or "bonferroni"

[[metrics]]
name = "conversion"
kind = "binary"                # binary | mean | ratio
column = "converted"
role = "primary"               # primary | secondary | guardrail
covariate = "pre_orders"       # optional, enables CUPED

[[metrics]]
name = "click_through_rate"
kind = "ratio"
numerator = "clicks"
denominator = "pageviews"

[[metrics]]
name = "page_load_ms"
kind = "mean"
column = "page_load_ms"
role = "guardrail"
higher_is_better = false
max_degradation = 0.03         # 3% worse is the most you accept
```

## Formulas

Notation: control arm c, treatment arm t, n units per arm, z_a = z_{1 - alpha/2}, z_b = z_{power}.

**Sample size, proportions** (pooled variance under H0, no continuity correction, allocation ratio r = n_t / n_c):

    n_c = [ z_a * sqrt(pbar (1 - pbar) (1 + 1/r)) + z_b * sqrt(p_c q_c + p_t q_t / r) ]^2 / (p_t - p_c)^2
    pbar = (p_c + r p_t) / (1 + r)

**Sample size, means**: `n_c = (z_a + z_b)^2 sigma^2 (1 + 1/r) / delta^2`. MDE for a given n inverts these (closed form
for means, bisection for proportions). Runtime = ceil(total units / (daily traffic x traffic fraction)). With k
treatments, planning uses alpha / k (conservative for Holm).

**SRM**: `chi2 = sum (observed - expected)^2 / expected`, df = arms - 1, p from the chi-square survival function.

**Two-proportion z**: `z = (p_t - p_c) / sqrt(pbar (1 - pbar) (1/n_c + 1/n_t))` for the test; the CI uses the unpooled
SE `sqrt(p_c q_c / n_c + p_t q_t / n_t)`.

**Welch t**: `t = (m_t - m_c) / sqrt(s_c^2/n_c + s_t^2/n_t)`, Welch-Satterthwaite df, CI with the t quantile.

**Relative lift (delta method)**: `r = m_t / m_c - 1`, `Var(r) ~= V_t / m_c^2 + m_t^2 V_c / m_c^4`, where V is the
variance of each arm mean.

**Ratio metrics** (per-unit sums, so units are the independent draws): `R = ybar / xbar`,
`Var(R) ~= (s_y^2 - 2 R s_xy + R^2 s_x^2) / (n xbar^2)`; the difference of two ratios gets a z test.

**CUPED**: `y_adj = y - theta (x - xbar)`, `theta = cov(y, x) / var(x)` over all units (pooled across arms). Welch on
`y_adj`. Variance cut reported = `1 - SE_adj^2 / SE_raw^2`; it should be close to `corr(y, x)^2`.

**Bayesian, conversion**: Beta(1, 1) prior, posterior Beta(1 + x, 1 + n - x) per arm, 40,000 seeded draws by default.
P(better) = share of draws where the treatment beats control in the metric's good direction; expected loss of shipping =
`E[max(control - treatment, 0)]` (direction-aware). **Means and ratios**: normal approximation with a flat prior,
`P(better) = Phi(d / s)`, expected loss of shipping `= s phi(d / s) - d Phi(-d / s)`.

**Holm**: sort p ascending; `p_adj(i) = max_{j <= i} min(1, (m - j + 1) p(j))`.

**Guardrails (non-inferiority)**: orient each change so positive = worse. Pass if the upper end of the 95% CI of the
worsening is below the allowed relative margin; fail if the lower end is above it; inconclusive otherwise. This is a
one-sided test at alpha / 2.

**Effect drift**: split units at the median exposure time; `z = (d_early - d_late) / sqrt(se_early^2 + se_late^2)`;
flag at p < 0.05 (configurable as `novelty_alpha`). It is a caveat, not a verdict change.

**Sequential boundaries** (stated plainly, since there are two conventions):
- `obf`: Lan-DeMets O'Brien-Fleming-type spending in its original two-sided form,
  `alpha(t) = 2 - 2 Phi(z_{1 - alpha/2} / sqrt(t))`. The spending function is exact; turning spent alpha into z
  boundaries is done by **seeded Monte Carlo** over 200,000 simulated null Brownian paths instead of numerical
  integration. The first boundary is exact; later ones carry Monte Carlo error of roughly 0.01 in z. For 5 looks at
  alpha 0.05 this gives about 4.38, 3.11, 2.55, 2.25, 2.06. (Software that spends one-sided alpha 0.025 per side, such
  as some group-sequential packages, gets a different, larger first boundary.)
- `bonferroni`: `z_{1 - alpha / (2K)}` at every look. Valid and simple, but conservative.

**Verdict**: SRM failure blocks. Otherwise: **ship** when the primary metric wins (Holm-adjusted p <= alpha, or crosses
the sequential boundary) and every guardrail passes; **don't ship** when a guardrail fails, the treatment loses, or the CI
rules out the planned MDE (a well-measured null); **inconclusive** otherwise. Bayesian/frequentist disagreement, drift,
an undersized sample and data problems become caveats.

## Evaluation

`ab-stats eval --seeds 1 2 3 --reps 300` generates 300 synthetic experiments per scenario per seed (900 per scenario,
29,502 users each: the planner's size for +10% on a 10% baseline at 80% power) and runs the full `analyze` path on each.
The true effects are known exactly (conversion rates come from Gauss-Hermite quadrature of the generator's model, not
from a big sample). Full tables, per-seed numbers and SEs: [docs/eval.md](docs/eval.md). Runtime: 320 s.

**Honest caveat: one author wrote both the generator and the tool.** These numbers show the statistics behave as
designed on data that follows the generator's assumptions (independent users, Poisson orders, lognormal baskets, no
interference). They are not evidence about any real product's data.

False positives on null data (alpha 0.05, target 0.05; SE about 0.007):

| Check | Rate |
|---|---:|
| Conversion, CUPED | 0.050 |
| Conversion, raw two-proportion z | 0.048 |
| Revenue per user (skewed), CUPED Welch | 0.061 |
| Minutes engaged, CUPED Welch | 0.047 |
| Click-through rate, delta method | 0.058 |
| Bayesian P(better) > 0.95 | 0.043 |
| Verdict = ship | 0.020 |
| Three arms, any primary win, no correction | 0.096 |
| Three arms, any primary win, Holm | 0.050 |

Power on known effects:

| Check | Empirical power | Planned |
|---|---:|---:|
| Conversion +10%, raw z | 0.801 | 0.80 |
| Conversion +10%, CUPED (weak covariate) | 0.809 | - |
| Minutes +3%, raw Welch | 0.613 | - |
| Minutes +3%, CUPED Welch | 0.829 | - |
| CTR +3%, delta method | 0.597 | - |
| Verdict = ship with a real +10% win | 0.728 | - |

The ship rate (0.728) is below the primary power (0.80) because the unsubscribe guardrail (2% base rate, allowed +30%)
cannot always be proven safe at this size, which turns some wins into "inconclusive".

95% CI coverage of the true effect (900 runs each; 18 metric x scenario cells): absolute-difference coverage ranged
from 0.927 to 0.961, median about 0.951. The lowest cells are the rare-event unsubscribe rate in the effect scenario
(0.927) and the CTR ratio in two of three scenarios (0.936, 0.942): Wald and delta-method intervals run slightly
narrow there. Relative-lift
(delta method) coverage: conversion 0.957, CTR 0.934.

CUPED variance reduction achieved vs theory (corr(y, x)^2 on a separate 400,000-user sample):

| Metric | Achieved | Theory |
|---|---:|---:|
| Conversion (pre-period orders) | 0.020 | 0.020 |
| Revenue per user (pre-period revenue) | 0.036 | 0.034 |
| Minutes engaged (pre-period minutes) | 0.429 | 0.422 |

CUPED is only as good as the covariate: on sparse conversion data it buys 2%, on a continuous engagement metric 43%.

SRM, drift and guardrails:

| Check | Rate |
|---|---:|
| SRM flagged on clean data (threshold 0.001) | 0.000 |
| SRM flagged, 1% of treatment lost | 0.006 |
| SRM flagged, 5% of treatment lost | 0.868 |
| Raw primary "win" when 5% of treatment (non-converters) is lost and SRM is ignored | 0.314 |
| Verdict = ship, 5% lost (SRM gate on) | 0.034 |
| Drift flagged, novelty scenario | 0.924 |
| Drift flagged, stable effect / null (target 0.05) | 0.062 / 0.053 |
| Verdict = ship on a novelty-only effect | 0.906 |
| page_load_ms guardrail fails when truly +8% (allowed 3%) | 1.000 |
| Verdict = don't ship despite the primary win | 0.857 |

Peeking, A/A and +10% effect, 12,000 simulations per row:

| Looks | Naive FPR | OBF FPR | Bonferroni FPR | Naive power | OBF power | Bonferroni power |
|---:|---:|---:|---:|---:|---:|---:|
| 1 | 0.048 | 0.048 | 0.048 | 0.798 | 0.798 | 0.798 |
| 5 | 0.141 | 0.050 | 0.033 | 0.855 | 0.788 | 0.647 |
| 10 | 0.195 | 0.050 | 0.023 | 0.868 | 0.779 | 0.583 |

What the numbers say plainly:
- False positives sit at alpha, Holm brings three-arm family-wise error from 0.096 back to 0.050, and the planned 80%
  power is hit (0.801).
- A 1% sample loss is invisible to the SRM test at this size (0.6% detection) and also barely biases the result. A 5%
  loss of non-converters makes the raw test "find" a win 31% of the time; the SRM gate catches 87% of those runs.
- **The novelty check flags 92% of novelty runs, but the verdict is still "ship" 91% of the time** with a caveat. The
  tool estimates the effect inside the test window correctly (0.151 estimated vs 0.149 true) while the long-run effect is
  0. Drift is a caveat by design, not a blocker; read the caveats.

## Limits

- Units are assumed independent. No cluster randomization, network effects or marketplace interference.
- Fixed-horizon tests unless `[sequential] looks > 1`; sequential boundaries assume equally spaced looks and equal
  information per look, and come from Monte Carlo (about 0.01 error in z), not exact numerical integration.
- The two-proportion and delta-method intervals are Wald-type; coverage drops a little for rare events (2% base rate:
  0.927) and would drop more for smaller samples or rarer events.
- Welch on heavy-tailed revenue is fine at tens of thousands of users per arm (null FPR 0.061 here); at small n it can
  be off. No trimming or winsorizing is built in.
- CUPED supports one covariate per metric and binary/mean metrics only (not ratios). Theta is pooled across arms.
- Bayesian reads use flat or Beta(1, 1) priors and a normal approximation for means; they are informational and do not
  change the verdict.
- The drift check compares exposure cohorts in calendar time. It cannot separate novelty from a mid-test change or a
  seasonal shift, and it does not model per-user time since exposure.
- Planning covers binary and mean metrics, not ratios.
- Guardrails are not multiplicity-corrected; with many guardrails, one may fail or look safe by chance.
- Everything runs in memory with the standard-library CSV reader. Tens of millions of rows will be slow and need a lot
  of RAM; aggregate to one row per unit first.

## Development

```bash
pip install -e ".[dev,xlsx]"
ruff check .
pytest -q          # 77 tests; the scipy comparisons are skipped if scipy is not installed
```

CI runs ruff and pytest on Ubuntu and Windows with Python 3.11 and 3.14.

## Related projects

- [cohort-lab](https://github.com/chasebuilds/cohort-lab): cohort retention analysis
- [survey-stats](https://github.com/chasebuilds/survey-stats): survey cleaning and weighted crosstabs
- [churn-lab](https://github.com/chasebuilds/churn-lab): churn scoring with from-scratch models, calibration and leakage checks
- [price-elastic](https://github.com/chasebuilds/price-elastic): price elasticity, promo lift and markdown planning

## License

MIT, see [LICENSE](LICENSE).
