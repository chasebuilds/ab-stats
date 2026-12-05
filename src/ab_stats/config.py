"""Experiment config, read from TOML.

Example (see examples/experiment.toml for a full one):

    [experiment]
    name = "Checkout redesign"
    unit = "user_id"
    variant = "variant"
    exposure = "exposure_time"
    control = "control"
    alpha = 0.05

    [variants]
    control = 0.5
    treatment = 0.5

    [[metrics]]
    name = "conversion"
    kind = "binary"
    column = "converted"
    role = "primary"
"""

from __future__ import annotations

import math
import tomllib
from dataclasses import dataclass, field
from pathlib import Path

KINDS = ("binary", "mean", "ratio")
ROLES = ("primary", "secondary", "guardrail")
AGGS = ("sum", "max", "mean", "min", "first")


class ConfigError(ValueError):
    pass


@dataclass
class Metric:
    name: str
    kind: str
    role: str = "secondary"
    column: str | None = None
    numerator: str | None = None
    denominator: str | None = None
    covariate: str | None = None
    higher_is_better: bool = True
    max_degradation: float | None = None  # relative, for guardrails (0.02 = 2% worse is allowed)
    agg: str | None = None  # how session rows roll up to a unit; default max for binary, sum otherwise

    @property
    def columns(self) -> list[str]:
        cols = [self.numerator, self.denominator] if self.kind == "ratio" else [self.column]
        return [c for c in cols if c]

    @property
    def unit_agg(self) -> str:
        return self.agg or ("max" if self.kind == "binary" else "sum")


@dataclass
class Planning:
    baseline: float | None = None  # conversion rate or mean in control
    sd: float | None = None  # standard deviation per unit, for mean metrics
    mde: float = 0.05
    mde_type: str = "relative"  # or "absolute"
    daily_traffic: float | None = None
    traffic_fraction: float = 1.0


@dataclass
class Sequential:
    looks: int = 1
    method: str = "obf"  # "obf" (Lan-DeMets O'Brien-Fleming-type spending) or "bonferroni"


@dataclass
class Experiment:
    name: str = "Experiment"
    unit: str = "user_id"
    variant: str = "variant"
    exposure: str | None = None
    control: str = "control"
    variants: dict[str, float] = field(default_factory=dict)
    metrics: list[Metric] = field(default_factory=list)
    alpha: float = 0.05
    power: float = 0.8
    srm_alpha: float = 0.001
    cuped: bool = True
    bayes_draws: int = 40000
    seed: int = 7
    novelty_alpha: float = 0.05
    data: str | None = None
    sheet: str | None = None
    planning: Planning = field(default_factory=Planning)
    sequential: Sequential = field(default_factory=Sequential)
    source_dir: Path | None = None

    @property
    def primary(self) -> Metric:
        return next(m for m in self.metrics if m.role == "primary")

    @property
    def treatments(self) -> list[str]:
        return [v for v in self.variants if v != self.control]

    def validate(self) -> Experiment:
        if not self.variants:
            raise ConfigError("[variants] must list each variant and its expected share")
        if self.control not in self.variants:
            raise ConfigError(f"control variant {self.control!r} is not in [variants]")
        if len(self.variants) < 2:
            raise ConfigError("need at least two variants")
        if any(v <= 0 for v in self.variants.values()):
            raise ConfigError("variant shares must be positive")
        total = sum(self.variants.values())
        if not math.isclose(total, 1.0, abs_tol=1e-9):
            self.variants = {k: v / total for k, v in self.variants.items()}
        for name, lo, hi in (("alpha", 0, 0.5), ("power", 0.5, 1), ("srm_alpha", 0, 0.5)):
            v = getattr(self, name)
            if not lo < v < hi:
                raise ConfigError(f"{name} must be between {lo} and {hi}, got {v}")
        names = set()
        for m in self.metrics:
            if m.name in names:
                raise ConfigError(f"duplicate metric name {m.name!r}")
            names.add(m.name)
            if m.kind not in KINDS:
                raise ConfigError(f"metric {m.name!r}: kind must be one of {KINDS}")
            if m.role not in ROLES:
                raise ConfigError(f"metric {m.name!r}: role must be one of {ROLES}")
            if m.agg is not None and m.agg not in AGGS:
                raise ConfigError(f"metric {m.name!r}: agg must be one of {AGGS}")
            if m.kind == "ratio":
                if not (m.numerator and m.denominator):
                    raise ConfigError(f"ratio metric {m.name!r} needs numerator and denominator")
                if m.covariate:
                    raise ConfigError(f"ratio metric {m.name!r}: CUPED covariates are only supported for binary and mean")
            elif not m.column:
                raise ConfigError(f"metric {m.name!r} needs a column")
            if m.role == "guardrail" and (m.max_degradation is None or m.max_degradation < 0):
                raise ConfigError(f"guardrail {m.name!r} needs max_degradation >= 0 (relative, 0.02 = 2%)")
        primaries = [m for m in self.metrics if m.role == "primary"]
        if len(primaries) != 1:
            raise ConfigError(f"exactly one metric must have role = 'primary' (found {len(primaries)})")
        if self.planning.mde_type not in ("relative", "absolute"):
            raise ConfigError("planning.mde_type must be 'relative' or 'absolute'")
        if self.sequential.method not in ("obf", "bonferroni"):
            raise ConfigError("sequential.method must be 'obf' or 'bonferroni'")
        if self.sequential.looks < 1:
            raise ConfigError("sequential.looks must be >= 1")
        return self


def _pick(d: dict, cls, where: str):
    allowed = set(cls.__dataclass_fields__)
    unknown = set(d) - allowed
    if unknown:
        raise ConfigError(f"unknown key(s) in {where}: {', '.join(sorted(unknown))}")
    return cls(**d)


def from_dict(raw: dict, source_dir: Path | None = None) -> Experiment:
    raw = dict(raw)
    exp_raw = dict(raw.pop("experiment", {}))
    variants = {str(k): float(v) for k, v in raw.pop("variants", {}).items()}
    metrics = [_pick(dict(m), Metric, "[[metrics]]") for m in raw.pop("metrics", [])]
    planning = _pick(dict(raw.pop("planning", {})), Planning, "[planning]")
    sequential = _pick(dict(raw.pop("sequential", {})), Sequential, "[sequential]")
    if raw:
        raise ConfigError(f"unknown section(s): {', '.join(sorted(raw))}")
    for key in ("variants", "metrics", "planning", "sequential", "source_dir"):
        if key in exp_raw:
            raise ConfigError(f"[experiment] cannot set {key!r}")
    exp = _pick(exp_raw, Experiment, "[experiment]")
    exp.variants, exp.metrics, exp.planning, exp.sequential = variants, metrics, planning, sequential
    exp.source_dir = source_dir
    return exp.validate()


def load(path: str | Path) -> Experiment:
    p = Path(path).expanduser()
    try:
        with p.open("rb") as fh:
            raw = tomllib.load(fh)
    except tomllib.TOMLDecodeError as exc:
        raise ConfigError(f"{p.name}: {exc}") from exc
    return from_dict(raw, p.resolve().parent)


def data_path(exp: Experiment) -> Path | None:
    """The data file named in the config, resolved against the config's folder."""
    if not exp.data:
        return None
    p = Path(exp.data).expanduser()
    if not p.is_absolute() and exp.source_dir is not None:
        p = exp.source_dir / p
    return p
