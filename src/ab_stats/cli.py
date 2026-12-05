"""Command line: ab-stats plan | analyze | simulate-peeking | generate | eval."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from . import __version__, config, data, evaluate, export, memo, planning, report_html, sequential, synth
from .analyze import analyze


def _out_dir(p: str) -> Path:
    out = Path(p).expanduser()
    out.mkdir(parents=True, exist_ok=True)
    return out


def _split(s: str) -> tuple[float, float]:
    parts = [float(x) for x in s.replace(":", ",").split(",") if x.strip()]
    if len(parts) < 2 or any(x <= 0 for x in parts):
        raise argparse.ArgumentTypeError("split needs positive shares like 50,50 (control first)")
    total = sum(parts)
    return parts[0] / total, parts[1] / total


def cmd_plan(a: argparse.Namespace) -> int:
    kind, baseline, sd, mde, mde_type = a.kind, a.baseline, a.sd, a.mde, ("absolute" if a.absolute else "relative")
    alpha, power, split, daily, frac, comps = a.alpha, a.power, a.split, a.daily_traffic, a.traffic_fraction, 1
    if a.config:
        exp = config.load(a.config)
        pl, m = exp.planning, exp.primary
        kind = kind or m.kind
        baseline = baseline if baseline is not None else pl.baseline
        sd = sd if sd is not None else pl.sd
        mde = mde if mde is not None else pl.mde
        mde_type = "absolute" if a.absolute else pl.mde_type
        alpha = a.alpha if a.alpha_set else exp.alpha
        power = a.power if a.power_set else exp.power
        daily = daily if daily is not None else pl.daily_traffic
        frac = pl.traffic_fraction if a.traffic_fraction == 1.0 else a.traffic_fraction
        share_c = exp.variants[exp.control]
        split = (share_c, max(v for k, v in exp.variants.items() if k != exp.control))
        comps = len(exp.treatments)
    kind = kind or "binary"
    if baseline is None:
        print("error: --baseline is required (or set planning.baseline in the config)", file=sys.stderr)
        return 2
    rows = {}
    if a.n:
        ratio = split[1] / split[0]
        mde_abs = planning.mde_given_n(kind, baseline, a.n, alpha / comps, power, ratio, sd)
        rows["mde_given_n"] = {"n_control": a.n, "mde_abs": mde_abs, "mde_rel": mde_abs / baseline}
        print(f"With {a.n:,} control units: smallest detectable change {mde_abs:.6g} absolute "
              f"({mde_abs / baseline * 100:.2f}% relative) at {power * 100:.0f}% power, alpha {alpha / comps:.4g}.")
    if mde is not None:
        p = planning.plan(kind, baseline, mde, mde_type, alpha, power, split, sd, daily, frac, comps)
        rows["plan"] = p.to_dict()
        print(f"{kind} metric, baseline {baseline:g}, target {p.target:.6g} ({p.relative_mde * 100:+.2f}% relative), "
              f"alpha {p.alpha:.4g} two-sided, power {power:.0%}")
        print(f"  control: {p.n_control:,}   per treatment: {p.n_treatment:,}   total (all arms): {p.n_total:,}")
        if p.days:
            print(f"  runtime: {p.days} days at {p.daily_units:,.0f} units/day; round up to {p.weeks} full week(s)")
    if a.json:
        export.write_json(rows, Path(a.json).expanduser())
    return 0


def cmd_analyze(a: argparse.Namespace) -> int:
    exp = config.load(a.config)
    src = Path(a.data).expanduser() if a.data else config.data_path(exp)
    if src is None:
        print("error: give a data file or set experiment.data in the config", file=sys.stderr)
        return 2
    units = data.load_units(src, exp)
    result = analyze(units, exp, look=a.look, peeking_sims=a.peeking_sims)
    result["data"]["source"] = src.name
    out = _out_dir(a.out)
    paths = export.write_outputs(result, out)
    (out / "memo.md").write_text(memo.render(result), encoding="utf-8")
    if not a.no_html:
        (out / "report.html").write_text(report_html.render(result), encoding="utf-8")
    v = result["verdict"]
    print(f"{memo.VERDICT_LABEL[v['verdict']]}: {v['headline']}")
    for r in v["reasons"]:
        print(f"  - {r}")
    print(f"wrote {', '.join(p.name for p in paths.values())}, memo.md{'' if a.no_html else ', report.html'} to {out}")
    return 0


def cmd_peeking(a: argparse.Namespace) -> int:
    rows = sequential.simulate_peeking(a.looks, a.n, a.baseline, a.alpha, a.sims, a.seed, a.effect)
    print(f"A/A simulation: {a.n:,} units per arm, baseline {a.baseline}, {a.sims:,} runs per row, alpha {a.alpha}")
    head = f"{'looks':>5}  {'naive':>7}  {'OBF':>7}  {'Bonf':>7}"
    if a.effect:
        head += f"  {'pow naive':>9}  {'pow OBF':>8}  {'pow Bonf':>8}"
    print(head)
    for r in rows:
        line = f"{r.looks:>5}  {r.naive_fpr:>7.3f}  {r.obf_fpr:>7.3f}  {r.bonferroni_fpr:>7.3f}"
        if a.effect:
            line += f"  {r.naive_power:>9.3f}  {r.obf_power:>8.3f}  {r.bonferroni_power:>8.3f}"
        print(line)
    print("OBF = Lan-DeMets O'Brien-Fleming-type alpha spending, boundaries by seeded Monte Carlo; "
          "Bonferroni = alpha / looks at every look.")
    if a.out:
        out = _out_dir(a.out)
        export.write_json([r.to_dict() for r in rows], out / "peeking.json")
        export.write_csv([r.to_dict() for r in rows], out / "peeking.csv")
        print(f"wrote peeking.json, peeking.csv to {out}")
    return 0


def cmd_generate(a: argparse.Namespace) -> int:
    sc = synth.preset(a.scenario, a.n)
    g = synth.generate(sc, a.seed, sessions=a.grain == "session")
    out = _out_dir(a.out)
    name = f"{a.scenario}-{a.grain}.csv"
    rows = synth.write_csv(g, out / name, a.grain)
    (out / f"{a.scenario}.toml").write_text(synth.config_toml(sc, name, a.grain == "session"), encoding="utf-8")
    export.write_json({"scenario": a.scenario, "seed": a.seed, "grain": a.grain, "truth": g.truth},
                      out / f"{a.scenario}-truth.json")
    print(f"wrote {rows:,} {a.grain} rows to {out / name}, config {a.scenario}.toml, truth {a.scenario}-truth.json")
    return 0


def cmd_eval(a: argparse.Namespace) -> int:
    ev = evaluate.run(a.seeds, a.reps, a.draws, progress=lambda s: print(s, file=sys.stderr))
    out = _out_dir(a.out)
    export.write_json(ev, out / "eval.json")
    md = evaluate.markdown(ev)
    (out / "eval.md").write_text(md, encoding="utf-8")
    print(md)
    print(f"wrote eval.json and eval.md to {out} ({ev['seconds']}s)")
    return 0


class _Track(argparse.Action):
    """Store a value and remember that the user set it explicitly."""

    def __call__(self, parser, ns, values, option_string=None):
        setattr(ns, self.dest, values)
        setattr(ns, self.dest + "_set", True)


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(prog="ab-stats", description="A/B test planning and analysis (numpy only).")
    ap.add_argument("--version", action="version", version=f"ab-stats {__version__}")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("plan", help="sample size, MDE and runtime")
    p.add_argument("--config", help="experiment TOML (fills defaults from [experiment] and [planning])")
    p.add_argument("--kind", choices=["binary", "mean"])
    p.add_argument("--baseline", type=float, help="control conversion rate or mean")
    p.add_argument("--sd", type=float, help="standard deviation per unit (mean metrics)")
    p.add_argument("--mde", type=float, help="minimum detectable effect (relative by default)")
    p.add_argument("--absolute", action="store_true", help="treat --mde as an absolute change")
    p.add_argument("--alpha", type=float, default=0.05, action=_Track)
    p.add_argument("--power", type=float, default=0.8, action=_Track)
    p.add_argument("--split", type=_split, default=(0.5, 0.5), help="control,treatment shares, e.g. 50,50")
    p.add_argument("--daily-traffic", type=float, help="eligible units per day")
    p.add_argument("--traffic-fraction", type=float, default=1.0, help="share of traffic in the experiment")
    p.add_argument("--n", type=int, help="control-arm size: report the MDE for this n")
    p.add_argument("--json", help="also write the plan to this JSON file")
    p.set_defaults(func=cmd_plan, alpha_set=False, power_set=False)

    p = sub.add_parser("analyze", help="analyze an experiment file")
    p.add_argument("data", nargs="?", help="CSV or xlsx (defaults to experiment.data in the config)")
    p.add_argument("--config", required=True, help="experiment TOML")
    p.add_argument("--out", default="out", help="output folder (default: out)")
    p.add_argument("--look", type=int, help="interim look number when [sequential] looks > 1 (default: final)")
    p.add_argument("--peeking-sims", type=int, default=2000, help="A/A runs for the report's peeking panel (0 = skip)")
    p.add_argument("--no-html", action="store_true")
    p.set_defaults(func=cmd_analyze)

    p = sub.add_parser("simulate-peeking", help="false positives from repeated looks on A/A data")
    p.add_argument("--looks", type=int, nargs="+", default=[1, 2, 5, 10, 20])
    p.add_argument("--n", type=int, default=10000, help="units per arm at the final look")
    p.add_argument("--baseline", type=float, default=0.10)
    p.add_argument("--alpha", type=float, default=0.05)
    p.add_argument("--sims", type=int, default=4000)
    p.add_argument("--seed", type=int, default=1)
    p.add_argument("--effect", type=float, help="relative lift for a power comparison, e.g. 0.1")
    p.add_argument("--out", help="folder for peeking.json and peeking.csv")
    p.set_defaults(func=cmd_peeking)

    p = sub.add_parser("generate", help="write a synthetic experiment (data, config, truth)")
    p.add_argument("--scenario", choices=synth.SCENARIOS, default="effect")
    p.add_argument("--n", type=int, default=30000, help="units before any SRM loss")
    p.add_argument("--seed", type=int, default=1)
    p.add_argument("--grain", choices=["user", "session"], default="user")
    p.add_argument("--out", default="out/synthetic")
    p.set_defaults(func=cmd_generate)

    p = sub.add_parser("eval", help="evaluate the tool on synthetic experiments with known effects")
    p.add_argument("--seeds", type=int, nargs="+", default=[1, 2, 3])
    p.add_argument("--reps", type=int, default=200, help="replicates per scenario per seed")
    p.add_argument("--draws", type=int, default=4000, help="Monte Carlo draws for the Bayesian read")
    p.add_argument("--out", default="out/eval")
    p.set_defaults(func=cmd_eval)
    return ap


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        return args.func(args)
    except (config.ConfigError, FileNotFoundError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    finally:
        sys.stdout.flush()


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())

