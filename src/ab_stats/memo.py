"""Markdown decision memo."""

from __future__ import annotations

import math
from datetime import UTC, datetime

VERDICT_LABEL = {"ship": "SHIP", "dont_ship": "DON'T SHIP", "inconclusive": "INCONCLUSIVE", "blocked": "BLOCKED"}


def isnum(x) -> bool:
    return isinstance(x, (int, float)) and not isinstance(x, bool) and not math.isnan(x)


def pct(x, signed: bool = True, digits: int = 2) -> str:
    if not isnum(x):
        return "n/a"
    return f"{x * 100:+.{digits}f}%" if signed else f"{x * 100:.{digits}f}%"


def num(x, digits: int = 4) -> str:
    if not isnum(x):
        return "n/a"
    if abs(x) >= 1000:
        return f"{x:,.1f}"
    if abs(x) >= 1:
        return f"{x:.{min(digits, 3)}f}"
    return f"{x:.{digits}f}"


def pval(x) -> str:
    if not isnum(x):
        return "n/a"
    return "<0.0001" if x < 1e-4 else f"{x:.4f}"


def when(ts) -> str:
    return "n/a" if ts is None else datetime.fromtimestamp(ts, UTC).strftime("%Y-%m-%d")


def _md(s: str) -> str:
    return str(s).replace("|", "\\|").replace("\n", " ")


def _metric_table(rows: list[dict]) -> list[str]:
    out = ["| Metric | Variant | Control | Treatment | Relative lift (95% CI) | p | Holm p | CUPED var. cut | P(better) |",
           "|---|---|---:|---:|---|---:|---:|---:|---:|"]
    for r in rows:
        out.append(f"| {_md(r['metric'])} | {_md(r['variant'])} | {num(r['control_value'])} | {num(r['treatment_value'])} | "
                   f"{pct(r['rel'])} ({pct(r['rel_low'])} to {pct(r['rel_high'])}) | {pval(r['p_value'])} | "
                   f"{pval(r['holm_p']) if r.get('holm_p') is not None else '-'} | "
                   f"{pct(r['variance_reduction'], False, 1) if r['variance_reduction'] is not None else '-'} | "
                   f"{r['prob_better']:.3f} |")
    return out


def render(result: dict) -> str:
    v = result["verdict"]
    e = result["experiment"]
    d = result["data"]
    lines = [f"# Decision memo: {_md(e['name'])}", "",
             f"**Verdict: {VERDICT_LABEL[v['verdict']]}.** {_md(v['headline'])}", "",
             f"Primary metric: `{_md(e['primary'])}`. Control: `{_md(e['control'])}`. alpha = {e['alpha']}. "
             f"Units analyzed: {d['units']:,} ({d['rows_read']:,} rows read). "
             f"Exposure window: {when(d['exposure_start'])} to {when(d['exposure_end'])}.", "",
             "## Why", ""]
    lines += [f"- {_md(r)}" for r in v["reasons"]]
    if v["caveats"]:
        lines += ["", "## Caveats", ""] + [f"- {_md(c)}" for c in v["caveats"]]

    s = result["srm"]
    lines += ["", "## Sample ratio check", "",
              f"Chi-square = {s['chi2']:.3f}, df = {s['df']}, p = {pval(s['p_value'])} "
              f"(fails below {s['threshold']}): **{'FAILED' if s['failed'] else 'passed'}**.", "",
              "| Variant | Units | Expected | Share | Expected share |", "|---|---:|---:|---:|---:|"]
    lines += [f"| {_md(a['variant'])} | {a['units']:,} | {a['expected']:,.0f} | {pct(a['share'], False)} | "
              f"{pct(a['expected_share'], False)} |" for a in s["arms"]]

    prim = [r for r in result["metrics"] if r["role"] == "primary"]
    sec = [r for r in result["metrics"] if r["role"] == "secondary"]
    lines += ["", "## Primary metric", ""] + _metric_table(prim)
    if result.get("sequential"):
        q = result["sequential"]
        lines += ["", f"Sequential design: look {q['look']} of {q['looks']}, {q['method']} boundaries "
                      f"{', '.join(f'{b:.3f}' for b in q['boundaries'])} (|z| must reach {q['boundary']:.3f})."]
    if result["guardrails"]:
        lines += ["", "## Guardrails (non-inferiority)", "",
                  "| Guardrail | Variant | Worsening (95% CI) | Allowed | Status |", "|---|---|---|---:|---|"]
        lines += [f"| {_md(g['metric'])} | {_md(g['variant'])} | {pct(g['worsening'])} ({pct(g['worsening_low'])} to "
                  f"{pct(g['worsening_high'])}) | {pct(g['margin'], False, 1)} | {g['status']} |" for g in result["guardrails"]]
    if sec:
        lines += ["", "## Secondary metrics (exploratory)", ""] + _metric_table(sec)
    if result["drift"]:
        lines += ["", "## Effect drift (novelty check)", "",
                  "| Variant | Early-exposed lift | Late-exposed lift | p | Flagged |", "|---|---:|---:|---:|---|"]
        lines += [f"| {_md(x['variant'])} | {pct(x['early_rel'])} | {pct(x['late_rel'])} | {pval(x['p_value'])} | "
                  f"{'yes' if x['flagged'] else 'no'} |" for x in result["drift"]]
    p = result["plan"]
    lines += ["", "## Plan vs actual", ""]
    req = p.get("required")
    if req:
        lines.append(f"Planned: {req['n_control']:,} control units and {req['n_treatment']:,} per treatment to detect a "
                     f"{pct(req['relative_mde'], False, 1)} relative change from a baseline of {num(req['baseline'])} "
                     f"({p['baseline_source']}) with {req['power'] * 100:.0f}% power at alpha = {req['alpha']:.4g}"
                     + (f", about {req['days']} days ({req['weeks']} weeks) of traffic." if req.get("days") else "."))
    for o in p["observed"]:
        lines.append(f"- {_md(o['variant'])}: {o['n_control']:,} control / {o['n_treatment']:,} treatment units; "
                     f"smallest relative change detectable with {p['power'] * 100:.0f}% power at this size: "
                     f"{pct(o['mde_rel'], False)}.")
    if result.get("peeking"):
        pk = result["peeking"]
        lines += ["", "## Why not peek", "",
                  f"Simulated A/A tests at this size ({pk['n_per_arm']:,} per arm, baseline {num(pk['baseline'])}), "
                  f"{pk['rows'][0]['sims']:,} runs each:", "",
                  "| Looks | False positives, naive | O'Brien-Fleming spending | Bonferroni |", "|---:|---:|---:|---:|"]
        lines += [f"| {r['looks']} | {pct(r['naive_fpr'], False, 1)} | {pct(r['obf_fpr'], False, 1)} | "
                  f"{pct(r['bonferroni_fpr'], False, 1)} |" for r in pk["rows"]]
    lines += ["", "## Method notes", "",
              "- Binary metrics: two-proportion z test (pooled SE for the test, unpooled for the CI). Means: Welch t test. "
              "Ratio metrics: delta method on per-unit sums. Relative lift CIs use the delta method.",
              "- CUPED: y - theta * (x - mean x) with theta pooled across arms; the variance cut is "
              "1 - SE(adjusted)^2 / SE(raw)^2.",
              "- Bayesian: Beta(1, 1) prior with Monte Carlo for binary metrics, normal approximation for means and ratios. "
              "P(better) respects each metric's direction.",
              "- Guardrails pass when the upper end of the 95% CI of the worsening is below the allowed margin, "
              "fail when the lower end is above it.", ""]
    return "\n".join(lines)
