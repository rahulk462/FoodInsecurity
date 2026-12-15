import numpy as np
import pandas as pd

from resilient_roots.config import load_crop
from resilient_roots.envs.stress import (expected_hot_days, gdd_daily, hargreaves_pet,
                                         portable_features, score, window_weights)


def test_gdd_clips_to_base_and_cap():
    assert gdd_daily(np.array([35.0]), np.array([5.0]))[0] == (30 + 10) / 2 - 10
    assert gdd_daily(np.array([8.0]), np.array([2.0]))[0] == 0


def test_hargreaves_summer_midwest_is_plausible():
    pet = hargreaves_pet(30.0, 18.0, 41.0, 196)
    assert 4.5 < float(pet) < 7.5  # mm/day, July in Iowa


def test_window_weights_cover_window_length():
    w = window_weights(196, 14)  # 15 July +/- 14 days
    days = (w * np.array([31, 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31])).sum()
    assert abs(days - 29) <= 1
    assert w[6] > 0.9 and w[5] == 0 and w[7] == 0


def test_hot_days_monotonic_in_temperature():
    cool, hot = expected_hot_days(np.array([28.0, 34.0]), 31, 35, 3.0)
    assert 0 <= cool < hot < 31


def test_portable_features_and_score_rank_hotter_drier_higher():
    crop = load_crop("corn")
    base = pd.DataFrame({"month": range(1, 13),
                         "tmax_c": [0, 3, 10, 17, 23, 28, 30, 29, 25, 18, 9, 2],
                         "tmin_c": [-10, -8, -2, 4, 10, 16, 18, 17, 12, 5, -1, -7],
                         "pr_mm_day": [1, 1, 2, 3, 4, 4, 3.5, 3.5, 3, 2, 2, 1]})
    hot = base.assign(tmax_c=base["tmax_c"] + 4, pr_mm_day=base["pr_mm_day"] * 0.5)
    f0 = portable_features(base, 41, 196, crop, tmax_sd=3)
    f1 = portable_features(hot, 41, 196, crop, tmax_sd=3)
    assert f1["heat_days_flower"] > f0["heat_days_flower"]
    assert f1["water_deficit_mm"] > f0["water_deficit_mm"]
    scaling = {"features": ["heat_days_flower", "tmax_flower_c", "water_deficit_mm"],
               "mean": {"heat_days_flower": 2, "tmax_flower_c": 29, "water_deficit_mm": 80},
               "sd": {"heat_days_flower": 3, "tmax_flower_c": 2.5, "water_deficit_mm": 90}}
    s = score(pd.DataFrame([f0, f1]), scaling)
    assert s.iloc[1] > s.iloc[0]
