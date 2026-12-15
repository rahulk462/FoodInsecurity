import numpy as np
import pandas as pd

from resilient_roots.genomics.resilience import candidate_genes, fw_regression, peaks, resilience_score, shrink_slopes


def _toy():
    rng = np.random.default_rng(0)
    envs = [f"E{i}" for i in range(12)]
    stress = pd.Series(np.linspace(-1.5, 1.5, 12), index=envs)
    rows = []
    for h, slope in [("STABLE/T", 0.0), ("SENSITIVE/T", -2.0), ("AVG/T", -1.0)]:
        for e in envs:
            rows.append({"env": e, "hybrid": h, "yield_mg_ha": 10 + slope * stress[e] + rng.normal(0, 0.05)})
    return pd.DataFrame(rows), stress


def test_fw_slopes_are_relative_to_average_hybrid():
    he, stress = _toy()
    fw, common = fw_regression(he, stress)
    fw = fw.set_index("hybrid")
    assert abs(common - (-1.0)) < 0.05
    assert fw.loc["STABLE/T", "fw_slope"] > 0.9
    assert fw.loc["SENSITIVE/T", "fw_slope"] < -0.9
    assert abs(fw.loc["STABLE/T", "abs_slope"]) < 0.1


def test_resilience_prefers_stable_hybrid_and_shrinkage_keeps_order():
    he, stress = _toy()
    fw, _ = fw_regression(he, stress)
    fw = resilience_score(shrink_slopes(fw)).set_index("hybrid")
    assert fw["resilience_rank"].idxmin() == "STABLE/T"
    assert (fw["shrink_factor"] > 0).all() and (fw["shrink_factor"] <= 1).all()


def test_peaks_and_candidate_genes():
    scan = pd.DataFrame({"snp": ["S1_100", "S1_200", "S2_5000000"], "chrom": [1, 1, 2],
                         "pos": [100, 200, 5_000_000], "p": [1e-5, 1e-4, 1e-3]})
    pk = peaks(scan, k=2)
    assert pk["snp"].tolist() == ["S1_100", "S2_5000000"]  # S1_200 is the same locus
    genes = pd.DataFrame({"gene_model": ["g1", "g2"], "chrom": [1, 2], "start": [50, 9_000_000],
                          "end": [150, 9_100_000], "locus_symbol": [None, None]})
    c = candidate_genes(pk, genes, window=1000)
    assert c["gene_model"].tolist() == ["g1"] and c["distance_bp"].iloc[0] == 0
