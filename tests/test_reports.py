import pandas as pd

from resilient_roots.reports.county import _env, caveats, lede


def test_lede_handles_no_corn_and_out_of_range():
    assert "Little or no grain corn" in lede(pd.Series({"acres": 0}), {"yield_change": None})
    assert "beyond anything US corn counties saw" in lede(pd.Series({"acres": 500}), {"yield_change": None})
    assert "about 6% less" in lede(pd.Series({"acres": 500}), {"yield_change": -6.2})


def test_caveats_mention_small_population():
    k = caveats(pd.Series({"acres_source": "census of agriculture 2017/2022", "check_small_population": True,
                           "check_wide_model_spread": False}))
    assert any("Census of Agriculture" in x for x in k)
    assert any("5,000" in x for x in k)


def test_template_loads():
    assert _env().get_template("county.html.j2") is not None


def test_caveats_flag_adaptation_and_trend_assumption():
    k = caveats(pd.Series({"acres_source": "survey 2018-2025"}))
    assert any("losses could be smaller" in x for x in k)
    assert any("keep rising" in x for x in k)
