import numpy as np
import pandas as pd
import pytest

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
    assert set(df["program"]) == {"SURVEY"}
    w = nass.wide(df)
    assert "yield" in w.columns and len(w) == 3


def test_nass_census_params_jobs_and_derived_yield():
    corn = load_crop("corn")
    p = nass.query_params(corn, "production", 2022, "KEY", "CENSUS")
    assert p["source_desc"] == "CENSUS" and p["domain_desc"] == "TOTAL"
    jobs = nass.jobs(corn, {"years": [2020, 2021], "census_years": [2022]})
    assert ("SURVEY", "yield", 2021) in jobs
    assert ("CENSUS", "production", 2022) in jobs
    assert ("CENSUS", "yield", 2022) not in jobs  # the census has no yield item
    rows = lambda v: [{"Value": v, "state_fips_code": "34", "county_ansi": "019", "year": "2022",
                       "state_alpha": "NJ", "county_name": "HUNTERDON"}]
    long = pd.concat([nass.tidy(rows("10,000"), "area_harvested", "CENSUS"),
                      nass.tidy(rows("1,500,000"), "production", "CENSUS")], ignore_index=True)
    w = nass.wide(long, program="CENSUS")
    assert len(w) == 1 and w.loc[0, "yield"] == 150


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


def test_loca2_select_and_cloud_flag():
    files = [
        {"name": "a.nc", "pathOnDisk": "__s3__", "url": "https://sciencebase.usgs.gov/manager/item/x/file/y"},
        {"name": "meta.txt", "url": "https://www.sciencebase.gov/catalog/file/get/y?f=__disk__aa"},
    ]
    chosen = loca2.select(files, ["meta.txt", "a.nc"])
    assert [f["name"] for f in chosen] == ["meta.txt", "a.nc"]
    assert [loca2.is_cloud(f) for f in chosen] == [False, True]
    with pytest.raises(KeyError):
        loca2.select(files, ["missing.nc"])


def test_loca2_needs_token(monkeypatch):
    monkeypatch.delenv(loca2.TOKEN_ENV, raising=False)
    with pytest.raises(RuntimeError, match="SCIENCEBASE_TOKEN"):
        loca2.signed_links("item", ["a.nc"])


def test_html_page_is_not_a_payload(tmp_path):
    from resilient_roots.data.http import _looks_like_payload

    page = tmp_path / "x.nc"
    page.write_bytes(b"<!DOCTYPE html><html>captcha</html>")
    assert not _looks_like_payload(page, "application/octet-stream")
    data = tmp_path / "y.nc"
    data.write_bytes(b"CDF\x01")
    assert _looks_like_payload(data, "application/x-netcdf")


CHR_CSV = """State FIPS Code,County FIPS Code,5-digit FIPS Code,Name,Release Year,Food Insecurity raw value,Food Insecurity numerator,Food Insecurity CI low,Food Insecurity CI high
statecode,countycode,fipscode,county,year,v139_rawvalue,v139_numerator,v139_cilow,v139_cihigh
00,000,00000,United States,2025,0.135,44151000,,
34,000,34000,New Jersey,2025,0.12,1100000,,
34,011,34011,Cumberland County,2025,0.18,27000,,
34,013,34013,Essex County,2025,,,,
"""


def test_read_chr(tmp_path):
    p = tmp_path / "chr.csv"
    p.write_text(CHR_CSV)
    out = food_insecurity.read_chr(p, "v139", lag=3)
    assert list(out["fips"]) == ["34011", "34013"]
    assert out.loc[0, "fi_rate"] == 0.18 and out.loc[0, "data_year"] == 2022
    assert pd.isna(out.loc[1, "fi_rate"])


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


def test_ucsd_file_filters():
    from resilient_roots.data import loca2_ucsd as u

    assert u.is_monthly_series("pr.X.ssp245.r1i1p1f1.2015-2044.LOCA_16thdeg_v20240915.cent.monthly.nc", "cent")
    assert u.is_monthly_series("tasmax.X.ssp245.r1i1p1f1.2015-2044.LOCA_16thdeg_v20220413.monthly.cent.nc", "cent")
    assert not u.is_monthly_series("pr.X.ssp245.r1i1p1f1.2015-2044.LOCA_16thdeg_v20240915.cent.monthly.clim.nc", "cent")
    assert not u.is_monthly_series("tasmax.X.ssp245.r1i1p1f1.2015-2044.LOCA_16thdeg_v20220413.cent.nc", "cent")
    assert not u.is_monthly_series("tasmax.X.ssp245.r1i1p1f1.2015-2044.LOCA_16thdeg_v20220413.monthly.west105.nc", "west")
    periods = [[1991, 2020], [2036, 2065]]
    assert u.in_periods("a.1950-2014.b", periods) and not u.in_periods("a.2075-2100.b", periods)


def test_ucsd_units():
    from resilient_roots.data import loca2_ucsd as u

    col, v = u.to_units("tasmax", np.array([273.15]), "K")
    assert col == "tasmax_c" and v[0] == 0
    col, v = u.to_units("pr", np.array([1 / 86400]), "kg m-2 s-1")
    assert col == "pr_mm_day" and abs(v[0] - 1) < 1e-9
