import tomllib
from dataclasses import replace

import pytest

from ab_stats import config, data, synth


def units_for(sc: synth.Scenario, seed: int, exp: config.Experiment | None = None):
    g = synth.generate(sc, seed)
    exp = exp or config.from_dict(tomllib.loads(synth.config_toml(sc, "x.csv")))
    u = g.users
    cols = {k: v for k, v in u.items() if k not in ("variant", "exposure", "user_id")}
    return g, exp, data.from_arrays(exp, u["variant"], cols, u["exposure"])


@pytest.fixture
def make():
    def _make(name: str, n: int = 30000, seed: int = 1, **kw):
        sc = replace(synth.preset(name, n), **kw)
        return units_for(sc, seed)
    return _make


@pytest.fixture
def written(tmp_path):
    """Write a scenario to disk as CSV + TOML; return (config path, csv path, generated)."""
    def _write(name: str = "effect", n: int = 30000, seed: int = 7, grain: str = "user"):
        sc = synth.preset(name, n)
        g = synth.generate(sc, seed, sessions=grain == "session")
        csv_name = f"{name}-{grain}.csv"
        synth.write_csv(g, tmp_path / csv_name, grain)
        cfg = tmp_path / f"{name}-{grain}.toml"
        cfg.write_text(synth.config_toml(sc, csv_name, grain == "session"), encoding="utf-8")
        return cfg, tmp_path / csv_name, g
    return _write
