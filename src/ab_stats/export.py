"""CSV and JSON writers.

CSV cells that start with = + - @ tab or carriage return are prefixed with a
single quote unless they are plain numbers, so spreadsheet apps do not run
them as formulas (CSV/formula injection). Metric and variant names come from
user files, so every string cell goes through the guard.
"""

from __future__ import annotations

import csv
import json
import math
import re
from pathlib import Path

import numpy as np

_NUMBER = re.compile(r"^[+-]?(\d+(\.\d*)?|\.\d+)([eE][+-]?\d+)?$")
_DANGER = ("=", "+", "-", "@", "\t", "\r")


def guard(value: object) -> object:
    if isinstance(value, str) and value.startswith(_DANGER) and not _NUMBER.match(value):
        return "'" + value
    return value


def _clean(v):
    if isinstance(v, dict):
        return {str(k): _clean(x) for k, x in v.items()}
    if isinstance(v, (list, tuple)):
        return [_clean(x) for x in v]
    if isinstance(v, np.ndarray):
        return [_clean(x) for x in v.tolist()]
    if isinstance(v, (np.floating, float)):
        f = float(v)
        return None if math.isnan(f) or math.isinf(f) else f
    if isinstance(v, np.integer):
        return int(v)
    if isinstance(v, np.bool_):
        return bool(v)
    return v


def write_json(obj, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(_clean(obj), indent=2, allow_nan=False), encoding="utf-8")


def write_csv(rows: list[dict], path: Path, columns: list[str] | None = None) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    cols = columns or (list(rows[0]) if rows else [])
    with path.open("w", encoding="utf-8", newline="") as fh:
        w = csv.writer(fh)
        w.writerow([guard(c) for c in cols])
        for r in rows:
            out = []
            for c in cols:
                v = _clean(r.get(c))
                if isinstance(v, (list, dict)):
                    v = json.dumps(v)
                out.append("" if v is None else guard(v))
            w.writerow(out)


METRIC_COLUMNS = ["metric", "kind", "role", "family", "variant", "control", "test", "cuped", "n_control", "n_treatment",
                  "control_value", "treatment_value", "diff", "ci_low", "ci_high", "rel", "rel_low", "rel_high",
                  "stat", "df", "p_value", "holm_p", "significant", "raw_diff", "raw_ci_low", "raw_ci_high",
                  "raw_p_value", "variance_reduction", "cuped_theta", "cuped_corr", "bayes_method", "prob_better",
                  "expected_loss_ship", "expected_loss_keep", "bayes_lift_low", "bayes_lift_high"]
GUARD_COLUMNS = ["metric", "variant", "higher_is_better", "margin", "control_value", "treatment_value", "worsening",
                 "worsening_low", "worsening_high", "status", "significant_harm"]


def write_outputs(result: dict, out_dir: Path) -> dict[str, Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    paths = {"json": out_dir / "results.json", "metrics": out_dir / "metrics.csv", "guardrails": out_dir / "guardrails.csv",
             "srm": out_dir / "srm.csv"}
    write_json(result, paths["json"])
    write_csv(result["metrics"], paths["metrics"], METRIC_COLUMNS)
    write_csv(result["guardrails"], paths["guardrails"], GUARD_COLUMNS)
    write_csv(result["srm"]["arms"], paths["srm"], ["variant", "units", "expected", "share", "expected_share"])
    return paths
