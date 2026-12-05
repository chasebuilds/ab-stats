# Evaluation results

Produced by `ab-stats eval --seeds 1 2 3 --reps 300` (320 s on a Ryzen 5 7600X). All data synthetic; the same author wrote the generator and the tool.

Seeds 1, 2, 3; 300 replicates per scenario per seed (900 per scenario). Each replicate: 29,502 units, the planner's total for a +10% relative lift on a 10% baseline (alpha 0.05, power 0.80, 14,751 per arm). SE = binomial standard error of the pooled rate (a 1.96 SE band is the expected noise).

### False positives on null data (alpha = 0.05)

| Check | Pooled | SE | Per seed | Target |
|---|---:|---:|---|---|
| Conversion, CUPED z/t test | 0.050 | 0.007 | 0.047 / 0.053 / 0.050 | 0.05 |
| Conversion, raw two-proportion z | 0.048 | 0.007 | 0.050 / 0.043 / 0.050 | 0.05 |
| Revenue per user, CUPED Welch | 0.061 | 0.008 | 0.067 / 0.067 / 0.050 | 0.05 |
| Minutes engaged, CUPED Welch | 0.047 | 0.007 | 0.060 / 0.030 / 0.050 | 0.05 |
| Click-through rate, delta method | 0.058 | 0.008 | 0.053 / 0.077 / 0.043 | 0.05 |
| Verdict = ship on a null | 0.020 | 0.005 | 0.017 / 0.020 / 0.023 | <= 0.05 |
| Bayesian P(better) > 0.95 on a null | 0.043 | 0.007 | 0.030 / 0.047 / 0.053 | 0.05 |
| Three arms, any primary win, no correction | 0.096 | 0.010 | 0.103 / 0.087 / 0.097 | about 0.10 |
| Three arms, any primary win, Holm | 0.050 | 0.007 | 0.063 / 0.033 / 0.053 | <= 0.05 |

### Power on known effects

| Check | Pooled | SE | Per seed | Target |
|---|---:|---:|---|---|
| Conversion +10%, raw z test | 0.801 | 0.013 | 0.810 / 0.810 / 0.783 | 0.80 (planned) |
| Conversion +10%, CUPED | 0.809 | 0.013 | 0.817 / 0.823 / 0.787 | >= 0.80 |
| Minutes +3%, raw Welch | 0.613 | 0.016 | 0.593 / 0.630 / 0.617 | - |
| Minutes +3%, CUPED Welch | 0.829 | 0.013 | 0.813 / 0.840 / 0.833 | higher than raw |
| CTR +3%, delta method | 0.597 | 0.016 | 0.630 / 0.573 / 0.587 | - |
| Verdict = ship with a real +10% win | 0.728 | 0.015 | 0.753 / 0.750 / 0.680 | - |

### 95% CI coverage of the true effect

| Check | Pooled | SE | Per seed | Target |
|---|---:|---:|---|---|
| conversion, null, absolute CI | 0.950 | 0.007 | 0.953 / 0.947 / 0.950 | 0.95 |
| revenue_per_user, null, absolute CI | 0.939 | 0.008 | 0.933 / 0.933 / 0.950 | 0.95 |
| minutes_engaged, null, absolute CI | 0.953 | 0.007 | 0.940 / 0.970 / 0.950 | 0.95 |
| click_through_rate, null, absolute CI | 0.942 | 0.008 | 0.947 / 0.923 / 0.957 | 0.95 |
| page_load_ms, null, absolute CI | 0.954 | 0.007 | 0.970 / 0.953 / 0.940 | 0.95 |
| unsubscribe_rate, null, absolute CI | 0.941 | 0.008 | 0.940 / 0.933 / 0.950 | 0.95 |
| conversion, effect, absolute CI | 0.957 | 0.007 | 0.957 / 0.957 / 0.957 | 0.95 |
| revenue_per_user, effect, absolute CI | 0.956 | 0.007 | 0.960 / 0.957 / 0.950 | 0.95 |
| minutes_engaged, effect, absolute CI | 0.951 | 0.007 | 0.960 / 0.957 / 0.937 | 0.95 |
| click_through_rate, effect, absolute CI | 0.936 | 0.008 | 0.943 / 0.933 / 0.930 | 0.95 |
| page_load_ms, effect, absolute CI | 0.951 | 0.007 | 0.940 / 0.960 / 0.953 | 0.95 |
| unsubscribe_rate, effect, absolute CI | 0.927 | 0.009 | 0.933 / 0.917 / 0.930 | 0.95 |
| conversion, novelty, absolute CI | 0.953 | 0.007 | 0.943 / 0.973 / 0.943 | 0.95 |
| revenue_per_user, novelty, absolute CI | 0.961 | 0.006 | 0.943 / 0.967 / 0.973 | 0.95 |
| minutes_engaged, novelty, absolute CI | 0.959 | 0.007 | 0.953 / 0.957 / 0.967 | 0.95 |
| click_through_rate, novelty, absolute CI | 0.950 | 0.007 | 0.957 / 0.950 / 0.943 | 0.95 |
| page_load_ms, novelty, absolute CI | 0.959 | 0.007 | 0.957 / 0.960 / 0.960 | 0.95 |
| unsubscribe_rate, novelty, absolute CI | 0.936 | 0.008 | 0.913 / 0.950 / 0.943 | 0.95 |
| conversion, effect, relative CI (delta) | 0.957 | 0.007 | 0.957 / 0.960 / 0.953 | 0.95 |
| click_through_rate, effect, relative CI (delta) | 0.934 | 0.008 | 0.943 / 0.937 / 0.923 | 0.95 |

