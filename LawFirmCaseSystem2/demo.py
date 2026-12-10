"""
demo.py - a scripted walkthrough of the database for the presentation.

    python main.py demo                 # all 1,000,000 cases
    python main.py demo --max-n 1000000 # the same million, with the size written out
"""
from __future__ import annotations      # lets `int | None` work on Python 3.9

import time
from datetime import date, timedelta

from case_types import ROOT, children
from generator import load_csv
from records import Case, Party, by_date
from system import CaseManager
from trees import BST


def _timer():
    start = time.perf_counter()
    return lambda: time.perf_counter() - start


SEARCH_RUNS = 1_000


def _average(action, runs: int = SEARCH_RUNS) -> float:
    """Average seconds per call. One sub-millisecond timing is mostly noise;
    the average of many is stable from run to run."""
    start = time.perf_counter()
    for _ in range(runs):
        action()
    return (time.perf_counter() - start) / runs


def _ms(seconds: float) -> str:
    return f"{seconds * 1000:,.3f} ms" if seconds < 1 else f"{seconds:,.2f} s"


def _money(cents: int) -> str:
    return f"${cents / 100:,.2f}"


def _heading(n: int, text: str) -> None:
    print(f"\n{'=' * 72}\n{n}. {text}\n{'=' * 72}")


def _show(c: Case) -> None:
    print(f"  Case {c.case_id}  {c.case_type} / {c.subcase}")
    print(f"    Client:   {c.client.name} ({c.client_role}), {c.client.job_title}")
    print(f"    Attorney: {c.attorney.name}, {_money(c.attorney.hourly_rate_cents)}/hr")
    print(f"    Filed {c.filed}   Status: {c.status}   Billed: {_money(c.billed_cents)}")
    if c.status == "Closed":
        extra = f"   Settlement: {_money(c.settlement.amount_cents)}" if c.settlement else ""
        print(f"    Closed {c.closed_on}   Outcome: {c.outcome}{extra}")
    for p in c.parties:
        print(f"    {p.role + ':':20} {p.name}")


