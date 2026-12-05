"""
gui.py - the case database in a web browser.

    python main.py gui                  (then open http://localhost:8000)
    python main.py gui --max-n 100000   (load fewer cases, to start faster)

Three tabs:
  * Find cases - look up a case by ID, find a client by the start of their
    name, or list the cases filed between two dates (with the billing total).
  * Sort race - run every sorting algorithm on the same 100, 500, 1,000,
    10,000 or 1,000,000 cases, 3 runs each, and rank them by average time in ms.
    (At 1,000,000, Insertion sort runs only on already sorted input.)
  * Charts    - the log-log charts from `python main.py plot`.

Uses only Python's built-in web server (http.server): nothing to install.
In a GitHub codespace, the codespace forwards the port and offers to open it
in your browser. Like app.py, this file only asks and shows: every search is
a CaseManager call, and every sort is one of the functions in sorting.py.
The GUI only reads; it never changes or saves a case.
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

from generator import DATA, build_dataset, load_csv, save_csv
from records import Case, by_case_id, by_client, by_date, by_subcase
from sorting import hybrid_merge_sort, insertion_sort, merge_sort, quick_sort
from system import CaseManager

HERE = Path(__file__).resolve().parent
PAGE = HERE / "gui.html"
FIGURES = HERE / "results" / "figures"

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


def whole_number(text: str, what: str) -> int:
    try:
        return int(text.replace(",", "").strip())
    except ValueError:
        raise ValueError(f"Please type {what} as a whole number, like 600000.") from None


def timed(action):
    """Run `action` once; return (seconds, result)."""
    start = time.perf_counter()
    result = action()
    return time.perf_counter() - start, result


# ---- the questions the page can ask ----------------------------------------
class Api:
    def __init__(self, firm: CaseManager, cases: list):
        self.firm = firm
        self.cases = cases              # in CSV order, which is random: the race's input

    def summary(self, q: dict) -> dict:
        dates = [c.filed for c in self.cases]
        return {"cases": len(self.firm.by_id), "clients": len(self.firm.cases_for_client),
                "first_id": min(self.firm.by_id), "last_id": max(self.firm.by_id),
                "first_date": min(dates).isoformat(), "last_date": max(dates).isoformat(),
                "tree_height": self.firm.by_date.height(),
                "sizes": [n for n in RACE_SIZES if n <= len(self.cases)],
                "fields": {k: label for k, (label, _) in FIELDS.items()},
                "runs": RACE_RUNS}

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
          "/api/figures": "figures"}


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
    if not DATA.exists():
        print("No case data yet: creating 1,000,000 cases (about 15 seconds)...", flush=True)
        save_csv(build_dataset(1_000_000))
    print("Loading cases...", flush=True)
    start = time.perf_counter()
    cases = load_csv(limit=max_n)
    firm = CaseManager()
    for c in cases:
        firm.open_case(c)
    print(f"Loaded {len(cases):,} cases in {time.perf_counter() - start:.1f} s.")

    server = HTTPServer(("127.0.0.1", port), make_handler(Api(firm, cases)))
    print(f"\n  Open this in your browser:  http://localhost:{port}")
    print("  (In a codespace, click 'Open in Browser' when it offers, or use the PORTS tab.)")
    print("  Press Ctrl+C here to stop.\n")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopped.")
    finally:
        server.server_close()


if __name__ == "__main__":
    run_gui()
