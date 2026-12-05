"""Peeking: why repeated looks inflate false positives, and boundaries that fix it.

Two boundary options for K equally spaced looks, two-sided level alpha:

1. "obf": Lan-DeMets O'Brien-Fleming-type alpha spending,
       alpha(t) = 2 - 2 * Phi(z_{1 - alpha/2} / sqrt(t)),  t = k / K.
   The spending function is exact. Turning spent alpha into z boundaries
   needs the joint law of the z statistics (corr(Z_i, Z_j) = sqrt(t_i / t_j)).
   This module does that step by seeded Monte Carlo over simulated null paths
   (default 200,000 paths) instead of numerical integration. That is the
   documented approximation: boundaries carry Monte Carlo error of roughly
   0.01 in z at the last look. The first boundary is exact
   (Phi^-1(1 - alpha(t_1) / 2)).
2. "bonferroni": every look uses z_{1 - alpha / (2K)}. Simple and valid,
   but conservative: the overall false positive rate ends up below alpha.

The peeking simulation uses binary A/A data. Each look adds a batch of units;
conversions per batch are drawn as Binomial counts, which is exact for
Bernoulli outcomes and much cheaper than drawing each unit.
"""

from __future__ import annotations

import math
from dataclasses import asdict, dataclass

import numpy as np

from .dist import norm_cdf, norm_ppf


def obf_spending(t: float, alpha: float = 0.05) -> float:
    if t <= 0:
        return 0.0
    return min(alpha, 2.0 - 2.0 * norm_cdf(norm_ppf(1 - alpha / 2) / math.sqrt(t)))


def boundaries(looks: int, alpha: float = 0.05, method: str = "obf", paths: int = 200_000, seed: int = 20240101) -> list[float]:
    """Two-sided |z| boundaries for equally spaced looks."""
    if looks < 1:
        raise ValueError("looks must be >= 1")
    if method == "bonferroni":
        return [norm_ppf(1 - alpha / (2 * looks))] * looks
    if method != "obf":
        raise ValueError("method must be 'obf' or 'bonferroni'")
    if looks == 1:
        return [norm_ppf(1 - alpha / 2)]
    t = np.arange(1, looks + 1) / looks
    spend = np.array([obf_spending(x, alpha) for x in t])
    inc = np.diff(np.concatenate([[0.0], spend]))
    rng = np.random.default_rng(seed)
    # Brownian motion at information times t_k: S_k = sum of N(0, 1/K) increments, Z_k = S_k / sqrt(t_k).
    steps = rng.standard_normal((paths, looks)) * math.sqrt(1.0 / looks)
    z = np.abs(np.cumsum(steps, axis=1) / np.sqrt(t))
    alive = np.ones(paths, dtype=bool)
    out = [float(norm_ppf(1 - float(spend[0]) / 2))]
    alive &= z[:, 0] < out[0]
    for k in range(1, looks):
        need = inc[k] * paths
        zk = z[alive, k]
        if need < 1 or len(zk) == 0:
            c = float(zk.max()) + 1.0 if len(zk) else out[-1]
        else:
            # boundary = value exceeded by `need` surviving paths
            srt = np.sort(zk)[::-1]
            j = min(int(round(need)), len(srt)) - 1
            c = float(srt[j]) if j + 1 >= len(srt) else float(0.5 * (srt[j] + srt[j + 1]))
        out.append(c)
        alive &= z[:, k] < c
    return out


@dataclass
class PeekRow:
    looks: int
    naive_fpr: float
    obf_fpr: float
    bonferroni_fpr: float
    naive_power: float | None
    obf_power: float | None
    bonferroni_power: float | None
    obf_boundaries: list[float]
    sims: int

    def to_dict(self) -> dict:
        return asdict(self)


def _z_paths(rng, sims: int, looks: int, n_per_arm: int, p_c: float, p_t: float) -> np.ndarray:
    sizes = np.diff(np.round(np.linspace(0, n_per_arm, looks + 1)).astype(int))
    xc = np.cumsum(rng.binomial(sizes, p_c, size=(sims, looks)), axis=1)
    xt = np.cumsum(rng.binomial(sizes, p_t, size=(sims, looks)), axis=1)
    n = np.cumsum(sizes)
    pool = (xc + xt) / (2 * n)
    se = np.sqrt(pool * (1 - pool) * (2 / n))
    with np.errstate(divide="ignore", invalid="ignore"):
        z = np.where(se > 0, (xt - xc) / n / se, 0.0)
    return np.abs(z)


def simulate_peeking(looks_list: list[int], n_per_arm: int = 10000, baseline: float = 0.1, alpha: float = 0.05,
                     sims: int = 4000, seed: int = 1, effect: float | None = None) -> list[PeekRow]:
    """False positive rate (A/A) and, if effect (relative) is given, power, for each number of looks."""
    rng = np.random.default_rng(seed)
    out = []
    crit = norm_ppf(1 - alpha / 2)
    for looks in looks_list:
        b_obf = np.array(boundaries(looks, alpha, "obf", seed=seed + 1000 * looks))
        b_bon = np.array(boundaries(looks, alpha, "bonferroni"))
        z0 = _z_paths(rng, sims, looks, n_per_arm, baseline, baseline)
        row = dict(naive_fpr=float((z0 >= crit).any(axis=1).mean()), obf_fpr=float((z0 >= b_obf).any(axis=1).mean()),
                   bonferroni_fpr=float((z0 >= b_bon).any(axis=1).mean()),
                   naive_power=None, obf_power=None, bonferroni_power=None)
        if effect:
            z1 = _z_paths(rng, sims, looks, n_per_arm, baseline, baseline * (1 + effect))
            row |= dict(naive_power=float((z1 >= crit).any(axis=1).mean()),
                        obf_power=float((z1 >= b_obf).any(axis=1).mean()),
                        bonferroni_power=float((z1 >= b_bon).any(axis=1).mean()))
        out.append(PeekRow(looks=looks, obf_boundaries=[float(x) for x in b_obf], sims=sims, **row))
    return out
