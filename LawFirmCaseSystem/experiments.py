"""
experiments.py - every timing experiment, saved to results/results.csv.

An Experiment says WHAT to time and on WHICH inputs:
    Experiment(name, kind, run, sizes, orders, key, prepare=None)
      run      the function being timed; it receives the prepared input
      sizes    how many cases to feed it
      orders   how the input is arranged first (random, sorted, ...)
      key      what the input is ordered by, and what sort output is checked against
      prepare  optional, NOT timed: turns the cases into run()'s input
               (used by the searches, which need a sorted list and targets)

Every sort's output is checked after every run, so a wrong algorithm can
never produce a "fast" result. Garbage collection is paused while the clock
runs, so Python's memory cleanup doesn't land randomly inside a timing.
"""
from __future__ import annotations

import csv
import gc
import random
import statistics
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from generator import load_csv
from records import by_client, by_date, by_subcase
from searching import binary_search, linear_search
from sorting import hybrid_merge_sort, insertion_sort, merge_sort, quick_sort
from trees import AVLTree, BST

RESULTS = Path(__file__).resolve().parent / "results" / "results.csv"

RANDOM, SORTED, REVERSED, NEARLY_SORTED = "random", "sorted", "reversed", "nearly sorted"
SIZES = [1_000, 10_000, 100_000, 1_000_000]
SMALL = [500, 1_000, 2_000, 5_000]               # insertion sort is O(n^2)
TREE_SIZES = [1_000, 2_000, 5_000, 10_000, 20_000]  # a plain BST in date order is slow
LOOKUPS = 100                                    # searches per timed search run


@dataclass
class Experiment:
    name: str
    kind: str                       # "sort", "tree" or "search"
    run: Callable
    sizes: list
    orders: list
    key: Callable
    prepare: Callable | None = None


def _build(tree_class):
    """A function that inserts every case into a new tree of the given class."""
    def build(cases):
        tree = tree_class()
        for c in cases:
            tree.insert(c.filed, c)
        return tree
    return build


