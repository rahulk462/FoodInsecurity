import numpy as np
import pandas as pd

from resilient_roots.config import load_crop
from resilient_roots.envs.stress import portable_features, portable_features_array
from resilient_roots.risk.county import period_of


def test_vectorised_features_match_scalar():
    crop = load_crop("corn")
    rng = np.random.default_rng(3)
    tx = 15 + 15 * np.sin(np.linspace(0, np.pi, 12))[None, :] + rng.normal(0, 1, (4, 12))
    tn, pr = tx - 11, rng.uniform(1, 5, (4, 12))
    lat, fd = np.array([35.0, 40, 44, 47]), np.array([180.0, 196, 205, 212])
    arr = portable_features_array(tx, tn, pr, lat, fd, crop.agronomy, 2.8)
    for i in range(4):
        m = pd.DataFrame({"month": range(1, 13), "tmax_c": tx[i], "tmin_c": tn[i], "pr_mm_day": pr[i]})
        one = portable_features(m, lat[i], fd[i], crop, 2.8)
        for k, v in one.items():
            assert np.isclose(v, arr[k][i])


def test_period_of():
    p = period_of(np.array([1990, 1991, 2020, 2036, 2066, 2070, 2099]))
    assert p.tolist() == [None, "baseline", "baseline", "mid_century", None, "late_century", "late_century"]
