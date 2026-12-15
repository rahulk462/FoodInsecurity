"""Phase 6: resilience scores, stability scan and candidate genes.

* Finlay-Wilkinson-style regression per hybrid of yield on the Phase 4 stress index:
  y_ij - mu_j = a_i + b_i (S_j - mean S) + e. ``b_i`` is the hybrid's *extra* sensitivity
  relative to the average hybrid (0 = average, negative = loses more under stress).
  The absolute slope adds the common slope of environment means on stress.
* Resilience score = mean of z(adjusted mean yield) and z(b_i) (D-602).
* Stability scan: single-SNP regression of b_i on dosage, adjusted for 5 SNP PCs,
  weighted by the precision of b_i (D-604). Manhattan plot data + PNG.
* Candidate genes: B73 v5 gene models from MaizeGDB within +/- window of top SNPs (D-605).
"""
from __future__ import annotations

import gzip
import json

import numpy as np
import pandas as pd
from scipy import stats

from resilient_roots.config import Crop
from resilient_roots.data.http import download

MAIZEGDB = "https://download.maizegdb.org/Zm-B73-REFERENCE-NAM-5.0/"
GENE_FILE = "Zm-B73-REFERENCE-NAM-5.0-GMs-GOTerms.csv.gz"
MIN_ENVS = 8
MIN_STRESS_RANGE = 1.0
WINDOW_BP = 250_000
TOP_PEAKS = 10


def fw_regression(he: pd.DataFrame, stress: pd.Series) -> tuple[pd.DataFrame, float]:
    d = he[["env", "hybrid", "yield_mg_ha"]].copy()
    d["S"] = d["env"].map(stress)
    d = d.dropna(subset=["S"])
    mu = d.groupby("env")["yield_mg_ha"].mean()
    d["dev"] = d["yield_mg_ha"] - d["env"].map(mu)
    s_env = stress.reindex(mu.index)
    common = float(np.polyfit(s_env, mu, 1)[0])
    grand = float(mu.mean())
    d["Sc"] = d["S"] - s_env.mean()

    def one(g: pd.DataFrame) -> pd.Series:
        n = len(g)
        x, y = g["Sc"].to_numpy(), g["dev"].to_numpy()
        rng = x.max() - x.min()
        out = {"n_envs": n, "stress_range": rng, "adj_mean": grand + y.mean(),
               "mean_stress": x.mean(), "fw_slope": np.nan, "fw_slope_se": np.nan,
               "fw_intercept": np.nan, "fw_r2": np.nan}
        if n >= MIN_ENVS and rng >= MIN_STRESS_RANGE:
            res = stats.linregress(x, y)
            out.update(fw_slope=res.slope, fw_slope_se=res.stderr, fw_intercept=res.intercept,
                       fw_r2=res.rvalue ** 2,
                       adj_mean=grand + res.intercept)  # deviation at average stress
        return pd.Series(out)

    fw = d.groupby("hybrid").apply(one, include_groups=False).reset_index()
    fw["abs_slope"] = fw["fw_slope"] + common
    return fw, common


def shrink_slopes(fw: pd.DataFrame) -> pd.DataFrame:
    """Empirical-Bayes shrinkage of FW slopes toward 0 by their standard error (D-603).

    A hybrid seen in 8 environments with a wild slope is mostly noise; shrinking by
    tau^2 / (tau^2 + se^2) keeps rankings from being led by the least-tested hybrids.
    """
    fw = fw.copy()
    ok = fw["fw_slope"].notna()
    tau2 = max(fw.loc[ok, "fw_slope"].var() - (fw.loc[ok, "fw_slope_se"] ** 2).mean(), 1e-6)
    fw["fw_slope_raw"] = fw["fw_slope"]
    fw["shrink_factor"] = tau2 / (tau2 + fw["fw_slope_se"] ** 2)
    fw["fw_slope"] = fw["fw_slope_raw"] * fw["shrink_factor"]
    fw.attrs["tau2"] = tau2
    return fw


