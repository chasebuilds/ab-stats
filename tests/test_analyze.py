import tomllib

import numpy as np
import pytest

from ab_stats import config, data, synth
from ab_stats.analyze import analyze


def _row(res, metric, variant="treatment"):
    return next(r for r in res["metrics"] if r["metric"] == metric and r["variant"] == variant)


def test_effect_scenario_ships(make):
    g, exp, units = make("effect", n=60000, seed=4)
    res = analyze(units, exp, peeking_sims=0)
    assert res["verdict"]["verdict"] == "ship"
    assert res["verdict"]["variant"] == "treatment"
    assert not res["srm"]["failed"]
    prim = _row(res, "conversion")
    true = g.truth["arms"]["treatment"]["diff"]["conversion"]
    assert prim["ci_low"] <= true <= prim["ci_high"]
    assert all(gr["status"] == "pass" for gr in res["guardrails"])


def test_srm_blocks_verdict(make):
    _, exp, units = make("srm", seed=2)
    res = analyze(units, exp, peeking_sims=0)
    assert res["srm"]["failed"]
    assert res["verdict"]["verdict"] == "blocked"
    assert "sample ratio mismatch" in res["verdict"]["reasons"][0].lower()


def test_guardrail_failure_stops_ship(make):
    _, exp, units = make("guardrail-fail", n=60000, seed=4)
    res = analyze(units, exp, peeking_sims=0)
    load = next(gr for gr in res["guardrails"] if gr["metric"] == "page_load_ms")
    assert load["status"] == "fail"
    assert res["verdict"]["verdict"] == "dont_ship"


def test_null_is_not_shipped(make):
    _, exp, units = make("null", seed=5)
    res = analyze(units, exp, peeking_sims=0)
    assert res["verdict"]["verdict"] in ("dont_ship", "inconclusive")


def test_three_arms_use_holm(make):
    _, exp, units = make("three-arm", n=45000, seed=3)
    res = analyze(units, exp, peeking_sims=0)
    prim = [r for r in res["metrics"] if r["role"] == "primary"]
    assert len(prim) == 2
    ps = sorted(r["p_value"] for r in prim)
    assert min(r["holm_p"] for r in prim) == pytest.approx(min(1, 2 * ps[0]))
    assert any("Holm" in c for c in res["verdict"]["caveats"])


def test_novelty_flagged_on_strong_decay(make):
    _, exp, units = make("novelty", n=120000, seed=1)
    res = analyze(units, exp, peeking_sims=0)
    d = res["drift"][0]
    assert d["flagged"] and d["shrinking"]
    assert d["early_rel"] > d["late_rel"]


def test_cuped_reduces_variance_and_keeps_estimate(make):
    _, exp, units = make("null", seed=8)
    res = analyze(units, exp, peeking_sims=0)
    m = _row(res, "minutes_engaged")
    assert m["cuped"] and m["variance_reduction"] > 0.3
    assert abs(m["diff"] - m["raw_diff"]) < 3 * m["raw_se"]


def test_session_grain_matches_user_grain(written):
    cfg_u, csv_u, _ = written("effect", n=8000, seed=3, grain="user")
    cfg_s, csv_s, _ = written("effect", n=8000, seed=3, grain="session")
    exp_u, exp_s = config.load(cfg_u), config.load(cfg_s)
    ru = analyze(data.load_units(csv_u, exp_u), exp_u, peeking_sims=0)
    rs = analyze(data.load_units(csv_s, exp_s), exp_s, peeking_sims=0)
    assert rs["data"]["rows_read"] > ru["data"]["rows_read"] == ru["data"]["units"] == rs["data"]["units"]
    for name in ("conversion", "click_through_rate", "unsubscribe_rate"):
        a, b = _row(ru, name), _row(rs, name)
        assert a["diff"] == pytest.approx(b["diff"], rel=1e-9, abs=1e-12)
        assert a["p_value"] == pytest.approx(b["p_value"], rel=1e-7)
    for name in ("revenue_per_user", "minutes_engaged", "page_load_ms"):  # rounded per session vs per user
        assert _row(ru, name)["diff"] == pytest.approx(_row(rs, name)["diff"], abs=0.05)


