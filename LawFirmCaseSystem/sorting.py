"""
sorting.py - sorting algorithms, written from scratch.

Rules for every function here (they keep the timings honest):
  * pure: no printing, no timing, no file access
  * take a `key` function (records.by_client, records.by_date, ...)
"""
from __future__ import annotations      # lets `int | None` work on Python 3.9


def insertion_sort(items: list, key, lo: int = 0, hi: int | None = None) -> list:
    """
    Sort items[lo:hi] IN PLACE and return the list.
    O(n) on sorted or nearly sorted data, O(n^2) in general. Stable.

    Works like sorting a hand of cards: take the next record and slide it
    left past every record with a bigger key, then drop it into the gap.
    """
    if hi is None:
        hi = len(items)
    for i in range(lo + 1, hi):
        current = items[i]
        current_key = key(current)
        j = i - 1
        # '>' (not '>=') so equal keys never swap: that keeps the sort stable
        while j >= lo and key(items[j]) > current_key:
            items[j + 1] = items[j]          # shift the bigger record one place right
            j -= 1
        items[j + 1] = current               # drop the record into the gap
    return items


def merge_sort(items: list, key) -> list:
    """
    Stable, O(n log n) in every case. Returns a NEW list; never changes `items`.

    Split the list in half until every piece has one item, then merge the
    pieces back together in order. Recursion depth is only ~20 for 1M items.
    """
    if len(items) <= 1:
        return items[:]
    mid = len(items) // 2
    return _merge(merge_sort(items[:mid], key), merge_sort(items[mid:], key), key)


def _merge(left: list, right: list, key) -> list:
    """
    Combine two sorted lists into one sorted list.
    On a tie the LEFT item goes first ('<='): that is what makes the sort stable.
    """
    out, i, j = [], 0, 0
    while i < len(left) and j < len(right):
        if key(left[i]) <= key(right[j]):
            out.append(left[i])
            i += 1
        else:
            out.append(right[j])
            j += 1
    out.extend(left[i:])          # one side runs out first; the rest of the
    out.extend(right[j:])         # other side is already in order
    return out


def hybrid_merge_sort(items: list, key, cutoff: int = 32) -> list:
    """
    Merge Sort that hands small pieces to insertion sort. Stable.
    Below `cutoff` items, insertion sort's low overhead beats more splitting.
    """
    if len(items) <= cutoff:
        return insertion_sort(items[:], key)      # sort a COPY: the caller's list is untouched
    mid = len(items) // 2
    return _merge(hybrid_merge_sort(items[:mid], key, cutoff),
                  hybrid_merge_sort(items[mid:], key, cutoff), key)


def quick_sort(items: list, key, rng) -> list:
    """
    O(n log n) on average, O(n^2) worst case. Returns a NEW list.

    Stable as written: each pass scans left to right and appends to the
    less / equal / greater lists in order, so equal keys keep their order.
    (The classic in-place version, which swaps elements, is NOT stable,
    but it uses far less extra memory.)

    The random pivot avoids the sorted-input trap, and the 'equal' list is
    finished in one pass, so keys with many duplicates sort much faster.
    `rng` is a random.Random(seed), so runs are repeatable.
    """
    if len(items) <= 1:
        return items[:]
    pivot = key(rng.choice(items))
    less, equal, greater = [], [], []
    for item in items:
        k = key(item)
        if k < pivot:
            less.append(item)
        elif k > pivot:
            greater.append(item)
        else:
            equal.append(item)
    return quick_sort(less, key, rng) + equal + quick_sort(greater, key, rng)