### CUPED variance reduction (null scenario)

| Metric | Achieved (pooled) | Per seed | Theory: corr(y, x)^2 on 400k units |
|---|---:|---|---:|
| conversion | 0.020 | 0.020 / 0.020 / 0.020 | 0.020 |
| revenue_per_user | 0.036 | 0.036 / 0.036 / 0.036 | 0.034 |
| minutes_engaged | 0.429 | 0.429 / 0.428 / 0.429 | 0.422 |

### Sample ratio mismatch

| Check | Pooled | SE | Per seed | Target |
|---|---:|---:|---|---|
| SRM flagged, clean null data | 0.000 | 0.000 | 0.000 / 0.000 / 0.000 | 0.001 |
| SRM flagged, 1% of treatment lost | 0.006 | 0.002 | 0.007 / 0.003 / 0.007 | - |
| SRM flagged, 5% of treatment lost | 0.868 | 0.011 | 0.873 / 0.847 / 0.883 | - |
| Raw primary 'win' if SRM ignored, 1% lost | 0.058 | 0.008 | 0.047 / 0.077 / 0.050 | - |
| Raw primary 'win' if SRM ignored, 5% lost | 0.314 | 0.015 | 0.280 / 0.327 / 0.337 | - |
| Verdict = ship, 1% lost | 0.042 | 0.007 | 0.033 / 0.050 / 0.043 | - |
| Verdict = ship, 5% lost | 0.034 | 0.006 | 0.030 / 0.040 / 0.033 | - |

### Novelty / effect drift

| Check | Pooled | SE | Per seed | Target |
|---|---:|---:|---|---|
| Drift flagged, novelty scenario | 0.924 | 0.009 | 0.927 / 0.923 / 0.923 | - |
| Drift flagged, stable +10% effect | 0.062 | 0.008 | 0.073 / 0.067 / 0.047 | 0.05 |
| Drift flagged, null | 0.053 | 0.007 | 0.040 / 0.050 / 0.070 | 0.05 |
| Verdict = ship on a novelty-only effect | 0.906 | 0.010 | 0.900 / 0.913 / 0.903 | - |

Mean estimated conversion lift in the novelty scenario: 0.151; true lift averaged over the exposure window: 0.149; true long-run lift: 0.000.

### Guardrails

| Check | Pooled | SE | Per seed | Target |
|---|---:|---:|---|---|
| page_load_ms fails (true +8%, allowed 3%) | 1.000 | 0.000 | 1.000 / 1.000 / 1.000 | high |
| Verdict = don't ship despite the primary win | 0.857 | 0.012 | 0.880 / 0.837 / 0.853 | - |
| page_load_ms passes on null | 1.000 | 0.000 | 1.000 / 1.000 / 1.000 | high |
| unsubscribe_rate passes on null (allowed 30%) | 0.922 | 0.009 | 0.920 / 0.920 / 0.927 | - |

### Peeking (A/A and +10% effect, binary, Binomial batches)

| Looks | Naive FPR | OBF FPR | Bonferroni FPR | Naive power | OBF power | Bonferroni power | Sims |
|---:|---:|---:|---:|---:|---:|---:|---:|
| 1 | 0.048 | 0.048 | 0.048 | 0.798 | 0.798 | 0.798 | 12,000 |
| 5 | 0.141 | 0.050 | 0.033 | 0.855 | 0.788 | 0.647 | 12,000 |
| 10 | 0.195 | 0.050 | 0.023 | 0.868 | 0.779 | 0.583 | 12,000 |
