import numpy as np
import pandas as pd

from resilient_roots.genomics.matrix import hybrid_from_parents, parse_marker, qc, vanraden_g


def test_parse_marker():
    assert parse_marker("S10_12345") == (10, 12345)


def test_qc_drops_missing_and_rare_markers_and_imputes():
    X = pd.DataFrame({"S1_1": [0, 2, np.nan, np.nan, np.nan],   # 60% missing
                      "S1_2": [0, 0, 0, 0, 0],                   # monomorphic
                      "S1_3": [0, 1, 2, np.nan, 1]}, dtype=float)
    Xq, markers, dropped = qc(X)
    assert list(Xq.columns) == ["S1_3"]
    assert not Xq.isna().any().any()
    # row 3 has no call at the one kept SNP, so it is dropped as > 50% missing
    assert list(dropped) == [3]
    assert Xq["S1_3"].tolist() == [0, 1, 2, 1]


def test_vanraden_g_is_symmetric_and_centred():
    rng = np.random.default_rng(1)
    X = rng.binomial(2, rng.uniform(0.1, 0.9, 500), (60, 500)).astype(float)  # HWE
    G = vanraden_g(X)
    assert np.allclose(G, G.T)
    assert abs(G.mean()) < 1e-8
    assert 0.8 < np.diag(G).mean() < 1.2


def test_hybrid_dosage_is_parent_average():
    assert hybrid_from_parents(np.array([0, 2, 2]), np.array([2, 2, 0])).tolist() == [1, 2, 1]
