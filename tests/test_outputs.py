import csv
import json
from pathlib import Path

import pytest

from ab_stats import cli, config, data, export, memo, report_html
from ab_stats.analyze import analyze

ROOT = Path(__file__).resolve().parents[1]


def test_guard():
    assert export.guard("=SUM(A1)") == "'=SUM(A1)"
    assert export.guard("+cmd") == "'+cmd"
    assert export.guard("@x") == "'@x"
    assert export.guard("-1.5") == "-1.5"
    assert export.guard("-2e-5") == "-2e-5"
    assert export.guard("plain") == "plain"
    assert export.guard(-3.0) == -3.0


def _hostile_result():
    exp = config.from_dict({
        "experiment": {"name": "</script><script>alert(1)</script>"},
        "variants": {"control": 1, "=HYPERLINK(\"x\")": 1},
        "metrics": [{"name": "=cmd|' /C calc'!A0", "kind": "binary", "column": "y", "role": "primary"}],
    })
    variants = ["control", "=HYPERLINK(\"x\")"] * 200
    ys = [0.0, 1.0, 1.0, 0.0] * 100
    u = data.from_arrays(exp, variants, {"y": ys})
    return analyze(u, exp, peeking_sims=200)


def test_csv_export_is_formula_safe(tmp_path):
    res = _hostile_result()
    export.write_outputs(res, tmp_path)
    with (tmp_path / "metrics.csv").open(encoding="utf-8", newline="") as fh:
        rows = list(csv.DictReader(fh))
    assert rows[0]["metric"].startswith("'=")
    assert rows[0]["variant"].startswith("'=")
    with (tmp_path / "srm.csv").open(encoding="utf-8", newline="") as fh:
        assert all(not r["variant"].startswith("=") for r in csv.DictReader(fh))
    json.loads((tmp_path / "results.json").read_text(encoding="utf-8"))


def test_report_is_self_contained_and_escaped():
    res = _hostile_result()
    html = report_html.render(res)
    assert html.count("</script>") == 2
    assert "http://" not in html and "https://" not in html
    assert "@import" not in html and "<link" not in html
    assert "prefers-color-scheme: dark" in html and 'data-theme="dark"' in html
    assert "prefers-reduced-motion" in html


def test_memo_markdown(written):
    cfg, csv_path, _ = written("srm", n=20000, seed=1)
    exp = config.load(cfg)
    res = analyze(data.load_units(csv_path, exp), exp, peeking_sims=0)
    md = memo.render(res)
    assert md.startswith("# Decision memo")
    assert "**Verdict: BLOCKED.**" in md
    assert "FAILED" in md


def test_cli_end_to_end(tmp_path, capsys):
    out = tmp_path / "gen"
    assert cli.main(["generate", "--scenario", "effect", "--n", "6000", "--seed", "2", "--out", str(out)]) == 0
    rep = tmp_path / "rep"
    assert cli.main(["analyze", "--config", str(out / "effect.toml"), "--out", str(rep), "--peeking-sims", "100"]) == 0
    for name in ("results.json", "metrics.csv", "guardrails.csv", "srm.csv", "memo.md", "report.html"):
        assert (rep / name).is_file(), name
    assert cli.main(["plan", "--config", str(out / "effect.toml")]) == 0
    assert "control: 14,751" in capsys.readouterr().out
    assert cli.main(["plan", "--baseline", "0.1", "--mde", "0.05", "--json", str(tmp_path / "plan.json")]) == 0
    assert json.loads((tmp_path / "plan.json").read_text(encoding="utf-8"))["plan"]["n_control"] > 50000
    assert cli.main(["simulate-peeking", "--looks", "1", "3", "--sims", "300", "--n", "2000",
                     "--out", str(tmp_path / "pk")]) == 0
    assert (tmp_path / "pk" / "peeking.csv").is_file()


def test_cli_errors_return_2(tmp_path, capsys):
    bad = tmp_path / "bad.toml"
    bad.write_text("[experiment]\nalpha = 0.9\n[variants]\ncontrol = 1\nt = 1\n", encoding="utf-8")
    assert cli.main(["analyze", "--config", str(bad), str(tmp_path / "missing.csv")]) == 2
    assert "error" in capsys.readouterr().err
    assert cli.main(["plan"]) == 2


def test_eval_smoke():
    from ab_stats import evaluate
    res = evaluate.run_seed(1, reps=2, draws=500)
    assert set(res["scenarios"]) >= {"null", "effect", "srm-5pct", "novelty", "three-arm-null"}
    assert 0.0 <= res["scenarios"]["srm-5pct"]["srm_flag"] <= 1.0
    assert res["scenarios"]["null"]["verdict_ship"] <= 1.0


@pytest.mark.parametrize("pattern", ["*.py", "*.md", "*.toml", "*.yml", "*.html", "*.txt", "*.csv", "*.json"])
def test_no_em_dash_in_repo(pattern):
    dash = chr(0x2014)
    skip = {".git", "out", ".venv", "__pycache__", ".pytest_cache", ".ruff_cache"}
    for p in ROOT.rglob(pattern):
        if skip & set(p.relative_to(ROOT).parts):
            continue
        assert dash not in p.read_text(encoding="utf-8", errors="ignore"), p
