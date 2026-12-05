"""Evaluation on synthetic experiments with known true effects.

The same author wrote the generator (synth.py) and the tool, so these numbers
show the statistics behave as designed on data that follows the generator's
assumptions. They are not evidence about real-world data.

Every replicate runs the real analysis path (analyze.analyze) on freshly
generated unit-level data. Scenarios:
- null: no effect anywhere. False positive rate should be near alpha, CI
  coverage near 95%.
- effect: conversion +10% relative (the planned MDE), sample size from the
  planner, so empirical power should be near the planned 80%.
- srm-1pct / srm-5pct: a logging bug drops 1% or 5% of treatment units (all
  non-converters). Measures SRM detection and what happens if you ignore it.
- novelty: no long-run effect, a boost that decays over the first days.
- guardrail-fail: a real primary win with page load 8% slower (allowed 3%).
- three-arm-null: two treatments, no effect; family-wise error with Holm vs none.
- peeking: A/A simulation with 1, 5 and 10 looks.
"""

from __future__ import annotations

import math
import time
import tomllib
from dataclasses import replace

import numpy as np

from . import config, data, planning, sequential, synth
from .analyze import analyze
from .dist import norm_ppf

TRUTH_KEY = {"conversion": "conversion", "revenue_per_user": "revenue", "minutes_engaged": "minutes",
             "click_through_rate": "ctr", "page_load_ms": "page_load_ms", "unsubscribe_rate": "unsubscribed"}


def _exp_for(sc: synth.Scenario, draws: int) -> config.Experiment:
    exp = config.from_dict(tomllib.loads(synth.config_toml(sc, "unused.csv")))
    exp.bayes_draws = draws
    return exp


def _units(g: synth.Generated, exp: config.Experiment) -> data.UnitData:
    u = g.users
    cols = {k: v for k, v in u.items() if k not in ("variant", "exposure", "user_id")}
    return data.from_arrays(exp, u["variant"], cols, u["exposure"])


def planned_n_total(alpha: float = 0.05, power: float = 0.8, base: float = 0.10, mde: float = 0.10) -> tuple[int, float]:
    p = planning.plan("binary", base, mde, "relative", alpha, power)
    return p.n_total, power


def theoretical_cuped(seed: int = 999, n: int = 400_000) -> dict[str, float]:
    """corr(y, x)^2 on one large null sample: the variance cut CUPED should reach."""
    g = synth.generate(replace(synth.preset("null"), n_units=n), seed)
    u = g.users
    return {name: float(np.corrcoef(u[y], u[x])[0, 1] ** 2)
            for name, y, x in (("conversion", "converted", "pre_orders"), ("revenue_per_user", "revenue", "pre_revenue"),
                               ("minutes_engaged", "minutes", "pre_minutes"))}


def _rate(xs: list[bool]) -> float:
    return float(np.mean(xs)) if xs else math.nan


