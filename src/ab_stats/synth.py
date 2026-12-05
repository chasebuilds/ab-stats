"""Synthetic experiments with known true effects. All data is made up.

Model (one latent engagement level per user, so pre-period and in-experiment
behaviour are correlated, which is what CUPED needs):

    z_i ~ N(0, 1),  s_i = exp(sigma * z_i - sigma^2 / 2)   (mean 1)
    orders_i ~ Poisson(lambda_arm * s_i), split over the user's sessions
    converted_i = orders_i > 0
    revenue_i = orders_i * basket_i, basket_i lognormal with mean `basket`
    pre_orders_i ~ Poisson(4 * lambda_control * s_i) (an 8-week pre-period for a 2-week test),
    pre_revenue_i = pre_orders_i * basket_i
    minutes_i ~ Gamma(shape 4, mean 12 * s_i * (1 + lift)), pre_minutes_i ~ Gamma(shape 4, mean 12 * s_i)
    sessions_i = 1 + Poisson(2 * sqrt(s_i)); pageviews per session = 1 + Poisson(2)
    clicks per session ~ Binomial(pageviews, ctr_arm)
    page_load_ms per session lognormal around load_ms_arm * user factor; user value = session mean
    unsubscribed_i ~ Bernoulli(unsub_arm)

True conversion rate = 1 - E[exp(-lambda * s)], computed with 80-node
Gauss-Hermite quadrature, so the true effects are known exactly rather than
estimated from a big sample. lambda for the treatment arm is solved so that
the conversion lift equals the requested relative lift.

Scenario knobs: novelty (a boost on lambda that decays with the day the user
was first exposed), srm_drop (a logging bug that loses that share of
treatment users, all of them non-converters, so the bug also biases the
result), extra arms.
"""

from __future__ import annotations

import csv
import math
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path

import numpy as np

_GH_X, _GH_W = np.polynomial.hermite_e.hermegauss(80)
_GH_W = _GH_W / math.sqrt(2 * math.pi)
START = datetime(2026, 3, 2, tzinfo=UTC)


@dataclass
class Scenario:
    name: str = "effect"
    n_units: int = 30000
    split: dict[str, float] = field(default_factory=lambda: {"control": 0.5, "treatment": 0.5})
    control: str = "control"
    base_conversion: float = 0.10
    conversion_lift: dict[str, float] = field(default_factory=dict)  # relative lift per treatment arm
    sigma: float = 0.8
    basket: float = 40.0
    basket_sigma: float = 0.5
    ctr: float = 0.08
    ctr_lift: dict[str, float] = field(default_factory=dict)
    load_ms: float = 900.0
    load_effect: dict[str, float] = field(default_factory=dict)  # relative change in page load time
    unsub: float = 0.02
    unsub_effect: dict[str, float] = field(default_factory=dict)
    minutes_mean: float = 12.0
    minutes_shape: float = 4.0
    minutes_lift: dict[str, float] = field(default_factory=dict)
    pre_period_factor: float = 4.0
    novelty_boost: float = 0.0  # extra relative lift on lambda at day 0 for treatment arms
    novelty_tau_days: float = 2.0
    srm_drop: float = 0.0  # share of the first treatment arm lost to a logging bug
    days: int = 14


def conversion_rate(lam: float | np.ndarray, sigma: float) -> np.ndarray:
    lam = np.atleast_1d(np.asarray(lam, float))
    s = np.exp(sigma * _GH_X - sigma * sigma / 2)
    return 1.0 - (np.exp(-lam[:, None] * s[None, :]) * _GH_W).sum(axis=1)


def solve_lambda(target: float, sigma: float) -> float:
    lo, hi = 1e-9, 50.0
    for _ in range(200):
        mid = 0.5 * (lo + hi)
        if conversion_rate(mid, sigma)[0] < target:
            lo = mid
        else:
            hi = mid
    return 0.5 * (lo + hi)


