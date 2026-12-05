"""Run every check on one experiment and reach a plain-language verdict.

Order of operations:
1. Sample ratio mismatch (chi-square goodness of fit vs the configured split).
   A failed SRM check blocks the verdict: the arms are not comparable.
2. Each metric x treatment: frequentist test (CUPED-adjusted when the metric
   has a pre-period covariate), Bayesian summary.
3. Holm correction in two families: (primary metric x treatments) decides the
   verdict; (secondary metrics x treatments) is reported as exploratory.
   Guardrails are non-inferiority tests and are not corrected.
4. Guardrails: non-inferiority with a relative margin, using the two-sided
   (1 - alpha) CI (one-sided level alpha / 2).
5. Effect drift (novelty) check on the primary metric: early vs late exposure cohorts.
6. Verdict: ship / dont_ship / inconclusive, or blocked when SRM fails.
"""

from __future__ import annotations

import math
from dataclasses import asdict

import numpy as np

from . import bayes, planning, sequential
from .config import Experiment, Metric
from .data import UnitData
from .dist import chi2_sf, norm_ppf, norm_sf
from .multiple import holm
from .stats import Comparison, cuped_adjust, ratio_test, two_proportion, welch


def srm_check(units: UnitData, exp: Experiment) -> dict:
    names = list(exp.variants)
    obs = np.array([int(units.mask(v).sum()) for v in names], float)
    total = obs.sum()
    exp_share = np.array([exp.variants[v] for v in names])
    expected = total * exp_share
    if total == 0:
        raise ValueError("no units left after cleaning; check the variant labels and unit column")
    chi2 = float(((obs - expected) ** 2 / expected).sum())
    df = len(names) - 1
    p = chi2_sf(chi2, df)
    return {
        "chi2": chi2, "df": df, "p_value": p, "threshold": exp.srm_alpha, "failed": bool(p < exp.srm_alpha),
        "arms": [{"variant": v, "units": int(o), "expected": float(e), "share": float(o / total),
                  "expected_share": float(s)} for v, o, e, s in zip(names, obs, expected, exp_share, strict=True)],
    }


def _compare(m: Metric, units: UnitData, ctrl: np.ndarray, trt: np.ndarray, alpha: float,
             adjusted: dict[str, np.ndarray] | None = None) -> Comparison:
    if m.kind == "ratio":
        num, den = units.cols[m.numerator], units.cols[m.denominator]
        return ratio_test(num[ctrl], den[ctrl], num[trt], den[trt], alpha)
    y = adjusted[m.name] if adjusted and m.name in adjusted else units.cols[m.column]
    if m.kind == "binary" and not (adjusted and m.name in adjusted):
        return two_proportion(float(y[ctrl].sum()), int(ctrl.sum()), float(y[trt].sum()), int(trt.sum()), alpha)
    test = "Welch t (CUPED)" if adjusted and m.name in adjusted else "Welch t"
    return welch(y[ctrl], y[trt], alpha, test)


def _good(m: Metric, x: float) -> float:
    """Orient a change so positive means better."""
    return x if m.higher_is_better else -x


def _bayes(m: Metric, units: UnitData, ctrl, trt, comp: Comparison, exp: Experiment) -> bayes.BayesResult:
    if m.kind == "binary":
        y = units.cols[m.column]
        return bayes.beta_binomial(float(y[ctrl].sum()), int(ctrl.sum()), float(y[trt].sum()), int(trt.sum()),
                                   m.higher_is_better, exp.bayes_draws, exp.seed)
    return bayes.normal_approx(comp.control, comp.var_control, comp.treatment, comp.var_treatment,
                               m.higher_is_better, exp.bayes_draws, exp.seed)


def _check_binary(m: Metric, units: UnitData) -> None:
    y = units.cols[m.column]
    if not np.isin(y, (0.0, 1.0)).all():
        raise ValueError(f"binary metric {m.name!r} has values other than 0/1 after rolling up to units; "
                         f"set agg = 'max' or use kind = 'mean'")


