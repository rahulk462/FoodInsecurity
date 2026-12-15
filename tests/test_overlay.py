import numpy as np
import pandas as pd

from resilient_roots.risk.overlay import tertile


def test_overlap_is_high_only_when_both_high():
    risk = np.array([95, 95, 5, 50])
    fi = np.array([95, 5, 95, 50])
    overlap = np.sqrt(risk * fi)
    assert overlap[0] > 90 and overlap[1] < 25 and overlap[2] < 25 and overlap[3] == 50


def test_tertiles_balanced():
    t = tertile(pd.Series(range(9)))
    assert t.value_counts().tolist() == [3, 3, 3]
    assert t.iloc[0] == 1 and t.iloc[-1] == 3