def run_seed(seed: int, reps: int = 200, draws: int = 4000) -> dict:
    n_total, _ = planned_n_total()
    scen = {
        "null": synth.preset("null", n_total),
        "effect": synth.preset("effect", n_total),
        "srm-1pct": replace(synth.preset("srm", n_total), srm_drop=0.01),
        "srm-5pct": replace(synth.preset("srm", n_total), srm_drop=0.05),
        "novelty": synth.preset("novelty", n_total),
        "guardrail-fail": synth.preset("guardrail-fail", n_total),
        "three-arm-null": replace(synth.preset("three-arm", n_total), conversion_lift={}),
    }
    rng = np.random.default_rng(seed)
    out: dict = {"seed": seed, "reps": reps, "n_units": n_total, "scenarios": {}}
    for name, sc in scen.items():
        exp = _exp_for(sc, draws)
        acc: dict[str, list] = {}

        def add(key: str, val, acc=acc) -> None:
            acc.setdefault(key, []).append(val)

        for _ in range(reps):
            g = synth.generate(sc, int(rng.integers(0, 2**31 - 1)))
            res = analyze(_units(g, exp), exp, peeking_sims=0)
            v = res["verdict"]["verdict"]
            add("verdict_" + v, True)
            for other in ("ship", "dont_ship", "inconclusive", "blocked"):
                if other != v:
                    add("verdict_" + other, False)
            add("srm_flag", res["srm"]["failed"])
            for d in res["drift"]:
                add("drift_flag", d["flagged"])
            prim = [r for r in res["metrics"] if r["role"] == "primary"]
            add("any_primary_sig_raw", any(r["raw_p_value"] < exp.alpha for r in prim))
            add("any_primary_sig_holm", any(r["significant"] for r in prim))
            for r in res["metrics"]:
                key = f"{r['metric']}|{r['variant']}"
                add(f"sig_raw|{key}", r["raw_p_value"] < exp.alpha)
                add(f"sig|{key}", r["p_value"] < exp.alpha)
                add(f"bayes95|{key}", r["prob_better"] > 0.95)
                add(f"est_rel|{key}", r["rel"])
                if r["variance_reduction"] is not None:
                    add(f"vr|{key}", r["variance_reduction"])
                t = g.truth["arms"][r["variant"]]
                if not name.startswith("srm"):
                    tk = TRUTH_KEY[r["metric"]]
                    add(f"cover|{key}", r["ci_low"] <= t["diff"][tk] <= r["ci_high"])
                    add(f"cover_rel|{key}", r["rel_low"] <= t["rel"][tk] <= r["rel_high"])
                    if r["cuped"]:
                        add(f"cover_raw|{key}", r["raw_ci_low"] <= t["diff"][tk] <= r["raw_ci_high"])
            for gr in res["guardrails"]:
                add(f"guard_{gr['status']}|{gr['metric']}|{gr['variant']}", True)
                for st in ("pass", "fail", "inconclusive"):
                    if st != gr["status"]:
                        add(f"guard_{st}|{gr['metric']}|{gr['variant']}", False)
        summary: dict = {k: float(np.mean(v)) for k, v in acc.items()}
        summary["_truth"] = g.truth["arms"]
        out["scenarios"][name] = summary
    peek = sequential.simulate_peeking([1, 5, 10], n_per_arm=n_total // 2, baseline=0.10, alpha=0.05, sims=4000,
                                       seed=seed, effect=0.10)
    out["peeking"] = [p.to_dict() for p in peek]
    return out


def run(seeds: list[int], reps: int = 200, draws: int = 4000, progress=None) -> dict:
    t0 = time.time()
    per_seed = []
    for s in seeds:
        per_seed.append(run_seed(s, reps, draws))
        if progress:
            progress(f"seed {s} done in {time.time() - t0:.0f}s")
    plan = planning.plan("binary", 0.10, 0.10, "relative", 0.05, 0.8)
    theo = theoretical_cuped()
    return {"seeds": seeds, "reps_per_scenario_per_seed": reps, "planned": plan.to_dict(), "cuped_theory": theo,
            "per_seed": per_seed, "tables": tables(per_seed, plan, theo), "seconds": round(time.time() - t0, 1)}


def _pooled(per_seed: list[dict], scen: str, key: str) -> tuple[float, list[float]]:
    vals = [s["scenarios"][scen].get(key, math.nan) for s in per_seed]
    return float(np.nanmean(vals)), vals


