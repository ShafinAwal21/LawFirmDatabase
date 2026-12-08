"""
gui.py - the case database in a web browser.

    python main.py gui                  (then open http://localhost:8000)
    python main.py gui --max-n 100000   (load fewer cases, to start faster)

Five tabs:
  * Find cases   - look up a case by ID, find a client by the start of their
    name, or list the cases filed between two dates (with the billing total).
    Any case shown can be changed: mark it Open or Pending, add billed hours,
    close it with an outcome, or remove it.
  * Open a case  - the same guided form as the terminal menu, with only the
    choices the rulebook allows; plus a button that checks the indexes agree.
  * BST vs AVL   - build a plain BST and an AVL tree from the same cases, in
    date order or random order, and compare their height and search time.
  * Sort race    - run every sorting algorithm on the same 100, 500, 1,000,
    10,000 or 1,000,000 cases, 3 runs each, and rank them by average time in ms.
    (At 1,000,000, Insertion sort runs only on already sorted input.)
  * Charts       - the log-log charts from `python main.py plot`.

Uses only Python's built-in web server (http.server): nothing to install.
In a GitHub codespace, the codespace forwards the port and offers to open it
in your browser. Like app.py, this file only asks and shows: every search and
every change is a CaseManager call, and every sort is one of the functions in
sorting.py, so the page can't put the three indexes out of step.

The data file is made automatically: if data/cases.csv is missing when the
GUI starts, it generates 1,000,000 cases first, and the page says so.
"Export current data" (Open a case tab) writes every case as it is now,
changes included, to data/data.csv. It happens once: an existing data.csv is
never overwritten.

Saving works like the terminal menu: changes stay in memory until you press
"Save to CSV" on the page, or answer yes when you stop the server with Ctrl+C.
If only part of the data was loaded (--max-n), saving is refused, because it
would overwrite the full file with that part.
"""
from __future__ import annotations

import gc
import json
import random
import time
from datetime import date
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from case_types import CASE_TYPES, CLIENT_ROLES, SUBCASES, case_type_of, children
from generator import DATA, build_dataset, load_csv, save_csv
from records import OUTCOMES, Case, Client, Party, by_case_id, by_client, by_date, by_subcase
from sorting import hybrid_merge_sort, insertion_sort, merge_sort, quick_sort
from system import CaseManager
from trees import AVLTree, BST

HERE = Path(__file__).resolve().parent
PAGE = HERE / "gui.html"
FIGURES = HERE / "results" / "figures"
EXPORT = DATA.parent / "data.csv"       # "Export current data" writes here, once

RACE_SIZES = (100, 500, 1_000, 10_000, 1_000_000)
RACE_RUNS = 3                           # runs per algorithm; the average is reported
INSERTION_LIMIT = 10_000                # above this, Insertion sort only runs on sorted input:
                                        # O(n^2) on 1,000,000 random cases would take hours
FIELDS = {                              # what the race can sort by
    "date": ("Filing date", by_date),
    "client": ("Client name", by_client),
    "subcase": ("Subcase", by_subcase),
    "id": ("Case ID", by_case_id),
}
ORDERS = ("random", "sorted", "reversed")
ALGORITHMS = [                          # (name, Big-O, function(list, key) -> sorted list)
    ("Insertion sort", "O(n²)", lambda d, k: insertion_sort(d[:], k)),
    ("Merge sort", "O(n log n)", merge_sort),
    ("Hybrid merge sort", "O(n log n)", hybrid_merge_sort),
    ("Quick sort", "O(n log n) average", lambda d, k: quick_sort(d, k, random.Random(7))),
    ("Python sorted()", "O(n log n), written in C", lambda d, k: sorted(d, key=k)),
]
TREE_SIZES = (1_000, 5_000, 10_000, 20_000)   # same sizes as the tree experiment
TREE_ORDERS = {"date": "date order (how new cases really arrive)", "random": "random order"}
SEARCH_RUNS = 1_000                     # searches averaged per tree, as in demo.py
MAX_BODY = 64_000                       # largest request body the server accepts


# ---- turning cases into JSON ------------------------------------------------
def money(cents: int) -> str:
    return f"${cents / 100:,.2f}"


