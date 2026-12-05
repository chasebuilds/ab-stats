"""Bayesian summaries of one treatment arm against control.

Conversion (binary) metrics: Beta-Binomial with a Beta(1, 1) prior. The
posterior of each rate is Beta(1 + conversions, 1 + non-conversions). Lift,
P(treatment > control) and expected loss come from seeded Monte Carlo draws.

Mean and ratio metrics: normal approximation with a flat prior. Each arm mean
is N(observed mean, SE^2), so the difference is N(d, s^2) with
    P(T > C) = Phi(d / s)
    expected loss of shipping T = E[max(C - T, 0)] = s * phi(d / s) - d * Phi(-d / s)
(with the sign flipped for metrics where lower is better). Relative lift draws
use the same normal posteriors.

Expected loss is in the metric's own units (for conversion: absolute rate).
"""

from __future__ import annotations

import math
from dataclasses import asdict, dataclass

import numpy as np

from .dist import norm_cdf, norm_pdf


@dataclass
class BayesResult:
    method: str
    prob_better: float  # P(treatment is better than control), respecting higher_is_better
    expected_loss_ship: float  # expected loss if you ship treatment and it is in fact worse
    expected_loss_keep: float  # expected loss if you keep control and treatment is in fact better
    lift_mean: float  # posterior mean of relative lift
    lift_low: float  # 95% credible interval of relative lift
    lift_high: float
    draws: int

    def to_dict(self) -> dict:
        return asdict(self)


def beta_binomial(x_c: float, n_c: int, x_t: float, n_t: int, higher_is_better: bool = True,
                  draws: int = 40000, seed: int = 7, prior: tuple[float, float] = (1.0, 1.0)) -> BayesResult:
    rng = np.random.default_rng(seed)
    a, b = prior
    pc = rng.beta(a + x_c, b + n_c - x_c, draws)
    pt = rng.beta(a + x_t, b + n_t - x_t, draws)
    gain = (pt - pc) if higher_is_better else (pc - pt)
    lift = pt / pc - 1.0
    return BayesResult("beta-binomial (Monte Carlo)", float((gain > 0).mean()), float(np.maximum(-gain, 0).mean()),
                       float(np.maximum(gain, 0).mean()), float(lift.mean()),
                       float(np.quantile(lift, 0.025)), float(np.quantile(lift, 0.975)), draws)


def normal_approx(m_c: float, v_c: float, m_t: float, v_t: float, higher_is_better: bool = True,
                  draws: int = 40000, seed: int = 7) -> BayesResult:
    """v_c and v_t are the variances of the arm means (SE^2)."""
    d = (m_t - m_c) if higher_is_better else (m_c - m_t)
    s = math.sqrt(max(v_c + v_t, 0.0))
    if s == 0:
        p = 0.5 if d == 0 else float(d > 0)
        loss_ship, loss_keep = max(-d, 0.0), max(d, 0.0)
    else:
        p = norm_cdf(d / s)
        loss_ship = s * norm_pdf(d / s) - d * norm_cdf(-d / s)
        loss_keep = s * norm_pdf(d / s) + d * norm_cdf(d / s)
    rng = np.random.default_rng(seed)
    mc = rng.normal(m_c, math.sqrt(max(v_c, 0.0)), draws)
    mt = rng.normal(m_t, math.sqrt(max(v_t, 0.0)), draws)
    with np.errstate(divide="ignore", invalid="ignore"):
        lift = mt / mc - 1.0
    lift = lift[np.isfinite(lift)]
    if len(lift) == 0:
        lo = hi = mean = math.nan
    else:
        mean, lo, hi = float(lift.mean()), float(np.quantile(lift, 0.025)), float(np.quantile(lift, 0.975))
    return BayesResult("normal approximation", float(p), float(loss_ship), float(loss_keep), mean, lo, hi, draws)
