"""
tests.py - checks every algorithm and every CaseManager rule.

    python tests.py

Each test compares our code against an answer that is obviously right
(Python's sorted(), a plain loop, a simple dict). No test library needed:
a failed `assert` stops the run and says which check broke.
"""
from __future__ import annotations

import bisect
import random
from datetime import date, timedelta

from generator import build_dataset
from records import Case, by_client, by_date, by_settlement, by_subcase
from searching import binary_search, linear_search, lower_bound, upper_bound
from sorting import hybrid_merge_sort, insertion_sort, merge_sort, quick_sort
from system import CaseManager
from trees import AVLTree, BST

CASES = build_dataset(3_000, seed=1)


def test_sorts_match_sorted_and_are_stable():
    for key in (by_date, by_client, by_subcase):
        expected = sorted(CASES, key=key)        # Python's sort is stable: the reference
        for name, sort in [("insertion", lambda d, k: insertion_sort(d[:], k)),
                           ("merge", merge_sort), ("hybrid", hybrid_merge_sort),
                           ("quick", lambda d, k: quick_sort(d, k, random.Random(3)))]:
            before = CASES[:]
            result = sort(CASES, key)
            # same objects in the same order = sorted AND stable
            assert [id(c) for c in result] == [id(c) for c in expected], f"{name} by {key.__name__}"
            assert [id(c) for c in CASES] == [id(c) for c in before], f"{name} changed its input"


def test_binary_search_finds_the_first_match():
    ordered = sorted(CASES, key=by_subcase)      # 16 values, so every key repeats a lot
    for target in {c.subcase for c in CASES}:
        assert binary_search(ordered, target, by_subcase) == \
            linear_search(ordered, target, by_subcase), target
    assert binary_search(ordered, "No Such Subcase", by_subcase) == -1
    assert binary_search([], "x", by_subcase) == -1
    keys = [c.subcase for c in ordered]          # Python's bisect module is the reference
    for target in sorted(set(keys)) + ["A", "Car", "Zzz"]:
        assert lower_bound(ordered, target, by_subcase) == bisect.bisect_left(keys, target)
        assert upper_bound(ordered, target, by_subcase) == bisect.bisect_right(keys, target)


def test_prefix_search_matches_a_plain_scan():
    firm = _firm()
    for prefix in ("S", "Sm", "Smith, ", "Garcia, M", "Zzz", "a"):
        got = [id(c) for c in firm.find_by_name_prefix(prefix)]
        want = {id(c) for c in firm.by_id.values() if c.client.name.startswith(prefix)}
        assert len(got) == len(want) and set(got) == want, prefix


def test_name_list_stays_sorted_through_opens_and_removes():
    firm = _firm()
    firm.cases_by_client()                       # build it once
    _open_defendant_case(firm)                   # inserted in place, not re-sorted
    for case_id in list(firm.by_id)[:50]:
        firm.remove_case(case_id)                # removed in place
    assert firm.has_name_index, "the sorted list was thrown away"
    fresh = merge_sort(list(firm.by_id.values()), by_client)
    assert [c.client.name for c in firm.cases_by_client()] == [c.client.name for c in fresh]
    firm.check_in_sync()


def _check_avl_shape(node):
    """Returns the height; asserts the AVL rule and stored heights everywhere (no recursion)."""
    heights, stack = {}, [(node, False)]
    while stack:
        n, children_done = stack.pop()
        if n is None:
            continue
        if children_done:
            hl, hr = heights.get(id(n.left), 0), heights.get(id(n.right), 0)
            assert abs(hl - hr) <= 1, "AVL rule broken"
            assert n.height == 1 + max(hl, hr), "stored height is wrong"
            heights[id(n)] = n.height
        else:
            stack += [(n, True), (n.left, False), (n.right, False)]
    return heights.get(id(node), 0)


def test_trees_against_a_dict():
    rng = random.Random(5)
    for tree in (BST(), AVLTree()):
        model = {}                               # date -> list of case IDs: the reference
        for c in CASES:
            tree.insert(c.filed, c)
            model.setdefault(c.filed, []).append(c.case_id)
        live = CASES[:]
        rng.shuffle(live)
        for c in live[:2_000]:                   # delete two thirds, checking as we go
            assert tree.delete(c.filed, c.case_id)
            model[c.filed].remove(c.case_id)
            if not model[c.filed]:
                del model[c.filed]
        assert not tree.delete(date(1900, 1, 1), 1), "deleting a missing case must fail"
        assert tree.size == sum(len(v) for v in model.values())
        for d, ids in model.items():
            assert [c.case_id for c in tree.search(d)] == ids
        lo, hi = date(2019, 1, 1), date(2021, 6, 30)
        got = [c.case_id for c in tree.range_query(lo, hi)]
        want = [i for d in sorted(model) if lo <= d <= hi for i in model[d]]
        assert got == want, "range query"
        if isinstance(tree, AVLTree):
            _check_avl_shape(tree.root)


