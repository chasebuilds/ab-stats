"""Frequentist comparisons of one treatment arm against control.

Every function returns a Comparison with the absolute difference (treatment
minus control), the relative lift (treatment / control - 1), confidence
intervals for both and a two-sided p-value.

Relative lift CI (delta method, arms independent):
    r = m_t / m_c - 1
    Var(r) ~= V_t / m_c^2 + m_t^2 * V_c / m_c^4
where V_t, V_c are the variances of the arm means.

Ratio metrics (sum of numerators / sum of denominators per arm, units are the
independent draws), delta method:
    R = ybar / xbar
    Var(R) ~= (s_y^2 - 2 R s_xy + R^2 s_x^2) / (n * xbar^2)
"""

from __future__ import annotations

import math
from dataclasses import asdict, dataclass

import numpy as np

from .dist import norm_ppf, norm_sf, t_ppf, t_sf


@dataclass
class Comparison:
    test: str
    n_control: int
    n_treatment: int
    control: float
    treatment: float
    diff: float
    se: float
    ci_low: float
    ci_high: float
    rel: float
    rel_se: float
    rel_low: float
    rel_high: float
    stat: float
    p_value: float
    df: float | None = None
    var_control: float = math.nan  # variance of the control-arm mean
    var_treatment: float = math.nan

    def to_dict(self) -> dict:
        return asdict(self)


def _rel(m_c: float, m_t: float, v_c: float, v_t: float, crit: float) -> tuple[float, float, float, float]:
    if m_c == 0:
        return math.nan, math.nan, math.nan, math.nan
    r = m_t / m_c - 1.0
    se = math.sqrt(max(v_t / m_c**2 + m_t**2 * v_c / m_c**4, 0.0))
    return r, se, r - crit * se, r + crit * se


def two_proportion(x_c: float, n_c: int, x_t: float, n_t: int, alpha: float = 0.05) -> Comparison:
    """Two-proportion z test (pooled SE for the test, unpooled SE for the CI)."""
    if n_c < 1 or n_t < 1:
        raise ValueError("each arm needs at least one unit")
    p_c, p_t = x_c / n_c, x_t / n_t
    pool = (x_c + x_t) / (n_c + n_t)
    se0 = math.sqrt(pool * (1 - pool) * (1 / n_c + 1 / n_t))
    v_c, v_t = p_c * (1 - p_c) / n_c, p_t * (1 - p_t) / n_t
    se = math.sqrt(v_c + v_t)
    diff = p_t - p_c
    z = diff / se0 if se0 > 0 else 0.0
    crit = norm_ppf(1 - alpha / 2)
    r, rse, rlo, rhi = _rel(p_c, p_t, v_c, v_t, crit)
    return Comparison("two-proportion z", n_c, n_t, p_c, p_t, diff, se, diff - crit * se, diff + crit * se,
                      r, rse, rlo, rhi, z, 2 * norm_sf(abs(z)), None, v_c, v_t)


def welch_from_stats(m_c: float, s2_c: float, n_c: int, m_t: float, s2_t: float, n_t: int,
                     alpha: float = 0.05, test: str = "Welch t") -> Comparison:
    if n_c < 2 or n_t < 2:
        raise ValueError("Welch t test needs at least two units per arm")
    v_c, v_t = s2_c / n_c, s2_t / n_t
    se = math.sqrt(v_c + v_t)
    diff = m_t - m_c
    if se == 0:
        df, t, p = float(n_c + n_t - 2), 0.0, 1.0
    else:
        df = (v_c + v_t) ** 2 / (v_c**2 / (n_c - 1) + v_t**2 / (n_t - 1))
        t = diff / se
        p = 2 * t_sf(abs(t), df)
    crit = t_ppf(1 - alpha / 2, df)
    r, rse, rlo, rhi = _rel(m_c, m_t, v_c, v_t, crit)
    return Comparison(test, n_c, n_t, m_c, m_t, diff, se, diff - crit * se, diff + crit * se,
                      r, rse, rlo, rhi, t, min(1.0, p), df, v_c, v_t)


def welch(y_c: np.ndarray, y_t: np.ndarray, alpha: float = 0.05, test: str = "Welch t") -> Comparison:
    y_c, y_t = np.asarray(y_c, float), np.asarray(y_t, float)
    return welch_from_stats(float(y_c.mean()), float(y_c.var(ddof=1)), len(y_c),
                            float(y_t.mean()), float(y_t.var(ddof=1)), len(y_t), alpha, test)


def ratio_stats(num: np.ndarray, den: np.ndarray) -> tuple[float, float]:
    """Ratio of sums and the delta-method variance of that ratio."""
    n = len(num)
    xbar = float(den.mean())
    if n < 2 or xbar == 0:
        raise ValueError("ratio metric needs at least two units and a non-zero denominator")
    r = float(num.mean()) / xbar
    c = np.cov(num, den, ddof=1)
    var = (c[0, 0] - 2 * r * c[0, 1] + r * r * c[1, 1]) / (n * xbar * xbar)
    return r, max(float(var), 0.0)


def ratio_test(num_c, den_c, num_t, den_t, alpha: float = 0.05) -> Comparison:
    num_c, den_c, num_t, den_t = (np.asarray(a, float) for a in (num_c, den_c, num_t, den_t))
    r_c, v_c = ratio_stats(num_c, den_c)
    r_t, v_t = ratio_stats(num_t, den_t)
    se = math.sqrt(v_c + v_t)
    diff = r_t - r_c
    z = diff / se if se > 0 else 0.0
    crit = norm_ppf(1 - alpha / 2)
    r, rse, rlo, rhi = _rel(r_c, r_t, v_c, v_t, crit)
    return Comparison("delta-method z (ratio)", len(num_c), len(num_t), r_c, r_t, diff, se,
                      diff - crit * se, diff + crit * se, r, rse, rlo, rhi, z, 2 * norm_sf(abs(z)), None, v_c, v_t)


@dataclass
class Cuped:
    theta: float
    variance_reduction: float  # 1 - Var(adjusted estimate) / Var(raw estimate)
    corr: float


def cuped_adjust(y: np.ndarray, x: np.ndarray, groups: list[np.ndarray]) -> tuple[np.ndarray, Cuped]:
    """CUPED: y_adj = y - theta * (x - mean(x)), theta = cov(y, x) / var(x) over all units.

    theta is pooled across arms. The pre-period covariate cannot be moved by the
    treatment, so the adjustment keeps the estimate unbiased while removing the
    part of the variance that the covariate explains.
    """
    y, x = np.asarray(y, float), np.asarray(x, float)
    vx = float(x.var(ddof=1))
    if vx == 0 or len(y) < 3:
        return y.copy(), Cuped(0.0, 0.0, 0.0)
    cov = float(np.cov(y, x, ddof=1)[0, 1])
    theta = cov / vx
    adj = y - theta * (x - x.mean())
    raw_v = sum(float(y[g].var(ddof=1)) / g.sum() for g in groups if g.sum() > 1)
    adj_v = sum(float(adj[g].var(ddof=1)) / g.sum() for g in groups if g.sum() > 1)
    vy = float(y.var(ddof=1))
    corr = cov / math.sqrt(vx * vy) if vy > 0 else 0.0
    vr = 1.0 - adj_v / raw_v if raw_v > 0 else 0.0
    return adj, Cuped(theta, vr, corr)
