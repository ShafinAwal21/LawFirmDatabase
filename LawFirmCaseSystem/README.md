# Law Firm Case Management System

A case database for 1,000,000 law-firm cases, built from scratch: hand-written
sorting, searching, a plain binary search tree and an AVL tree, measured
against each other.

## Run it

Everything runs from this folder with one command, `main.py`:

```bash
python main.py generate                 # build data/cases.csv (1,000,000 cases, ~15 s)
python main.py demo                     # walkthrough of the database (~20 s)
python main.py demo --max-n 100000      # a faster walkthrough
python main.py benchmark                # every experiment -> results/results.csv (several minutes)
python main.py benchmark --max-n 20000 --repeats 1   # quick trial run
python main.py plot                     # charts -> results/figures/ (needs matplotlib)
python tests.py                         # check every algorithm and rule
```

`generate` must run first: the data and results are not stored in the
repository (the CSV is about 250 MB). For charts: `pip install matplotlib`.

## Files

| File | What it does |
|---|---|
| `main.py` | The one command that runs everything |
| `case_types.py` | The tree of practice areas (root, 4 case types, 16 subcases) |
| `records.py` | The case record classes, the key functions and the `check_case` rulebook |
| `generator.py` | Builds the repeatable fake dataset and saves and loads the CSV |
| `sorting.py` | Insertion, merge, hybrid merge and quick sort |
| `searching.py` | Linear search and binary search (returns the leftmost match) |
| `trees.py` | Plain BST and AVL tree, keyed by filing date, written with loops |
| `system.py` | `CaseManager`: the dictionary, AVL tree and client index kept in step |
| `demo.py` | The scripted presentation walkthrough |
| `experiments.py` | The timing experiments |
| `plots.py` | Log-log charts of the results |
| `tests.py` | Tests against obviously correct answers (`sorted()`, plain loops, a dict) |
| `DESIGN_DEFENSE.md` | Every design decision, the alternatives rejected, and known weaknesses |

Requires Python 3.9 or newer.
