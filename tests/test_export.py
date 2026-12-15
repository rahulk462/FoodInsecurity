import json

import pytest

from resilient_roots.export.static import APP_DATA, _r


def test_round_helper_handles_nan():
    assert _r(float("nan")) is None and _r(1.234, 1) == 1.2


@pytest.mark.skipif(not (APP_DATA / "counties.geojson").exists(), reason="export not built")
def test_exported_geojson_is_valid_and_small():
    gj = json.loads((APP_DATA / "counties.geojson").read_text())
    assert gj["type"] == "FeatureCollection" and len(gj["features"]) > 3000
    p = gj["features"][0]["properties"]
    assert {"id", "n", "s", "fi"} <= set(p)
    assert (APP_DATA / "counties.geojson").stat().st_size < 3_000_000
