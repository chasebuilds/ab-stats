"""Sample size, minimum detectable effect and runtime for two-sided tests.

Notation: control arm size n_c, treatment arm size n_t = r * n_c, two-sided
level alpha, power 1 - beta, z_a = z_{1 - alpha/2}, z_b = z_{1 - beta}.

Proportions (pooled variance under H0, no continuity correction):
    n_c = [z_a * sqrt(pbar * (1 - pbar) * (1 + 1/r)) + z_b * sqrt(p1 q1 + p2 q2 / r)]^2 / (p2 - p1)^2
    pbar = (p1 + r * p2) / (1 + r)

Means (common standard deviation sigma):
    n_c = (z_a + z_b)^2 * sigma^2 * (1 + 1/r) / delta^2
"""

from __future__ import annotations

import math
from dataclasses import asdict, dataclass

from .dist import norm_cdf, norm_ppf


@dataclass
class Plan:
    kind: str
    baseline: float
    target: float
    delta: float
    relative_mde: float
    alpha: float
    power: float
    ratio: float
    n_control: int
    n_treatment: int
    n_total: int
    sd: float | None = None
    days: int | None = None
    weeks: int | None = None
    daily_units: float | None = None

    def to_dict(self) -> dict:
        return asdict(self)


def _z(alpha: float, power: float) -> tuple[float, float]:
    return norm_ppf(1.0 - alpha / 2.0), norm_ppf(power)


def n_proportions(p1: float, p2: float, alpha: float = 0.05, power: float = 0.8, ratio: float = 1.0) -> float:
    if not (0 < p1 < 1 and 0 < p2 < 1) or p1 == p2:
        raise ValueError("need 0 < p1, p2 < 1 and p1 != p2")
    za, zb = _z(alpha, power)
    pbar = (p1 + ratio * p2) / (1 + ratio)
    num = za * math.sqrt(pbar * (1 - pbar) * (1 + 1 / ratio)) + zb * math.sqrt(p1 * (1 - p1) + p2 * (1 - p2) / ratio)
    return num * num / (p2 - p1) ** 2


def power_proportions(p1: float, p2: float, n_control: float, alpha: float = 0.05, ratio: float = 1.0) -> float:
    za = norm_ppf(1.0 - alpha / 2.0)
    pbar = (p1 + ratio * p2) / (1 + ratio)
    s0 = math.sqrt(pbar * (1 - pbar) * (1 + 1 / ratio))
    s1 = math.sqrt(p1 * (1 - p1) + p2 * (1 - p2) / ratio)
    return norm_cdf((abs(p2 - p1) * math.sqrt(n_control) - za * s0) / s1)


def n_means(delta: float, sd: float, alpha: float = 0.05, power: float = 0.8, ratio: float = 1.0) -> float:
    if delta == 0 or sd <= 0:
        raise ValueError("need delta != 0 and sd > 0")
    za, zb = _z(alpha, power)
    return (za + zb) ** 2 * sd * sd * (1 + 1 / ratio) / (delta * delta)


def power_means(delta: float, sd: float, n_control: float, alpha: float = 0.05, ratio: float = 1.0) -> float:
    za = norm_ppf(1.0 - alpha / 2.0)
    se = sd * math.sqrt((1 + 1 / ratio) / n_control)
    return norm_cdf(abs(delta) / se - za)


def mde_means(sd: float, n_control: float, alpha: float = 0.05, power: float = 0.8, ratio: float = 1.0) -> float:
    za, zb = _z(alpha, power)
    return (za + zb) * sd * math.sqrt((1 + 1 / ratio) / n_control)


def mde_proportions(p1: float, n_control: float, alpha: float = 0.05, power: float = 0.8, ratio: float = 1.0) -> float:
    """Smallest absolute upward change p2 - p1 detectable with the given power (bisection)."""
    lo, hi = 1e-12, 1.0 - p1 - 1e-12
    if power_proportions(p1, p1 + hi, n_control, alpha, ratio) < power:
        return math.nan
    for _ in range(200):
        mid = 0.5 * (lo + hi)
        if power_proportions(p1, p1 + mid, n_control, alpha, ratio) < power:
            lo = mid
        else:
            hi = mid
    return hi


def runtime(n_total: float, daily_traffic: float | None, traffic_fraction: float = 1.0) -> tuple[int | None, int | None]:
    if not daily_traffic or daily_traffic <= 0:
        return None, None
    days = math.ceil(n_total / (daily_traffic * traffic_fraction))
    return days, math.ceil(days / 7)


def plan(kind: str, baseline: float, mde: float, mde_type: str = "relative", alpha: float = 0.05, power: float = 0.8,
         split: tuple[float, float] = (0.5, 0.5), sd: float | None = None, daily_traffic: float | None = None,
         traffic_fraction: float = 1.0, comparisons: int = 1) -> Plan:
    """Per-arm sample size for one treatment vs control.

    With several treatment arms, pass comparisons = number of treatments: alpha is
    split Bonferroni-style (alpha / comparisons), which is conservative for Holm.
    The total counts every arm in the split (split = shares of all arms, control first).
    """
    a = alpha / max(1, comparisons)
    share_c, share_t = split[0], split[1]
    ratio = share_t / share_c
    delta = mde * baseline if mde_type == "relative" else mde
    target = baseline + delta
    if kind == "binary":
        n_c = n_proportions(baseline, target, a, power, ratio)
    elif kind == "mean":
        if not sd:
            raise ValueError("mean metrics need sd (standard deviation per unit)")
        n_c = n_means(delta, sd, a, power, ratio)
    else:
        raise ValueError("planning supports kind = 'binary' or 'mean'")
    n_c = math.ceil(n_c)
    n_t = math.ceil(n_c * ratio)
    n_total = math.ceil(n_c / share_c)
    days, weeks = runtime(n_total, daily_traffic, traffic_fraction)
    return Plan(kind=kind, baseline=baseline, target=target, delta=delta,
                relative_mde=delta / baseline if baseline else math.nan, alpha=a, power=power, ratio=ratio,
                n_control=n_c, n_treatment=n_t, n_total=n_total, sd=sd, days=days, weeks=weeks,
                daily_units=None if not daily_traffic else daily_traffic * traffic_fraction)


def mde_given_n(kind: str, baseline: float, n_control: float, alpha: float = 0.05, power: float = 0.8,
                ratio: float = 1.0, sd: float | None = None) -> float:
    """Absolute MDE (upward) for a given control-arm size."""
    if kind == "binary":
        return mde_proportions(baseline, n_control, alpha, power, ratio)
    if not sd:
        raise ValueError("mean metrics need sd")
    return mde_means(sd, n_control, alpha, power, ratio)