def resilience_score(fw: pd.DataFrame) -> pd.DataFrame:
    ok = fw["fw_slope"].notna()
    z = lambda s: (s - s[ok].mean()) / s[ok].std()
    fw = fw.copy()
    fw["z_mean"] = z(fw["adj_mean"])
    fw["z_stability"] = z(fw["fw_slope"])  # higher = holds up better under stress
    fw["resilience_score"] = (fw["z_mean"] + fw["z_stability"]) / 2
    fw.loc[~ok, ["z_mean", "z_stability", "resilience_score"]] = np.nan
    fw["resilience_rank"] = fw["resilience_score"].rank(ascending=False, method="min")
    m_cut, s_cut = fw.loc[ok, "adj_mean"].median(), fw.loc[ok, "fw_slope"].median()
    fw["quadrant"] = np.select(
        [(fw["adj_mean"] >= m_cut) & (fw["fw_slope"] >= s_cut),
         (fw["adj_mean"] >= m_cut) & (fw["fw_slope"] < s_cut),
         (fw["adj_mean"] < m_cut) & (fw["fw_slope"] >= s_cut)],
        ["high yield, stable", "high yield, stress-sensitive", "low yield, stable"],
        "low yield, stress-sensitive")
    fw.loc[~ok, "quadrant"] = None
    return fw


def _reml_delta(y_rot, X_rot, ev, grid=np.logspace(-3, 3, 61)) -> float:
    """Ratio delta = sigma_e^2 / sigma_g^2 maximising the REML likelihood (FaST-LMM form)."""
    n, p = X_rot.shape
    best, best_d = -np.inf, None
    for dlt in grid:
        w = 1 / (ev + dlt)
        XtWX = X_rot.T @ (X_rot * w[:, None])
        b = np.linalg.solve(XtWX, X_rot.T @ (y_rot * w))
        r = y_rot - X_rot @ b
        sig = (r ** 2 * w).sum() / (n - p)
        ll = -0.5 * ((n - p) * np.log(sig) + np.log(ev + dlt).sum() + np.linalg.slogdet(XtWX)[1])
        if ll > best:
            best, best_d = ll, dlt
    return best_d


def stability_scan(fw: pd.DataFrame, dosage: pd.DataFrame, markers: pd.DataFrame, n_pc: int = 3) -> pd.DataFrame:
    """EMMAX-style scan: y = mu + PCs + snp*beta + g + e, g ~ N(0, s_g G) (D-604)."""
    ok = fw.dropna(subset=["fw_slope"]).set_index("hybrid")
    ok = ok[ok.index.isin(dosage.index)]
    X = dosage.loc[ok.index].to_numpy(np.float64)
    y = ok["fw_slope"].to_numpy()
    p_ = X.mean(0) / 2
    Z = X - 2 * p_
    G = Z @ Z.T / (2 * np.sum(p_ * (1 - p_)))
    ev, U = np.linalg.eigh(G)
    ev = np.clip(ev, 0, None)
    order = np.argsort(ev)[::-1]
    ev, U = ev[order], U[:, order]
    C = np.column_stack([np.ones(len(y)), U[:, :n_pc]])
    y_r, C_r = U.T @ y, U.T @ C
    dlt = _reml_delta(y_r, C_r, ev)
    w = 1 / (ev + dlt)
    sw = np.sqrt(w)
    yw, Cw = y_r * sw, C_r * sw[:, None]
    Xw = (U.T @ X) * sw[:, None]
    Q, _ = np.linalg.qr(Cw)
    ry = yw - Q @ (Q.T @ yw)
    RX = Xw - Q @ (Q.T @ Xw)
    sxx = (RX ** 2).sum(0)
    beta = RX.T @ ry / np.where(sxx > 0, sxx, np.nan)
    df = len(y) - C.shape[1] - 1
    rss = (ry ** 2).sum() - beta ** 2 * sxx
    se = np.sqrt(rss / df / sxx)
    t = beta / se
    pval = 2 * stats.t.sf(np.abs(t), df)
    out = markers[markers["kept"]].reset_index(drop=True)[["snp", "chrom", "pos", "maf"]].copy()
    out["beta"], out["se"], out["p"] = beta, se, pval
    out["neg_log10_p"] = -np.log10(out["p"])
    out["n_hybrids"] = len(y)
    out.attrs["lambda_gc"] = float(np.median(stats.chi2.isf(out["p"].dropna(), 1)) / stats.chi2.ppf(0.5, 1))
    out.attrs["h2_slope"] = float(1 / (1 + dlt))
    return out


