import numpy as np
import pandas as pd

from resilient_roots.data.nass import median_planting
from resilient_roots.risk import trend as T


def test_degree_days_sine_method():
    # all below / all above the base
    assert T.degree_days_above(5, 9, 10) == 0
    assert np.isclose(T.degree_days_above(12, 20, 10), 6.0)
    # symmetric day around the base: area of a half sine above the line = W / pi
    assert np.isclose(T.degree_days_above(20, 30, 25), 5 / np.pi)
    # more heat -> more extreme degree days
    assert T.degree_days_above(20, 36, 29) > T.degree_days_above(20, 32, 29) > 0


def test_season_features_shapes_and_edd():
    tmax = np.full((2, 3, 10), 35.0)
    tmin = np.full((2, 3, 10), 23.0)
    pr = np.full((2, 3, 10), 2.0)
    f = T.season_features(tmax, tmin, pr)
    assert f["edd"].shape == (2, 3)
    assert np.allclose(f["prcp"], 20.0)
    assert np.allclose(f["gdd"] + f["edd"], 10 * 19.0)  # degree days above 10 C = mean - 10 per day
    assert (f["hot_days35"] == 10).all()


def _synthetic_panel(seed=0, slope=0.015, beta_edd=-0.006):
    rng = np.random.default_rng(seed)
    rows = []
    for c in range(60):
        base = rng.normal(5.0, 0.2)
        for y in range(2000, 2026):
            w = {k: rng.normal(0, 1) for k in ["gdd", "prcp", "prcp2", "winter_tmin", "plant50_doy"]}
            edd = rng.gamma(2, 30)
            ly = base + slope * (y - 2000) + beta_edd * edd + rng.normal(0, 0.03)
            rows.append({"fips": f"19{c:03d}", "state_fips": "19", "year": y, "program": "SURVEY",
                         "area_harvested": 1000.0, "edd": edd, **w, "log_yield": ly, "yield": np.exp(ly)})
    return pd.DataFrame(rows)


def test_first_difference_separates_trend_and_heat():
    p = _synthetic_panel()
    fd = T.fit_fd(p)
    assert abs(fd["coef"]["edd"] - (-0.006)) < 0.0005
    assert abs(fd["coef"]["trend_growth"] - 0.015) < 0.005
    lev = T.fit_levels(p)
    assert abs(lev["coef"]["edd"] - (-0.006)) < 0.0005


def test_trend_lines_recover_slope_after_weather_adjustment():
    p = _synthetic_panel(seed=1)
    fd = T.fit_fd(p)
    adj = T.weather_adjusted(p, fd["coef"])
    lines = T.trend_lines(p, adj)
    assert len(lines) == 60
    # log slope 1.5%/yr on ~150 bu -> roughly 2-3 bu/yr, positive and similar across counties
    assert lines["trend_slope"].between(1.0, 4.5).all()
    assert lines["trend_slope"].std() < lines["b_raw"].std() + 1e-9  # shrinkage never adds spread


def test_median_planting_interpolates():
    long = pd.DataFrame({"state_fips": "34", "state_alpha": "NJ", "year": 2020,
                         "week_ending": pd.to_datetime(["2020-04-26", "2020-05-03", "2020-05-10"]),
                         "pct_planted": [20, 40, 80]})
    out = median_planting(long)
    doy_may3 = pd.Timestamp("2020-05-03").dayofyear
    assert np.isclose(out["plant50_doy"].iloc[0], doy_may3 + 7 * 10 / 40)


def test_month_of_doy():
    m = T.month_of_doy(1, 365)
    assert m[0] == 1 and m[30] == 1 and m[31] == 2 and m[-1] == 12
    assert m[T.SEASON[0] - 1] == 4  # season starts 1 April