_TRUTH_KEYS = ("conversion", "revenue", "ctr", "page_load_ms", "unsubscribed", "minutes")


def _novelty_mult(sc: Scenario, day: np.ndarray) -> np.ndarray:
    return 1.0 + sc.novelty_boost * np.exp(-day / sc.novelty_tau_days)


def truth(sc: Scenario) -> dict:
    """True population values for every arm, plus lifts vs control."""
    lam_c = solve_lambda(sc.base_conversion, sc.sigma)
    out = {"lambda_control": lam_c, "arms": {}}
    grid = (np.arange(2000) + 0.5) / 2000 * sc.days
    for arm in sc.split:
        if arm == sc.control:
            lam_long = lam_c
            mult = np.ones_like(grid)
        else:
            lam_long = solve_lambda(sc.base_conversion * (1 + sc.conversion_lift.get(arm, 0.0)), sc.sigma)
            mult = _novelty_mult(sc, grid)
        conv = float(conversion_rate(lam_long * mult, sc.sigma).mean())
        lam_avg = float((lam_long * mult).mean())
        out["arms"][arm] = {
            "lambda_long_run": lam_long,
            "conversion": conv,
            "conversion_long_run": float(conversion_rate(lam_long, sc.sigma)[0]),
            "revenue": lam_avg * sc.basket,
            "ctr": sc.ctr * (1 + sc.ctr_lift.get(arm, 0.0)),
            "page_load_ms": sc.load_ms * (1 + sc.load_effect.get(arm, 0.0)),
            "unsubscribed": sc.unsub * (1 + sc.unsub_effect.get(arm, 0.0)),
            "minutes": sc.minutes_mean * (1 + sc.minutes_lift.get(arm, 0.0)),
        }
    c = out["arms"][sc.control]
    for v in out["arms"].values():
        v["diff"] = {k: v[k] - c[k] for k in _TRUTH_KEYS}
        v["rel"] = {k: v[k] / c[k] - 1 for k in _TRUTH_KEYS}
        v["rel"]["conversion_long_run"] = v["conversion_long_run"] / c["conversion_long_run"] - 1
    return out


@dataclass
class Generated:
    scenario: Scenario
    users: dict[str, np.ndarray]  # unit-level columns
    sessions: dict[str, np.ndarray] | None
    truth: dict


