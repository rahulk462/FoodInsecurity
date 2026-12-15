import numpy as np
import pandas as pd

from resilient_roots.trials.clean import env_id, repeatability, robust_z, split_env


def test_env_id_standardises():
    s = env_id(pd.Series([" iah1a_2014", "DEH1_2020 "]))
    assert s.tolist() == ["IAH1A_2014", "DEH1_2020"]
    parts = split_env(s)
    assert parts["site"].tolist() == ["IAH1A", "DEH1"]
    assert parts["year"].tolist() == [2014, 2020]


def test_robust_z_flags_outlier():
    x = pd.Series([10, 10.5, 9.5, 10.2, 9.8, 30.0])
    z = robust_z(x)
    assert abs(z.iloc[-1]) > 3.5
    assert (z.iloc[:-1].abs() < 3.5).all()


def test_repeatability_high_when_reps_agree_and_zero_when_noise():
    rng = np.random.default_rng(0)
    g = rng.normal(0, 2, 40)
    good = pd.DataFrame({"hybrid": np.repeat(np.arange(40), 2),
                         "yield_mg_ha": np.repeat(g, 2) + rng.normal(0, 0.3, 80)})
    noise = pd.DataFrame({"hybrid": np.repeat(np.arange(40), 2),
                          "yield_mg_ha": rng.normal(10, 2, 80)})
    assert repeatability(good) > 0.9
    assert repeatability(noise) < 0.3
