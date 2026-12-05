import itertools
import math

import pytest

from ab_stats import dist

stats = pytest.importorskip("scipy.stats")


@pytest.mark.parametrize("x", [-38.0, -8.0, -3.1, -1.0, 0.0, 0.4, 1.959964, 5.0, 9.0])
def test_norm_cdf_matches_scipy(x):
    assert dist.norm_cdf(x) == pytest.approx(stats.norm.cdf(x), rel=1e-13, abs=1e-300)
    assert dist.norm_sf(x) == pytest.approx(stats.norm.sf(x), rel=1e-13, abs=1e-300)


@pytest.mark.parametrize("p", [1e-300, 1e-15, 1e-8, 1e-3, 0.02425, 0.025, 0.3, 0.5, 0.8, 0.975, 0.999, 1 - 1e-12])
def test_norm_ppf_matches_scipy(p):
    assert dist.norm_ppf(p) == pytest.approx(stats.norm.ppf(p), rel=1e-12, abs=1e-14)


def test_t_cdf_matches_scipy():
    worst = 0.0
    for t, df in itertools.product([-40, -6, -2.5, -0.3, 0, 0.7, 1.96, 3, 12], [1, 2.5, 4, 17.3, 120, 3e4, 2e6]):
        worst = max(worst, abs(dist.t_cdf(t, df) - stats.t.cdf(t, df)))
    assert worst < 1e-9


def test_t_ppf_matches_scipy():
    for p, df in itertools.product([0.0005, 0.025, 0.2, 0.5, 0.9, 0.975], [1, 3, 9.5, 60, 25000]):
        assert dist.t_ppf(p, df) == pytest.approx(stats.t.ppf(p, df), rel=1e-9, abs=1e-10)


def test_chi2_sf_matches_scipy():
    for x, k in itertools.product([1e-4, 0.5, 2, 3.84, 10, 60, 300], [1, 2, 3, 6, 40]):
        assert dist.chi2_sf(x, k) == pytest.approx(stats.chi2.sf(x, k), rel=1e-10, abs=1e-300)


def test_betainc_matches_scipy():
    special = pytest.importorskip("scipy.special")
    for a, b, x in [(0.5, 0.5, 0.3), (2, 5, 0.1), (30, 0.5, 0.97), (1000, 0.5, 0.999)]:
        assert dist.betainc(a, b, x) == pytest.approx(special.betainc(a, b, x), rel=1e-10)


def test_edges():
    assert dist.norm_ppf(0.0) == -math.inf
    assert dist.norm_ppf(1.0) == math.inf
    with pytest.raises(ValueError):
        dist.norm_ppf(1.5)
    assert dist.chi2_sf(0, 3) == 1.0
