"""
searching.py - searching algorithms, written from scratch.

Same rules as sorting.py: pure functions that take a `key` function.
All of the binary searches need `items` already sorted by `key`.
"""
from __future__ import annotations


def linear_search(items: list, target, key) -> int:
    """Check every item in turn. Works on unsorted data. O(n).
    Index of the first match, or -1."""
    for i, item in enumerate(items):
        if key(item) == target:
            return i
    return -1


def lower_bound(items: list, target, key) -> int:
    """
    The first position whose key is >= target (len(items) if there is none).
    O(log n). This is where `target` would be inserted BEFORE any equal keys.

    Instead of stopping at the first match it hits, it keeps narrowing:
    lo..hi always brackets the first position whose key is >= target.
    """
    lo, hi = 0, len(items)
    while lo < hi:
        mid = (lo + hi) // 2
        if key(items[mid]) < target:
            lo = mid + 1            # everything up to mid is too small
        else:
            hi = mid                # mid could be the answer: keep it in range
    return lo


def upper_bound(items: list, target, key) -> int:
    """
    The first position whose key is > target. O(log n).
    This is where `target` would be inserted AFTER any equal keys, so a new
    item goes behind the old ones with the same key, as a stable sort would put it.
    """
    lo, hi = 0, len(items)
    while lo < hi:
        mid = (lo + hi) // 2
        if key(items[mid]) <= target:
            lo = mid + 1
        else:
            hi = mid
    return lo


def binary_search(items: list, target, key) -> int:
    """
    Index of the FIRST (leftmost) item whose key equals `target`, or -1. O(log n).
    Returning the leftmost match matters when keys repeat: a caller can read
    forward from here and be sure it sees every match.
    """
    i = lower_bound(items, target, key)
    if i < len(items) and key(items[i]) == target:
        return i
    return -1
