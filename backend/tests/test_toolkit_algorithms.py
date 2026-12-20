import random

import cv2
import numpy as np
import pytest

from app.toolkit.algorithms import (
    DisjointSet, dhash, find_similar_groups, hamming, lower_bound, merge_sort,
    photos_with_score_at_least, quick_sort, top_k,
)
from tests.conftest import FIXTURES


@pytest.mark.parametrize("n", [0, 1, 2, 7, 100, 1001])
def test_sorts_match_builtin(n):
    rng = random.Random(n)
    data = [rng.randint(-50, 50) for _ in range(n)]
    assert merge_sort(data) == sorted(data)
    assert quick_sort(data) == sorted(data)
    assert merge_sort(data, reverse=True) == sorted(data, reverse=True)
    assert quick_sort(data, reverse=True) == sorted(data, reverse=True)


def test_merge_sort_is_stable_and_does_not_change_input():
    photos = [{"id": i, "s": s} for i, s in enumerate([50, 10, 50, 10, 50])]
    original = list(photos)
    asc = merge_sort(photos, key=lambda p: p["s"])
    desc = merge_sort(photos, key=lambda p: p["s"], reverse=True)
    assert [p["id"] for p in asc] == [1, 3, 0, 2, 4]
    assert [p["id"] for p in desc] == [0, 2, 4, 1, 3]  # ties keep original order
    assert photos == original


def test_lower_bound():
    values = [10, 20, 20, 30]
    assert [lower_bound(values, t) for t in (5, 10, 15, 20, 25, 30, 99)] == [0, 0, 1, 1, 3, 3, 4]
    assert lower_bound([], 1) == 0


def test_photos_with_score_at_least():
    photos = [{"id": 1, "quality_score": 69.9}, {"id": 2, "quality_score": 70},
              {"id": 3, "quality_score": 95}, {"id": 4, "quality_score": None}]
    assert [p["id"] for p in photos_with_score_at_least(photos, 70)] == [3, 2]
    assert photos_with_score_at_least(photos, 100) == []


def test_top_k():
    data = [5, 1, 9, 3, 9, 7]
    assert top_k(data, 3) == [9, 9, 7]
    assert top_k(data, 0) == [] and top_k([], 3) == []
    assert top_k(data, 10) == sorted(data, reverse=True)
    rows = [{"id": i, "q": q} for i, q in enumerate([1, 8, 8, 2])]
    assert [r["id"] for r in top_k(rows, 2, key=lambda r: r["q"])] == [1, 2]  # tie: earlier first


def gray(name):
    return cv2.imread(str(FIXTURES / name), cv2.IMREAD_GRAYSCALE)


def test_dhash_survives_resize_but_not_a_different_image():
    img = gray("sharp.jpg")
    smaller = cv2.resize(img, (400, 300))
    noise = np.random.default_rng(1).integers(0, 255, img.shape, dtype=np.uint8)
    h = dhash(img)
    assert 0 <= h < 2**64
    assert hamming(h, dhash(smaller)) <= 4
    assert hamming(h, dhash(noise)) > 15


def test_hamming():
    assert hamming(0b1011, 0b1011) == 0
    assert hamming(0b1011, 0b0010) == 2


def test_disjoint_set():
    ds = DisjointSet(range(6))
    ds.union(0, 1)
    ds.union(1, 2)
    ds.union(4, 5)
    assert ds.find(0) == ds.find(2) != ds.find(3)
    assert sorted(sorted(g) for g in ds.groups()) == [[0, 1, 2], [3], [4, 5]]


def test_find_similar_groups_is_transitive_and_skips_singles():
    hashes = {10: 0b0000, 2: 0b0001, 3: 0b0011, 4: 0b1111_0000_0000}
    # 10~2 and 2~3 (1 bit each), so 10, 2, 3 are one group even though 10 vs 3 is 2 bits.
    assert find_similar_groups(hashes, max_distance=1) == [[2, 3, 10]]
    assert find_similar_groups(hashes, max_distance=0) == []