def load_genes(crop: Crop) -> pd.DataFrame:
    path = crop.raw_dir / "maizegdb" / GENE_FILE
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        download(MAIZEGDB + GENE_FILE, path, source="maizegdb")
    g = pd.read_csv(path, usecols=["gene_model", "gene_model_chr", "gene_model_start", "gene_model_end",
                                   "locus_symbol", "gene_products", "obo_names"], na_values=["NULL"])
    g = g[g["gene_model_chr"].str.fullmatch(r"chr\d+")].copy()
    g["chrom"] = g["gene_model_chr"].str[3:].astype(int)
    g["go_terms"] = (g["obo_names"].fillna("").str.findall(r'"?([^":,{}]+):')
                     .apply(lambda xs: "; ".join(dict.fromkeys(xs))[:300]))
    return g.drop(columns=["obo_names", "gene_model_chr"]).rename(
        columns={"gene_model_start": "start", "gene_model_end": "end"})


def peaks(scan: pd.DataFrame, k: int = TOP_PEAKS, min_gap_bp: int = 1_000_000) -> pd.DataFrame:
    """Top k SNPs, keeping at most one per 1 Mb so one locus isn't listed k times."""
    chosen = []
    for _, r in scan.sort_values("p").iterrows():
        if all(r["chrom"] != c["chrom"] or abs(r["pos"] - c["pos"]) > min_gap_bp for c in chosen):
            chosen.append(r)
        if len(chosen) == k:
            break
    return pd.DataFrame(chosen).reset_index(drop=True)


def candidate_genes(pk: pd.DataFrame, genes: pd.DataFrame, window: int = WINDOW_BP) -> pd.DataFrame:
    rows = []
    for _, r in pk.iterrows():
        g = genes[(genes["chrom"] == r["chrom"]) & (genes["end"] >= r["pos"] - window)
                  & (genes["start"] <= r["pos"] + window)].copy()
        g["distance_bp"] = np.where((g["start"] <= r["pos"]) & (g["end"] >= r["pos"]), 0,
                                    np.minimum((g["start"] - r["pos"]).abs(), (g["end"] - r["pos"]).abs()))
        g["snp"], g["snp_p"] = r["snp"], r["p"]
        rows.append(g.sort_values("distance_bp"))
    return pd.concat(rows, ignore_index=True) if rows else pd.DataFrame()


def build(crop: Crop, write: bool = True) -> dict:
    d = crop.processed_dir
    he = pd.read_parquet(d / "hybrid_env.parquet")
    st = pd.read_parquet(d / "env_stress.parquet").set_index("env")["stress_index"].dropna()
    fw, common = fw_regression(he, st)
    fw = shrink_slopes(fw)
    tau2 = fw.attrs["tau2"]
    fw = resilience_score(fw)
    fw["abs_slope"] = fw["fw_slope"] + common
    eff = pd.read_parquet(d / "models" / "hybrid_effects.parquet")
    fw = fw.merge(eff[["hybrid", "g_main"]], on="hybrid", how="left")
    fw["parent1"] = fw["hybrid"].str.split("/").str[0]
    fw["tester"] = fw["hybrid"].str.split("/").str[1]
    dos = pd.read_parquet(d / "genomics" / "dosage.parquet")
    mk = pd.read_parquet(d / "genomics" / "markers.parquet")
    scan = stability_scan(fw.assign(fw_slope=fw["fw_slope_raw"]), dos, mk)
    n_test = scan["p"].notna().sum()
    bonf = 0.05 / n_test
    pk = peaks(scan)
    genes = load_genes(crop)
    cands = candidate_genes(pk, genes)
    ok = fw["fw_slope"].notna()
    report = {
        "hybrids_scored": int(ok.sum()), "hybrids_total": len(fw),
        "common_slope_mg_ha_per_stress_unit": common,
        "fw_slope_sd_raw": float(fw.loc[ok, "fw_slope_raw"].std()),
        "fw_slope_sd_shrunk": float(fw.loc[ok, "fw_slope"].std()),
        "slope_true_variance_tau2": float(tau2),
        "corr_adj_mean_vs_slope": float(fw.loc[ok, ["adj_mean", "fw_slope"]].corr().iloc[0, 1]),
        "corr_adj_mean_vs_genomic_g": float(fw.loc[ok, ["adj_mean", "g_main"]].corr().iloc[0, 1]),
        "scan_n_snps": int(n_test), "bonferroni_p": bonf,
        "snps_past_bonferroni": int((scan["p"] < bonf).sum()),
        "lambda_gc": scan.attrs["lambda_gc"],
        "h2_fw_slope_snp": scan.attrs["h2_slope"],
        "top_peaks": pk[["snp", "chrom", "pos", "p", "beta"]].to_dict("records"),
        "candidate_genes": len(cands), "gene_window_bp": WINDOW_BP,
        "reference": "B73 RefGen_v5 Zm00001eb.1 (MaizeGDB), matching the genotype coordinates (D-301)",
    }
    if write:
        out = d / "resilience"
        out.mkdir(parents=True, exist_ok=True)
        fw.to_parquet(out / "hybrid_resilience.parquet", index=False)
        scan.to_parquet(out / "stability_scan.parquet", index=False)
        cands.to_csv(out / "candidate_genes.csv", index=False)
        (out / "resilience_report.json").write_text(json.dumps(report, indent=2, default=float))
        plot_quadrant(fw, out / "quadrant.png")
        plot_manhattan(scan, bonf, out / "manhattan.png")
    return {"report": report, "fw": fw, "scan": scan, "candidates": cands}