def case_json(c: Case) -> dict:
    return {
        "id": c.case_id, "filed": c.filed.isoformat(), "type": c.case_type,
        "subcase": c.subcase, "client": c.client.name, "client_id": c.client.client_id,
        "job": c.client.job_title, "role": c.client_role, "attorney": c.attorney.name,
        "rate": money(c.attorney.hourly_rate_cents), "status": c.status,
        "outcome": c.outcome, "closed_on": c.closed_on.isoformat() if c.closed_on else None,
        "billed": money(c.billed_cents),
        "settlement": money(c.settlement.amount_cents) if c.settlement else None,
        "parties": [{"name": p.name, "role": p.role} for p in c.parties],
    }


def row_json(c: Case) -> dict:
    """The short form used in tables."""
    return {"id": c.case_id, "filed": c.filed.isoformat(), "subcase": c.subcase,
            "client": c.client.name,
            "status": c.outcome if c.status == "Closed" else c.status}


def whole_number(text, what: str) -> int:
    try:
        return int(str(text).replace(",", "").strip())
    except ValueError:
        raise ValueError(f"Please type {what} as a whole number, like 600000.") from None


def a_date(text, what: str) -> date:
    try:
        return date.fromisoformat(str(text))
    except ValueError:
        raise ValueError(f"The {what} must be a date written year-month-day, "
                         f"like 2025-03-31.") from None


def cents_from(text) -> int:
    """An amount of money typed as $50,000 or 50000.50, returned in cents."""
    try:
        dollars = float(str(text).replace("$", "").replace(",", "").strip())
    except ValueError:
        raise ValueError(f"'{text}' isn't an amount of money. Type it like 50000 "
                         f"or $50,000.00.") from None
    if dollars <= 0:
        raise ValueError("The settlement must be more than zero.")
    return round(dollars * 100)


def end_key(tree, rightmost: bool):
    """The smallest (or largest) key in a tree: walk all the way left (or right)."""
    node = tree.root
    if node is None:
        return None
    while (node.right if rightmost else node.left) is not None:
        node = node.right if rightmost else node.left
    return node.key


def nodes_walked(tree, key) -> int:
    """How many nodes a search for `key` visits: the same walk as BST.search,
    counted. This is the number the tree's height decides."""
    node, steps = tree.root, 0
    while node is not None:
        steps += 1
        if key == node.key:
            break
        node = node.left if key < node.key else node.right
    return steps


def timed(action):
    """Run `action` once; return (seconds, result)."""
    start = time.perf_counter()
    result = action()
    return time.perf_counter() - start, result


