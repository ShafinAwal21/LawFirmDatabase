# Design defense: Law Firm Case Management System

The design rests on one principle: every question the firm asks gets the structure that answers it fastest, and every structure points to the same case objects, so nothing is ever copied or out of date. Below is each major decision, what I rejected and why, and where the design is weak. A defense that hides its weak points won't survive questioning, so the weaknesses are listed, with the fixes already made and the ones still open.

All numbers are measured on the project's own dataset: 1,000,000 cases filed between 2016-01-01 and 2026-10-31 (3,957 distinct filing dates, about 253 cases per date, 198,740 clients, about 5 cases each).

## 1. Three structures instead of one

**The choice:** a dictionary by case ID, an AVL tree by filing date, and a dictionary of lists by client, all holding references to the same million `Case` objects.

**Why:** no single structure is fast at everything the firm asks.

| Question | Best structure | Cost (measured) |
|---|---|---|
| "Pull up case 600000" | Dictionary | O(1): 0.005 ms |
| "Everything filed in 2025" | Balanced tree | O(log d + results): 13.8 ms for 92,321 cases |
| "This client's history" | Dictionary of lists | O(1) to find, then sort about 5 cases |

A list alone would make the first question O(n). A dictionary alone can't answer the second without scanning everything. A date tree can't answer the first at all; you would need a second tree keyed by ID, and even that is O(log n) instead of O(1).

**What it costs:** the indexes hold references, not copies. Building all three for a million cases takes about **83 MB** (measured with `tracemalloc`). The real risk is that the structures fall out of step. That is why there are exactly two ways in and out (`open_case` and `remove_case`), both of which touch all three, and why `check_in_sync()` exists. It checks two things on all million cases in the demo:
- **membership:** all three structures hold exactly the same case objects;
- **placement:** every case sits where its own fields say it belongs (the tree node for its filing date, the list for its client, the dictionary entry for its ID). This catches a field such as `filed` being changed directly after a case was opened.

## 2. An AVL tree, not a plain BST, a sorted list or a red-black tree

**A plain BST:** fine on random data, a long chain on sorted data, and new cases arrive in roughly date order, which is its worst case. Inserting 20,000 cases in date order produced **3,937 levels against the AVL tree's 14**, and finding the latest date was about **260× slower** (0.19 ms against 0.001 ms, averaged over 1,000 searches). One honest qualification: because the tree has one node per date, the plain BST's chain can never be longer than the number of distinct dates. Its worst case is O(d) in dates, not O(n) in cases. That is still about 280 times more steps than the AVL tree, and d keeps growing every day the firm operates.

**A sorted list of dates with binary search:** finding the position is O(log d), but inserting in the middle shifts everything after it, which is O(d). Python's own `bisect` documentation warns that this slow insertion step dominates. To be fair, at this scale a sorted list would also work: there are only about 3,957 dates, and a new date that arrives in order is appended at the end in O(1). I chose the AVL tree because its O(log d) guarantee holds whatever order dates arrive in (backdated filings, bulk imports of old cases) and however many years of data accumulate. The sorted list is only fast while the input happens to be ordered.

**A red-black tree:** also guaranteed O(log n). Both trees need at most two rotations for an insert. The difference is on delete: an AVL tree may rotate at every level on the way back up, while a red-black tree needs at most three rotations. In exchange, the AVL tree is more strictly balanced (height at most about 1.44 log₂ n, against 2 log₂ n), so searches are slightly faster. This firm reads far more than it deletes, so the AVL trade-off fits, and the AVL tree is considerably easier to write and explain correctly.

## 3. One tree node per date, holding a list of that day's cases

**Why:** a million cases cover only 3,957 distinct filing dates. Grouping by date gives a tree of 3,957 nodes, 14 levels deep, instead of a million nodes. Range queries ask about dates anyway, so a node per date matches the question exactly.

**Rejected alternative:** a compound key of (date, case ID), one node per case. Every key would be unique, but the tree would be about 250 times larger and use far more memory, for no benefit to any query the firm actually asks.

**What it costs:** deleting one case scans that day's list (about 253 cases), so a delete is O(log d + k) rather than pure O(log n). That is a fair trade for a tree 250 times smaller, but it is a real cost.

