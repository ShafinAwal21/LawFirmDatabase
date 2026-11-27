"""
searching.py - searching algorithms, written from scratch.

Same rules as sorting.py: pure functions that take a `key` function.
Both return an INDEX into `items`, or -1 if nothing matches.
"""
from __future__ import annotations


def linear_search(items: list, target, key) -> int:
    """Check every item in turn. Works on unsorted data. O(n)."""
    for i, item in enumerate(items):
        if key(item) == target:
            return i
    return -1


def binary_search(items: list, target, key) -> int:
    """
    `items` must already be sorted by `key`. O(log n).

    Returns the index of the FIRST (leftmost) item whose key equals `target`.
    That matters when keys repeat: a caller can read forward from here and
    be sure it sees every match.

    Instead of stopping at the first match it hits, it keeps narrowing:
    lo..hi always brackets the first position whose key is >= target.
    """
    lo, hi = 0, len(items)
    while lo < hi:
        mid = (lo + hi) // 2
        if key(items[mid]) < target:
            lo = mid + 1            # the first match is to the right of mid
        else:
            hi = mid                # mid could be the first match: keep it in range
    if lo < len(items) and key(items[lo]) == target:
        return lo
    return -1