def generate(sc: Scenario, seed: int = 1, sessions: bool = False) -> Generated:
    rng = np.random.default_rng(seed)
    tr = truth(sc)
    n = sc.n_units
    arms = list(sc.split)
    probs = np.array([sc.split[a] for a in arms], float)
    arm_idx = rng.choice(len(arms), size=n, p=probs / probs.sum())
    z = rng.standard_normal(n)
    s = np.exp(sc.sigma * z - sc.sigma**2 / 2)
    day = rng.uniform(0, sc.days, n)
    lam = np.empty(n)
    mins = np.empty(n)
    ctr = np.empty(n)
    load = np.empty(n)
    unsub_p = np.empty(n)
    for k, a in enumerate(arms):
        m = arm_idx == k
        t = tr["arms"][a]
        lam[m] = t["lambda_long_run"] * (1 if a == sc.control else _novelty_mult(sc, day[m]))
        ctr[m], load[m], unsub_p[m], mins[m] = t["ctr"], t["page_load_ms"], t["unsubscribed"], t["minutes"]
    basket = sc.basket * np.exp(sc.basket_sigma * rng.standard_normal(n) - sc.basket_sigma**2 / 2)
    n_sess = 1 + rng.poisson(2.0 * np.sqrt(s))
    owner = np.repeat(np.arange(n), n_sess)
    ns = len(owner)
    orders_s = rng.poisson(lam[owner] * s[owner] / n_sess[owner])
    pv_s = 1 + rng.poisson(2.0, ns)
    clicks_s = rng.binomial(pv_s, ctr[owner])
    user_load = np.exp(0.25 * rng.standard_normal(n) - 0.25**2 / 2)
    load_s = load[owner] * user_load[owner] * np.exp(0.3 * rng.standard_normal(ns) - 0.3**2 / 2)
    unsub = (rng.random(n) < unsub_p).astype(float)
    pre_orders = rng.poisson(sc.pre_period_factor * tr["lambda_control"] * s).astype(float)
    k = sc.minutes_shape
    minutes = np.round(rng.gamma(k, mins * s / k), 2)
    pre_minutes = np.round(rng.gamma(k, sc.minutes_mean * s / k), 2)

    orders = np.bincount(owner, weights=orders_s, minlength=n)
    users = {
        "variant": np.array(arms, dtype=object)[arm_idx],
        "exposure": START.timestamp() + day * 86400.0,
        "converted": (orders > 0).astype(float),
        "orders": orders,
        "revenue": np.round(orders * basket, 2),
        "sessions": n_sess.astype(float),
        "pageviews": np.bincount(owner, weights=pv_s, minlength=n),
        "clicks": np.bincount(owner, weights=clicks_s, minlength=n),
        "page_load_ms": np.bincount(owner, weights=load_s, minlength=n) / n_sess,
        "unsubscribed": unsub,
        "pre_orders": pre_orders,
        "pre_revenue": np.round(pre_orders * basket, 2),
        "minutes": minutes,
        "pre_minutes": pre_minutes,
    }
    keep = np.ones(n, dtype=bool)
    if sc.srm_drop > 0:
        first_t = next(k for k, a in enumerate(arms) if a != sc.control)
        cand = (arm_idx == first_t) & (orders == 0)
        n_t = int((arm_idx == first_t).sum())
        p_drop = min(1.0, sc.srm_drop * n_t / max(1, int(cand.sum())))
        keep &= ~(cand & (rng.random(n) < p_drop))
    users = {k: v[keep] for k, v in users.items()}
    users["user_id"] = np.array([f"u{i:07d}" for i in np.flatnonzero(keep)], dtype=object)

    sess = None
    if sessions:
        ks = keep[owner]
        # Session start: first session at exposure, later ones spread over the next week.
        offset = np.where(np.r_[True, owner[1:] != owner[:-1]], 0.0, rng.uniform(0, 7 * 86400.0, ns))
        sess = {
            "session_id": np.array([f"s{i:08d}" for i in range(ns)], dtype=object)[ks],
            "user_id": np.array([f"u{i:07d}" for i in owner], dtype=object)[ks],
            "variant": np.array(arms, dtype=object)[arm_idx[owner]][ks],
            "exposure": (START.timestamp() + day[owner] * 86400.0 + offset)[ks],
            "converted": (orders_s > 0).astype(float)[ks],
            "orders": orders_s.astype(float)[ks],
            "revenue": np.round(orders_s * basket[owner], 2)[ks],
            "sessions": np.ones(ns)[ks],
            "pageviews": pv_s.astype(float)[ks],
            "clicks": clicks_s.astype(float)[ks],
            "page_load_ms": load_s[ks],
            # unsubscribe lands on the user's last session
            "unsubscribed": np.where(np.r_[owner[1:] != owner[:-1], True], unsub[owner], 0.0)[ks],
            "pre_orders": pre_orders[owner][ks],
            "pre_revenue": np.round(pre_orders * basket, 2)[owner][ks],
            "minutes": (minutes / n_sess)[owner][ks],
            "pre_minutes": pre_minutes[owner][ks],
        }
    return Generated(sc, users, sess, tr)


SCENARIOS = ("effect", "null", "srm", "novelty", "guardrail-fail", "three-arm")


