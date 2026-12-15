import numpy as np
import pandas as pd

from resilient_roots.analysis.tradeoff import (
    class_table,
    crossfit_mean_slope,
    retained_advantage,
    rg_stats,
    slope_sd_implied_by_rg,
)


def _sim(rho: float, n_h: int = 600, n_e: int = 24, noise: float = 1.0, seed: int = 0):
    """Hybrids with genetic values g_low, g_high correlated rho; env class 0/1 alternate."""
    rng = np.random.default_rng(seed)
    cov = [[1, rho], [rho, 1]]
    g = rng.multivariate_normal([0, 0], cov, n_h)
    envs = [f"E{j}" for j in range(n_e)]
    cls = pd.Series([j % 2 for j in range(n_e)], index=envs, dtype=float)
    S = pd.Series(np.where(cls == 1, 1.0, -1.0), index=envs)
    rows = []
    for i in range(n_h):
        for e in envs:
            rows.append({"hybrid": f"H{i}", "env": e, "year": 2020,
                         "dev": g[i, int(cls[e])] + rng.normal(0, noise), "S": S[e]})
    return pd.DataFrame(rows), cls


def test_rg_recovers_true_genetic_correlation():
    for rho in [1.0, 0.5]:
        dev, cls = _sim(rho)
        r = rg_stats(class_table(dev, cls))
        assert abs(r["rg"] - rho) < 0.12, (rho, r)
        assert r["r_raw"] < r["rg"] + 1e-9  # noise attenuates the raw correlation


def test_retained_advantage_near_one_without_gxe():
    dev, cls = _sim(1.0)
    ret = retained_advantage(class_table(dev, cls), n_boot=50)
    assert 0.8 < ret["retained_ratio"] < 1.2


def test_crossfit_has_no_spurious_correlation():
    dev, _ = _sim(1.0)  # level and slope independent (slope = 0 for all)
    cf = crossfit_mean_slope(dev, reps=4)
    assert abs(cf["r_crossfit"]) < 0.12


def test_implied_slope_sd_round_trip():
    va, sb, gap = 0.6, 0.3, 1.2
    h = gap / 2
    rg = (va - h ** 2 * sb ** 2) / (va + h ** 2 * sb ** 2)
    assert abs(slope_sd_implied_by_rg(rg, np.sqrt(va), gap) - sb) < 1e-9