def tables(per_seed: list[dict], plan: planning.Plan, theo: dict) -> dict:
    reps = per_seed[0]["reps"]
    n_runs = reps * len(per_seed)
    t: dict = {"runs_per_scenario": n_runs}

    def se(p: float) -> float:
        return math.sqrt(max(p * (1 - p), 1e-12) / n_runs)

    def row(label: str, scen: str, key: str, target: str) -> dict:
        m, vals = _pooled(per_seed, scen, key)
        return {"check": label, "scenario": scen, "pooled": m, "se": se(m), "per_seed": vals, "target": target}

    tr = "treatment"
    t["false_positives"] = [
        row("Conversion, CUPED z/t test", "null", f"sig|conversion|{tr}", "0.05"),
        row("Conversion, raw two-proportion z", "null", f"sig_raw|conversion|{tr}", "0.05"),
        row("Revenue per user, CUPED Welch", "null", f"sig|revenue_per_user|{tr}", "0.05"),
        row("Minutes engaged, CUPED Welch", "null", f"sig|minutes_engaged|{tr}", "0.05"),
        row("Click-through rate, delta method", "null", f"sig|click_through_rate|{tr}", "0.05"),
        row("Verdict = ship on a null", "null", "verdict_ship", "<= 0.05"),
        row("Bayesian P(better) > 0.95 on a null", "null", f"bayes95|conversion|{tr}", "0.05"),
        row("Three arms, any primary win, no correction", "three-arm-null", "any_primary_sig_raw", "about 0.10"),
        row("Three arms, any primary win, Holm", "three-arm-null", "any_primary_sig_holm", "<= 0.05"),
    ]
    t["power"] = [
        row("Conversion +10%, raw z test", "effect", f"sig_raw|conversion|{tr}", f"{plan.power:.2f} (planned)"),
        row("Conversion +10%, CUPED", "effect", f"sig|conversion|{tr}", f">= {plan.power:.2f}"),
        row("Minutes +3%, raw Welch", "effect", f"sig_raw|minutes_engaged|{tr}", "-"),
        row("Minutes +3%, CUPED Welch", "effect", f"sig|minutes_engaged|{tr}", "higher than raw"),
        row("CTR +3%, delta method", "effect", f"sig|click_through_rate|{tr}", "-"),
        row("Verdict = ship with a real +10% win", "effect", "verdict_ship", "-"),
    ]
    cov = []
    for scen in ("null", "effect", "novelty"):
        for metric in ("conversion", "revenue_per_user", "minutes_engaged", "click_through_rate", "page_load_ms",
                       "unsubscribe_rate"):
            cov.append(row(f"{metric}, {scen}, absolute CI", scen, f"cover|{metric}|{tr}", "0.95"))
    for metric in ("conversion", "click_through_rate"):
        cov.append(row(f"{metric}, effect, relative CI (delta)", "effect", f"cover_rel|{metric}|{tr}", "0.95"))
    t["coverage"] = cov
    t["cuped"] = []
    for metric in ("conversion", "revenue_per_user", "minutes_engaged"):
        m, vals = _pooled(per_seed, "null", f"vr|{metric}|{tr}")
        t["cuped"].append({"metric": metric, "pooled": m, "per_seed": vals, "theory": theo[metric]})
    t["srm"] = [
        row("SRM flagged, clean null data", "null", "srm_flag", "0.001"),
        row("SRM flagged, 1% of treatment lost", "srm-1pct", "srm_flag", "-"),
        row("SRM flagged, 5% of treatment lost", "srm-5pct", "srm_flag", "-"),
        row("Raw primary 'win' if SRM ignored, 1% lost", "srm-1pct", f"sig_raw|conversion|{tr}", "-"),
        row("Raw primary 'win' if SRM ignored, 5% lost", "srm-5pct", f"sig_raw|conversion|{tr}", "-"),
        row("Verdict = ship, 1% lost", "srm-1pct", "verdict_ship", "-"),
        row("Verdict = ship, 5% lost", "srm-5pct", "verdict_ship", "-"),
    ]
    nov_est, _ = _pooled(per_seed, "novelty", f"est_rel|conversion|{tr}")
    truth_nov = per_seed[0]["scenarios"]["novelty"]["_truth"][tr]["rel"]
    t["novelty"] = [
        row("Drift flagged, novelty scenario", "novelty", "drift_flag", "-"),
        row("Drift flagged, stable +10% effect", "effect", "drift_flag", "0.05"),
        row("Drift flagged, null", "null", "drift_flag", "0.05"),
        row("Verdict = ship on a novelty-only effect", "novelty", "verdict_ship", "-"),
        {"check": "Mean estimated conversion lift (novelty)", "pooled": nov_est,
         "true_in_window": truth_nov["conversion"], "true_long_run": truth_nov["conversion_long_run"]},
    ]
    t["guardrails"] = [
        row("page_load_ms fails (true +8%, allowed 3%)", "guardrail-fail", f"guard_fail|page_load_ms|{tr}", "high"),
        row("Verdict = don't ship despite the primary win", "guardrail-fail", "verdict_dont_ship", "-"),
        row("page_load_ms passes on null", "null", f"guard_pass|page_load_ms|{tr}", "high"),
        row("unsubscribe_rate passes on null (allowed 30%)", "null", f"guard_pass|unsubscribe_rate|{tr}", "-"),
    ]
    looks = [p["looks"] for p in per_seed[0]["peeking"]]
    t["peeking"] = []
    for i, k in enumerate(looks):
        r = {"looks": k}
        for f in ("naive_fpr", "obf_fpr", "bonferroni_fpr", "naive_power", "obf_power", "bonferroni_power"):
            r[f] = float(np.mean([s["peeking"][i][f] for s in per_seed]))
        r["sims"] = per_seed[0]["peeking"][i]["sims"] * len(per_seed)
        t["peeking"].append(r)
    return t


