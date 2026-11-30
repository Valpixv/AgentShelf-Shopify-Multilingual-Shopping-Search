import math
import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import benchmark as bm  # noqa: E402
import kappa  # noqa: E402

QRELS = {"a": 3, "b": 2, "c": 0, "d": 1}


def test_ndcg_perfect_is_one():
    assert bm.ndcg_at_k(["a", "b", "d", "c"], QRELS, 10) == pytest.approx(1.0)


def test_ndcg_known_value():
    # ranking c,a,b: DCG = 0/log2(2) + 3/log2(3) + 2/log2(4)
    dcg = 3 / math.log2(3) + 2 / 2
    idcg = 3 + 2 / math.log2(3) + 1 / 2
    assert bm.ndcg_at_k(["c", "a", "b"], QRELS, 10) == pytest.approx(dcg / idcg)


def test_ndcg_cutoff_and_unjudged():
    # unjudged doc counts as 0; @1 only first position
    assert bm.ndcg_at_k(["zzz", "a"], QRELS, 1) == 0.0
    assert bm.ndcg_at_k(["a"], {"a": 0}, 10) == 0.0  # no relevant -> 0


def test_recall_mrr_precision():
    run = ["c", "d", "b", "x", "y"]
    assert bm.recall_at_k(run, QRELS, 10) == pytest.approx(0.5)  # b of {a,b}
    assert bm.rr_at_k(run, QRELS) == pytest.approx(1 / 3)
    assert bm.precision_at_k(run, QRELS, 5) == pytest.approx(1 / 5)


def test_randomization_identical_is_one_and_shift_is_small():
    x = np.linspace(0, 1, 40)
    assert bm.paired_randomization(x, x) == 1.0
    assert bm.paired_randomization(x + 0.5, x) < 0.01


def test_kappa():
    assert kappa.cohen_kappa([0, 1, 2, 3], [0, 1, 2, 3]) == pytest.approx(1.0)
    # po = 0.7, pe = 0.7*0.6 + 0.3*0.4 = 0.54 -> kappa = 0.16 / 0.46
    a = [1] * 25 + [1] * 10 + [0] * 5 + [0] * 10
    b = [1] * 25 + [0] * 10 + [1] * 5 + [0] * 10
    assert kappa.cohen_kappa(a, b, labels=(0, 1)) == pytest.approx(0.16 / 0.46)
