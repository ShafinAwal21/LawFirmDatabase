"""
plots.py - turns results/results.csv into PNG charts in results/figures/.

Needs matplotlib:  python3 -m pip install matplotlib

Every timing chart is log-log (both axes on a log scale). On a log-log chart
an O(n) algorithm is a straight line of slope 1 and O(n^2) a line of slope 2,
so the SLOPE shows the growth rate. That's the point, not the absolute times.
"""
from __future__ import annotations

import csv
from collections import defaultdict
from pathlib import Path

from experiments import RESULTS

FIGURES = RESULTS.parent / "figures"

# Fixed colour order (colourblind-checked palette); one colour per thing being
# compared, used in the same order on every chart.
COLORS = ["#2a78d6", "#eb6834", "#1baf7a", "#eda100"]
INK, MUTED, GRID = "#1f1f1e", "#6b6a65", "#e4e3df"


def _load() -> dict:
    """{(experiment, order): [(n, median_s, tree_height), ...]} sorted by n."""
    if not RESULTS.exists():
        raise FileNotFoundError(f"{RESULTS} not found: run `python main.py benchmark` first")
    series = defaultdict(list)
    with open(RESULTS, newline="") as f:
        for row in csv.DictReader(f):
            height = int(row["tree_height"]) if row["tree_height"] else None
            series[(row["experiment"], row["order"])].append(
                (int(row["n"]), float(row["median_s"]), height))
    for points in series.values():
        points.sort()
    return series


def _panel(ax, lines, title, ylabel="Median time (seconds)", value=1, log_y=True):
    """Draw up to four lines on one axis, with a legend and a label at each line's end."""
    drawn = 0
    for (label, points), color in zip(lines, COLORS):
        points = [p for p in points if p[value] is not None]
        if not points:
            continue
        xs, ys = [p[0] for p in points], [p[value] for p in points]
        ax.plot(xs, ys, color=color, linewidth=2, marker="o", markersize=6,
                markeredgecolor="white", markeredgewidth=1.5, label=label)
        ax.annotate(label, (xs[-1], ys[-1]), xytext=(6, 0), textcoords="offset points",
                    va="center", fontsize=8, color=INK)
        drawn += 1
    ax.set_xscale("log")
    if log_y:
        ax.set_yscale("log")
    ax.set_title(title, loc="left", fontsize=11, color=INK, fontweight="bold")
    ax.set_xlabel("Number of cases (n)", color=MUTED, fontsize=9)
    ax.set_ylabel(ylabel, color=MUTED, fontsize=9)
    ax.grid(True, which="major", color=GRID, linewidth=0.8)
    ax.tick_params(colors=MUTED, labelsize=8)
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    for side in ("left", "bottom"):
        ax.spines[side].set_color(GRID)
    ax.margins(x=0.25)                       # room for the end-of-line labels
    if drawn >= 2:
        ax.legend(frameon=False, fontsize=8, loc="upper left", labelcolor=INK)


def make_charts() -> None:
    try:
        import matplotlib
        matplotlib.use("Agg")                # draw to files, no window needed
        import matplotlib.pyplot as plt
    except ImportError:
        print("matplotlib is not installed. Install it with:\n"
              "    python3 -m pip install matplotlib")
        return
    s = _load()
    FIGURES.mkdir(parents=True, exist_ok=True)

    def get(name, order="random"):
        return s.get((name, order), [])

    def save(fig, filename):
        fig.tight_layout()
        fig.savefig(FIGURES / filename, dpi=160, facecolor="white")
        plt.close(fig)
        print(f"  {FIGURES / filename}")

    print("Writing charts:")

    # 1. The O(n log n) sorts head to head on random input
    fig, ax = plt.subplots(figsize=(8, 5))
    _panel(ax, [("Merge sort", get("Merge sort by date")),
                ("Quick sort", get("Quick sort by date")),
                ("Hybrid merge sort", get("Hybrid merge sort by date")),
                ("Python sorted()", get("Python sorted() by date"))],
           "Sorting by filing date, random input")
    save(fig, "1_sorts_random.png")

    # 2. Does input order matter? Small multiples: one panel per algorithm, same scale
    fig, axes = plt.subplots(1, 2, figsize=(11, 4.5), sharey=True)
    for ax, algo in zip(axes, ("Merge sort", "Quick sort")):
        _panel(ax, [(o.capitalize(), get(f"{algo} by date", o))
                    for o in ("random", "sorted", "reversed")],
               f"{algo}: input order")
    save(fig, "2_input_order.png")

    # 3. Insertion sort: O(n) on sorted input, O(n^2) on random
    fig, ax = plt.subplots(figsize=(8, 5))
    _panel(ax, [(o.capitalize(), get("Insertion sort by date", o))
                for o in ("random", "nearly sorted", "sorted")],
           "Insertion sort: input order changes the growth rate")
    save(fig, "3_insertion_sort.png")

    # 4. Many distinct keys vs very few: where three-way Quick Sort wins
    fig, ax = plt.subplots(figsize=(8, 5))
    _panel(ax, [("Merge sort, by name", get("Merge sort by client")),
                ("Quick sort, by name", get("Quick sort by client")),
                ("Merge sort, by subcase", get("Merge sort by subcase")),
                ("Quick sort, by subcase", get("Quick sort by subcase"))],
           "Duplicate keys: names (many values) vs subcases (16 values)")
    save(fig, "4_duplicate_keys.png")

    # 5. Trees: build time and height as two separate panels (never two y-scales)
    trees = [("BST, random order", get("BST insert", "random")),
             ("BST, date order", get("BST insert", "sorted")),
             ("AVL, random order", get("AVL insert", "random")),
             ("AVL, date order", get("AVL insert", "sorted"))]
    fig, axes = plt.subplots(1, 2, figsize=(12, 4.5))
    _panel(axes[0], trees, "Building the tree")
    _panel(axes[1], trees, "Tree height", ylabel="Levels", value=2)
    save(fig, "5_trees.png")

    # 6. Searching by name
    fig, ax = plt.subplots(figsize=(8, 5))
    _panel(ax, [("Linear search", get("Linear search by client (100 lookups)")),
                ("Binary search", get("Binary search by client (100 lookups)"))],
           "100 searches by client name")
    save(fig, "6_search.png")
