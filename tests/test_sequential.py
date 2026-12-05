import numpy as np
import pytest

from ab_stats import sequential
from ab_stats.dist import norm_ppf


def test_single_look_is_fixed_horizon():
    assert sequential.boundaries(1) == [pytest.approx(1.959964, abs=1e-6)]


def test_obf_first_boundary_is_exact_and_decreasing():
    b = sequential.boundaries(5, 0.05, "obf")
    spent = sequential.obf_spending(0.2, 0.05)
    assert b[0] == pytest.approx(norm_ppf(1 - spent / 2))
    assert all(x > y for x, y in zip(b, b[1:], strict=False))
    assert 1.96 < b[-1] < 2.15


def test_obf_boundaries_hold_alpha_on_fresh_paths():
    K = 5
    b = np.array(sequential.boundaries(K, 0.05, "obf", seed=1))
    rng = np.random.default_rng(99)
    paths = 200000
    t = np.arange(1, K + 1) / K
    z = np.abs(np.cumsum(rng.standard_normal((paths, K)) * np.sqrt(1 / K), axis=1) / np.sqrt(t))
    rate = (z >= b).any(axis=1).mean()
    assert rate == pytest.approx(0.05, abs=0.003)


def test_bonferroni_boundaries():
    b = sequential.boundaries(4, 0.05, "bonferroni")
    assert b == [pytest.approx(norm_ppf(1 - 0.05 / 8))] * 4


def test_peeking_inflates_naive_and_spending_controls_it():
    rows = sequential.simulate_peeking([1, 10], n_per_arm=5000, baseline=0.1, sims=4000, seed=3)
    one, ten = rows
    assert one.naive_fpr == pytest.approx(0.05, abs=0.015)
    assert ten.naive_fpr > 0.12
    assert ten.obf_fpr == pytest.approx(0.05, abs=0.015)
    assert ten.bonferroni_fpr < 0.05


def test_bad_method():
    with pytest.raises(ValueError):
        sequential.boundaries(3, method="pocock")