def _search_setup(cases):
    """Not timed: sort by name once and pick LOOKUPS names spread across the list."""
    ordered = sorted(cases, key=by_client)
    step = max(1, len(ordered) // LOOKUPS)
    return ordered, [ordered[i].client.name for i in range(0, len(ordered), step)][:LOOKUPS]


EXPERIMENTS = [
    # ---- sorting by date: how input order changes each algorithm ----------
    Experiment("Insertion sort by date", "sort", lambda d: insertion_sort(d[:], by_date),
               SMALL, [RANDOM, NEARLY_SORTED, SORTED], by_date),
    Experiment("Merge sort by date", "sort", lambda d: merge_sort(d, by_date),
               SIZES, [RANDOM, SORTED, REVERSED], by_date),
    Experiment("Hybrid merge sort by date", "sort", lambda d: hybrid_merge_sort(d, by_date),
               SIZES, [RANDOM], by_date),
    Experiment("Quick sort by date", "sort", lambda d: quick_sort(d, by_date, random.Random(7)),
               SIZES, [RANDOM, SORTED, REVERSED], by_date),
    Experiment("Python sorted() by date", "sort", lambda d: sorted(d, key=by_date),
               SIZES, [RANDOM], by_date),

    # ---- many distinct keys (names) vs very few (16 subcases) --------------
    Experiment("Merge sort by client", "sort", lambda d: merge_sort(d, by_client),
               SIZES, [RANDOM], by_client),
    Experiment("Quick sort by client", "sort", lambda d: quick_sort(d, by_client, random.Random(7)),
               SIZES, [RANDOM], by_client),
    Experiment("Merge sort by subcase", "sort", lambda d: merge_sort(d, by_subcase),
               SIZES, [RANDOM], by_subcase),
    Experiment("Quick sort by subcase", "sort", lambda d: quick_sort(d, by_subcase, random.Random(7)),
               SIZES, [RANDOM], by_subcase),

    # ---- trees: building one, in random and in date order -----------------
    Experiment("BST insert", "tree", _build(BST), TREE_SIZES, [RANDOM, SORTED], by_date),
    Experiment("AVL insert", "tree", _build(AVLTree), TREE_SIZES + [100_000, 1_000_000],
               [RANDOM, SORTED], by_date),

    # ---- searching by name: LOOKUPS searches per run ----------------------
    Experiment(f"Linear search by client ({LOOKUPS} lookups)", "search",
               lambda st: [linear_search(st[0], t, by_client) for t in st[1]],
               [1_000, 10_000, 100_000], [RANDOM], by_client, _search_setup),
    Experiment(f"Binary search by client ({LOOKUPS} lookups)", "search",
               lambda st: [binary_search(st[0], t, by_client) for t in st[1]],
               SIZES, [RANDOM], by_client, _search_setup),
]


def arrange(cases: list, order: str, key) -> list:
    """Return the cases in the requested order (a new list)."""
    if order == RANDOM:
        return cases[:]                  # the CSV rows are already in random order
    ordered = sorted(cases, key=key)
    if order == SORTED:
        return ordered
    if order == REVERSED:
        return ordered[::-1]
    if order == NEARLY_SORTED:           # sorted, then 1% of items swapped at random
        rng = random.Random(11)
        for _ in range(max(1, len(ordered) // 100)):
            i, j = rng.randrange(len(ordered)), rng.randrange(len(ordered))
            ordered[i], ordered[j] = ordered[j], ordered[i]
        return ordered
    raise ValueError(f"unknown order {order!r}")


def check(exp: Experiment, data: list, result) -> int | str:
    """Raise AssertionError if the result is wrong. Returns the tree height for trees."""
    if exp.kind == "sort":
        assert len(result) == len(data), f"{exp.name}: lost or gained items"
        assert [exp.key(c) for c in result] == sorted(exp.key(c) for c in data), \
            f"{exp.name}: output is not sorted"
        return ""
    if exp.kind == "tree":
        assert result.size == len(data), f"{exp.name}: wrong number of cases in the tree"
        return result.height()
    if exp.kind == "search":
        ordered, targets = data
        assert all(i != -1 and exp.key(ordered[i]) == t for i, t in zip(result, targets)), \
            f"{exp.name}: a search missed"
        return ""
    raise ValueError(exp.kind)


def time_once(run, arg) -> tuple[float, object]:
    gc.collect()
    gc.disable()
    try:
        start = time.perf_counter()
        result = run(arg)
        return time.perf_counter() - start, result
    finally:
        gc.enable()


def run_all(max_n: int | None = None, repeats: int = 5) -> None:
    biggest = max(s for e in EXPERIMENTS for s in e.sizes)
    limit = biggest if max_n is None else min(max_n, biggest)
    print(f"Loading up to {limit:,} cases...")
    cases = load_csv(limit=limit)
    print(f"Loaded {len(cases):,}. {repeats} run(s) per measurement.\n")

    RESULTS.parent.mkdir(parents=True, exist_ok=True)
    with open(RESULTS, "w", newline="") as f:
        out = csv.writer(f)
        out.writerow(["experiment", "kind", "n", "order", "repeats",
                      "median_s", "best_s", "tree_height"])
        for exp in EXPERIMENTS:
            for n in exp.sizes:
                if n > len(cases):
                    continue
                for order in exp.orders:
                    data = arrange(cases[:n], order, exp.key)
                    arg = exp.prepare(data) if exp.prepare else data
                    times, extra = [], ""
                    for _ in range(repeats):
                        seconds, result = time_once(exp.run, arg)
                        extra = check(exp, arg, result)
                        times.append(seconds)
                    median = statistics.median(times)
                    out.writerow([exp.name, exp.kind, n, order, repeats,
                                  f"{median:.6f}", f"{min(times):.6f}", extra])
                    f.flush()
                    height = f"   height {extra}" if extra != "" else ""
                    print(f"  {exp.name:38} n={n:>9,}  {order:13} "
                          f"{median * 1000:>12,.2f} ms{height}")
    print(f"\nSaved {RESULTS}")
