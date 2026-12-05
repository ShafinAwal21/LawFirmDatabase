# Law Firm Case Management System

A case database for 1,000,000 law-firm cases, built from scratch: hand-written
sorting, searching, a plain binary search tree and an AVL tree, measured
against each other.

## Run it

Everything runs from this folder. To use the database, just run:

```bash
python main.py
```

That opens a numbered menu: look up a case, find a client by name (or the start
of one), list cases between two dates, open, update, close or remove a case,
and more. If there is no data yet, it offers to create some. Every question
shows an example and a default in [brackets]; press Enter on an empty answer,
or Ctrl+C, to go back to the menu. Changes are saved when you quit.

To use it in a web browser instead:

```bash
python main.py gui
```

Then open http://localhost:8000 (in a GitHub codespace, click **Open in Browser**
when it offers, or open the **PORTS** tab). The page has three tabs: **Find cases**
(by ID, by the start of a client's name, or between two dates), **Sort race** (every
sorting algorithm on the same 100, 500, 1,000, 10,000 or 1,000,000 cases, 3 runs each,
ranked by average time in ms, with a CSV download of every race; at 1,000,000, Insertion
sort runs only on already sorted input, because O(n²) on random input would take hours) and **Charts** (the figures
from `python main.py plot`). It needs nothing installed. Press Ctrl+C in the terminal
to stop it.

The other commands, for the experiments and the presentation:

```bash
python main.py generate                 # build data/cases.csv (1,000,000 cases, ~15 s)
python main.py demo                     # walkthrough of the database (~20 s)
python main.py demo --max-n 100000      # a faster walkthrough
python main.py benchmark                # every experiment -> results/results.csv (several minutes)
python main.py benchmark --max-n 20000 --repeats 1   # quick trial run
python main.py plot                     # charts -> results/figures/ (needs matplotlib)
python tests.py                         # check every algorithm and rule
```

The menu creates data for you if there is none; otherwise run `generate` first. The data and results are not stored in the
repository (the CSV is about 250 MB). For charts: `pip install matplotlib`.

## Files

| File | What it does |
|---|---|
| `main.py` | The one command that runs everything; on its own it opens the menu |
| `app.py` | The interactive menu: asks questions and shows results; all the work is done by `CaseManager` |
| `gui.py`, `gui.html` | The web interface: a small built-in web server (`gui.py`) and the page it serves (`gui.html`) |
| `case_types.py` | The tree of practice areas (root, 4 case types, 16 subcases) |
| `records.py` | The case record classes, the key functions and the `check_case` rulebook |
| `generator.py` | Builds the repeatable fake dataset and saves and loads the CSV |
| `sorting.py` | Insertion, merge, hybrid merge and quick sort |
| `searching.py` | Linear search, binary search (leftmost match), and lower and upper bounds for prefix search and in-place inserts |
| `trees.py` | Plain BST and AVL tree, keyed by filing date, written with loops |
| `system.py` | `CaseManager`: the dictionary, AVL tree and client index kept in step |
| `demo.py` | The scripted presentation walkthrough |
| `experiments.py` | The timing experiments |
| `plots.py` | Log-log charts of the results |
| `tests.py` | Tests against obviously correct answers (`sorted()`, plain loops, a dict) |
| `DESIGN_DEFENSE.md` | Every design decision, the alternatives rejected, and known weaknesses |

Requires Python 3.9 or newer.
