"""Data structures and algorithms used on photos.

Written by hand (not only sorted()/SQL ORDER BY) so they can be explained and
compared in benchmark.py:

- merge_sort / quick_sort ... sort photos by any key
- lower_bound .............. binary search in a sorted list
- photos_with_score_at_least  uses binary search
- top_k .................... the k best photos with a heap
- dhash / hamming .......... perceptual hash: similar images get similar bits
- DisjointSet .............. union-find, groups photos that look the same
- find_similar_groups ...... near-duplicate photo detection
"""
import heapq
from collections.abc import Callable, Hashable, Iterable, Sequence
from typing import Any, TypeVar

import cv2
import numpy as np

T = TypeVar("T")


def _identity(x):
    return x


# --------------------------------------------------------------------------
# Sorting
# --------------------------------------------------------------------------
def merge_sort(items: Sequence[T], key: Callable[[T], Any] = _identity, reverse: bool = False) -> list[T]:
    """Stable merge sort. O(n log n) time, O(n) extra memory. Returns a new list.

    Stable: photos with the same score keep their original order.
    """
    items = list(items)
    if len(items) <= 1:
        return items
    mid = len(items) // 2
    left = merge_sort(items[:mid], key, reverse)
    right = merge_sort(items[mid:], key, reverse)

    merged: list[T] = []
    i = j = 0
    while i < len(left) and j < len(right):
        a, b = key(left[i]), key(right[j])
        # Take from the left on ties, which keeps the sort stable.
        take_left = a >= b if reverse else a <= b
        if take_left:
            merged.append(left[i])
            i += 1
        else:
            merged.append(right[j])
            j += 1
    merged.extend(left[i:])
    merged.extend(right[j:])
    return merged


def quick_sort(items: Sequence[T], key: Callable[[T], Any] = _identity, reverse: bool = False) -> list[T]:
    """Quick sort with a middle pivot and three-way partition. O(n log n) on average.

    Not stable. Kept to compare against merge_sort and sorted() in benchmark.py.
    """
    items = list(items)
    if len(items) <= 1:
        return items
    pivot = key(items[len(items) // 2])
    smaller = [x for x in items if key(x) < pivot]
    equal = [x for x in items if key(x) == pivot]
    larger = [x for x in items if key(x) > pivot]
    if reverse:
        return quick_sort(larger, key, True) + equal + quick_sort(smaller, key, True)
    return quick_sort(smaller, key) + equal + quick_sort(larger, key)


# --------------------------------------------------------------------------
# Searching
# --------------------------------------------------------------------------
def lower_bound(sorted_values: Sequence[float], target: float) -> int:
    """Binary search: index of the first value >= target in an ascending list. O(log n)."""
    lo, hi = 0, len(sorted_values)
    while lo < hi:
        mid = (lo + hi) // 2
        if sorted_values[mid] < target:
            lo = mid + 1
        else:
            hi = mid
    return lo


def photos_with_score_at_least(photos: Iterable[dict], min_score: float) -> list[dict]:
    """All analysed photos with quality_score >= min_score, best first.

    Sort once (merge sort), then one binary search instead of checking every photo.
    """
    scored = [p for p in photos if p.get("quality_score") is not None]
    ascending = merge_sort(scored, key=lambda p: p["quality_score"])
    start = lower_bound([p["quality_score"] for p in ascending], min_score)
    return ascending[start:][::-1]


def top_k(items: Iterable[T], k: int, key: Callable[[T], Any] = _identity) -> list[T]:
    """The k largest items, largest first. Heap of size k: O(n log k)."""
    if k <= 0:
        return []
    heap: list[tuple[Any, int, T]] = []  # (key, position, item); position breaks ties
    for pos, item in enumerate(items):
        entry = (key(item), -pos, item)
        if len(heap) < k:
            heapq.heappush(heap, entry)
        elif entry[:2] > heap[0][:2]:
            heapq.heapreplace(heap, entry)
    return [item for _, _, item in sorted(heap, key=lambda e: e[:2], reverse=True)]


# --------------------------------------------------------------------------
# Similarity: perceptual hash + union-find
# --------------------------------------------------------------------------
def dhash(gray: np.ndarray, size: int = 8) -> int:
    """Difference hash of a grayscale image as a size*size-bit integer.

    The image is shrunk to (size+1) x size pixels; each bit says whether a
    pixel is brighter than its right neighbour. Resizing, small colour or
    JPEG changes keep most bits the same, so near-duplicates get close hashes.
    """
    small = cv2.resize(gray, (size + 1, size), interpolation=cv2.INTER_AREA)
    bits = (small[:, 1:] > small[:, :-1]).flatten()
    value = 0
    for bit in bits:
        value = (value << 1) | int(bit)
    return value


def hamming(a: int, b: int) -> int:
    """Number of different bits between two hashes."""
    return (a ^ b).bit_count()


class DisjointSet:
    """Union-find with path compression and union by size."""

    def __init__(self, items: Iterable[Hashable] = ()) -> None:
        self.parent: dict[Hashable, Hashable] = {}
        self.size: dict[Hashable, int] = {}
        for item in items:
            self.add(item)

    def add(self, item: Hashable) -> None:
        if item not in self.parent:
            self.parent[item] = item
            self.size[item] = 1

    def find(self, item: Hashable) -> Hashable:
        root = item
        while self.parent[root] != root:
            root = self.parent[root]
        while self.parent[item] != root:  # path compression
            self.parent[item], item = root, self.parent[item]
        return root

    def union(self, a: Hashable, b: Hashable) -> None:
        ra, rb = self.find(a), self.find(b)
        if ra == rb:
            return
        if self.size[ra] < self.size[rb]:
            ra, rb = rb, ra
        self.parent[rb] = ra
        self.size[ra] += self.size[rb]

    def groups(self) -> list[list[Hashable]]:
        out: dict[Hashable, list[Hashable]] = {}
        for item in self.parent:
            out.setdefault(self.find(item), []).append(item)
        return list(out.values())


def find_similar_groups(hashes: dict[Hashable, int], max_distance: int = 6) -> list[list[Hashable]]:
    """Groups of ids whose hashes differ in at most `max_distance` bits.

    Only groups with 2 or more photos are returned (single photos are not duplicates).
    Compares every pair: O(n^2), fine for one event's photos.
    """
    ids = list(hashes)
    ds = DisjointSet(ids)
    for i in range(len(ids)):
        for j in range(i + 1, len(ids)):
            if hamming(hashes[ids[i]], hashes[ids[j]]) <= max_distance:
                ds.union(ids[i], ids[j])
    groups = [_sorted_ids(g) for g in ds.groups() if len(g) > 1]
    return sorted(groups, key=lambda g: ids.index(g[0]))


def _sorted_ids(ids: list) -> list:
    """Sort ids naturally (2 before 10); fall back to text order for mixed types."""
    try:
        return sorted(ids)
    except TypeError:
        return sorted(ids, key=str)
