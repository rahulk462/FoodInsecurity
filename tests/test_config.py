import pytest

from resilient_roots.config import PROJECT_ROOT, available_crops, load_crop, settings


def test_corn_is_default_active_crop():
    corn = load_crop("corn")
    assert corn.status == "active"
    assert corn.trials_source == "g2f"
    assert corn.agronomy["heat_stress_c"] == 35.0
    assert corn.raw_dir == PROJECT_ROOT / "data" / "raw" / "corn"


def test_every_crop_has_the_same_keys():
    for key in available_crops():
        c = load_crop(key)
        assert set(c.nass["short_desc"]) == {"yield", "area_harvested", "production"}
        assert {"gdd_base_c", "gdd_cap_c", "heat_stress_c", "flowering_window_days"} <= set(c.agronomy)


def test_unknown_crop():
    with pytest.raises(KeyError):
        load_crop("rice")


def test_settings_have_sources():
    s = settings()
    assert s["new_jersey"]["state_fips"] == "34"
    assert s["g2f"]["webdav_root"].endswith("/")
