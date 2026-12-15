import numpy as np
import pandas as pd

from resilient_roots.nj.layer import haversine_miles, pantry_access


def test_haversine_one_degree_latitude():
    assert abs(haversine_miles(40.0, -74.0, 41.0, -74.0) - 69.1) < 0.5


def test_pantry_access_counts_far_residents():
    tracts = pd.DataFrame({"fips": ["34001", "34001"], "pop": [1000, 3000],
                           "lat": [40.0, 40.5], "lon": [-74.0, -74.0]})
    sites = pd.DataFrame({"lat": [40.0], "lon": [-74.01]})
    a = pantry_access(tracts, sites, pd.Series({"34001": 0.1})).set_index("fips")
    assert a.loc["34001", "pop_far"] == 3000
    assert np.isclose(a.loc["34001", "fi_far_est"], 300)
    assert np.isclose(a.loc["34001", "share_far"], 0.75)


def test_pantry_access_empty_without_sites():
    assert pantry_access(pd.DataFrame(), pd.DataFrame(), pd.Series(dtype=float)).empty
