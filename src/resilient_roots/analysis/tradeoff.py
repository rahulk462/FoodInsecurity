"""Extra analysis: do stress-resilient hybrids give up yield? (D-1301..D-1306)

Question. Breeders often worry that hybrids which hold up under stress are the
ones that yield less in good years (a "yield-stability trade-off"), and that the
best hybrids for today's climate will not be the best in a hotter one. If that
were true, the hybrid choice for a county would have to change as its climate
changes. This module tests it on the 2014-2024 G2F trials with the Phase 4
stress index, and asks how much of the projected gap between "most" and
"least resilient" hybrids (Phase 7) comes from yield level versus stress
response.

Tests (all decided before looking at their results, D-1301):

1. Genetic correlation (r_g) between a hybrid's yield in low-stress and in
   high-stress environments. Yields are deviations from the environment mean.
   r_g = r(low, high) / sqrt(rel_low * rel_high), where each reliability is the
   Spearman-Brown corrected split-half correlation within the class. r_g = 1
   means stress does not re-rank hybrids at all; r_g near 0 or below means a
   strong trade-off. 95% interval: bootstrap over hybrids.
2. Placebo: the same estimator on random 50/50 splits of the environments, and
   on a structured but stress-free split (odd vs even years). This shows what
   r_g looks like when stress plays no role, so method bias is not mistaken for
   a finding. One-sided p = share of placebo r_g at or below the stress r_g.
3. Retained advantage: hybrids in the top 10% on one random half of their
   low-stress environments; their edge is measured on the other half (an
   independent replicate) and in the high-stress environments.
4. Cross-fitted mean vs slope: yield level from one random half of each
   hybrid's environments, Finlay-Wilkinson slope from the other half, so that
   shared noise cannot create (or hide) a correlation.
5. Robustness grid: other stress definitions (PC1, heat-only, deficit-only,
   classic environment-mean yield), extreme terciles, rain-fed trials only,
   within-year comparisons, a stricter minimum, and a leave-one-year-out
   jackknife.
6. Projected-gap decomposition: the Phase 7 gap between the 5 most and 5 least
   resilient hybrids, split into a level part (difference in adjusted mean)
   and a response part (difference in slope x county stress change). Plus the
   "break-even" stress shift at which a 1-SD better slope would be worth as
   much as a 1-SD higher yield level.

Two further hypotheses are checked and reported whatever they show
(``side_checks``): within-site (year-to-year) yield sensitivity to the stress
index versus the pooled one used for projections, and whether counties with
larger projected losses already have worse food access.
"""
from __future__ import annotations

import json

import numpy as np
import pandas as pd

from resilient_roots.config import PROCESSED_DIR, Crop

MIN_PER_CLASS = 4
N_BOOT = 500
N_PLACEBO = 200
TOP_SHARE = 0.10
SEED = 20261215


# ---------------------------------------------------------------- data
def deviations(he: pd.DataFrame, st: pd.DataFrame) -> pd.DataFrame:
    """Hybrid x environment yields as deviations from the environment mean."""
    s = st.dropna(subset=["stress_index"]).set_index("env")
    d = he[he["env"].isin(s.index)][["env", "hybrid", "year", "yield_mg_ha"]].copy()
    d["dev"] = d["yield_mg_ha"] - d.groupby("env")["yield_mg_ha"].transform("mean")
    d["S"] = d["env"].map(s["stress_index"])
    return d