def run_demo(max_n: int | None = None) -> None:
    # 1 -------------------------------------------------------------------
    _heading(1, "Load the data and open every case")
    t = _timer()
    cases = load_csv(limit=max_n)
    loaded = t()
    firm, t = CaseManager(), _timer()
    for c in cases:
        firm.open_case(c)
    print(f"  Loaded {len(cases):,} cases in {_ms(loaded)}, opened them in {_ms(t())}")
    print(f"  AVL tree: {firm.by_date.height()} levels for every filing date "
          f"({len(firm.cases_for_client):,} clients)")

    # 2 -------------------------------------------------------------------
    _heading(2, "Caseload by practice area (counts rolled up the case tree)")
    t = _timer()
    load = firm.caseload()
    took = t()
    print(f"  {ROOT}: {load[ROOT]:,} cases")
    for case_type in children(ROOT):
        print(f"  ├─ {case_type}: {load[case_type]:,}")
        for sub in children(case_type):
            print(f"  │    {sub:22} {load[sub]:>9,}")
    print(f"  ({_ms(took)})")

    # 3 -------------------------------------------------------------------
    _heading(3, "Find a case by its ID (dictionary lookup)")
    target = cases[len(cases) // 2].case_id
    t = _timer()
    case = firm.find_case(target)
    took = t()
    _show(case)
    print(f"  Found in {_ms(took)}")

    # 4 -------------------------------------------------------------------
    _heading(4, "A client's full case history")
    client_id = max(firm.cases_for_client, key=lambda k: len(firm.cases_for_client[k]))
    t = _timer()
    history = firm.client_history(client_id)
    took = t()
    print(f"  {history[0].client.name}: {len(history)} cases, oldest first ({_ms(took)})")
    for c in history[:8]:
        print(f"    {c.filed}  {c.case_id}  {c.subcase:22} {c.status:8} {c.outcome or ''}")

    # 5 -------------------------------------------------------------------
    _heading(5, "Search by client name (sort once, then binary search)")
    t = _timer()
    firm.cases_by_client()
    sort_time = t()
    name = case.client.name
    t = _timer()
    matches = firm.find_by_client_name(name)
    search_time = t()
    print(f"  Sorted {len(firm.by_id):,} cases by name with Merge Sort: {_ms(sort_time)} (once)")
    print(f"  Binary search for '{name}': {len(matches)} case(s) in {_ms(search_time)}")
    for c in matches[:5]:
        print(f"    {c.case_id}  {c.subcase:22} filed {c.filed}")

    # 6 -------------------------------------------------------------------
    _heading(6, "Billing report for 2025 (AVL range query)")
    start, end = date(2025, 1, 1), date(2025, 12, 31)
    t = _timer()
    in_range = firm.cases_between(start, end)
    total = sum(c.billed_cents for c in in_range)
    took = t()
    print(f"  {len(in_range):,} cases filed in 2025, billed {_money(total)} ({_ms(took)})")
    print(f"  First filed: {in_range[0].filed}, last filed: {in_range[-1].filed}")

    # 7 -------------------------------------------------------------------
    _heading(7, "A new case, from intake to outcome")
    attorney = next(c.attorney for c in cases if c.case_type == "Securities Fraud")
    new = Case(case_id=max(firm.by_id) + 1, client=case.client, attorney=attorney,
               subcase="Insider Trading", client_role="Defendant", filed=date(2026, 11, 19),
               status="Open", billed_cents=0,
               parties=[Party("U.S. Securities and Exchange Commission", "Opposing Party",
                              "Government"),
                        Party("Reyes, Dana", "Government Attorney", "Person")])
    firm.open_case(new)
    print("  Opened:")
    _show(new)
    firm.update_status(new.case_id, "Pending")
    print(f"  Status changed to: {firm.find_case(new.case_id).status}")
    print("  Try to close it as 'Settled' with a $50,000 payout to our accused client:")
    try:
        firm.close_case(new.case_id, "Settled", date(2027, 3, 1), 5_000_000)
    except ValueError as err:
        print(f"    REJECTED: {err}")
        print(f"    Case left unchanged: status {new.status}, settlement {new.settlement}")
    new.billed_cents = 4_275_000
    firm.close_case(new.case_id, "Dismissed", date(2027, 3, 1))
    print("  Closed correctly:")
    _show(new)

    # 8 -------------------------------------------------------------------
    _heading(8, "Largest settlements (Quick Sort on the settled cases)")
    t = _timer()
    top = firm.largest_settlements(5)
    took = t()
    for c in top:
        print(f"    {_money(c.settlement.amount_cents):>16}  {c.case_id:>8}  "
              f"{c.subcase:22} {c.client.name}")
    print(f"  ({_ms(took)})")

    # 9 -------------------------------------------------------------------
    _heading(9, "Remove a case record, then check the three structures agree")
    firm.remove_case(new.case_id)
    print(f"  Removed case {new.case_id}: find_case -> {firm.find_case(new.case_id)}")
    t = _timer()
    firm.check_in_sync()
    print(f"  Dictionary, AVL tree and client lists all hold the same "
          f"{len(firm.by_id):,} cases ({_ms(t())})")

    # 10 ------------------------------------------------------------------
    _heading(10, "Why the AVL tree: the same dates in a plain BST, inserted in date order")
    sample = sorted(cases[:20_000], key=by_date)
    plain = BST()
    t = _timer()
    for c in sample:
        plain.insert(c.filed, c)
    build = t()
    latest = sample[-1].filed
    plain_search = _average(lambda: plain.search(latest))
    avl_search = _average(lambda: firm.by_date.search(latest))
    print(f"  Plain BST, {len(sample):,} cases in date order: {plain.height():,} levels "
          f"(built in {_ms(build)})")
    print(f"  AVL tree, all {len(firm.by_id):,} cases: {firm.by_date.height()} levels")
    print(f"  Find the latest date (average of {SEARCH_RUNS:,} searches): "
          f"plain BST {_ms(plain_search)}, AVL {_ms(avl_search)} "
          f"({plain_search / avl_search:,.0f}x faster)")
    print()
