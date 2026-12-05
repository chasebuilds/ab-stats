"""Read per-unit or per-session tables and roll them up to one row per unit.

A unit (user, account, device) must stay in one variant. Rows for a unit that
shows up in more than one variant are dropped and counted, because a unit
that saw both experiences breaks the comparison.
"""

from __future__ import annotations

import csv
import math
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path

import numpy as np

from .config import ConfigError, Experiment

_TRUE = {"true", "yes", "y", "t"}
_FALSE = {"false", "no", "n", "f"}


@dataclass
class UnitData:
    variant: np.ndarray  # str label per unit
    cols: dict[str, np.ndarray]  # aggregated float column per unit
    exposure: np.ndarray | None  # seconds since epoch per unit (first exposure), or None
    rows_read: int = 0
    units: int = 0
    dropped_mixed_units: int = 0
    dropped_unknown_rows: int = 0
    unknown_labels: dict[str, int] = field(default_factory=dict)
    missing_cells: dict[str, int] = field(default_factory=dict)
    imputed_covariate: dict[str, int] = field(default_factory=dict)

    def mask(self, label: str) -> np.ndarray:
        return self.variant == label


def read_table(path: str | Path, sheet: str | None = None) -> dict[str, list]:
    """Return {column: [values]} from a CSV or xlsx file."""
    p = Path(path).expanduser()
    if not p.is_file():
        raise FileNotFoundError(f"data file not found: {p}")
    if p.suffix.lower() in (".xlsx", ".xlsm"):
        return _read_xlsx(p, sheet)
    with p.open("r", encoding="utf-8-sig", newline="") as fh:
        reader = csv.reader(fh)
        try:
            header = [h.strip() for h in next(reader)]
        except StopIteration:
            raise ConfigError(f"{p.name} is empty") from None
        cols: dict[str, list] = {h: [] for h in header}
        if len(cols) != len(header):
            raise ConfigError(f"{p.name} has duplicate column names")
        for row in reader:
            if not any(cell.strip() for cell in row):
                continue
            row = row + [""] * (len(header) - len(row))
            for h, v in zip(header, row, strict=False):
                cols[h].append(v)
    return cols


def _read_xlsx(p: Path, sheet: str | None) -> dict[str, list]:
    try:
        import openpyxl
    except ImportError as exc:  # pragma: no cover - depends on the install
        raise ConfigError("reading .xlsx needs openpyxl: pip install 'ab-stats[xlsx]'") from exc
    wb = openpyxl.load_workbook(p, read_only=True, data_only=True)
    try:
        ws = wb[sheet] if sheet else wb.worksheets[0]
        rows = ws.iter_rows(values_only=True)
        header = [str(h).strip() if h is not None else "" for h in next(rows)]
        cols: dict[str, list] = {h: [] for h in header}
        for row in rows:
            if row is None or all(v is None or str(v).strip() == "" for v in row):
                continue
            for h, v in zip(header, row, strict=False):
                cols[h].append("" if v is None else v)
    finally:
        wb.close()
    return cols


def _to_float(v) -> float:
    if isinstance(v, bool):
        return float(v)
    if isinstance(v, (int, float)):
        return float(v)
    s = str(v).strip()
    if s == "":
        return math.nan
    low = s.lower()
    if low in _TRUE:
        return 1.0
    if low in _FALSE:
        return 0.0
    try:
        return float(s.replace(",", ""))
    except ValueError:
        raise ConfigError(f"not a number: {s[:40]!r}") from None


def _to_time(v) -> float:
    if isinstance(v, datetime):
        dt = v
    elif isinstance(v, (int, float)) and not isinstance(v, bool):
        return float(v)
    else:
        s = str(v).strip()
        if s == "":
            return math.nan
        try:
            return float(s)
        except ValueError:
            pass
        try:
            dt = datetime.fromisoformat(s)
        except ValueError:
            raise ConfigError(f"exposure time is not ISO 8601 or a number: {s[:40]!r}") from None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=UTC)
    return dt.timestamp()


def _agg(x: np.ndarray, inv: np.ndarray, n: int, how: str, first_idx: np.ndarray) -> np.ndarray:
    if how == "first":
        return x[first_idx]
    ok = ~np.isnan(x)
    if how == "sum":
        return np.bincount(inv, weights=np.where(ok, x, 0.0), minlength=n)
    if how == "mean":
        s = np.bincount(inv, weights=np.where(ok, x, 0.0), minlength=n)
        c = np.bincount(inv, weights=ok.astype(float), minlength=n)
        with np.errstate(invalid="ignore", divide="ignore"):
            return np.where(c > 0, s / np.maximum(c, 1), np.nan)
    out = np.full(n, -np.inf if how == "max" else np.inf)
    (np.maximum if how == "max" else np.minimum).at(out, inv[ok], x[ok])
    out[np.isinf(out)] = np.nan
    return out


