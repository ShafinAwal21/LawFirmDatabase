"""
case_types.py - the firm's practice areas as a TREE, stored as an adjacency list.

    All Cases                      <- ROOT
    ├─ Securities Fraud            <- case types (4)
    │    Insider Trading ...       <- subcases (16), the leaves
    ├─ Personal Injury
    ...

1 root + 4 case types + 16 subcases = 21 nodes. Every case is filed under
one subcase (a leaf); its case type is that leaf's parent.
"""
from __future__ import annotations

from collections import deque

ROOT = "All Cases"

# The adjacency list: each node -> its children, in display order.
TREE: dict[str, list[str]] = {
    ROOT: ["Securities Fraud", "Personal Injury", "Employment", "Contract Dispute"],
    "Securities Fraud": ["Insider Trading", "Accounting Fraud",
                         "Ponzi Scheme", "Market Manipulation"],
    "Personal Injury": ["Car Accident", "Medical Malpractice",
                        "Slip and Fall", "Product Liability"],
    "Employment": ["Wrongful Termination", "Discrimination",
                   "Wage and Hour", "Harassment"],
    "Contract Dispute": ["Breach of Contract", "Commercial Lease",
                         "Construction", "Partnership Dispute"],
}

# Which side of a case the firm's client may be on, per case type.
# (In securities fraud the firm only defends the accused.)
CLIENT_ROLES: dict[str, tuple[str, ...]] = {
    "Securities Fraud": ("Defendant",),
    "Personal Injury": ("Plaintiff", "Defendant"),
    "Employment": ("Plaintiff", "Defendant"),
    "Contract Dispute": ("Plaintiff", "Defendant"),
}


def children(node: str) -> list[str]:
    """The node's children; a leaf (subcase) has none."""
    return TREE.get(node, [])


def walk() -> list[str]:
    """Every node in breadth-first order: root, then case types, then subcases.
    Reversed, this order visits every child before its parent."""
    order, queue = [], deque([ROOT])
    while queue:
        node = queue.popleft()
        order.append(node)
        queue.extend(children(node))
    return order


CASE_TYPES: list[str] = children(ROOT)
SUBCASES: list[str] = [sub for t in CASE_TYPES for sub in children(t)]
_PARENT: dict[str, str] = {sub: t for t in CASE_TYPES for sub in children(t)}


def case_type_of(subcase: str) -> str:
    """The case type a subcase belongs to (its parent in the tree).
    Raises KeyError for an unknown subcase."""
    return _PARENT[subcase]