def env_splits(st: pd.DataFrame) -> dict[str, pd.Series]:
    """Environment -> class (0 = low stress, 1 = high stress), NaN = not used."""
    s = st.dropna(subset=["stress_index"]).set_index("env").copy()
    z = lambda c: (s[c] - s[c].mean()) / s[c].std()
    heat = (z("heat_days_flower") + z("tmax_flower_c")) / 2
    med = lambda x: (x > x.median()).astype(float)

    def tercile(x):
        lo, hi = x.quantile([1 / 3, 2 / 3])
        return pd.Series(np.where(x <= lo, 0.0, np.where(x > hi, 1.0, np.nan)), index=x.index)

    rainfed = ~(s["irrigated"].astype(bool) | s["managed_stress"].astype(bool))
    out = {
        "main: stress index, median split": med(s["stress_index"]),
        "extreme terciles of stress index": tercile(s["stress_index"]),
        "rain-fed, non-managed trials only": med(s["stress_index"]).where(rainfed),
        "first principal component (PC1)": med(s["stress_pc1"]),
        "heat features only": med(heat),
        "water deficit only": med(z("water_deficit_mm")),
        "classic: low vs high environment-mean yield": (s["mean_yield"] < s["mean_yield"].median()).astype(float),
    }
    return out


# ---------------------------------------------------------------- r_g
def class_table(dev: pd.DataFrame, cls: pd.Series, min_n: int = MIN_PER_CLASS, seed: int = SEED,
                unit: str = "hybrid") -> pd.DataFrame:
    """Per unit (hybrid, or hybrid-year): mean deviation in each class and in two random halves."""
    x = dev.assign(c=dev["env"].map(cls)).dropna(subset=["c"])
    if unit == "hybrid-year":
        x = x.assign(unit=x["hybrid"] + "|" + x["year"].astype(str))
    else:
        x = x.assign(unit=x["hybrid"])
    n = x.groupby(["unit", "c"]).size().unstack(fill_value=0)
    keep = n.index[(n.reindex(columns=[0.0, 1.0], fill_value=0).min(axis=1) >= min_n)]
    x = x[x["unit"].isin(keep)].copy()
    rng = np.random.default_rng(seed)
    x["u"] = rng.random(len(x))
    x["half"] = (x.groupby(["unit", "c"])["u"].rank(method="first") % 2).astype(int)
    full = x.groupby(["unit", "c"])["dev"].mean().unstack()
    halves = x.groupby(["unit", "c", "half"])["dev"].mean().unstack(["c", "half"])
    t = pd.DataFrame({"m0": full[0.0], "m1": full[1.0],
                      "m0a": halves[(0.0, 0)], "m0b": halves[(0.0, 1)],
                      "m1a": halves[(1.0, 0)], "m1b": halves[(1.0, 1)],
                      "n0": n.loc[keep, 0.0], "n1": n.loc[keep, 1.0]})
    return t


def _sb(r: float) -> float:
    return 2 * r / (1 + r)


def rg_stats(t: pd.DataFrame) -> dict:
    v = t[["m0", "m1", "m0a", "m0b", "m1a", "m1b"]].to_numpy()
    c = np.corrcoef(v, rowvar=False)
    rel0, rel1 = _sb(c[2, 3]), _sb(c[4, 5])
    r = c[0, 1]
    return {"n": len(t), "r_raw": float(r), "rel_low": float(rel0), "rel_high": float(rel1),
            "rg": float(r / np.sqrt(rel0 * rel1)) if rel0 > 0 and rel1 > 0 else np.nan,
            "sd_low": float(t["m0"].std()), "sd_high": float(t["m1"].std())}


def bootstrap_rg(t: pd.DataFrame, n_boot: int = N_BOOT, seed: int = SEED) -> tuple[float, float]:
    rng = np.random.default_rng(seed)
    v = t[["m0", "m1", "m0a", "m0b", "m1a", "m1b"]].to_numpy()
    out = []
    for _ in range(n_boot):
        c = np.corrcoef(v[rng.integers(0, len(v), len(v))], rowvar=False)
        rel0, rel1 = _sb(c[2, 3]), _sb(c[4, 5])
        if rel0 > 0 and rel1 > 0:
            out.append(c[0, 1] / np.sqrt(rel0 * rel1))
    lo, hi = np.percentile(out, [2.5, 97.5])
    return float(lo), float(hi)


