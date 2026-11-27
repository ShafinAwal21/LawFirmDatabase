"""
trees.py - a plain binary search tree and an AVL tree, keyed by filing date.

Every method uses LOOPS, not recursion: a lopsided BST can be thousands of
levels deep, and Python stops recursion at about 1,000 levels.

Each node holds EVERY case filed on its date, so the tree has one node per
distinct date (about 3,900 over ten years), not one per case.
"""
from __future__ import annotations      # lets newer type-hint syntax work on Python 3.9

from collections import deque


class Node:
    __slots__ = ("key", "cases", "left", "right", "height")

    def __init__(self, key, case):
        self.key = key              # a filing date
        self.cases = [case]         # ALL cases filed that day (dates repeat)
        self.left = None
        self.right = None
        self.height = 1             # used by the AVL tree only


class BST:
    """Plain binary search tree. Fast on random input, a long line on sorted input."""

    def __init__(self):
        self.root = None
        self.size = 0               # number of cases stored (not nodes)

    # ---- insert ---------------------------------------------------------
    def insert(self, key, case) -> None:
        """Walk down (smaller key -> left, bigger -> right) and attach. O(height)."""
        self.size += 1
        if self.root is None:
            self.root = Node(key, case)
            return
        node = self.root
        while True:
            if key == node.key:
                node.cases.append(case)         # another case filed that day
                return
            if key < node.key:
                if node.left is None:
                    node.left = Node(key, case)
                    return
                node = node.left
            else:
                if node.right is None:
                    node.right = Node(key, case)
                    return
                node = node.right

    # ---- search ---------------------------------------------------------
    def search(self, key) -> list:
        """Every case filed on `key`, or [] if none. O(height)."""
        node = self.root
        while node is not None:
            if key == node.key:
                return node.cases
            node = node.left if key < node.key else node.right
        return []

    # ---- delete ---------------------------------------------------------
    def delete(self, key, case_id) -> bool:
        """
        Remove ONE case (matched by case_id) from the node for `key`.
        If that was the node's last case, remove the node itself.
        Returns True if a case was removed.
        """
        parent, node = None, self.root
        while node is not None and node.key != key:
            parent, node = node, (node.left if key < node.key else node.right)
        if node is None or not self._remove_case(node, case_id):
            return False
        if not node.cases:
            self._remove_node(node, parent)
        return True

    def _remove_case(self, node, case_id) -> bool:
        for i, case in enumerate(node.cases):
            if case.case_id == case_id:
                node.cases.pop(i)
                self.size -= 1
                return True
        return False

    def _remove_node(self, node, parent) -> None:
        """The three textbook cases."""
        if node.left is not None and node.right is not None:
            # Two children: copy in the in-order successor (smallest key on the
            # right), then remove the successor, which has at most a right child.
            succ_parent, succ = node, node.right
            while succ.left is not None:
                succ_parent, succ = succ, succ.left
            node.key, node.cases = succ.key, succ.cases
            node, parent = succ, succ_parent
        child = node.left if node.left is not None else node.right   # 0 or 1 child
        if parent is None:
            self.root = child
        elif parent.left is node:
            parent.left = child
        else:
            parent.right = child

    # ---- range query ----------------------------------------------------
    def range_query(self, low, high) -> list:
        """
        Every case with low <= key <= high, in date order. O(height + results).
        An in-order walk with an explicit stack that skips branches outside the range.
        """
        out, stack, node = [], [], self.root
        while stack or node is not None:
            while node is not None:
                if node.key < low:
                    node = node.right           # this node and its left side are too early
                else:
                    stack.append(node)
                    node = node.left
            if not stack:
                break                           # nothing left at or after `low`
            node = stack.pop()
            if node.key > high:
                break                           # everything still to come is later
            out.extend(node.cases)
            node = node.right
        return out

    # ---- height ---------------------------------------------------------
    def height(self) -> int:
        """Number of levels. Counted level by level with a queue (no recursion)."""
        if self.root is None:
            return 0
        levels = 0
        queue = deque([self.root])
        while queue:
            levels += 1
            for _ in range(len(queue)):
                node = queue.popleft()
                if node.left:
                    queue.append(node.left)
                if node.right:
                    queue.append(node.right)
        return levels


class AVLTree(BST):
    """A BST that rebalances itself after every insert and delete.
    search, range_query and height are inherited from BST unchanged."""

    @staticmethod
    def _h(node) -> int:
        """Height of a node; an empty spot has height 0."""
        return node.height if node else 0

    def _update(self, node) -> None:
        node.height = 1 + max(self._h(node.left), self._h(node.right))

    def _balance(self, node) -> int:
        """Positive = left-heavy, negative = right-heavy."""
        return self._h(node.left) - self._h(node.right)

    def _rotate_right(self, node) -> Node:
        """Left child moves up; node moves down to the right."""
        pivot = node.left
        node.left = pivot.right
        pivot.right = node
        self._update(node)                      # node is now lower: update it first
        self._update(pivot)
        return pivot

    def _rotate_left(self, node) -> Node:
        """Right child moves up; node moves down to the left."""
        pivot = node.right
        node.right = pivot.left
        pivot.left = node
        self._update(node)
        self._update(pivot)
        return pivot

    def _rebalance(self, node) -> Node:
        """Fix one node and return the new top of its subtree."""
        self._update(node)
        balance = self._balance(node)
        if balance > 1:                                     # left-heavy
            if self._balance(node.left) < 0:                # left-right shape
                node.left = self._rotate_left(node.left)
            return self._rotate_right(node)
        if balance < -1:                                    # right-heavy
            if self._balance(node.right) > 0:               # right-left shape
                node.right = self._rotate_right(node.right)
            return self._rotate_left(node)
        return node

    def _rebalance_path(self, path: list) -> None:
        """Walk back UP the path, rebalancing each node and reattaching it."""
        for i in range(len(path) - 1, -1, -1):
            node = path[i]
            top = self._rebalance(node)
            if top is node:
                continue
            if i == 0:
                self.root = top
            elif path[i - 1].left is node:
                path[i - 1].left = top
            else:
                path[i - 1].right = top

    def insert(self, key, case) -> None:
        """Same walk as BST.insert, remembering the path, then rebalance up it."""
        self.size += 1
        if self.root is None:
            self.root = Node(key, case)
            return
        path, node = [], self.root
        while True:
            path.append(node)
            if key == node.key:
                node.cases.append(case)         # no new node: the shape is unchanged
                return
            if key < node.key:
                if node.left is None:
                    node.left = Node(key, case)
                    break
                node = node.left
            else:
                if node.right is None:
                    node.right = Node(key, case)
                    break
                node = node.right
        self._rebalance_path(path)

    def delete(self, key, case_id) -> bool:
        """Delete as in BST.delete, keeping the path, then rebalance back up it."""
        path, node = [], self.root
        while node is not None and node.key != key:
            path.append(node)
            node = node.left if key < node.key else node.right
        if node is None or not self._remove_case(node, case_id):
            return False
        if node.cases:
            return True                         # node still has cases: shape unchanged
        path.append(node)
        if node.left is not None and node.right is not None:
            succ = node.right                   # in-order successor, tracked on the path
            path.append(succ)
            while succ.left is not None:
                succ = succ.left
                path.append(succ)
            node.key, node.cases = succ.key, succ.cases
            node = succ
        child = node.left if node.left is not None else node.right
        path.pop()                              # `node` leaves the tree
        if not path:
            self.root = child
        elif path[-1].left is node:
            path[-1].left = child
        else:
            path[-1].right = child
        self._rebalance_path(path)
        return True