# ---- the questions the page can ask ----------------------------------------
class Api:
    def __init__(self, firm: CaseManager, cases: list, loaded_all: bool = True,
                 generated_seconds: float | None = None):
        self.firm = firm
        self.generated_seconds = generated_seconds   # set if this run created the data file
        self.cases = cases              # in CSV order, which is random: the race's input
                                        # (as loaded: later changes don't affect the race)
        self.loaded_all = loaded_all    # only then is saving to the CSV safe
        self.changed = False
        self.next_id = max(firm.by_id) + 1 if firm.by_id else 100_000
        self.next_client_id = max(firm.cases_for_client, default=0) + 1
        attorneys = {}                  # practice area -> attorneys, by name (as in app.py)
        for c in firm.by_id.values():
            attorneys.setdefault(c.attorney.practice_area, {})[c.attorney.attorney_id] = c.attorney
        self.attorneys = {area: sorted(a.values(), key=lambda a: a.name)
                          for area, a in attorneys.items()}

    def summary(self, q: dict) -> dict:
        ids, tree = self.firm.by_id, self.firm.by_date
        first, last = end_key(tree, False), end_key(tree, True)
        return {"cases": len(ids), "clients": len(self.firm.cases_for_client),
                "first_id": min(ids) if ids else None, "last_id": max(ids) if ids else None,
                "first_date": first.isoformat() if first else None,
                "last_date": last.isoformat() if last else None,
                "tree_height": tree.height(),
                "sizes": [n for n in RACE_SIZES if n <= len(self.cases)],
                "tree_sizes": [n for n in TREE_SIZES if n <= len(self.cases)],
                "fields": {k: label for k, (label, _) in FIELDS.items()},
                "runs": RACE_RUNS, "changed": self.changed, "can_save": self.loaded_all,
                "data_file": DATA.name, "generated_seconds": self.generated_seconds,
                "export_file": f"{EXPORT.parent.name}/{EXPORT.name}",
                "exported": EXPORT.exists()}

    # ---- the form for a new case: only the choices the rulebook allows ----
    def options(self, q: dict) -> dict:
        return {"types": [{"name": t, "subcases": children(t), "roles": list(CLIENT_ROLES[t]),
                           "attorneys": [{"id": a.attorney_id, "name": a.name,
                                          "rate": money(a.hourly_rate_cents)}
                                         for a in self.attorneys.get(t, [])]}
                          for t in CASE_TYPES],
                "outcomes": {role: list(o) for role, o in OUTCOMES.items()},
                "today": date.today().isoformat(), "next_id": self.next_id}

    # ---- changing cases: every change is one CaseManager call -------------
    def _case(self, body: dict) -> Case:
        case_id = whole_number(body.get("id", ""), "a case ID")
        case = self.firm.find_case(case_id)
        if case is None:
            raise LookupError(f"There is no case {case_id:,}.")
        return case

    def _done(self, case: Case, message: str) -> dict:
        self.changed = True
        return {"case": case_json(case), "message": message}

    def open_case(self, body: dict) -> dict:
        subcase = body.get("subcase", "")
        if subcase not in SUBCASES:
            raise ValueError("Choose a kind of case from the list.")
        case_type = case_type_of(subcase)
        role = body.get("role", "")
        if role not in CLIENT_ROLES[case_type]:
            raise ValueError(f"In {case_type} cases our client can be: "
                             f"{', '.join(CLIENT_ROLES[case_type])}.")
        attorney_id = whole_number(body.get("attorney", ""), "an attorney")
        attorney = next((a for a in self.attorneys.get(case_type, [])
                         if a.attorney_id == attorney_id), None)
        if attorney is None:
            raise ValueError(f"Choose one of the firm's {case_type} attorneys.")
        filed = a_date(body.get("filed", ""), "filing date")

        if body.get("client_id"):                       # an existing client
            client_id = whole_number(body["client_id"], "a client ID")
            history = self.firm.cases_for_client.get(client_id)
            if not history:
                raise LookupError(f"There is no client {client_id}. Search for them by name.")
            client = history[0].client                  # the one shared Client object
        else:                                           # a new client
            name = str(body.get("name", "")).strip()
            if not name:
                raise ValueError("Type the new client's name, written Last, First "
                                 "(e.g. Garcia, Maria).")
            job = str(body.get("job", "")).strip() or "Not given"
            client = Client(self.next_client_id, name, job)

        opposing = str(body.get("opposing", "")).strip()
        parties = [Party(opposing, "Opposing Party", "Person")] if opposing else []
        case = Case(self.next_id, client, attorney, subcase, role, filed, "Open", 0, parties)
        try:
            self.firm.open_case(case)                   # checks the rulebook first
        except ValueError as err:
            raise ValueError(f"The case couldn't be opened: {err}") from None
        self.next_id += 1
        if client.client_id == self.next_client_id:
            self.next_client_id += 1
        return self._done(case, f"Opened case {case.case_id:,}.")

    def set_status(self, body: dict) -> dict:
        case = self._case(body)
        status = body.get("status", "")
        if status not in ("Open", "Pending"):
            raise ValueError("A case can be marked Open or Pending. To finish it, close it.")
        if not self.firm.update_status(case.case_id, status):
            raise ValueError("This case is closed. A closed record can't be reopened.")
        return self._done(case, f"Case {case.case_id:,} is now {status}.")

    def bill(self, body: dict) -> dict:
        case = self._case(body)
        if case.status == "Closed":
            raise ValueError("This case is closed, so no more hours can be billed to it.")
        hours = whole_number(body.get("hours", ""), "the hours")
        if not 1 <= hours <= 10_000:
            raise ValueError("Please choose from 1 to 10,000 hours.")
        case.billed_cents += hours * case.attorney.hourly_rate_cents
        return self._done(case, f"Added {hours:,} hour(s). Billed total is now "
                                f"{money(case.billed_cents)}.")

    def close(self, body: dict) -> dict:
        case = self._case(body)
        outcome = body.get("outcome", "")
        closed_on = a_date(body.get("closed_on", ""), "closing date")
        amount = str(body.get("settlement", "") or "").strip()
        cents = cents_from(amount) if amount else None
        try:
            self.firm.close_case(case.case_id, outcome, closed_on, cents)   # all or nothing
        except ValueError as err:
            raise ValueError(f"Not closed: {err}. The case was left exactly as it was.") from None
        return self._done(case, f"Case {case.case_id:,} closed as {outcome}.")

    def remove(self, body: dict) -> dict:
        case = self._case(body)
        self.firm.remove_case(case.case_id)
        self.changed = True
        return {"message": f"Case {case.case_id:,} was removed from all three indexes."}

    def save(self, body: dict) -> dict:
        if not self.loaded_all:
            raise ValueError("Only part of the data was loaded (--max-n), so saving would "
                             "overwrite the full file with that part. Nothing was saved.")
        seconds, _ = timed(lambda: save_csv(list(self.firm.by_id.values()), DATA))
        self.changed = False
        return {"message": f"Saved {len(self.firm.by_id):,} cases to {DATA.name} "
                           f"in {seconds:.1f} s."}

    def export(self, body: dict) -> dict:
        """Write every case as it is now to data/data.csv, once. An existing
        data.csv is never overwritten. The rows go to a temporary file first and
        are renamed at the end, so a half-written file can't block a later export."""
        if EXPORT.exists():
            raise ValueError(f"{EXPORT.name} already exists, so nothing was written. The "
                             f"export only happens once; delete that file to export again.")
        temp = EXPORT.with_name(EXPORT.name + ".part")
        try:
            seconds, _ = timed(lambda: save_csv(list(self.firm.by_id.values()), temp))
            temp.replace(EXPORT)
        except OSError as err:          # disk full, no permission...: say so, don't crash
            raise ValueError(f"The export couldn't be written: {err}") from None
        finally:
            temp.unlink(missing_ok=True)
        part = "" if self.loaded_all else " (only part of the data was loaded, with --max-n)"
        return {"message": f"Exported {len(self.firm.by_id):,} cases to "
                           f"{EXPORT.parent.name}/{EXPORT.name} in {seconds:.1f} s{part}."}

    def check(self, q: dict) -> dict:
        try:
            seconds, _ = timed(self.firm.check_in_sync)
        except AssertionError as err:
            return {"ok": False, "message": f"Problem found: {err}"}
        return {"ok": True, "seconds": seconds,
                "message": f"The dictionary, the AVL tree and the client lists agree on all "
                           f"{len(self.firm.by_id):,} cases."}

    # ---- BST vs AVL: the same cases into both trees ------------------------
    def trees(self, q: dict) -> dict:
        n = whole_number(q.get("n", "1000"), "a size")
        order = q.get("order", "date")
        if n not in TREE_SIZES or n > len(self.cases):
            raise ValueError(f"Choose a size from {', '.join(map(str, TREE_SIZES))}.")
        if order not in TREE_ORDERS:
            raise ValueError("Unknown input order.")
        data = self.cases[:n]                       # CSV order is random
        if order == "date":
            data = sorted(data, key=by_date)
        latest = max(c.filed for c in data)         # the search a busy firm makes most
        results = []
        for name, tree_class in (("Plain BST", BST), ("AVL tree", AVLTree)):
            tree = tree_class()
            gc.collect()
            gc.disable()                            # no garbage-collection pause mid-run
            try:
                start = time.perf_counter()
                for c in data:
                    tree.insert(c.filed, c)
                build = time.perf_counter() - start
                start = time.perf_counter()
                for _ in range(SEARCH_RUNS):
                    tree.search(latest)
                search = (time.perf_counter() - start) / SEARCH_RUNS
            finally:
                gc.enable()
            results.append({"name": name, "levels": tree.height(), "build_ms": build * 1000,
                            "search_ms": search * 1000, "walked": nodes_walked(tree, latest),
                            "correct": tree.size == n and len(tree.search(latest)) > 0})
        bst, avl = results
        return {"n": n, "order": TREE_ORDERS[order], "dates": len({c.filed for c in data}),
                "latest": latest.isoformat(), "runs": SEARCH_RUNS, "trees": results,
                "search_ratio": bst["search_ms"] / avl["search_ms"] if avl["search_ms"] else 1.0,
                "db_cases": len(self.firm.by_id), "db_levels": self.firm.by_date.height()}

    def case(self, q: dict) -> dict:
        case_id = whole_number(q.get("id", ""), "a case ID")
        seconds, c = timed(lambda: self.firm.find_case(case_id))
        if c is None:
            raise LookupError(f"There is no case {case_id:,}. Case IDs run from "
                              f"{min(self.firm.by_id):,} to {max(self.firm.by_id):,}.")
        return {"case": case_json(c), "seconds": seconds, "how": "dictionary lookup, O(1)"}

    def clients(self, q: dict) -> dict:
        prefix = q.get("prefix", "").strip()
        if not prefix:
            raise ValueError("Type a name, or the start of one, such as Smith.")
        built = 0.0
        if not self.firm.has_name_index:            # the first name search sorts once
            built, _ = timed(self.firm.cases_by_client)
        seconds, matches = timed(lambda: self.firm.find_by_name_prefix(prefix))
        if not matches and prefix != prefix.title():
            seconds, matches = timed(lambda: self.firm.find_by_name_prefix(prefix.title()))
        clients, counts = [], {}
        for c in matches:                           # one row per client, in name order
            cid = c.client.client_id
            if cid not in counts:
                clients.append(c.client)
                counts[cid] = 0
            counts[cid] += 1
        return {"total_clients": len(clients), "total_cases": len(matches),
                "clients": [{"id": cl.client_id, "name": cl.name, "job": cl.job_title,
                             "cases": counts[cl.client_id]} for cl in clients[:50]],
                "seconds": seconds, "built_seconds": built,
                "how": "binary search on the sorted name list, O(log n)"}

    def client(self, q: dict) -> dict:
        client_id = whole_number(q.get("id", ""), "a client ID")
        seconds, history = timed(lambda: self.firm.client_history(client_id))
        if not history:
            raise LookupError(f"There is no client {client_id}.")
        return {"name": history[0].client.name, "job": history[0].client.job_title,
                "rows": [row_json(c) for c in history], "seconds": seconds,
                "how": "dictionary of lists, then Merge Sort by date"}

    def range(self, q: dict) -> dict:
        try:
            start, end = date.fromisoformat(q["start"]), date.fromisoformat(q["end"])
        except (KeyError, ValueError):
            raise ValueError("Use dates written year-month-day, like 2025-03-31.")
        if start > end:
            raise ValueError("The start date must come before the end date.")
        seconds, found = timed(lambda: self.firm.cases_between(start, end))
        return {"count": len(found), "billing": money(sum(c.billed_cents for c in found)),
                "open": sum(c.status != "Closed" for c in found),
                "rows": [row_json(c) for c in found[:100]], "seconds": seconds,
                "how": "AVL tree range query, O(log d + k)"}

    def race(self, q: dict) -> dict:
        n = whole_number(q.get("n", "1000"), "a size")
        field = q.get("field", "date")
        order = q.get("order", "random")
        if n not in RACE_SIZES or n > len(self.cases):
            raise ValueError(f"Choose a size from {', '.join(map(str, RACE_SIZES))}.")
        if field not in FIELDS or order not in ORDERS:
            raise ValueError("Unknown field or input order.")
        label, key = FIELDS[field]
        data = self.cases[:n]
        if order != "random":
            data = sorted(data, key=key, reverse=order == "reversed")
        expected = [key(c) for c in sorted(data, key=key)]
        results, skipped = [], []
        for name, big_o, sort in ALGORITHMS:
            if name == "Insertion sort" and n > INSERTION_LIMIT and order != "sorted":
                # O(n^2): 100 times more cases than 10,000 means about 10,000 times longer.
                skipped.append({"name": name, "big_o": big_o, "skipped":
                                f"Not run: O(n²) on {n:,} {order} cases would take hours "
                                f"({n // INSERTION_LIMIT}× the cases of 10,000, so about "
                                f"{(n // INSERTION_LIMIT) ** 2:,}× the time). On already "
                                f"sorted input it is O(n), so it runs."})
                continue
            runs, output = [], None
            for _ in range(RACE_RUNS):
                gc.collect()
                gc.disable()                        # no garbage-collection pause mid-run
                try:
                    seconds, output = timed(lambda: sort(data, key))
                finally:
                    gc.enable()
                runs.append(seconds * 1000)
            results.append({"name": name, "big_o": big_o, "runs_ms": runs,
                            "average_ms": sum(runs) / len(runs),
                            "correct": [key(c) for c in output] == expected})
        results.sort(key=lambda r: r["average_ms"])
        fastest = results[0]["average_ms"]
        for r in results:
            r["times_slower"] = r["average_ms"] / fastest if fastest else 1.0
        preview = sorted(data, key=key)
        return {"n": n, "field": label, "order": order, "runs": RACE_RUNS,
                "results": results, "skipped": skipped,
                "lowest": [row_json(c) for c in preview[:5]],
                "highest": [row_json(c) for c in preview[-5:][::-1]]}

    def figures(self, q: dict) -> dict:
        names = sorted(p.name for p in FIGURES.glob("*.png")) if FIGURES.exists() else []
        return {"figures": names}


