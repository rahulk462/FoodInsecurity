import geopandas as gpd
import numpy as np
import pandas as pd
from shapely.geometry import box

from resilient_roots.data.food_access import aggregate, assign_county


def _counties():
    return gpd.GeoDataFrame({"fips": ["09110", "34001"]},
                            geometry=[box(-73, 41, -72, 42), box(-75, 39, -74, 40)], crs=4326)


def test_aggregate_shares():
    t = pd.DataFrame({"tract": ["34001000100", "34001000200", "34001000300"], "pop": [1000, 3000, 0],
                      "lila": [1, 0, 0], "la_lowinc": [400.0, 0.0, 0.0]})
    a = aggregate(t, t["tract"].str[:5]).set_index("fips")
    assert a.loc["34001", "pop2010"] == 4000
    assert a.loc["34001", "n_lila_tracts"] == 1
    assert np.isclose(a.loc["34001", "lila_share"], 0.25)
    assert np.isclose(a.loc["34001", "la_lowinc_share"], 0.10)


def test_stale_county_codes_placed_by_point():
    # 09003 (old Hartford County) no longer exists; its tract falls in planning region 09110.
    t = pd.DataFrame({"tract": ["09003000100", "34001000100"]})
    pts = pd.DataFrame({"tract": ["09003000100"], "lat": [41.5], "lon": [-72.5]})
    f = assign_county(t, _counties(), points=pts)
    assert f.tolist() == ["09110", "34001"]