def drift_check(m: Metric, units: UnitData, exp: Experiment, variant: str) -> dict | None:
    """Compare the primary effect for units exposed early vs late (split at the median exposure time)."""
    if units.exposure is None or m.kind == "ratio":
        return None
    ctrl_all, trt_all = units.mask(exp.control), units.mask(variant)
    t = units.exposure
    if np.isnan(t).all():
        return None
    cut = float(np.nanmedian(t[ctrl_all | trt_all]))
    halves = {}
    for name, sel in (("early", t <= cut), ("late", t > cut)):
        c, tr = ctrl_all & sel, trt_all & sel
        if c.sum() < 2 or tr.sum() < 2:
            return None
        halves[name] = _compare(m, units, c, tr, exp.alpha)
    e, late = halves["early"], halves["late"]
    se = math.sqrt(e.se**2 + late.se**2)
    z = (e.diff - late.diff) / se if se > 0 else 0.0
    p = 2 * norm_sf(abs(z))
    # Quartile cohorts for the chart.
    qs = np.nanquantile(t[ctrl_all | trt_all], [0, 0.25, 0.5, 0.75, 1.0])
    cohorts = []
    for i in range(4):
        sel = (t >= qs[i]) & ((t <= qs[i + 1]) if i == 3 else (t < qs[i + 1]))
        c, tr = ctrl_all & sel, trt_all & sel
        if c.sum() >= 2 and tr.sum() >= 2:
            cc = _compare(m, units, c, tr, exp.alpha)
            cohorts.append({"cohort": i + 1, "start": float(qs[i]), "end": float(qs[i + 1]), "rel": cc.rel,
                            "rel_low": cc.rel_low, "rel_high": cc.rel_high, "units": int(c.sum() + tr.sum())})
    shrinking = abs(_good(m, e.diff)) > abs(_good(m, late.diff)) and _good(m, e.diff) > 0
    return {"variant": variant, "metric": m.name, "split_time": cut, "early_rel": e.rel, "late_rel": late.rel,
            "early_diff": e.diff, "late_diff": late.diff, "z": z, "p_value": p, "threshold": exp.novelty_alpha,
            "flagged": bool(p < exp.novelty_alpha), "shrinking": bool(shrinking), "cohorts": cohorts}


def _plan_section(exp: Experiment, prim_rows: list[dict]) -> dict:
    m = exp.primary
    names = list(exp.variants)
    share_c = exp.variants[exp.control]
    share_t = max(exp.variants[v] for v in names if v != exp.control)
    pl = exp.planning
    out: dict = {"mde": pl.mde, "mde_type": pl.mde_type, "alpha": exp.alpha, "power": exp.power}
    control_value = prim_rows[0]["control_raw"] if prim_rows else math.nan
    baseline = pl.baseline if pl.baseline is not None else control_value
    out["baseline"] = baseline
    out["baseline_source"] = "config" if pl.baseline is not None else "observed control"
    if m.kind in ("binary", "mean") and baseline and not math.isnan(baseline):
        sd = pl.sd
        if m.kind == "mean" and not sd and prim_rows:
            sd = prim_rows[0]["sd_control_raw"]
            out["sd_source"] = "observed control"
        try:
            p = planning.plan(m.kind, baseline, pl.mde, pl.mde_type, exp.alpha, exp.power, (share_c, share_t), sd,
                              pl.daily_traffic, pl.traffic_fraction, comparisons=len(exp.treatments))
            out["required"] = p.to_dict()
        except ValueError as exc:
            out["required_error"] = str(exc)
    za, zb = norm_ppf(1 - exp.alpha / 2), norm_ppf(exp.power)
    out["observed"] = []
    for r in prim_rows:
        mde_abs = (za + zb) * r["se"]
        out["observed"].append({"variant": r["variant"], "n_control": r["n_control"], "n_treatment": r["n_treatment"],
                                "mde_abs": mde_abs,
                                "mde_rel": mde_abs / abs(r["control_value"]) if r["control_value"] else math.nan})
    return out