ROUTES = {"/api/summary": "summary", "/api/case": "case", "/api/clients": "clients",
          "/api/client": "client", "/api/range": "range", "/api/race": "race",
          "/api/figures": "figures", "/api/options": "options", "/api/trees": "trees",
          "/api/check": "check"}
# Anything that changes data is a POST, never a GET, so a link or a reload can't change a case.
POST_ROUTES = {"/api/open": "open_case", "/api/status": "set_status", "/api/bill": "bill",
               "/api/close": "close", "/api/remove": "remove", "/api/save": "save",
               "/api/export": "export"}


def make_handler(api: Api):
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            url = urlparse(self.path)
            if url.path in ("/", "/index.html"):
                return self.send(200, PAGE.read_bytes(), "text/html; charset=utf-8")
            if url.path.startswith("/figures/"):
                return self.figure(url.path[len("/figures/"):])
            method = ROUTES.get(url.path)
            if method is None:
                return self.send(404, b"Not found", "text/plain")
            query = {k: v[0] for k, v in parse_qs(url.query).items()}
            try:
                body, status = getattr(api, method)(query), 200
            except (ValueError, LookupError) as err:    # a bad request: say what's wrong
                body, status = {"error": str(err)}, 400
            self.send(status, json.dumps(body).encode(), "application/json")

        def do_POST(self):
            method = POST_ROUTES.get(urlparse(self.path).path)
            if method is None:
                return self.send(404, b"Not found", "text/plain")
            # Only JSON from the page itself. A browser won't send JSON to another
            # site without asking first, so other web pages can't change cases here.
            if not self.headers.get("Content-Type", "").startswith("application/json"):
                return self.reply(415, {"error": "Requests must be sent as JSON."})
            length = int(self.headers.get("Content-Length") or 0)
            if length > MAX_BODY:
                return self.reply(413, {"error": "That request is too large."})
            try:
                body = json.loads(self.rfile.read(length) or b"{}")
                if not isinstance(body, dict):
                    raise ValueError
            except ValueError:
                return self.reply(400, {"error": "The request wasn't readable JSON."})
            try:
                self.reply(200, getattr(api, method)(body))
            except (ValueError, LookupError) as err:    # a bad request: say what's wrong
                self.reply(400, {"error": str(err)})

        def reply(self, status: int, body: dict):
            self.send(status, json.dumps(body).encode(), "application/json")

        def figure(self, name: str):
            # Only serve a file that is really in results/figures (no ../ tricks).
            allowed = {p.name for p in FIGURES.glob("*.png")} if FIGURES.exists() else set()
            if name not in allowed:
                return self.send(404, b"Not found", "text/plain")
            self.send(200, (FIGURES / name).read_bytes(), "image/png")

        def send(self, status: int, body: bytes, content_type: str):
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *args):          # keep the terminal quiet
            pass

    return Handler


