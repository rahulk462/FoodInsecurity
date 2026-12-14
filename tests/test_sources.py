import pandas as pd

from resilient_roots.config import load_crop
from resilient_roots.data import food_insecurity, g2f, loca2, nass, nj_food_network, tiger


def test_tiger_url():
    assert tiger.county_url(2023, "500k") == (
        "https://www2.census.gov/geo/tiger/GENZ2023/shp/cb_2023_us_county_500k.zip"
    )


def test_nass_params_and_tidy():
    corn = load_crop("corn")
    p = nass.query_params(corn, "yield", 2020, "KEY")
    assert p["agg_level_desc"] == "COUNTY" and p["short_desc"].startswith("CORN, GRAIN - YIELD")
    rows = [
        {"Value": "181.2", "state_fips_code": "17", "county_ansi": "1", "year": "2020", "state_alpha": "IL", "county_name": "ADAMS"},
        {"Value": "1,234", "state_fips_code": "34", "county_ansi": "19", "year": "2020", "state_alpha": "NJ", "county_name": "HUNTERDON"},
        {"Value": " (D)", "state_fips_code": "34", "county_ansi": "13", "year": "2020", "state_alpha": "NJ", "county_name": "ESSEX"},
        {"Value": "99", "state_fips_code": "17", "county_ansi": "", "year": "2020", "state_alpha": "IL", "county_name": "OTHER (COMBINED) COUNTIES"},
    ]
    df = nass.tidy(rows, "yield")
    assert list(df["fips"]) == ["17001", "34019", "34013"]
    assert df.loc[1, "value"] == 1234
    assert df.loc[2, "suppressed"] and pd.isna(df.loc[2, "value"])
    w = nass.wide(df)
    assert "yield" in w.columns and len(w) == 3


PROPFIND = """<?xml version="1.0"?>
<D:multistatus xmlns:D="DAV:">
 <D:response><D:href>/dav-anon/root/Training_data/</D:href>
  <D:propstat><D:prop><D:resourcetype><D:collection/></D:resourcetype></D:prop></D:propstat></D:response>
 <D:response><D:href>/dav-anon/root/Training_data/1_Training_Trait_Data.csv</D:href>
  <D:propstat><D:prop><D:resourcetype/><D:getcontentlength>2048</D:getcontentlength></D:prop></D:propstat></D:response>
 <D:response><D:href>/dav-anon/root/Training_data/sub/</D:href>
  <D:propstat><D:prop><D:resourcetype><D:collection/></D:resourcetype></D:prop></D:propstat></D:response>
</D:multistatus>"""


def test_parse_propfind():
    entries = g2f.parse_propfind(PROPFIND)
    assert [e.is_dir for e in entries] == [True, False, True]
    assert entries[1].size == 2048


def test_loca2_select():
    files = [
        {"name": "counties_tasmax_ssp245.nc"},
        {"name": "counties_tasmax_ssp370.nc"},
        {"name": "counties_pr_historical.nc"},
        {"name": "README.xml"},
    ]
    names = [f["name"] for f in loca2.select(files, ["ssp245", "ssp585"], loca2.DEFAULT_PATTERNS)]
    assert names == ["counties_tasmax_ssp245.nc", "counties_pr_historical.nc"]


def test_food_insecurity_normalise():
    df = pd.DataFrame({
        "FIPS": [1001, 34019, 34000],
        "State": ["AL", "NJ", "NJ"],
        "Overall Food Insecurity Rate": [0.14, "8.5%", 0.1],
        "# of Food Insecure Persons Overall": [8000, 10000, 900000],
    })
    out = food_insecurity.normalise(df, year=2023)
    assert list(out["fips"]) == ["01001", "34019"]
    assert out["fi_rate"].round(4).tolist() == [0.14, 0.085]


def test_nj_network_template_flags_unverified_rows():
    df = nj_food_network.load()
    issues = nj_food_network.validate(df)
    assert len(df) >= 1
    assert (issues["column"] == "verified_on").any()