## 4. Loops instead of recursion in the trees

Python stops recursion at about 1,000 levels by default. The plain BST in the experiment reaches 3,937 levels, so a recursive version would crash during the very experiment meant to show its weakness. (Raising the limit with `sys.setrecursionlimit` risks crashing the interpreter itself.) The cost is that the AVL tree has to carry its path in a list in order to rebalance on the way back up. That is more bookkeeping, but it can never crash.

The sorts do use recursion, deliberately. Merge Sort goes about 20 levels deep for a million items (log₂ 1,000,000 ≈ 20). Quick Sort's depth was measured at **43 sorting by name, 42 by settlement and 9 by subcase**, far below the limit.

## 5. `AVLTree` built as an extension of `BST`

Search, range queries and height are identical in both trees, so they are written once. More importantly, it makes the experiment fair: the two trees differ only in rebalancing, so any difference in timing comes from rebalancing alone. The measurements show that rebalancing has a cost too. On random input the plain BST builds faster (24 ms against 50 ms for 20,000 cases), and the AVL tree only pays off when input is ordered.

## 6. Sorts as pure functions with a key

They return a new list, never change their input, and never print or time anything. That is what makes the timings honest (the clock measures only the sort) and the tests simple: `tests.py` checks every sort against Python's `sorted()`, object by object, which proves both that the result is sorted and that it is stable. The key function means one Merge Sort serves every field.

**What it costs:** O(n) extra memory per sort. An in-place sort would save it, but would complicate both correctness and testing.

## 7. Quick Sort: list-based, three-way, random pivot

- **A random pivot** avoids the O(n²) trap on sorted input, which matters because the data often arrives sorted. Measured: Quick Sort takes the same time on random, sorted and reversed input.
- **The three-way split** finishes every copy of the pivot value in one pass. The cleanest evidence compares the two algorithms on the same key. On 1,000,000 cases:

  | Key | Distinct values | Merge Sort | Quick Sort | Quick Sort is |
  |---|---|---|---|---|
  | Client name | 161,928 | 7.10 s | 3.38 s | 2.1× faster |
  | Subcase | 16 | 5.06 s | 0.55 s | **9.2× faster** |

  Merge Sort does the same O(n log n) work whatever the keys are. Quick Sort's advantage grows from 2× to 9× as duplicates increase, which isolates the effect of the three-way split.
- **Building new lists** keeps it stable and short enough to explain.

**What it costs:** O(n) extra memory, and in theory an O(n²) worst case remains, though with random pivots its probability is negligible.

## 8. Sort by name once, then binary search many times

Sorting a million cases by name takes about 7 seconds (measured 6.6–7.1 s). Each binary search afterwards takes about 0.005 ms. A plain scan of all million cases takes about 113 ms. So sorting pays for itself after about **61 searches**: below that, scanning is cheaper; above it, sort-once wins, and by more with every search. This is amortization: pay once, benefit many times.

**The list stays current as cases change.** Opening or removing a case doesn't throw the sorted list away: binary search finds the case's place, and it is inserted or removed in place. On a million cases that takes **0.85 ms to open and 0.16 ms to remove**, against about 7 s to re-sort. The insert is still O(n), because the list shifts everything after the new position, but that shift is one fast memory move. Only renaming a client discards the list, because a rename moves that client's cases to a different part of the order.

**Why a sorted list rather than a dictionary of names?** For one exact name, a dictionary would be O(1). But the menu lets users type just the start of a name ("Smith" or "Garcia, M"), and a dictionary can only answer exact keys. On the sorted list, binary search finds the first name that is ≥ "Smith" in O(log n), and every match follows it: **4,285 cases in 1.2 ms** on a million cases.

`binary_search` returns the **leftmost** match, which is what makes reading forward safe: `find_by_client_name` is guaranteed to see every case with that name. Different clients can share a name, so the menu groups the matches by client and lists people with the same name as separate choices.

## 9. Closing a case is not deleting it

In a firm, a closed case is a finished case with an outcome, and its record matters more than ever. `close_case` is all-or-nothing:
1. every check that can fail without touching the case runs first: does the case exist, is it already closed, is the settlement amount valid;
2. only then are the four fields (status, outcome, closing date, settlement) changed together;
3. if the rulebook rejects the result, or any other error occurs, all four are restored before the error is passed on.