def run_gui(max_n: int | None = None, port: int = 8000) -> None:
    generated = None                    # seconds, if this run creates the data file
    if not DATA.exists():
        print("No case data yet: creating 1,000,000 cases (about 15 seconds)...", flush=True)
        generated, _ = timed(lambda: save_csv(build_dataset(1_000_000)))
        print(f"Created {DATA.name} in {generated:.1f} s.")
    print("Loading cases...", flush=True)
    start = time.perf_counter()
    cases = load_csv(limit=max_n)
    firm = CaseManager()
    for c in cases:
        firm.open_case(c)
    print(f"Loaded {len(cases):,} cases in {time.perf_counter() - start:.1f} s.")
    loaded_all = max_n is None or len(cases) < max_n

    api = Api(firm, cases, loaded_all, generated)
    server = HTTPServer(("127.0.0.1", port), make_handler(api))
    print(f"\n  Open this in your browser:  http://localhost:{port}")
    print("  (In a codespace, click 'Open in Browser' when it offers, or use the PORTS tab.)")
    print("  Press Ctrl+C here to stop.\n")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopped.")
    finally:
        server.server_close()
        offer_to_save(api)


def offer_to_save(api: Api) -> None:
    """Like quitting the terminal menu: unsaved changes get one chance to be saved."""
    if not api.changed:
        return
    if not api.loaded_all:
        print("  Your changes were not saved: only part of the data was loaded, and saving")
        print("  would overwrite the full file with that part.")
        return
    try:
        answer = input(f"  You changed some cases. Save them to {DATA.name}? [Y/n]: ")
    except (EOFError, KeyboardInterrupt):
        print("\n  Not saved.")
        return
    if answer.strip().lower() in ("", "y", "yes"):
        print("  Saving...", flush=True)
        print(f"  {api.save({})['message']}")
    else:
        print("  Not saved.")


if __name__ == "__main__":
    run_gui()