def plot_quadrant(fw: pd.DataFrame, path) -> None:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    ok = fw.dropna(subset=["fw_slope"])
    fig, ax = plt.subplots(figsize=(7, 6), dpi=150)
    sc = ax.scatter(ok["adj_mean"], ok["fw_slope"], c=ok["resilience_score"], cmap="viridis", s=6, lw=0)
    ax.axvline(ok["adj_mean"].median(), color="#888", lw=0.8, ls="--")
    ax.axhline(ok["fw_slope"].median(), color="#888", lw=0.8, ls="--")
    for _, r in ok.nsmallest(5, "resilience_rank").iterrows():
        ax.annotate(r["hybrid"], (r["adj_mean"], r["fw_slope"]), fontsize=6, xytext=(3, 3), textcoords="offset points")
    ax.set_xlabel("Average yield, adjusted for where it was grown (Mg/ha)")
    ax.set_ylabel("Stress response vs. average hybrid\n(Mg/ha per unit of stress index; higher = holds up better)")
    ax.set_title(f"{len(ok):,} G2F hybrids: yield vs. stability")
    ax.text(0.98, 0.98, "high yield, stable", transform=ax.transAxes, ha="right", va="top", fontsize=8, color="#2a6")
    ax.text(0.02, 0.02, "low yield, stress-sensitive", transform=ax.transAxes, fontsize=8, color="#a33")
    fig.colorbar(sc, ax=ax, shrink=0.7, label="resilience score")
    ax.spines[["top", "right"]].set_visible(False)
    fig.tight_layout()
    fig.savefig(path)
    plt.close(fig)


def plot_manhattan(scan: pd.DataFrame, bonf: float, path) -> None:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    s = scan.sort_values(["chrom", "pos"]).copy()
    offs = s.groupby("chrom")["pos"].max().cumsum().shift(fill_value=0)
    s["x"] = s["pos"] + s["chrom"].map(offs)
    fig, ax = plt.subplots(figsize=(10, 4), dpi=150)
    for c, g in s.groupby("chrom"):
        ax.scatter(g["x"], g["neg_log10_p"], s=5, color="#3b6ea5" if c % 2 else "#9cb7d4", lw=0)
    ax.axhline(-np.log10(bonf), color="#c0392b", lw=0.8, ls="--", label="Bonferroni 5%")
    ax.axhline(-np.log10(1e-3), color="#999", lw=0.6, ls=":", label="p = 0.001")
    mids = s.groupby("chrom")["x"].agg(lambda v: (v.min() + v.max()) / 2)
    ax.set_xticks(mids.values, [str(c) for c in mids.index])
    ax.set_xlabel("Chromosome (B73 v5)")
    ax.set_ylabel("-log10 p")
    ax.set_title("SNP association with stress stability (Finlay-Wilkinson slope)")
    ax.legend(fontsize=7, frameon=False)
    ax.spines[["top", "right"]].set_visible(False)
    fig.tight_layout()
    fig.savefig(path)
    plt.close(fig)