A bad request can never leave a half-changed record, and a closed case can't be closed a second time with a different outcome. `tests.py` sends five different invalid requests and checks that the case is unchanged after each one.

## 10. Why not just use a database (SQLite)?

Because it would do the indexing, sorting and searching for you, and those are what this project is graded on. The design copies what a real database does internally (a primary-key index, an ordered index on dates, a secondary index on clients), but builds each piece by hand, where it can be measured. A real database would use a B-tree for the ordered index; this project uses an AVL tree.

## 11. A menu-driven terminal interface

Running `python main.py` opens a numbered menu: look up a case, find a client by name, list cases between two dates, open a new case, update or close or remove a case, top settlements, caseload, and a consistency check.

**Why a terminal menu:** it needs no installs, works unchanged in a GitHub codespace (where a desktop window can't display), and keeps the interface code separate from the algorithms. `app.py` only asks questions and shows results; every piece of real work is a `CaseManager` call, so the interface can't break an index.

**What makes it user friendly:**
- every prompt says what it expects, with an example, and a default in [brackets] that Enter accepts;
- a wrong answer gets a plain explanation and the question again, never a crash;
- Enter on an empty answer, or Ctrl+C, goes back to the menu from anywhere;
- opening a case is a guided six-step form that only offers valid choices (only the roles, outcomes and attorneys that the rulebook allows for that case type);
- long lists are shown 20 rows at a time, and any case in a list can be opened by typing its ID;
- each result shows how long it took and which structure answered it, so the interface also demonstrates the project;
- changes are saved to the CSV on quit, after asking. If only part of the data was loaded, it refuses to save, because that would overwrite the full file with the part.

## Weaknesses

### Fixed in this version

| Weakness | Fix |
|---|---|
| A rejected or failed close could leave a half-changed record | `close_case` validates first, changes all four fields together, and rolls back on any error |
| A closed case could be closed again, overwriting its outcome | `close_case` now rejects an already closed case |
| Renaming a client left the sorted name list out of order | `rename_client()` changes the name and discards the sorted list |
| `check_in_sync` only checked that cases were present, not where | It now also checks every case is stored under its own date, client and ID |
| "Top 5 settlements" reversed a sorted list, which flipped the order of equal amounts | It sorts by the negative amount, so the largest come first and ties keep their order |
| The BST-vs-AVL search time was a single, noisy measurement | The demo now averages 1,000 searches |
| Opening a case discarded the sorted name list, so the next name search re-sorted everything (about 7 s) | The case is inserted into the sorted list in place: 0.85 ms on a million cases |
| Name search needed the exact full name | Prefix search: "Smith" finds every name starting with Smith |
| The program could only be run with typed commands | An interactive menu with guided, validated prompts (section 11) |

### Still open, and what I would say about each

| Weakness | Why it exists | Honest fix |
|---|---|---|
| Inserting into the sorted name list is O(n), because everything after the new position shifts | A Python list is one block of memory | Fast enough at a million cases (0.85 ms); a balanced tree keyed by name would make it O(log n) |
| Python can't stop code from changing a case's fields directly | Python has no truly private attributes | All changes go through `CaseManager` methods; `check_in_sync` now detects a case stored under the wrong date or client, and a name list left out of order |
| A closed case can't be corrected | Closing is deliberately final | A separate `correct_outcome()` method that records who changed what and when |
| "Top 5 settlements" sorts all 206,606 settled cases | It reuses the project's Quick Sort, to showcase project code | A heap (`heapq.nlargest`) does it in O(m log k) |
| Removing a case scans the client's list and that date's list | Plain lists inside the indexes | Fine at about 5 and about 253 items each; it would matter only if those grew large |
| The case tree has only 21 nodes, so its speed benefit is negligible | The tree is about modeling and traversal, not speed | Present it as data modeling and a breadth-first traversal, not a performance win |
| Python is slow in absolute terms | The course allows it, and it is quicker to write | Absolute times aren't the point; the growth rates (slopes on the log-log charts) are |