def analyze(units: UnitData, exp: Experiment, look: int | None = None, peeking_sims: int = 2000) -> dict:
    srm = srm_check(units, exp)
    for m in exp.metrics:
        if m.kind == "binary":
            _check_binary(m, units)
    ctrl = units.mask(exp.control)
    treatments = [v for v in exp.treatments if units.mask(v).sum() > 0]
    groups = [units.mask(v) for v in exp.variants]

    adjusted: dict[str, np.ndarray] = {}
    cuped_info: dict[str, dict] = {}
    if exp.cuped:
        for m in exp.metrics:
            if m.covariate and m.kind in ("binary", "mean"):
                adj, info = cuped_adjust(units.cols[m.column], units.cols[m.covariate], groups)
                adjusted[m.name] = adj
                cuped_info[m.name] = asdict(info)

    rows: list[dict] = []
    for m in exp.metrics:
        for v in treatments:
            trt = units.mask(v)
            raw = _compare(m, units, ctrl, trt, exp.alpha)
            used = _compare(m, units, ctrl, trt, exp.alpha, adjusted) if m.name in adjusted else raw
            b = _bayes(m, units, ctrl, trt, used, exp)
            sd_c = float(units.cols[m.column][ctrl].std(ddof=1)) if m.kind != "ratio" and ctrl.sum() > 1 else math.nan
            row = {
                "metric": m.name, "kind": m.kind, "role": m.role, "variant": v, "control": exp.control,
                "higher_is_better": m.higher_is_better, "test": used.test, "cuped": m.name in adjusted,
                "n_control": used.n_control, "n_treatment": used.n_treatment,
                "control_value": used.control, "treatment_value": used.treatment,
                "control_raw": raw.control, "treatment_raw": raw.treatment, "sd_control_raw": sd_c,
                "diff": used.diff, "se": used.se, "ci_low": used.ci_low, "ci_high": used.ci_high,
                "rel": used.rel, "rel_low": used.rel_low, "rel_high": used.rel_high,
                "stat": used.stat, "df": used.df, "p_value": used.p_value,
                "raw_diff": raw.diff, "raw_ci_low": raw.ci_low, "raw_ci_high": raw.ci_high, "raw_p_value": raw.p_value,
                "raw_rel": raw.rel, "raw_se": raw.se,
                "variance_reduction": 1 - (used.se / raw.se) ** 2 if m.name in adjusted and raw.se > 0 else None,
                "cuped_theta": cuped_info.get(m.name, {}).get("theta"),
                "cuped_corr": cuped_info.get(m.name, {}).get("corr"),
                "bayes_method": b.method, "prob_better": b.prob_better, "expected_loss_ship": b.expected_loss_ship,
                "expected_loss_keep": b.expected_loss_keep, "bayes_lift_low": b.lift_low, "bayes_lift_high": b.lift_high,
                "bayes_lift_mean": b.lift_mean,
            }
            rows.append(row)

    # Holm families
    for fam, pred in (("primary", lambda r: r["role"] == "primary"), ("secondary", lambda r: r["role"] == "secondary")):
        idx = [i for i, r in enumerate(rows) if pred(r)]
        adj = holm([rows[i]["p_value"] for i in idx])
        for i, a in zip(idx, adj, strict=True):
            rows[i]["family"] = fam
            rows[i]["holm_p"] = a
            rows[i]["significant"] = bool(a <= exp.alpha)
    for r in rows:
        if r["role"] == "guardrail":
            r["family"], r["holm_p"], r["significant"] = "guardrail", None, bool(r["p_value"] <= exp.alpha)

    # Sequential boundary for the primary decision when the config plans several looks.
    seq = None
    K = exp.sequential.looks
    if K > 1:
        k = look or K
        if not 1 <= k <= K:
            raise ValueError(f"look must be between 1 and {K}")
        a_seq = exp.alpha / max(1, len(treatments))
        bounds = sequential.boundaries(K, a_seq, exp.sequential.method, seed=exp.seed)
        seq = {"look": k, "looks": K, "method": exp.sequential.method, "alpha": a_seq, "boundaries": bounds,
               "boundary": bounds[k - 1], "final": k == K}
        for r in rows:
            if r["role"] == "primary":
                r["significant"] = bool(abs(r["stat"]) >= bounds[k - 1])
                r["boundary"] = bounds[k - 1]

    # Guardrails: non-inferiority on the relative change.
    guards = []
    for r in rows:
        if r["role"] != "guardrail":
            continue
        m = next(x for x in exp.metrics if x.name == r["metric"])
        margin = m.max_degradation
        if m.higher_is_better:
            worse, worse_low, worse_high = -r["rel"], -r["rel_high"], -r["rel_low"]
        else:
            worse, worse_low, worse_high = r["rel"], r["rel_low"], r["rel_high"]
        status = "pass" if worse_high < margin else ("fail" if worse_low > margin else "inconclusive")
        guards.append({"metric": m.name, "variant": r["variant"], "margin": margin, "worsening": worse,
                       "worsening_low": worse_low, "worsening_high": worse_high, "status": status,
                       "control_value": r["control_value"], "treatment_value": r["treatment_value"],
                       "higher_is_better": m.higher_is_better, "significant_harm": bool(r["significant"] and worse > 0)})

    prim = exp.primary
    prim_rows = [r for r in rows if r["role"] == "primary"]
    drift = [d for d in (drift_check(prim, units, exp, v) for v in treatments) if d]
    plan = _plan_section(exp, prim_rows)

    peeking = None
    if prim.kind == "binary" and peeking_sims > 0 and prim_rows:
        base = prim_rows[0]["control_raw"]
        if 0 < base < 1:
            rel_mde = exp.planning.mde if exp.planning.mde_type == "relative" else exp.planning.mde / base
            sim = sequential.simulate_peeking([1, 2, 5, 10], int(ctrl.sum()), base, exp.alpha, peeking_sims, exp.seed,
                                              effect=rel_mde if base * (1 + rel_mde) < 1 else None)
            peeking = {"baseline": base, "n_per_arm": int(ctrl.sum()), "relative_effect": rel_mde,
                       "rows": [p.to_dict() for p in sim]}

    verdict = decide(exp, srm, prim_rows, guards, drift, plan, seq, units)
    return {
        "experiment": {"name": exp.name, "control": exp.control, "variants": exp.variants, "alpha": exp.alpha,
                       "power": exp.power, "primary": prim.name, "cuped": exp.cuped, "seed": exp.seed},
        "data": {"rows_read": units.rows_read, "units": units.units, "dropped_mixed_units": units.dropped_mixed_units,
                 "dropped_unknown_rows": units.dropped_unknown_rows, "unknown_labels": units.unknown_labels,
                 "missing_cells": units.missing_cells, "imputed_covariate": units.imputed_covariate,
                 "exposure_start": _tmin(units.exposure, np.nanmin), "exposure_end": _tmin(units.exposure, np.nanmax)},
        "srm": srm, "metrics": rows, "guardrails": guards, "drift": drift, "plan": plan, "sequential": seq,
        "peeking": peeking, "verdict": verdict,
    }