def build_units(table: dict[str, list], exp: Experiment) -> UnitData:
    for col in (exp.unit, exp.variant):
        if col not in table:
            raise ConfigError(f"column {col!r} not found; columns are: {', '.join(table)}")
    ids_all = np.array([str(v).strip() for v in table[exp.unit]], dtype=object)
    labels_all = np.array([str(v).strip() for v in table[exp.variant]], dtype=object)
    rows_read = len(ids_all)
    known = np.isin(labels_all, list(exp.variants))
    unknown: dict[str, int] = {}
    for lab in labels_all[~known]:
        unknown[lab] = unknown.get(lab, 0) + 1
    keep = known & (ids_all != "")

    needed: dict[str, str] = {}
    for m in exp.metrics:
        for c in m.columns:
            needed.setdefault(c, m.unit_agg)
        if m.covariate:
            needed.setdefault(m.covariate, "first")
    for c in needed:
        if c not in table:
            raise ConfigError(f"metric column {c!r} not found; columns are: {', '.join(table)}")
    if exp.exposure and exp.exposure not in table:
        raise ConfigError(f"exposure column {exp.exposure!r} not found")

    idx = np.flatnonzero(keep)
    ids, labels = ids_all[idx], labels_all[idx]
    uniq, first_idx, inv = np.unique(ids.astype(str), return_index=True, return_inverse=True)
    n = len(uniq)
    names = list(exp.variants)
    code = np.array([names.index(lab) for lab in labels], dtype=int) if len(labels) else np.zeros(0, int)
    lo = np.full(n, len(names))
    hi = np.full(n, -1)
    np.minimum.at(lo, inv, code)
    np.maximum.at(hi, inv, code)
    mixed = lo != hi

    cols: dict[str, np.ndarray] = {}
    missing: dict[str, int] = {}
    for c, how in needed.items():
        raw = table[c]
        try:
            x = np.array([_to_float(raw[i]) for i in idx], dtype=float)
        except ConfigError as exc:
            raise ConfigError(f"column {c!r}: {exc}") from None
        nmiss = int(np.isnan(x).sum())
        if nmiss:
            missing[c] = nmiss
        cols[c] = _agg(x, inv, n, how, first_idx)
    exposure = None
    if exp.exposure:
        raw = table[exp.exposure]
        t = np.array([_to_time(raw[i]) for i in idx], dtype=float)
        exposure = _agg(t, inv, n, "min", first_idx)

    good = ~mixed
    variant = np.array(names, dtype=object)[lo[good]] if n else np.zeros(0, dtype=object)
    cols = {k: v[good] for k, v in cols.items()}
    if exposure is not None:
        exposure = exposure[good]

    # Units with no value for a metric column contribute 0 (sum/max) or are imputed below.
    imputed: dict[str, int] = {}
    for m in exp.metrics:
        for c in m.columns:
            cols[c] = np.nan_to_num(cols[c], nan=0.0)
        if m.covariate:
            x = cols[m.covariate]
            bad = np.isnan(x)
            if bad.any():
                imputed[m.covariate] = int(bad.sum())
                cols[m.covariate] = np.where(bad, np.nanmean(x) if (~bad).any() else 0.0, x)
    return UnitData(variant=variant, cols=cols, exposure=exposure, rows_read=rows_read, units=int(good.sum()),
                    dropped_mixed_units=int(mixed.sum()), dropped_unknown_rows=int((~known).sum()),
                    unknown_labels=unknown, missing_cells=missing, imputed_covariate=imputed)


def from_arrays(exp: Experiment, variant, cols: dict[str, np.ndarray], exposure=None) -> UnitData:
    """Build UnitData directly from unit-level arrays (used by the evaluation harness)."""
    variant = np.asarray(variant, dtype=object)
    return UnitData(variant=variant, cols={k: np.asarray(v, dtype=float) for k, v in cols.items()},
                    exposure=None if exposure is None else np.asarray(exposure, dtype=float),
                    rows_read=len(variant), units=len(variant))


def load_units(path: str | Path, exp: Experiment) -> UnitData:
    return build_units(read_table(path, exp.sheet), exp)