def test_dirty_rows_are_dropped_and_counted():
    exp = config.from_dict({
        "experiment": {"unit": "id", "variant": "arm", "exposure": "t"},
        "variants": {"control": 1, "treatment": 1},
        "metrics": [{"name": "conv", "kind": "binary", "column": "y", "role": "primary"}],
    })
    table = {"id": ["a", "a", "b", "c", "d", "e", "f", "g"],
             "arm": ["control", "treatment", "control", "treatment", "control", "treatment", "holdout", "control"],
             "t": ["2026-01-01T00:00:00Z", "2026-01-02", "2026-01-01", "", "1767225600", "2026-01-03", "x", "2026-01-04"],
             "y": ["1", "0", "yes", "no", "", "true", "1", "0"]}
    u = data.build_units(table, exp)
    assert u.dropped_mixed_units == 1  # "a" saw both arms
    assert u.dropped_unknown_rows == 1 and u.unknown_labels == {"holdout": 1}
    assert u.units == 5
    assert u.missing_cells == {"y": 1}
    assert sorted(u.cols["y"].tolist()) == [0, 0, 0, 1, 1]


def test_binary_metric_with_counts_is_rejected():
    exp = config.from_dict({"experiment": {}, "variants": {"control": 1, "treatment": 1},
                            "metrics": [{"name": "c", "kind": "binary", "column": "y", "role": "primary", "agg": "sum"}]})
    u = data.from_arrays(exp, ["control", "treatment"] * 10, {"y": np.array([0, 2] * 10, float)})
    with pytest.raises(ValueError, match="0/1"):
        analyze(u, exp, peeking_sims=0)


def test_interim_look_uses_boundary(make):
    sc = synth.preset("effect", 30000)
    raw = tomllib.loads(synth.config_toml(sc, "x.csv"))
    raw["sequential"] = {"looks": 4, "method": "obf"}
    exp = config.from_dict(raw)
    _, _, units = make("effect", seed=4)
    res = analyze(units, exp, look=1, peeking_sims=0)
    seq = res["sequential"]
    assert seq["look"] == 1 and seq["boundary"] > 3.5
    assert _row(res, "conversion")["significant"] == (abs(_row(res, "conversion")["stat"]) >= seq["boundary"])
    with pytest.raises(ValueError):
        analyze(units, exp, look=5, peeking_sims=0)


def test_ratio_metric_cannot_take_covariate():
    with pytest.raises(config.ConfigError, match="CUPED"):
        config.from_dict({"variants": {"control": 1, "t": 1}, "metrics": [
            {"name": "r", "kind": "ratio", "numerator": "a", "denominator": "b", "role": "primary", "covariate": "z"}]})


@pytest.mark.parametrize("raw, msg", [
    ({"variants": {"control": 1, "t": 1}, "metrics": []}, "primary"),
    ({"variants": {"a": 1, "b": 1}, "metrics": [{"name": "m", "kind": "binary", "column": "y", "role": "primary"}]}, "control"),
    ({"variants": {"control": 1, "t": 1}, "metrics": [{"name": "m", "kind": "binary", "column": "y", "role": "guardrail"},
                                                     {"name": "p", "kind": "binary", "column": "y", "role": "primary"}]},
     "max_degradation"),
    ({"experiment": {"bogus": 1}, "variants": {"control": 1, "t": 1}}, "unknown"),
])
def test_config_errors(raw, msg):
    with pytest.raises(config.ConfigError, match=msg):
        config.from_dict(raw)


def test_xlsx_input(tmp_path):
    openpyxl = pytest.importorskip("openpyxl")
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.append(["user_id", "variant", "converted"])
    rng = np.random.default_rng(0)
    for i in range(400):
        ws.append([f"u{i}", "control" if i % 2 else "treatment", int(rng.random() < 0.2)])
    path = tmp_path / "data.xlsx"
    wb.save(path)
    exp = config.from_dict({"experiment": {"exposure": None}, "variants": {"control": 1, "treatment": 1},
                            "metrics": [{"name": "conv", "kind": "binary", "column": "converted", "role": "primary"}]})
    u = data.load_units(path, exp)
    assert u.units == 400
    res = analyze(u, exp, peeking_sims=0)
    assert res["srm"]["p_value"] == pytest.approx(1.0)
