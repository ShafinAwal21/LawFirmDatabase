"""
records.py - what a case IS: the record classes, the key functions the sorts
use, and check_case(), the rulebook every case must pass.

Money is always whole CENTS (int), never a float, so totals never drift.

Memory matters with a million cases, so the classes use __slots__ (no
per-object dictionary), and Party is an immutable NamedTuple, so identical
parties can be shared between cases instead of stored again.
"""
from __future__ import annotations

from datetime import date
from typing import NamedTuple

from case_types import CLIENT_ROLES, case_type_of


class Client:
    __slots__ = ("client_id", "name", "job_title")

    def __init__(self, client_id: int, name: str, job_title: str):
        self.client_id = client_id
        self.name = name                    # "Last, First M."
        self.job_title = job_title

    def __repr__(self):
        return f"Client({self.client_id}, {self.name!r})"


class Attorney:
    __slots__ = ("attorney_id", "name", "practice_area", "hourly_rate_cents")

    def __init__(self, attorney_id: int, name: str, practice_area: str,
                 hourly_rate_cents: int):
        self.attorney_id = attorney_id
        self.name = name
        self.practice_area = practice_area  # one of the case types
        self.hourly_rate_cents = hourly_rate_cents

    def __repr__(self):
        return f"Attorney({self.attorney_id}, {self.name!r})"


class Party(NamedTuple):
    """Anyone else involved in a case. Immutable, so one object can be shared."""
    name: str
    role: str        # "Opposing Party", "Opposing Counsel", "Judge", ...
    kind: str        # "Person", "Company" or "Government"


class Settlement:
    """Money paid TO the firm's client when a case settles."""
    __slots__ = ("amount_cents", "paid_on")

    def __init__(self, amount_cents: int, paid_on: date):
        if not isinstance(amount_cents, int) or amount_cents <= 0:
            raise ValueError(f"a settlement must be a positive whole number of cents, "
                             f"not {amount_cents!r}")
        self.amount_cents = amount_cents
        self.paid_on = paid_on

    def __repr__(self):
        return f"Settlement({self.amount_cents}, {self.paid_on})"


class Case:
    """
    One case. Plain class with __slots__ (not a dataclass) to save memory.
    No __eq__ is defined, so two Case objects are equal only if they are the
    SAME object: list.remove(case) removes exactly that case and no other.
    """
    __slots__ = ("case_id", "client", "attorney", "subcase", "client_role", "filed",
                 "status", "billed_cents", "parties", "outcome", "closed_on", "settlement")

    def __init__(self, case_id: int, client: Client, attorney: Attorney, subcase: str,
                 client_role: str, filed: date, status: str, billed_cents: int,
                 parties: list[Party] | None = None, outcome: str | None = None,
                 closed_on: date | None = None, settlement: Settlement | None = None):
        self.case_id = case_id
        self.client = client
        self.attorney = attorney
        self.subcase = subcase              # a leaf of the case tree
        self.client_role = client_role      # "Plaintiff" or "Defendant"
        self.filed = filed
        self.status = status                # "Open", "Pending" or "Closed"
        self.billed_cents = billed_cents
        self.parties = parties if parties is not None else []
        self.outcome = outcome              # only once Closed
        self.closed_on = closed_on          # only once Closed
        self.settlement = settlement        # only for some Closed cases

    @property
    def case_type(self) -> str:
        """Worked out from the case tree, so it can never disagree with the subcase."""
        return case_type_of(self.subcase)

    def __repr__(self):
        return f"Case({self.case_id}, {self.subcase!r}, filed {self.filed}, {self.status})"


# ---- key functions: what the sorts and searches compare -----------------
def by_case_id(c: Case) -> int:
    return c.case_id


def by_client(c: Case) -> str:
    return c.client.name


def by_date(c: Case) -> date:
    return c.filed


def by_subcase(c: Case) -> str:
    return c.subcase


def by_settlement(c: Case) -> int:
    return c.settlement.amount_cents


# ---- the rulebook --------------------------------------------------------
STATUSES = ("Open", "Pending", "Closed")

OUTCOMES: dict[str, tuple[str, ...]] = {
    "Plaintiff": ("Settled", "Won at Trial", "Lost at Trial", "Dismissed", "Withdrawn"),
    "Defendant": ("Dismissed", "Won at Trial", "Lost at Trial", "Settled"),
}


def check_case(case: Case) -> None:
    """
    Raise ValueError if the case breaks any rule; return None if it is valid.

    Settlement rule: a settlement is money paid TO our client, so it exists
    only when our client is the Plaintiff and the case was Settled (and then
    it must exist). A Defendant who settles pays; they never receive one.
    """
    try:
        case_type = case_type_of(case.subcase)
    except KeyError:
        raise ValueError(f"unknown subcase {case.subcase!r}") from None
    roles = CLIENT_ROLES[case_type]
    if case.client_role not in roles:
        raise ValueError(f"in {case_type} our client must be {' or '.join(roles)}, "
                         f"not {case.client_role!r}")
    if case.status not in STATUSES:
        raise ValueError(f"status must be one of {STATUSES}, not {case.status!r}")
    if not isinstance(case.billed_cents, int) or case.billed_cents < 0:
        raise ValueError(f"billed_cents must be a whole number >= 0, not {case.billed_cents!r}")

    if case.status != "Closed":
        if case.outcome is not None or case.closed_on is not None or case.settlement is not None:
            raise ValueError("only a Closed case can have an outcome, closing date or settlement")
        return

    allowed = OUTCOMES[case.client_role]
    if case.outcome not in allowed:
        raise ValueError(f"a {case.client_role} case can't end as {case.outcome!r}; "
                         f"allowed: {', '.join(allowed)}")
    if case.closed_on is None or case.closed_on < case.filed:
        raise ValueError("a Closed case needs a closing date on or after its filing date")
    pays_client = case.client_role == "Plaintiff" and case.outcome == "Settled"
    if pays_client and case.settlement is None:
        raise ValueError("a Plaintiff whose case Settled must have a settlement amount")
    if not pays_client and case.settlement is not None:
        raise ValueError(f"a {case.client_role} whose case ended as {case.outcome!r} "
                         f"can't receive a settlement")
