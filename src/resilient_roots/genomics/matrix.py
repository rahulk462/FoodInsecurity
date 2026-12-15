"""Phase 3: build the genotype matrix and genomic relationship matrix (G).

Outputs (``data/processed/<crop>/genomics/``):

* ``dosage.parquet``    hybrids x SNPs, 0/1/2 dosage of the alternate allele after QC and
                        mean imputation (float32)
* ``markers.parquet``   per-SNP chrom, pos, missingness, MAF, kept flag
* ``G.npy`` + ``G_ids.txt``  VanRaden (2008) relationship matrix for phenotyped hybrids
* ``pca.parquet``, ``pca.png``  top principal components of the dosage matrix
* ``geno_report.json``
See docs/methods.md D-301..D-306.
"""
from __future__ import annotations

import json

import numpy as np
import pandas as pd

from resilient_roots.config import Crop

GENO_FILE = "g2f/Training_data/5_Genotype_Data_All_2014_2025_Hybrids_numerical.txt"


def out_dir(crop: Crop):
    d = crop.processed_dir / "genomics"
    d.mkdir(parents=True, exist_ok=True)
    return d


def read_numeric(path) -> pd.DataFrame:
    """TASSEL numeric export (0 / 0.5 / 1 = fraction of alt allele) -> 0/1/2 dosage."""
    df = pd.read_csv(path, sep="\t", skiprows=1, index_col=0, na_values=["NA", "N", "."])
    df.index = df.index.astype(str).str.strip()
    df.index.name = "hybrid"
    return (df.astype("float32") * 2).round().clip(0, 2)


def parse_marker(name: str) -> tuple[int, int]:
    chrom, pos = name.split("_", 1)
    return int(chrom.lstrip("Ss")), int(pos)


def qc(X: pd.DataFrame, max_missing: float = 0.2, min_maf: float = 0.05,
       max_hybrid_missing: float = 0.5) -> tuple[pd.DataFrame, pd.DataFrame, pd.Index]:
    miss = X.isna().mean()
    p = (X.mean() / 2).fillna(0)
    maf = np.minimum(p, 1 - p)
    markers = pd.DataFrame({"snp": X.columns, "missing": miss.values, "maf": maf.values})
    markers[["chrom", "pos"]] = [parse_marker(s) for s in X.columns]
    markers["kept"] = (markers["missing"] <= max_missing) & (markers["maf"] >= min_maf)
    X = X.loc[:, markers["kept"].values]
    hyb_miss = X.isna().mean(axis=1)
    dropped = X.index[hyb_miss > max_hybrid_missing]
    X = X.drop(index=dropped)
    X = X.fillna(X.mean())  # D-303: mean imputation
    return X, markers, dropped


def vanraden_g(X: np.ndarray) -> np.ndarray:
    """VanRaden method 1: G = ZZ' / (2 sum p(1-p)), Z = X - 2p."""
    p = X.mean(axis=0) / 2
    Z = X - 2 * p
    return (Z @ Z.T) / (2 * np.sum(p * (1 - p)))


def hybrid_from_parents(p1: np.ndarray, p2: np.ndarray) -> np.ndarray:
    """Expected hybrid dosage from two inbred parents (0/2 coded): the average (D-302)."""
    return (p1 + p2) / 2


def build(crop: Crop, write: bool = True) -> dict:
    X = read_numeric(crop.raw_dir / GENO_FILE)
    n_raw = X.shape
    X, markers, dropped = qc(X)
    he = pd.read_parquet(crop.processed_dir / "hybrid_env.parquet")
    phen = pd.Index(sorted(set(he["hybrid"]) & set(X.index)))
    Xp = X.loc[phen].to_numpy(np.float64)
    G = vanraden_g(Xp)
    # PCA on centred dosage of phenotyped hybrids.
    Zc = Xp - Xp.mean(axis=0)
    U, S, Vt = np.linalg.svd(Zc, full_matrices=False)
    k = 10
    var = (S ** 2) / np.sum(S ** 2)
    pcs = pd.DataFrame(U[:, :k] * S[:k], index=phen, columns=[f"PC{i+1}" for i in range(k)])
    # Tester (second parent) is the main family structure in G2F.
    tester = he.drop_duplicates("hybrid").set_index("hybrid")["parent2"]
    pcs["tester"] = tester.reindex(pcs.index).values
    report = {
        "hybrids_raw": n_raw[0], "snps_raw": n_raw[1],
        "snps_kept": int(markers["kept"].sum()),
        "snps_dropped_missing": int((markers["missing"] > 0.2).sum()),
        "snps_dropped_maf": int(((markers["missing"] <= 0.2) & (markers["maf"] < 0.05)).sum()),
        "hybrids_dropped_missing": len(dropped),
        "hybrids_phenotyped_in_G": len(phen),
        "pca_var_explained": [round(float(v), 4) for v in var[:k]],
        "G_diag_mean": round(float(np.diag(G).mean()), 3),
        "G_offdiag_mean": round(float((G.sum() - np.trace(G)) / (G.size - len(G))), 4),
        "reference_genome": "B73 RefGen_v5 (Zm-B73-REFERENCE-NAM-5.0), per competition README",
    }
    if write:
        d = out_dir(crop)
        X.astype("float32").to_parquet(d / "dosage.parquet")
        markers.to_parquet(d / "markers.parquet", index=False)
        np.save(d / "G.npy", G.astype("float32"))
        (d / "G_ids.txt").write_text("\n".join(phen))
        pcs.reset_index().to_parquet(d / "pca.parquet", index=False)
        _plot_pca(pcs, var, d / "pca.png")
        (d / "geno_report.json").write_text(json.dumps(report, indent=2))
    return {"report": report, "G": G, "ids": phen}


def _plot_pca(pcs: pd.DataFrame, var: np.ndarray, path) -> None:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    top = pcs["tester"].value_counts().index[:7]
    fig, ax = plt.subplots(figsize=(7, 5.5), dpi=150)
    other = ~pcs["tester"].isin(top)
    ax.scatter(pcs.loc[other, "PC1"], pcs.loc[other, "PC2"], s=4, c="#c7c7c7", label="other testers", lw=0)
    for t in top:
        m = pcs["tester"] == t
        ax.scatter(pcs.loc[m, "PC1"], pcs.loc[m, "PC2"], s=5, label=f"x {t} ({m.sum()})", lw=0)
    ax.set_xlabel(f"PC1 ({var[0]:.1%} of variance)")
    ax.set_ylabel(f"PC2 ({var[1]:.1%})")
    ax.set_title("G2F hybrids: population structure, coloured by tester parent")
    ax.legend(fontsize=7, markerscale=3, frameon=False, loc="best")
    ax.spines[["top", "right"]].set_visible(False)
    fig.tight_layout()
    fig.savefig(path)
    plt.close(fig)
