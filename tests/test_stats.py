import math

import numpy as np
import pytest

from ab_stats import bayes, planning, stats
from ab_stats.multiple import holm


def test_two_proportion_hand_calc():
    c = stats.two_proportion(100, 1000, 130, 1000)
    pool = 230 / 2000
    z = 0.03 / math.sqrt(pool * (1 - pool) * 2 / 1000)
    assert c.stat == pytest.approx(z)
    se = math.sqrt(0.1 * 0.9 / 1000 + 0.13 * 0.87 / 1000)
    assert c.ci_low == pytest.approx(0.03 - 1.959964 * se, abs=1e-6)
    assert c.rel == pytest.approx(0.3)


def test_welch_matches_scipy():
    sp = pytest.importorskip("scipy.stats")
    rng = np.random.default_rng(3)
    a, b = rng.lognormal(0, 1, 400), rng.lognormal(0.1, 1.2, 250)
    c = stats.welch(a, b)
    ref = sp.ttest_ind(b, a, equal_var=False)
    assert c.stat == pytest.approx(ref.statistic, rel=1e-10)
    assert c.p_value == pytest.approx(ref.pvalue, rel=1e-8)


def test_two_proportion_matches_statistics_reference():
    sp = pytest.importorskip("scipy.stats")
    c = stats.two_proportion(480, 5000, 545, 5000)
    # Pooled z test equals the chi-square test of independence without continuity correction.
    chi2, p, _, _ = sp.chi2_contingency([[480, 4520], [545, 4455]], correction=False)
    assert c.stat**2 == pytest.approx(chi2, rel=1e-10)
    assert c.p_value == pytest.approx(p, rel=1e-8)


def test_relative_ci_delta_method_covers_in_simulation():
    rng = np.random.default_rng(11)
    hits = 0
    for _ in range(400):
        a = rng.binomial(1, 0.1, 4000)
        b = rng.binomial(1, 0.12, 4000)
        c = stats.two_proportion(a.sum(), 4000, b.sum(), 4000)
        hits += c.rel_low <= 0.2 <= c.rel_high
    assert 0.92 <= hits / 400 <= 0.98


def test_ratio_delta_method_variance_matches_bootstrap():
    rng = np.random.default_rng(5)
    den = 1 + rng.poisson(4, 3000)
    num = rng.binomial(den, 0.08)
    r, var = stats.ratio_stats(num.astype(float), den.astype(float))
    boots = []
    for _ in range(600):
        i = rng.integers(0, 3000, 3000)
        boots.append(num[i].sum() / den[i].sum())
    assert r == pytest.approx(num.sum() / den.sum())
    assert math.sqrt(var) == pytest.approx(np.std(boots), rel=0.12)


def test_cuped_reduces_variance_by_corr_squared():
    rng = np.random.default_rng(2)
    n = 40000
    x = rng.normal(0, 1, n)
    y = 0.7 * x + rng.normal(0, math.sqrt(1 - 0.49), n)
    g = rng.random(n) < 0.5
    adj, info = stats.cuped_adjust(y, x, [g, ~g])
    assert info.variance_reduction == pytest.approx(0.49, abs=0.02)
    assert info.theta == pytest.approx(0.7, abs=0.02)
    assert adj.mean() == pytest.approx(y.mean())


def test_holm():
    assert holm([0.01, 0.04, 0.03, 0.005]) == pytest.approx([0.03, 0.06, 0.06, 0.02])
    assert holm([]) == []
    assert holm([0.5, 0.9]) == pytest.approx([1.0, 1.0])


def test_holm_matches_statsmodels_style_reference():
    # Hand-computed: sorted 0.001, 0.01, 0.02, 0.2 -> 0.004, 0.03, 0.04, 0.2
    assert holm([0.2, 0.01, 0.001, 0.02]) == pytest.approx([0.2, 0.03, 0.004, 0.04])


def test_sample_size_proportions_reference():
    # Fleiss formula without continuity correction; common calculators give 14,751 per arm for 10% -> 11%.
    assert math.ceil(planning.n_proportions(0.10, 0.11)) == 14751
    p = planning.plan("binary", 0.10, 0.10, daily_traffic=5000)
    assert p.n_control == 14751 and p.n_total == 29502 and p.days == 6 and p.weeks == 1


def test_sample_size_means_and_mde_roundtrip():
    n = planning.n_means(0.5, 10, 0.05, 0.8)
    assert n == pytest.approx(2 * (1.959964 + 0.841621) ** 2 * 100 / 0.25, rel=1e-5)
    assert planning.mde_means(10, n) == pytest.approx(0.5, rel=1e-9)
    mde = planning.mde_proportions(0.1, 14751)
    assert mde == pytest.approx(0.01, rel=2e-3)
    assert planning.power_proportions(0.1, 0.11, 14751) == pytest.approx(0.8, abs=0.002)


def test_unequal_split_needs_more_total():
    even = planning.plan("binary", 0.1, 0.1, split=(0.5, 0.5))
    skew = planning.plan("binary", 0.1, 0.1, split=(0.8, 0.2))
    assert skew.n_total > even.n_total
    assert skew.n_treatment < skew.n_control


def test_beta_binomial_prob_and_loss():
    r = bayes.beta_binomial(100, 1000, 150, 1000, draws=50000, seed=1)
    assert r.prob_better > 0.99
    assert r.expected_loss_ship < 1e-4
    same = bayes.beta_binomial(100, 1000, 100, 1000, draws=50000, seed=1)
    assert same.prob_better == pytest.approx(0.5, abs=0.01)
    worse = bayes.beta_binomial(100, 1000, 150, 1000, higher_is_better=False, draws=20000, seed=1)
    assert worse.prob_better < 0.01


def test_normal_approx_closed_form_loss_matches_monte_carlo():
    r = bayes.normal_approx(10.0, 0.04, 10.1, 0.05)
    rng = np.random.default_rng(0)
    d = rng.normal(0.1, math.sqrt(0.09), 400000)
    assert r.prob_better == pytest.approx((d > 0).mean(), abs=0.003)
    assert r.expected_loss_ship == pytest.approx(np.maximum(-d, 0).mean(), rel=0.02)
    assert r.expected_loss_keep == pytest.approx(np.maximum(d, 0).mean(), rel=0.02)