def _firm():
    firm = CaseManager()
    for c in build_dataset(500, seed=2):
        firm.open_case(c)
    return firm


def _open_defendant_case(firm):
    """A fresh open Securities Fraud case (our client is always the Defendant there)."""
    base = next(c for c in firm.by_id.values() if c.case_type == "Securities Fraud")
    new = Case(max(firm.by_id) + 1, base.client, base.attorney, "Insider Trading",
               "Defendant", date(2026, 1, 5), "Open", 0)
    firm.open_case(new)
    return new


def _snapshot(case):
    return (case.status, case.outcome, case.closed_on, case.settlement)


def test_close_case_is_all_or_nothing():
    firm = _firm()
    case = _open_defendant_case(firm)
    before = _snapshot(case)
    bad_requests = [
        ("Settled", date(2026, 3, 1), 5_000_000),   # rulebook: a Defendant gets no settlement
        ("Settled", date(2026, 3, 1), -500),        # Settlement itself rejects the amount
        ("Settled", date(2026, 3, 1), 12.5),        # not whole cents
        ("Exploded", date(2026, 3, 1), None),       # not an outcome at all
        ("Dismissed", date(2025, 1, 1), None),      # closed before it was filed
    ]
    for outcome, closed_on, cents in bad_requests:
        try:
            firm.close_case(case.case_id, outcome, closed_on, cents)
        except ValueError:
            pass
        else:
            raise AssertionError(f"{outcome}, {cents} should have been rejected")
        assert _snapshot(case) == before, f"case changed by a rejected request: {outcome}, {cents}"

    firm.close_case(case.case_id, "Dismissed", date(2026, 3, 1))
    closed = _snapshot(case)
    try:
        firm.close_case(case.case_id, "Lost at Trial", date(2026, 4, 1))
    except ValueError:
        pass
    else:
        raise AssertionError("closing an already closed case should be rejected")
    assert _snapshot(case) == closed, "re-closing changed a closed record"
    assert not firm.update_status(case.case_id, "Open"), "a closed case can't reopen"


def test_rename_client_keeps_name_search_correct():
    firm = _firm()
    client_id, history = next(iter(firm.cases_for_client.items()))
    firm.find_by_client_name("anything")        # builds the sorted name list
    assert firm.rename_client(client_id, "Aaaaa, Renamed Q.")
    assert {id(c) for c in firm.find_by_client_name("Aaaaa, Renamed Q.")} == \
        {id(c) for c in history}
    assert not firm.rename_client(-1, "Nobody")


def test_largest_settlements():
    firm = _firm()
    top = firm.largest_settlements(5)
    settled = [c for c in firm.by_id.values() if c.settlement]
    expected = sorted(settled, key=by_settlement, reverse=True)[:5]
    assert [c.settlement.amount_cents for c in top] == \
        [c.settlement.amount_cents for c in expected]


def test_sync_check_catches_a_misplaced_case():
    firm = _firm()
    firm.check_in_sync()                         # a healthy firm passes
    victim = next(iter(firm.by_id.values()))
    victim.filed += timedelta(days=1)            # changed behind CaseManager's back
    try:
        firm.check_in_sync()
    except AssertionError:
        pass
    else:
        raise AssertionError("check_in_sync missed a case stored under the wrong date")


def test_open_and_remove_keep_all_three_in_step():
    firm = _firm()
    ids = list(firm.by_id)
    random.Random(9).shuffle(ids)
    for case_id in ids[:300]:
        assert firm.remove_case(case_id)
    assert not firm.remove_case(ids[0]), "removing twice must fail"
    firm.check_in_sync()
    assert firm.find_case(ids[0]) is None


if __name__ == "__main__":
    tests = [f for name, f in sorted(globals().items()) if name.startswith("test_")]
    for test in tests:
        test()
        print(f"  ok  {test.__name__}")
    print(f"\nAll {len(tests)} tests passed.")