def _tmin(t: np.ndarray | None, fn) -> float | None:
    if t is None or len(t) == 0 or np.isnan(t).all():
        return None
    return float(fn(t))


def _pct(x: float) -> str:
    return "n/a" if x is None or (isinstance(x, float) and math.isnan(x)) else f"{x * 100:+.2f}%"


def decide(exp: Experiment, srm: dict, prim_rows: list[dict], guards: list[dict], drift: list[dict], plan: dict,
           seq: dict | None, units: UnitData) -> dict:
    reasons: list[str] = []
    caveats: list[str] = []
    m = exp.primary
    if units.dropped_mixed_units:
        caveats.append(f"{units.dropped_mixed_units} units appeared in more than one variant and were dropped.")
    if units.dropped_unknown_rows:
        labels = ", ".join(f"{k!r} ({v})" for k, v in list(units.unknown_labels.items())[:5])
        caveats.append(f"{units.dropped_unknown_rows} rows had a variant label not in the config and were dropped: {labels}.")
    for col, n in units.imputed_covariate.items():
        caveats.append(f"Covariate {col!r} was missing for {n} units; filled with the mean (CUPED stays unbiased, "
                       f"variance reduction is smaller).")

    if srm["failed"]:
        arms = ", ".join(f"{a['variant']} {a['share'] * 100:.2f}% (expected {a['expected_share'] * 100:.2f}%)"
                         for a in srm["arms"])
        reasons.append(f"Sample ratio mismatch: chi-square p = {srm['p_value']:.2g} is below {srm['threshold']}. "
                       f"Observed split: {arms}. Assignment or logging is broken, so the arms are not comparable.")
        reasons.append("Fix the assignment or logging bug and rerun. Do not read the metric results below as evidence.")
        return {"verdict": "blocked", "variant": None, "headline": "No verdict: sample ratio mismatch",
                "reasons": reasons, "caveats": caveats}

    target_rel = plan["mde"] if plan["mde_type"] == "relative" else (
        plan["mde"] / plan["baseline"] if plan.get("baseline") else math.nan)
    status: dict[str, str] = {}
    for r in prim_rows:
        good_rel = _good(m, r["rel"])
        good_hi = _good(m, r["rel_high"]) if m.higher_is_better else _good(m, r["rel_low"])
        if r["significant"]:
            status[r["variant"]] = "win" if _good(m, r["diff"]) > 0 else "loss"
        elif not math.isnan(target_rel) and good_hi < target_rel:
            status[r["variant"]] = "flat"
        else:
            status[r["variant"]] = "unclear"
        r["_good_rel"] = good_rel

    g_by_v: dict[str, list[dict]] = {}
    for g in guards:
        g_by_v.setdefault(g["variant"], []).append(g)

    wins = [r for r in prim_rows if status[r["variant"]] == "win"]
    clean = [r for r in wins if all(g["status"] == "pass" for g in g_by_v.get(r["variant"], []))]
    failed = [r for r in wins if any(g["status"] == "fail" for g in g_by_v.get(r["variant"], []))]
    pval = "Holm-adjusted p" if len(prim_rows) > 1 else "p"
    test_note = (f"interim look {seq['look']} of {seq['looks']} uses the {seq['method']} boundary |z| >= {seq['boundary']:.3f}"
                 if seq else None)

    def describe(r: dict) -> str:
        p = r["holm_p"] if len(prim_rows) > 1 else r["p_value"]
        return (f"{r['variant']}: {m.name} {_pct(r['rel'])} relative (95% CI {_pct(r['rel_low'])} to {_pct(r['rel_high'])}), "
                f"{pval} = {p:.3g}{' with CUPED' if r['cuped'] else ''}")

    if clean:
        best = max(clean, key=lambda r: r["_good_rel"])
        verdict, variant = "ship", best["variant"]
        headline = f"Ship {variant}"
        reasons.append(f"The primary metric improved: {describe(best)}.")
        names = [g["metric"] for g in g_by_v.get(variant, [])]
        if names:
            reasons.append(f"Every guardrail ({', '.join(names)}) is within its allowed degradation.")
    elif failed:
        r = failed[0]
        bad = [g for g in g_by_v[r["variant"]] if g["status"] == "fail"]
        verdict, variant = "dont_ship", r["variant"]
        headline = f"Don't ship {variant}: a guardrail failed"
        reasons.append(f"The primary metric improved ({describe(r)}), but guardrails got worse than allowed: " + "; ".join(
            f"{g['metric']} worsened {_pct(g['worsening'])} (CI {_pct(g['worsening_low'])} to {_pct(g['worsening_high'])}), "
            f"allowed {g['margin'] * 100:.1f}%" for g in bad) + ".")
    elif wins:
        r = wins[0]
        unsure = [g for g in g_by_v[r["variant"]] if g["status"] != "pass"]
        verdict, variant = "inconclusive", r["variant"]
        headline = f"Inconclusive: {variant} won on {m.name} but a guardrail is unproven"
        reasons.append(f"The primary metric improved ({describe(r)}).")
        reasons.append("These guardrails could not rule out a larger degradation than allowed: " + "; ".join(
            f"{g['metric']} worst case {_pct(g['worsening_high'])} vs allowed {g['margin'] * 100:.1f}%" for g in unsure)
            + ". Run longer or accept the risk explicitly.")
    elif prim_rows and all(status[r["variant"]] in ("loss", "flat") for r in prim_rows):
        verdict, variant = "dont_ship", None
        headline = "Don't ship: no treatment beat control"
        for r in prim_rows:
            if status[r["variant"]] == "loss":
                reasons.append(f"{describe(r)}. The treatment made the primary metric worse.")
            else:
                reasons.append(f"{describe(r)}. The CI rules out the {target_rel * 100:.1f}% lift the test was "
                               f"planned to detect, so this is a well-measured null.")
    else:
        verdict, variant = "inconclusive", None
        headline = "Inconclusive: not enough evidence either way"
        for r in prim_rows:
            if status[r["variant"]] == "unclear":
                reasons.append(f"{describe(r)}. The CI still includes both no effect and the "
                               f"{target_rel * 100:.1f}% lift the test was planned for.")
            elif status[r["variant"]] == "loss":
                reasons.append(f"{describe(r)}. Worse than control.")
            else:
                reasons.append(f"{describe(r)}. Ruled out the planned lift.")

    if test_note:
        caveats.append(f"Sequential design: {test_note}. p-values shown are nominal.")
        if seq and not seq["final"] and verdict != "ship":
            caveats.append("This is an interim look: not crossing the boundary means keep running, not stop.")
    for d in drift:
        if d["flagged"]:
            caveats.append(f"Effect drift on {d['metric']} ({d['variant']}): early-exposed units saw {_pct(d['early_rel'])}, "
                           f"late-exposed units {_pct(d['late_rel'])} (p = {d['p_value']:.2g}). "
                           + ("This looks like a novelty effect; the long-run lift is likely closer to the late number."
                              if d["shrinking"] else
                              "The effect is changing over time; check for a learning effect or a mid-test change."))
    for r in prim_rows:
        if (r["prob_better"] > 0.95 and not r["significant"]) or (r["prob_better"] < 0.95 and r["significant"]
                                                                 and _good(m, r["diff"]) > 0):
            caveats.append(f"Bayesian and frequentist reads differ for {r['variant']}: P(better) = {r['prob_better']:.3f} "
                           f"vs {pval} = {(r['holm_p'] if len(prim_rows) > 1 else r['p_value']):.3g}. "
                           f"Treat the result as borderline.")
    req = plan.get("required")
    if req:
        for o in plan["observed"]:
            if o["n_control"] < req["n_control"]:
                caveats.append(f"{o['variant']}: control arm has {o['n_control']:,} units, below the planned "
                               f"{req['n_control']:,}. The test had less power than planned.")
    if len(prim_rows) > 1:
        caveats.append(f"{len(prim_rows)} treatments were compared with control; Holm correction applied to the primary metric.")
    caveats.append("Secondary metrics are exploratory (Holm-corrected within their own family) and do not drive the verdict.")
    for r in prim_rows:
        r.pop("_good_rel", None)
    return {"verdict": verdict, "variant": variant, "headline": headline, "reasons": reasons, "caveats": caveats}