def preset(name: str, n_units: int = 30000) -> Scenario:
    if name == "effect":
        return Scenario(name, n_units, conversion_lift={"treatment": 0.10}, ctr_lift={"treatment": 0.03},
                        minutes_lift={"treatment": 0.03})
    if name == "null":
        return Scenario(name, n_units)
    if name == "srm":
        return Scenario(name, n_units, srm_drop=0.05)
    if name == "novelty":
        return Scenario(name, n_units, conversion_lift={"treatment": 0.0}, novelty_boost=0.8, novelty_tau_days=3.0)
    if name == "guardrail-fail":
        return Scenario(name, n_units, conversion_lift={"treatment": 0.10}, load_effect={"treatment": 0.08})
    if name == "three-arm":
        return Scenario(name, n_units, split={"control": 1 / 3, "treatment_a": 1 / 3, "treatment_b": 1 / 3},
                        conversion_lift={"treatment_b": 0.10})
    raise ValueError(f"unknown scenario {name!r}; choose from {', '.join(SCENARIOS)}")


def _iso(ts: np.ndarray) -> list[str]:
    return [datetime.fromtimestamp(float(t), UTC).strftime("%Y-%m-%dT%H:%M:%S") for t in ts]


COLUMNS = ["user_id", "variant", "exposure_time", "converted", "orders", "revenue", "sessions", "pageviews", "clicks",
           "page_load_ms", "unsubscribed", "minutes", "pre_orders", "pre_revenue", "pre_minutes"]


def write_csv(g: Generated, path: Path, grain: str = "user") -> int:
    cols = g.sessions if grain == "session" else g.users
    if cols is None:
        raise ValueError("generate(..., sessions=True) is needed for session grain")
    names = (["session_id"] if grain == "session" else []) + COLUMNS
    times = _iso(cols["exposure"])
    path.parent.mkdir(parents=True, exist_ok=True)
    n = len(cols["user_id"])
    with path.open("w", encoding="utf-8", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(names)
        for i in range(n):
            row = []
            for c in names:
                if c == "exposure_time":
                    row.append(times[i])
                elif c in ("user_id", "variant", "session_id"):
                    row.append(cols[c][i])
                elif c in ("revenue", "pre_revenue", "pre_minutes"):
                    row.append(f"{cols[c][i]:.2f}")
                elif c == "minutes":
                    row.append(f"{cols[c][i]:.4f}" if grain == "session" else f"{cols[c][i]:.2f}")
                elif c == "page_load_ms":
                    row.append(f"{cols[c][i]:.1f}")
                else:
                    row.append(str(int(cols[c][i])))
            w.writerow(row)
    return n


def config_toml(sc: Scenario, data_name: str, sessions: bool = False) -> str:
    variants = "\n".join(f'{a} = {v:.6g}' for a, v in sc.split.items())
    agg_load = '\nagg = "mean"' if sessions else ""
    return f'''# Synthetic experiment generated by `ab-stats generate --scenario {sc.name}`. All data is made up.
[experiment]
name = "Checkout redesign ({sc.name} scenario, synthetic)"
data = "{data_name}"
unit = "user_id"
variant = "variant"
exposure = "exposure_time"
control = "{sc.control}"
alpha = 0.05
power = 0.8
srm_alpha = 0.001
cuped = true
seed = 7

[variants]
{variants}

[planning]
baseline = {sc.base_conversion}
mde = 0.10
mde_type = "relative"
daily_traffic = {max(1, round(sc.n_units / sc.days))}

[sequential]
looks = 1
method = "obf"

[[metrics]]
name = "conversion"
kind = "binary"
column = "converted"
role = "primary"
covariate = "pre_orders"

[[metrics]]
name = "revenue_per_user"
kind = "mean"
column = "revenue"
covariate = "pre_revenue"

[[metrics]]
name = "minutes_engaged"
kind = "mean"
column = "minutes"
covariate = "pre_minutes"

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
max_degradation = 0.03{agg_load}

[[metrics]]
name = "unsubscribe_rate"
kind = "binary"
column = "unsubscribed"
role = "guardrail"
higher_is_better = false
max_degradation = 0.30
'''