def placebo_rg(dev: pd.DataFrame, envs: pd.Index, n: int = N_PLACEBO, seed: int = SEED, **kw) -> np.ndarray:
    rng = np.random.default_rng(seed)
    out = []
    for i in range(n):
        cls = pd.Series((rng.permutation(len(envs)) < len(envs) // 2).astype(float), index=envs)
        out.append(rg_stats(class_table(dev, cls, seed=seed + i, **kw))["rg"])
    return np.array(out)


def year_jackknife(dev: pd.DataFrame, cls: pd.Series) -> pd.DataFrame:
    rows = []
    for y in sorted(dev["year"].unique()):
        r = rg_stats(class_table(dev[dev["year"] != y], cls))
        rows.append({"left_out_year": int(y), **r})
    return pd.DataFrame(rows)


# ---------------------------------------------------------------- retained advantage
def retained_advantage(t: pd.DataFrame, share: float = TOP_SHARE, n_boot: int = N_BOOT,
                       seed: int = SEED) -> dict:
    """Select on low-stress half A; measure on low-stress half B and on high stress."""
    def one(tt: pd.DataFrame) -> tuple[float, float, float, float]:
        cut = tt["m0a"].quantile(1 - share)
        top = tt[tt["m0a"] >= cut]
        pct_high = tt["m1"].rank(pct=True).loc[top.index].mean()
        return top["m0b"].mean(), top["m1"].mean(), top["m1"].mean() / top["m0b"].mean(), pct_high
    low_b, high, ratio, pct = one(t)
    rng = np.random.default_rng(seed)
    boots = np.array([one(t.iloc[rng.integers(0, len(t), len(t))]) for _ in range(n_boot)])
    lo, hi = np.percentile(boots[:, 2], [2.5, 97.5])
    return {"n_hybrids": len(t), "n_selected": round(share * len(t)),
            "edge_low_stress_replicate_mg_ha": float(low_b), "edge_high_stress_mg_ha": float(high),
            "retained_ratio": float(ratio), "retained_ratio_ci": [float(lo), float(hi)],
            "mean_percentile_under_high_stress": float(100 * pct)}


# ---------------------------------------------------------------- cross-fitted mean vs slope
def crossfit_mean_slope(dev: pd.DataFrame, min_half: int = 4, min_range: float = 0.5,
                        reps: int = 20, seed: int = SEED) -> dict:
    """corr(level from half A, slope from half B), averaged over random splits and both directions."""
    rng = np.random.default_rng(seed)
    d = dev[["hybrid", "S", "dev"]].copy()
    rs, ns = [], []
    for k in range(reps):
        d["half"] = (pd.Series(rng.random(len(d)), index=d.index)
                     .groupby(d["hybrid"]).rank(method="first") % 2).astype(int)
        g = d.groupby(["hybrid", "half"])
        n = g.size().unstack()
        mean = g["dev"].mean().unstack()
        sbar = g["S"].transform("mean")
        d["sc"] = d["S"] - sbar
        sxy = (d["sc"] * d["dev"]).groupby([d["hybrid"], d["half"]]).sum().unstack()
        sxx = (d["sc"] ** 2).groupby([d["hybrid"], d["half"]]).sum().unstack()
        rngS = g["S"].agg(lambda s: s.max() - s.min()).unstack()
        slope = sxy / sxx
        ok = (n.min(axis=1) >= min_half) & (rngS.min(axis=1) >= min_range)
        m, s = mean[ok], slope[ok]
        rs += [np.corrcoef(m[0], s[1])[0, 1], np.corrcoef(m[1], s[0])[0, 1]]
        ns.append(int(ok.sum()))
    # naive (same data) for comparison
    return {"r_crossfit": float(np.mean(rs)), "r_crossfit_sd_over_splits": float(np.std(rs)),
            "n_hybrids": int(np.median(ns)),
            "r_crossfit_ci_approx": [float(np.mean(rs) - 1.96 / np.sqrt(np.median(ns) - 3)),
                                     float(np.mean(rs) + 1.96 / np.sqrt(np.median(ns) - 3))]}


# ---------------------------------------------------------------- projected gap
def slope_sd_implied_by_rg(rg: float, sd_level: float, stress_gap: float) -> float:
    """SD of stress slopes consistent with r_g between two classes stress_gap apart.

    With g_low = a - b*h and g_high = a + b*h (h = half the gap between class mean
    stresses), r_g = (Va - h^2 Vb) / (Va + h^2 Vb), so Vb = Va (1 - r_g) / ((1 + r_g) h^2).
    """
    h = stress_gap / 2
    return float(np.sqrt(max(sd_level ** 2 * (1 - rg) / ((1 + rg) * h ** 2), 0.0)))


def projected_gap(crop: Crop) -> dict:
    """Split the Phase 7 most-vs-least-resilient gap into level and stress-response parts."""
    d = crop.processed_dir
    fw = pd.read_parquet(d / "resilience" / "hybrid_resilience.parquet")
    risk = pd.read_parquet(d / "risk" / "county_risk.parquet")
    st = pd.read_parquet(d / "env_stress.parquet").dropna(subset=["stress_index"])
    he = pd.read_parquet(d / "hybrid_env.parquet")
    env_mu = he.groupby("env")["yield_mg_ha"].mean()
    s_bar = float(st.set_index("env")["stress_index"].reindex(env_mu.index).mean())
    from resilient_roots.risk.county import hybrid_panel
    panel = hybrid_panel(crop)
    top, bot = panel[panel["group"] == "most resilient"], panel[panel["group"] == "least resilient"]
    da = float(top["adj_mean"].mean() - bot["adj_mean"].mean())
    db = float(top["fw_slope"].mean() - bot["fw_slope"].mean())
    rows = []
    corn = risk[(risk["acres"] > 0) & risk["in_trial_range"]]
    for (sc, pe), g in corn.groupby(["scenario", "period"]):
        s_med = float(g["stress_index"].median())
        dS = float(g["delta_stress"].median()) if pe != "baseline" else 0.0
        level, resp = da, db * (s_med - s_bar)
        rows.append({"scenario": sc, "period": pe, "median_county_stress": s_med,
                     "median_delta_stress": dS, "gap_mg_ha": level + resp, "level_part": level,
                     "response_part": resp, "level_share": level / (level + resp),
                     "response_part_of_change": db * dS})
    # break-even: true SDs of level and slope among hybrids with slopes
    ok = fw.dropna(subset=["fw_slope"])
    rep6 = json.loads((d / "resilience" / "resilience_report.json").read_text())
    tau = float(np.sqrt(rep6["slope_true_variance_tau2"]))
    return {"panel_level_diff_mg_ha": da, "panel_slope_diff": db, "trial_mean_stress": s_bar,
            "by_scenario": rows, "sd_adj_mean_observed": float(ok["adj_mean"].std()),
            "sd_slope_true": tau}


def level_true_sd(dev: pd.DataFrame, min_n: int = 8) -> float:
    """Reliability-corrected SD of hybrid yield level (split halves, Spearman-Brown)."""
    x = dev.copy()
    rng = np.random.default_rng(SEED)
    x["half"] = (pd.Series(rng.random(len(x)), index=x.index).groupby(x["hybrid"]).rank(method="first") % 2)
    n = x.groupby("hybrid").size()
    x = x[x["hybrid"].map(n) >= min_n]
    h = x.groupby(["hybrid", "half"])["dev"].mean().unstack()
    full = x.groupby("hybrid")["dev"].mean()
    rel = _sb(h.corr().iloc[0, 1])
    return float(full.std() * np.sqrt(rel))


# ---------------------------------------------------------------- side checks
def side_checks(crop: Crop) -> dict:
    import statsmodels.formula.api as smf
    from scipy import stats
    d = crop.processed_dir
    st = pd.read_parquet(d / "env_stress.parquet").dropna(subset=["stress_index"]).copy()
    st["site"] = st["site"].astype(str)
    codes = st["site"].astype("category").cat.codes
    out = {"within_site": []}
    for label, f in [("pooled (used for projections)", "mean_yield ~ stress_index"),
                     ("site fixed effects", "mean_yield ~ stress_index + C(site)"),
                     ("site + year fixed effects", "mean_yield ~ stress_index + C(site) + C(year)")]:
        m = smf.ols(f, st).fit(cov_type="cluster", cov_kwds={"groups": codes})
        out["within_site"].append({"model": label, "slope": float(m.params["stress_index"]),
                                   "se": float(m.bse["stress_index"]),
                                   "p": float(m.pvalues["stress_index"]), "n_envs": int(m.nobs)})
    ov = pd.read_parquet(d / "overlay" / "county_overlay.parquet")
    fa = pd.read_parquet(PROCESSED_DIR / "food_access.parquet")
    rows = []
    for (sc, pe), g in ov[ov["in_trial_range"] & (ov["acres"] > 0)].groupby(["scenario", "period"]):
        if "la_lowinc_share" not in g.columns:  # the overlay already carries it since Phase 8 (PR 19)
            g = g.merge(fa[["fips", "la_lowinc_share"]], on="fips", how="left")
        g = g.dropna(subset=["la_lowinc_share", "fi_rate"])
        loss = -g["trial_yield_change_pct"]
        dm = lambda v, st=g["state_abbr"]: v - v.groupby(st).transform("mean")
        for var in ["la_lowinc_share", "fi_rate"]:
            rho = stats.spearmanr(loss, g[var])
            rows.append({"scenario": sc, "period": pe, "measure": var, "n": len(g),
                         "spearman_national": float(rho.statistic), "p_national": float(rho.pvalue),
                         "pearson_within_state": float(np.corrcoef(dm(loss), dm(g[var]))[0, 1])})
    out["exposure_vs_food"] = rows
    return out


# ---------------------------------------------------------------- driver
def build(crop: Crop, write: bool = True) -> dict:
    d = crop.processed_dir
    he = pd.read_parquet(d / "hybrid_env.parquet")
    st = pd.read_parquet(d / "env_stress.parquet")
    dev = deviations(he, st)
    splits = env_splits(st)
    main_key = "main: stress index, median split"
    main = splits[main_key]

    grid = []
    for name, cls in splits.items():
        t = class_table(dev, cls)
        r = rg_stats(t)
        r["rg_ci"] = list(bootstrap_rg(t))
        grid.append({"split": name, **r})
    for name, kw in [("within-year (hybrid-year units, >= 2 per class)", {"unit": "hybrid-year", "min_n": 2}),
                     ("stricter minimum (>= 8 per class)", {"min_n": 8})]:
        t = class_table(dev, main, **kw)
        r = rg_stats(t)
        r["rg_ci"] = list(bootstrap_rg(t))
        grid.append({"split": name, **r})
    grid = pd.DataFrame(grid)

    envs = main.index
    plc = placebo_rg(dev, envs)
    s = st.dropna(subset=["stress_index"]).set_index("env")
    parity = (s["year"] % 2).astype(float)
    t_par = class_table(dev, parity)
    par = rg_stats(t_par)
    par["rg_ci"] = list(bootstrap_rg(t_par))
    rg_main = float(grid.loc[grid["split"] == main_key, "rg"].iloc[0])
    plc_wy = placebo_rg(dev, envs, n=N_PLACEBO // 2, unit="hybrid-year", min_n=2)
    jk = year_jackknife(dev, main)
    t_main = class_table(dev, main)
    ret = retained_advantage(t_main)
    cf = crossfit_mean_slope(dev)
    gap = projected_gap(crop)
    gap["sd_level_true"] = level_true_sd(dev)
    gap["break_even_stress_shift"] = gap["sd_level_true"] / gap["sd_slope_true"]
    x = dev.assign(c=dev["env"].map(main)).dropna(subset=["c"])
    s_gap = float(x.groupby("c")["S"].mean().diff().iloc[-1])
    # within-year r_g is free of hybrid x year confounding, so use it for the implied slope SD
    rg_wy = float(grid.loc[grid["split"].str.startswith("within-year"), "rg"].iloc[0])
    gap["class_stress_gap"] = s_gap
    gap["sd_slope_implied_by_within_year_rg"] = slope_sd_implied_by_rg(rg_wy, gap["sd_level_true"], s_gap)
    gap["break_even_stress_shift_rg_implied"] = gap["sd_level_true"] / gap["sd_slope_implied_by_within_year_rg"]
    for r in gap["by_scenario"]:
        S = r["median_county_stress"] - gap["trial_mean_stress"]
        r["slope_value_vs_level_fw"] = gap["sd_slope_true"] * abs(S) / gap["sd_level_true"]
        r["slope_value_vs_level_rg"] = gap["sd_slope_implied_by_within_year_rg"] * abs(S) / gap["sd_level_true"]
        # value of a 1-SD better slope against the projected *change* in stress only
        # (avoids the LOCA2-vs-trial-weather level bias, D-705), relative to a 1-SD better level
        dS = r["median_delta_stress"]
        r["change_slope_value_vs_level_fw"] = gap["sd_slope_true"] * dS / gap["sd_level_true"]
        r["change_slope_value_vs_level_rg"] = gap["sd_slope_implied_by_within_year_rg"] * dS / gap["sd_level_true"]
    side = side_checks(crop)

    report = {
        "question": "Do stress-resilient hybrids give up yield, and does stress re-rank hybrids?",
        "rg_main": rg_main,
        "rg_main_ci": grid.loc[grid["split"] == main_key, "rg_ci"].iloc[0],
        "placebo_random_split": {"median": float(np.median(plc)), "p2_5": float(np.percentile(plc, 2.5)),
                                 "p97_5": float(np.percentile(plc, 97.5)), "n": len(plc),
                                 "one_sided_p_stress_below_placebo": float((np.sum(plc <= rg_main) + 1) / (len(plc) + 1))},
        "placebo_odd_even_years": par,
        "placebo_random_split_within_year": {
            "median": float(np.median(plc_wy)), "p2_5": float(np.percentile(plc_wy, 2.5)),
            "p97_5": float(np.percentile(plc_wy, 97.5)), "n": len(plc_wy),
            "rg_within_year_stress": float(grid.loc[grid["split"].str.startswith("within-year"), "rg"].iloc[0]),
            "one_sided_p": float((np.sum(plc_wy <= grid.loc[grid["split"].str.startswith("within-year"), "rg"].iloc[0]) + 1)
                                 / (len(plc_wy) + 1))},
        "year_jackknife_rg_range": [float(jk["rg"].min()), float(jk["rg"].max())],
        "retained_advantage_top10": ret,
        "crossfit_level_vs_slope": cf,
        "projected_gap": gap,
        "side_checks": side,
        "robustness_grid": grid.to_dict("records"),
    }
    if write:
        out = d / "discovery"
        out.mkdir(parents=True, exist_ok=True)
        grid.to_csv(out / "rg_robustness.csv", index=False)
        jk.to_csv(out / "rg_year_jackknife.csv", index=False)
        pd.DataFrame({"placebo_rg": plc}).to_csv(out / "rg_placebo.csv", index=False)
        t_main.to_csv(out / "hybrid_low_high_means.csv")
        (out / "tradeoff_report.json").write_text(json.dumps(report, indent=2, default=float))
        plot_main(t_main, grid, plc, rg_main, par["rg"], out / "tradeoff.png")
        plot_value(gap, out / "stability_value.png")
    return {"report": {k: report[k] for k in ["rg_main", "rg_main_ci", "placebo_random_split",
                                                "retained_advantage_top10", "crossfit_level_vs_slope"]},
            "full": report}


def plot_main(t: pd.DataFrame, grid: pd.DataFrame, plc: np.ndarray, rg_main: float, rg_par: float, path) -> None:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    fig, axes = plt.subplots(1, 3, figsize=(13, 4.2), dpi=150, gridspec_kw={"width_ratios": [1.1, 1.0, 1.25]})
    ax = axes[0]
    ax.scatter(t["m0"], t["m1"], s=4, alpha=0.35, color="#2f6b4f", lw=0)
    lim = np.nanpercentile(np.r_[t["m0"], t["m1"]], [0.5, 99.5])
    ax.plot(lim, lim, color="#888", lw=0.8, ls="--")
    ax.set_xlim(lim)
    ax.set_ylim(lim)
    ax.set_xlabel("yield vs trial average, low-stress trials (Mg/ha)")
    ax.set_ylabel("yield vs trial average, high-stress trials (Mg/ha)")
    ax.set_title(f"A. Same hybrids, low vs high stress\n(n = {len(t):,} hybrids)", fontsize=10)
    ax = axes[1]
    ax.hist(plc, bins=30, color="#c9c9c9", edgecolor="white")
    ax.axvline(rg_main, color="#b2432f", lw=2, label=f"stress split r_g = {rg_main:.2f}")
    ax.axvline(rg_par, color="#3b6ea5", lw=1.5, ls="--", label=f"odd vs even years = {rg_par:.2f}")
    ax.set_xlabel("genetic correlation r_g")
    ax.set_ylabel("random splits")
    ax.set_title("B. Stress split vs 200 random splits", fontsize=10)
    ax.legend(fontsize=7, loc="upper left")
    ax = axes[2]
    g = grid.iloc[::-1].reset_index(drop=True)
    lo = np.array([c[0] for c in g["rg_ci"]])
    hi = np.array([c[1] for c in g["rg_ci"]])
    ax.errorbar(g["rg"], range(len(g)), xerr=[g["rg"] - lo, hi - g["rg"]], fmt="o", color="#2f6b4f",
                ms=4, capsize=2, lw=1)
    ax.axvline(1, color="#888", lw=0.8, ls="--")
    ax.set_yticks(range(len(g)))
    ax.set_yticklabels([s.replace("main: ", "") for s in g["split"]], fontsize=7)
    ax.set_xlabel("r_g (95% bootstrap interval)")
    ax.set_title("C. Robustness", fontsize=10)
    fig.tight_layout()
    fig.savefig(path)
    plt.close(fig)


def plot_value(gap: dict, path) -> None:
    """Value of a 1-SD better stress slope against the projected stress change, vs a 1-SD better level."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    order = [("ssp245", "mid_century"), ("ssp585", "mid_century"), ("ssp245", "late_century"),
             ("ssp585", "late_century")]
    lab = {"ssp245": "moderate", "ssp585": "high", "mid_century": "2036-65", "late_century": "2070-99"}
    rows = {(r["scenario"], r["period"]): r for r in gap["by_scenario"]}
    lo = [100 * rows[k]["change_slope_value_vs_level_rg"] for k in order]
    hi = [100 * rows[k]["change_slope_value_vs_level_fw"] for k in order]
    x = np.arange(len(order))
    fig, ax = plt.subplots(figsize=(6.4, 3.6), dpi=150)
    ax.bar(x, hi, color="#cfe0d6", label="upper estimate (Finlay-Wilkinson slope spread)")
    ax.bar(x, lo, color="#2f6b4f", label="lower estimate (implied by within-year r_g)")
    ax.axhline(100, color="#b2432f", lw=1, ls="--")
    ax.text(len(order) - 0.5, 103, "break-even with choosing for yield", ha="right", fontsize=7, color="#b2432f")
    ax.set_xticks(x)
    ax.set_xticklabels([f"{lab[s]} emissions\n{lab[p]}\n(stress +{rows[(s, p)]['median_delta_stress']:.2f})"
                        for s, p in order], fontsize=7)
    ax.set_ylabel("worth of better stress response\n(% of worth of higher yield level)", fontsize=8)
    ax.set_ylim(0, 115)
    ax.legend(fontsize=7, loc="upper left", frameon=False)
    ax.spines[["top", "right"]].set_visible(False)
    fig.tight_layout()
    fig.savefig(path)
    plt.close(fig)
