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

To use it in a web browser instead, run `python main.py gui` and open http://localhost:8000.
See [The browser GUI](#the-browser-gui) below for what it can do.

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

## The browser GUI

The same database in a web page, with buttons and forms instead of typed answers.
It needs nothing installed: Python's own web server runs it.

```bash
python main.py gui                    # all cases
python main.py gui --max-n 100000     # loads faster; changes can't be saved
python main.py gui --port 8080        # if port 8000 is already in use
```

Then open http://localhost:8000. In a GitHub codespace, click **Open in Browser** when
it offers, or open the **PORTS** tab. If there is no data yet, it creates 1,000,000
cases first (about 15 seconds). Press Ctrl+C in the terminal to stop it.

### One search box

The box at the top answers every lookup. It works out what you typed and says which
structure answered:

| You type | It reads it as | Answered by |
|---|---|---|
| `600412` | a case ID | the dictionary, O(1) |
| `Smith` or `Garcia, M` | the start of a client's name | binary search on the sorted names, O(log n) |
| `2025`, `2025-03` or `2025-03-14` | a year, month or day of filings | the AVL tree range query, O(log d + k) |
| `2025-01-01 to 2025-06-30` | a range of filing dates | the AVL tree range query |

Results stay in a list on the left and the open case stays on the right, so nothing is
lost by opening a case. Each case carries a coloured edge for its practice area (the
key is under the list). Keyboard: `/` jumps to the search box, ↑ and ↓ move through the
results, Enter opens one.

### The five tabs

| Tab | What you can do |
|---|---|
| **Cases** | The results of the search box, and the open case with its progress line (filed, in progress, closed) and the changes it allows. Click a client to see their cases, oldest first. |
| **Open a case** | A guided form that only offers what the rulebook allows: the sides our client can take and the attorneys in that practice area. Works for an existing client (search by name) or a new one. A second button checks that the dictionary, the AVL tree and the client lists all agree. |
| **BST vs AVL** | Builds a plain BST and an AVL tree from the same 1,000, 5,000, 10,000 or 20,000 cases, in date order or random order. Compares their height, the nodes a search walks, build time, and search time averaged over 1,000 searches, and **draws both trees to the same scale**: in date order the AVL tree is a small triangle and the plain BST a line thousands of levels long. |
| **Sort race** | Runs every sorting algorithm on the same 100, 500, 1,000, 10,000 or 1,000,000 cases, 3 runs each, and ranks them by average time. **Download as CSV** saves every race for the report. At 1,000,000, Insertion sort runs only on already sorted input, because O(n²) on random input would take hours. |
| **Charts** | The log-log figures from `python main.py plot` (run `benchmark`, then `plot`, first). |

### Changing a case

The open case has a **Change this case** panel:

- **Mark as Open / Pending**;
- **Add hours**, billed at the attorney's hourly rate;
- **Close the case** with an outcome and a closing date. The settlement box appears only
  when our client is the Plaintiff and the outcome is Settled;
- **Remove this record**, which asks for a second click to confirm.

Every change is a `CaseManager` call, so all three indexes stay in step. A change the
rulebook rejects is explained on the page, and the case is left exactly as it was. A
closed case can only be removed: it can't be reopened or closed again.

### Timings

Each result shows how long it took and which structure answered it. **Every sort is timed in milliseconds, or in seconds once it reaches 1,000 ms**: the Sort race table, a client's case history (Merge Sort by date), and the one-time Merge Sort by name on the first name search. Other operations pick the clearest unit (µs, ms or s).

### Saving

Changes stay in memory until you save them, as in the menu:

- press **Save to CSV**, which appears in the header once something has changed; or
- press Ctrl+C in the terminal, and answer **y** when it asks to save.

If only part of the data was loaded with `--max-n`, saving is refused, because it would
overwrite the full file with that part.

## Files

| File | What it does |
|---|---|
| `main.py` | The one command that runs everything; on its own it opens the menu |
| `app.py` | The interactive menu: asks questions and shows results; all the work is done by `CaseManager` |
| `gui.py`, `gui.html` | The browser GUI: a small built-in web server (`gui.py`) and the page it serves (`gui.html`). Every search and change is a `CaseManager` call |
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
| `NOTES.md` | Presenter notes: GUI walkthrough, design choices, likely questions, code tour |

Requires Python 3.9 or newer.