def _f(x: float, d: int = 3) -> str:
    return "n/a" if x is None or (isinstance(x, float) and math.isnan(x)) else f"{x:.{d}f}"


def markdown(ev: dict) -> str:
    t = ev["tables"]
    n = t["runs_per_scenario"]
    p = ev["planned"]
    seeds = ", ".join(str(s) for s in ev["seeds"])
    za = norm_ppf(0.975)
    lines = [f"Seeds {seeds}; {ev['reps_per_scenario_per_seed']} replicates per scenario per seed ({n} per scenario). "
             f"Each replicate: {ev['per_seed'][0]['n_units']:,} units, the planner's total for a +10% relative lift on a "
             f"10% baseline (alpha 0.05, power 0.80, {p['n_control']:,} per arm). SE = binomial standard error of the "
             f"pooled rate (a {za:.2f} SE band is the expected noise).", ""]

    def tbl(title: str, rows: list[dict]) -> None:
        lines.extend([f"### {title}", "", "| Check | Pooled | SE | Per seed | Target |", "|---|---:|---:|---|---|"])
        for r in rows:
            lines.append(f"| {r['check']} | {_f(r['pooled'])} | {_f(r['se'])} | {' / '.join(_f(v) for v in r['per_seed'])} | "
                         f"{r['target']} |")
        lines.append("")

    tbl("False positives on null data (alpha = 0.05)", t["false_positives"])
    tbl("Power on known effects", t["power"])
    tbl("95% CI coverage of the true effect", t["coverage"])
    lines.extend(["### CUPED variance reduction (null scenario)", "",
                  "| Metric | Achieved (pooled) | Per seed | Theory: corr(y, x)^2 on 400k units |", "|---|---:|---|---:|"])
    for r in t["cuped"]:
        lines.append(f"| {r['metric']} | {_f(r['pooled'])} | {' / '.join(_f(v) for v in r['per_seed'])} | {_f(r['theory'])} |")
    lines.append("")
    tbl("Sample ratio mismatch", t["srm"])
    nov = [r for r in t["novelty"] if "se" in r]
    tbl("Novelty / effect drift", nov)
    last = t["novelty"][-1]
    lines.extend([f"Mean estimated conversion lift in the novelty scenario: {_f(last['pooled'])}; true lift averaged over "
                  f"the exposure window: {_f(last['true_in_window'])}; true long-run lift: {_f(last['true_long_run'])}.", ""])
    tbl("Guardrails", t["guardrails"])
    lines.extend(["### Peeking (A/A and +10% effect, binary, Binomial batches)", "",
                  "| Looks | Naive FPR | OBF FPR | Bonferroni FPR | Naive power | OBF power | Bonferroni power | Sims |",
                  "|---:|---:|---:|---:|---:|---:|---:|---:|"])
    for r in t["peeking"]:
        lines.append(f"| {r['looks']} | {_f(r['naive_fpr'])} | {_f(r['obf_fpr'])} | {_f(r['bonferroni_fpr'])} | "
                     f"{_f(r['naive_power'])} | {_f(r['obf_power'])} | {_f(r['bonferroni_power'])} | {r['sims']:,} |")
    lines.append("")
    return "\n".join(lines)
