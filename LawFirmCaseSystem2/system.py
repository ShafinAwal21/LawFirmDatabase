"""
system.py - the law firm itself.

CaseManager keeps THREE structures in step, all pointing at the same Case objects:
  by_id            : dict     Case ID -> Case              (O(1) lookups and status updates)
  by_date          : AVLTree  date -> cases                (ordered listings, billing ranges)
  cases_for_client : dict     client_id -> list of Cases   (a client's case history, O(1))
The one rule: every add and every delete touches ALL THREE.

Closing a case (it ends, with an outcome) is not the same as removing it
(the record is deleted): close_case() and remove_case() are separate.
"""
from __future__ import annotations      # lets `int | None` work on Python 3.9

import random
from datetime import date

from case_types import children, walk
from records import Case, Settlement, by_client, by_date, by_settlement, check_case
from searching import binary_search, lower_bound, upper_bound
from sorting import merge_sort, quick_sort
from trees import AVLTree


class CaseManager:
    def __init__(self):
        self.by_id: dict[int, Case] = {}
        self.by_date = AVLTree()
        self.cases_for_client: dict[int, list[Case]] = {}
        self._by_name: list[Case] | None = None      # sorted-by-client list, built on demand

    # ---- adding and removing: always ALL THREE structures --------------
    def open_case(self, case: Case) -> None:
        """Add a new case. Rejects a duplicate ID or a case that breaks the rules."""
        if case.case_id in self.by_id:
            raise ValueError(f"case {case.case_id} already exists")
        check_case(case)
        self.by_id[case.case_id] = case
        self.by_date.insert(case.filed, case)
        self.cases_for_client.setdefault(case.client.client_id, []).append(case)
        if self._by_name is not None:                # keep the sorted name list current:
            i = upper_bound(self._by_name, by_client(case), by_client)
            self._by_name.insert(i, case)            # O(log n) to find + a fast O(n) shift

    def remove_case(self, case_id: int) -> bool:
        """Delete a case record entirely, from all three structures."""
        case = self.by_id.pop(case_id, None)
        if case is None:
            return False
        self.by_date.delete(case.filed, case_id)
        history = self.cases_for_client[case.client.client_id]
        history.remove(case)
        if not history:
            del self.cases_for_client[case.client.client_id]
        if self._by_name is not None:                # take it out of the sorted name list
            i = lower_bound(self._by_name, by_client(case), by_client)
            while self._by_name[i] is not case:      # step past other cases with that name
                i += 1
            self._by_name.pop(i)
        return True

    # ---- looking up and changing ----------------------------------------
    def find_case(self, case_id: int) -> Case | None:
        """dict only: O(1). None if the case doesn't exist."""
        return self.by_id.get(case_id)

    def update_status(self, case_id: int, status: str) -> bool:
        """Move a case between Open and Pending. (Finishing one is close_case.)
        All three structures hold the same object, so they all see the change."""
        if status not in ("Open", "Pending"):
            raise ValueError("status must be 'Open' or 'Pending'; use close_case() to close")
        case = self.find_case(case_id)
        if case is None or case.status == "Closed":
            return False
        case.status = status
        return True

    def close_case(self, case_id: int, outcome: str, closed_on: date,
                   settlement_cents: int | None = None) -> Case:
        """
        Finish a case with an outcome. The rulebook decides what is allowed:
        an outcome the subcase can't have, or a settlement where none is
        possible, is rejected and the case is left exactly as it was.

        All-or-nothing, in three steps:
          1. every check that can fail WITHOUT touching the case runs first
             (does it exist, is it already closed, is the settlement valid);
          2. only then are the four fields changed, together;
          3. if the rulebook rejects the result, or ANY error happens,
             the four fields are put back before the error is passed on.
        """
        case = self.find_case(case_id)
        if case is None:
            raise KeyError(f"no case {case_id}")
        if case.status == "Closed":
            raise ValueError(f"case {case_id} is already closed; a closed record "
                             f"can't be closed again")
        settlement = (Settlement(settlement_cents, closed_on)       # may raise: nothing
                      if settlement_cents is not None else None)    # has changed yet
        before = (case.status, case.outcome, case.closed_on, case.settlement)
        case.status, case.outcome, case.closed_on, case.settlement = (
            "Closed", outcome, closed_on, settlement)
        try:
            check_case(case)
        except Exception:                   # not just ValueError: roll back on anything
            case.status, case.outcome, case.closed_on, case.settlement = before
            raise
        return case

    def rename_client(self, client_id: int, new_name: str) -> bool:
        """
        Change a client's name. This is the ONLY safe way to do it: the sorted
        name list is ordered by name, so it must be thrown away and rebuilt.
        (Setting client.name directly would leave that list out of order, and
        binary search on an out-of-order list gives wrong answers.)
        Every case for this client shares one Client object, so one change
        updates them all.
        """
        history = self.cases_for_client.get(client_id)
        if not history:
            return False
        history[0].client.name = new_name
        self._by_name = None                         # the name index is now out of date
        return True

    # ---- questions the firm asks ----------------------------------------
    def client_history(self, client_id: int) -> list[Case]:
        """Every case for one client, oldest first."""
        return merge_sort(self.cases_for_client.get(client_id, []), by_date)

    def cases_between(self, start: date, end: date) -> list[Case]:
        """Every case filed start..end, in date order (AVL range query)."""
        return self.by_date.range_query(start, end)

    def billing_total(self, start: date, end: date) -> int:
        """Total billed (in cents) for cases filed start..end."""
        return sum(c.billed_cents for c in self.cases_between(start, end))

    @property
    def has_name_index(self) -> bool:
        """True once the sorted-by-name list has been built."""
        return self._by_name is not None

    def cases_by_client(self) -> list[Case]:
        """
        All cases sorted by client name. Sorted ONCE with Merge Sort; after that,
        open_case and remove_case keep it up to date in place (binary search for
        the spot, then insert or remove), so it never has to be re-sorted.
        Only rename_client throws it away, because a rename moves a client's
        cases to a different part of the order.
        """
        if self._by_name is None:
            self._by_name = merge_sort(list(self.by_id.values()), by_client)
        return self._by_name

    def find_by_name_prefix(self, prefix: str) -> list[Case]:
        """Every case whose client name STARTS WITH `prefix` ("Smith" finds
        "Smith, Anna B." and "Smithers, Joe K."), in name order.
        Binary search finds the first name >= prefix in O(log n); all the
        matches sit together from there. A dictionary can't do this: it only
        answers exact keys. This is why the names are kept sorted."""
        if not prefix:
            return []
        ordered = self.cases_by_client()
        i = lower_bound(ordered, prefix, by_client)
        matches = []
        while i < len(ordered) and ordered[i].client.name.startswith(prefix):
            matches.append(ordered[i])
            i += 1
        return matches

    def find_by_client_name(self, name: str) -> list[Case]:
        """Every case for a client name: binary search on the sorted list, then
        read forward through the matches (they sit next to each other)."""
        ordered = self.cases_by_client()
        i = binary_search(ordered, name, by_client)
        if i == -1:
            return []
        matches = []
        while i < len(ordered) and ordered[i].client.name == name:
            matches.append(ordered[i])
            i += 1
        return matches

    def largest_settlements(self, k: int = 5) -> list[Case]:
        """The k biggest settlements, largest first.
        Sorts by the NEGATIVE amount, so the biggest comes first. (Sorting
        smallest-first and reversing would also flip the order of equal
        settlements, which undoes the sort's stability.)"""
        settled = [c for c in self.by_id.values() if c.settlement]
        return quick_sort(settled, lambda c: -by_settlement(c), random.Random(7))[:k]

    def caseload(self) -> dict[str, int]:
        """
        Number of cases at every node of the case tree.
        Count each subcase once, then roll the counts UP the adjacency list:
        walking the breadth-first order backwards visits children before parents.
        """
        counts = {node: 0 for node in walk()}
        for c in self.by_id.values():
            counts[c.subcase] += 1
        for node in reversed(walk()):
            for child in children(node):
                counts[node] += counts[child]
        return counts

    # ---- self-check ------------------------------------------------------
    def check_in_sync(self) -> None:
        """
        Raise AssertionError if the three structures ever disagree.
        Two kinds of check:
          * membership: all three hold exactly the same case objects;
          * placement: every case sits where its OWN fields say it belongs
            (the tree node for its filing date, the list for its client,
            the dict entry for its ID). This catches a field such as
            `filed` being changed directly after the case was opened.
        """
        # placement
        for case_id, c in self.by_id.items():
            assert c.case_id == case_id, f"case {c.case_id} is stored under ID {case_id}"
        for client_id, cases in self.cases_for_client.items():
            for c in cases:
                assert c.client.client_id == client_id, \
                    f"case {c.case_id} belongs to client {c.client.client_id}, " \
                    f"but is in client {client_id}'s list"
        stack = [self.by_date.root] if self.by_date.root else []
        while stack:                                 # visit every tree node, no recursion
            node = stack.pop()
            for c in node.cases:
                assert c.filed == node.key, \
                    f"case {c.case_id} is filed {c.filed} but stored under {node.key}"
            stack.extend(child for child in (node.left, node.right) if child)

        # membership
        assert self.by_date.size == len(self.by_id), "tree and dict sizes differ"
        assert sum(len(v) for v in self.cases_for_client.values()) == len(self.by_id), \
            "client lists and dict sizes differ"
        in_tree = {id(c) for c in self.by_date.range_query(date.min, date.max)}
        in_lists = {id(c) for cases in self.cases_for_client.values() for c in cases}
        in_dict = {id(c) for c in self.by_id.values()}
        assert in_tree == in_dict, "tree and dict hold different cases"
        assert in_lists == in_dict, "client lists and dict hold different cases"

        # the sorted name list, if it has been built, must hold the same cases, in order
        if self._by_name is not None:
            assert len(self._by_name) == len(self.by_id) and \
                {id(c) for c in self._by_name} == in_dict, "name list and dict hold different cases"
            names = [c.client.name for c in self._by_name]
            assert all(a <= b for a, b in zip(names, names[1:])), "name list is out of order"
