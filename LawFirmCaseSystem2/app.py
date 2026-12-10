"""
app.py - the interactive menu: the friendly way to use the case database.

    python main.py          (or: python app.py)

Every task is one numbered option away, and every prompt:
  * says what it expects, with an example;
  * shows a default in [brackets] that Enter accepts;
  * asks again on a mistake instead of crashing;
  * goes back to the menu if you type 'back', choose 0 in a numbered list,
    press Enter on an empty answer (when there is no default) or press Ctrl+C.

This file only ASKS and SHOWS. All the real work (searching, sorting, the
trees, the rulebook) is done by CaseManager in system.py.
"""
from __future__ import annotations

import os
import sys
import time
from datetime import date

from case_types import CASE_TYPES, CLIENT_ROLES, ROOT, children
from generator import DATA, build_dataset, load_csv, save_csv
from records import OUTCOMES, Case, Client, Party
from system import CaseManager

# ---- how text looks -------------------------------------------------------
if os.name == "nt":
    os.system("")                       # switches on colour codes in Windows terminals
_COLOR = sys.stdout.isatty() and "NO_COLOR" not in os.environ


def _style(code: str):
    return (lambda s: f"\033[{code}m{s}\033[0m") if _COLOR else (lambda s: s)


bold, dim, green, red, cyan, yellow = (_style(c) for c in ("1", "2", "32", "31", "36", "33"))
WIDTH = 78
PAGE = 20                               # rows shown before asking to show more


class Back(Exception):
    """Abandon the current task and return to the main menu."""


class Quit(Exception):
    """Input has ended (for example, a script fed the menu): leave the program."""


def heading(text: str) -> None:
    print(f"\n{bold(text)}\n{dim('─' * min(WIDTH, max(len(text), 40)))}")


def ok(text: str) -> None:
    print(green(f"  ✓ {text}"))


def error(text: str) -> None:
    print(red(f"  ✗ {text}"))


def note(text: str) -> None:
    print(dim(f"  {text}"))


def money(cents: int) -> str:
    return f"${cents / 100:,.2f}"


def took(seconds: float) -> str:
    """A friendly duration: 0.6 µs (microseconds), 0.004 ms, 12.5 ms or 3.2 s."""
    if seconds < 0.0001:
        return f"{seconds * 1_000_000:.1f} µs"
    if seconds < 0.001:
        return f"{seconds * 1000:.3f} ms"
    return f"{seconds * 1000:,.1f} ms" if seconds < 1 else f"{seconds:,.1f} s"


def fit(text, width: int) -> str:
    """Cut text to `width` characters (with … if cut), then pad it to exactly that width."""
    text = str(text)
    return (text[:width - 1] + "…" if len(text) > width else text).ljust(width)


# ---- asking questions -----------------------------------------------------
def read(prompt: str) -> str:
    """One line of input. Typing 'back' (or Ctrl+C) means 'go back';
    end of input means 'quit'."""
    try:
        text = input(prompt).strip()
    except KeyboardInterrupt:
        print()
        raise Back
    except EOFError:
        print()
        raise Quit
    if text.lower() == "back":
        raise Back("typed")             # "typed" tells the main menu it was the word, not Ctrl+C
    return text


def ask(prompt: str, default: str | None = None) -> str:
    """Free text. Enter takes the default; Enter with no default goes back."""
    hint = f" [{default}]" if default else ""
    text = read(f"  {prompt}{hint}: ")
    if text:
        return text
    if default:
        return default
    raise Back


def ask_int(prompt: str, low: int, high: int, default: int | None = None) -> int:
    while True:
        text = ask(prompt, None if default is None else str(default)).replace(",", "")
        try:
            value = int(text)
        except ValueError:
            error(f"Please type a whole number, like {low}.")
            continue
        if low <= value <= high:
            return value
        error(f"Please choose a number from {low:,} to {high:,}.")


def ask_choice(prompt: str, options: list, default: int | None = None) -> int:
    """Show a numbered list, plus 0 to go back, and return the INDEX (0-based) of the one picked."""
    for i, option in enumerate(options, 1):
        print(f"    {cyan(str(i).rjust(2))}  {option}")
    print(f"    {cyan(' 0')}  {dim('Back')}")
    choice = ask_int(prompt, 0, len(options), default)
    if choice == 0:
        raise Back
    return choice - 1


def ask_yes_no(prompt: str, default: bool) -> bool:
    while True:
        text = read(f"  {prompt} [{'Y/n' if default else 'y/N'}]: ").lower()
        if not text:
            return default
        if text in ("y", "yes"):
            return True
        if text in ("n", "no"):
            return False
        error("Please answer y (yes) or n (no).")


def ask_date(prompt: str, default: date | None = None) -> date:
    while True:
        text = ask(f"{prompt} (YYYY-MM-DD)", default.isoformat() if default else None)
        if text.lower() == "today":
            return date.today()
        try:
            return date.fromisoformat(text)
        except ValueError:
            error(f"'{text}' isn't a date. Use year-month-day, like 2025-03-31.")


def ask_money(prompt: str) -> int:
    """An amount of money, returned in cents. Accepts $50,000 or 50000.50."""
    while True:
        text = ask(f"{prompt} (e.g. 50000 or $50,000.00)")
        try:
            dollars = float(text.replace("$", "").replace(",", ""))
        except ValueError:
            error(f"'{text}' isn't an amount of money.")
            continue
        if dollars <= 0:
            error("The amount must be more than zero.")
            continue
        return round(dollars * 100)


def pause() -> None:
    try:
        read(dim("\n  Press Enter to return to the menu..."))
    except Back:
        pass


# ---- showing cases --------------------------------------------------------
def status_text(c: Case) -> str:
    return c.outcome if c.status == "Closed" else c.status


def case_rows(cases: list, header: bool = True) -> None:
    """A compact table: one line per case, fitted to an 80-column terminal."""
    widths = (7, 10, 19, 18, 16)
    if header:
        cols = ("ID", "Filed", "Subcase", "Client", "Status / outcome")
        print(dim("  " + "  ".join(fit(h, w) for h, w in zip(cols, widths))))
    for c in cases:
        status = fit(status_text(c), widths[4])
        if c.status != "Closed":
            status = yellow(status)
        print("  " + "  ".join([fit(c.case_id, widths[0]), fit(c.filed, widths[1]),
                                fit(c.subcase, widths[2]), fit(c.client.name, widths[3]),
                                status]))


def case_card(c: Case) -> None:
    """Everything about one case."""
    status = c.status if c.status == "Closed" else yellow(c.status)
    print(f"\n  {bold(f'Case {c.case_id}')}   {c.case_type} / {c.subcase}")
    print(f"    Client      {c.client.name} ({c.client_role}), {c.client.job_title}")
    print(f"    Attorney    {c.attorney.name}, {money(c.attorney.hourly_rate_cents)}/hr")
    print(f"    Filed       {c.filed}      Status: {status}")
    print(f"    Billed      {money(c.billed_cents)}")
    if c.status == "Closed":
        print(f"    Closed      {c.closed_on}      Outcome: {c.outcome}")
        if c.settlement:
            print(f"    Settlement  {money(c.settlement.amount_cents)} paid to our client")
    for p in c.parties:
        print(f"    {fit(p.role, 20)}{p.name}")


class App:
    def __init__(self, firm: CaseManager, loaded_all: bool):
        self.firm = firm
        self.loaded_all = loaded_all            # only then is saving to the CSV safe
        self.changed = False
        self.first_id = min(firm.by_id) if firm.by_id else 100_000
        self.next_id = max(firm.by_id) + 1 if firm.by_id else 100_000
        self.attorneys = {}                     # practice area -> attorneys, by name
        for c in firm.by_id.values():
            self.attorneys.setdefault(c.attorney.practice_area, {})[c.attorney.attorney_id] = c.attorney
        self.attorneys = {area: sorted(a.values(), key=lambda a: a.name)
                          for area, a in self.attorneys.items()}

    # ---- the menu -------------------------------------------------------
    MENU = [
        ("Look up a case by its ID", "look_up_case"),
        ("Find a client by name and see their cases", "find_client"),
        ("List cases filed between two dates (with billing total)", "cases_between"),
        ("Open a new case", "open_case"),
        ("Update, close or remove a case", "update_case"),
        ("Largest settlements", "largest_settlements"),
        ("Caseload by practice area", "caseload"),
        ("Check that the database is consistent", "check"),
        ("Run the presentation demo", "demo"),
    ]

    def run(self) -> None:
        while True:
            print(f"\n{bold('LAW FIRM CASE MANAGER')}   "
                  f"{dim(f'{len(self.firm.by_id):,} cases · {len(self.firm.cases_for_client):,} clients')}")
            print(dim("─" * WIDTH))
            for i, (label, _) in enumerate(self.MENU, 1):
                print(f"   {cyan(str(i))}  {label}")
            print(f"   {cyan('0')}  Quit")
            try:
                choice = read(f"\n  Choose an option (0-{len(self.MENU)}): ")
            except Back as back:
                if back.args:                   # they typed 'back' here: there's nowhere to go back to
                    note("You're already at the main menu. Type 0 to quit.")
                    continue
                choice = "0"                    # Ctrl+C at the main menu means quit
            if choice == "0":
                if self.quit():
                    return
                continue
            if not choice.isdigit() or not 1 <= int(choice) <= len(self.MENU):
                error(f"Please type a number from 0 to {len(self.MENU)}.")
                continue
            label, method = self.MENU[int(choice) - 1]
            heading(label)
            note("Type 'back' at any question, or 0 in a list, to return to the menu.")
            try:
                getattr(self, method)()
            except Back:
                note("Back to the menu.")
                continue
            pause()

    def quit(self) -> bool:
        """Offer to save changes. Returns True when it's fine to leave."""
        if self.changed and self.loaded_all:
            try:
                if ask_yes_no(f"You changed some cases. Save them to {DATA.name}?", True):
                    print("  Saving...", flush=True)
                    start = time.perf_counter()
                    save_csv(list(self.firm.by_id.values()))
                    ok(f"Saved {len(self.firm.by_id):,} cases in {took(time.perf_counter() - start)}.")
            except Back:
                return False                    # Ctrl+C here means "don't quit after all"
        elif self.changed:
            note("Your changes were not saved: only part of the data was loaded, and saving")
            note("would overwrite the full file with that part.")
        print("  Goodbye.\n")
        return True

    def find(self, case_id: int) -> Case:
        case = self.firm.find_case(case_id)
        if case is None:
            ids = self.firm.by_id
            error(f"There is no case {case_id}. Case IDs run from {min(ids):,} to {max(ids):,}.")
            raise Back
        return case

    def browse(self, cases: list) -> None:
        """Show cases a page at a time, and open any of them by ID."""
        shown, show_next = 0, True
        while True:
            if show_next and shown < len(cases):
                chunk = cases[shown:shown + PAGE]
                case_rows(chunk, header=shown == 0)
                shown += len(chunk)
            show_next = False                   # the next page only appears on Enter
            left = len(cases) - shown
            if left:
                prompt = (f"\n  Showing {shown:,} of {len(cases):,}. Press Enter for the next "
                          f"{min(PAGE, left)}, type a case ID to open it, or 0 to stop: ")
            else:
                prompt = "\n  Type a case ID to see it in full, or press Enter to finish: "
            text = read(prompt).replace(",", "")
            if text == "0" or (not text and not left):
                return
            if not text:
                show_next = True
                continue
            if not text.isdigit():
                error("Please type a case ID (a number), or press Enter.")
                continue
            case = self.firm.find_case(int(text))
            if case is None:
                error(f"There is no case {text}.")
            else:
                case_card(case)

    # ---- 1. look up --------------------------------------------------------
    def look_up_case(self) -> None:
        note(f"Case IDs run from {self.first_id} to {self.next_id - 1}.")
        case_id = ask_int("Case ID", 0, 10**9)
        start = time.perf_counter()
        case = self.find(case_id)
        seconds = time.perf_counter() - start
        case_card(case)
        note(f"\n  Found in {took(seconds)} (dictionary lookup).")

    # ---- 2. clients --------------------------------------------------------
    def pick_client(self) -> Client:
        """Search by name and let the user pick one client. Used by several options."""
        note("Type a full name or just the start of one: 'Smith', 'Smith, J' or 'Smith, John A.'")
        while True:
            prefix = ask("Client name")
            if not self.firm.has_name_index:
                print(f"  Sorting {len(self.firm.by_id):,} cases by name, once "
                      f"(later searches are instant)...", flush=True)
                start = time.perf_counter()
                self.firm.cases_by_client()
                note(f"Sorted in {took(time.perf_counter() - start)} with Merge Sort.")
            start = time.perf_counter()
            matches = self.firm.find_by_name_prefix(prefix)
            if not matches and prefix != prefix.title():
                matches = self.firm.find_by_name_prefix(prefix.title())   # 'smith' -> 'Smith'
            seconds = time.perf_counter() - start
            if not matches:
                error(f"No client name starts with '{prefix}'. Names are written "
                      f"'Last, First', e.g. 'Garcia, Maria'.")
                continue
            clients, counts = [], {}
            for c in matches:                   # one row per client, in name order
                cid = c.client.client_id
                if cid not in counts:
                    clients.append(c.client)
                    counts[cid] = 0
                counts[cid] += 1
            note(f"{len(clients):,} client(s) found in {took(seconds)} (binary search).")
            shown = clients[:30]
            index = ask_choice(
                "Which client? (number)",
                [f"{fit(cl.name, 26)} {counts[cl.client_id]:>3} case(s)   {dim(cl.job_title)}"
                 for cl in shown], 1 if len(shown) == 1 else None)
            if len(clients) > 30:
                note(f"Only the first 30 of {len(clients):,} are listed: type more of the name to narrow it.")
            return shown[index]

    def find_client(self) -> None:
        client = self.pick_client()
        start = time.perf_counter()
        history = self.firm.client_history(client.client_id)
        seconds = time.perf_counter() - start
        print(f"\n  {bold(client.name)}, {client.job_title}: {len(history)} case(s), oldest first")
        billed = sum(c.billed_cents for c in history)
        note(f"Total billed {money(billed)}. History sorted in {took(seconds)} (Merge Sort).\n")
        self.browse(history)

    # ---- 3. date range -----------------------------------------------------
    def cases_between(self) -> None:
        start_day = ask_date("From", date(2025, 1, 1))
        end_day = ask_date("To", date(2025, 12, 31))
        if end_day < start_day:
            note("The end came before the start, so I swapped them.")
            start_day, end_day = end_day, start_day
        start = time.perf_counter()
        found = self.firm.cases_between(start_day, end_day)
        seconds = time.perf_counter() - start
        if not found:
            error(f"No cases were filed between {start_day} and {end_day}.")
            return
        statuses = {}
        for c in found:
            statuses[c.status] = statuses.get(c.status, 0) + 1
        print(f"\n  {bold(f'{len(found):,} cases')} filed {start_day} to {end_day}   "
              f"billed {bold(money(sum(c.billed_cents for c in found)))}")
        note(", ".join(f"{n:,} {s.lower()}" for s, n in sorted(statuses.items()))
             + f". Found in {took(seconds)} (AVL range query).\n")
        self.browse(found)

    # ---- 4. open -----------------------------------------------------------
    def open_case(self) -> None:
        print("  Step 1 of 6: practice area")
        case_type = CASE_TYPES[ask_choice("Case type", CASE_TYPES)]
        subs = children(case_type)
        print("\n  Step 2 of 6: kind of case")
        subcase = subs[ask_choice("Subcase", subs)]

        print("\n  Step 3 of 6: the client")
        if ask_yes_no("Is this for an existing client?", True):
            client = self.pick_client()
        else:
            name = ask("New client's name, written 'Last, First' (e.g. Garcia, Maria)")
            job = ask("Their job title", "Not given")
            client = Client(max(self.firm.cases_for_client, default=0) + 1, name, job)

        print("\n  Step 4 of 6: which side our client is on")
        roles = CLIENT_ROLES[case_type]
        if len(roles) == 1:
            role = roles[0]
            note(f"In {case_type} cases the firm only represents the {role}.")
        else:
            role = roles[ask_choice("Our client is the", list(roles))]

        print("\n  Step 5 of 6: the attorney")
        lawyers = self.attorneys.get(case_type, [])
        if not lawyers:
            error(f"No {case_type} attorneys are loaded.")
            return
        attorney = lawyers[ask_choice(
            "Attorney", [f"{fit(a.name, 24)} {money(a.hourly_rate_cents)}/hr" for a in lawyers])]

        print("\n  Step 6 of 6: details")
        filed = ask_date("Filing date", date.today())
        opposing = ask("Opposing party's name (Enter to skip)", "skip")
        parties = [] if opposing == "skip" else [Party(opposing, "Opposing Party", "Person")]

        case = Case(self.next_id, client, attorney, subcase, role, filed, "Open", 0, parties)
        case_card(case)
        if not ask_yes_no("\n  Open this case?", True):
            note("Nothing was saved.")
            return
        try:
            self.firm.open_case(case)
        except ValueError as err:
            error(f"The case couldn't be opened: {err}")
            return
        self.next_id += 1
        self.changed = True
        ok(f"Opened case {case.case_id}. Look it up any time with option 1.")

    # ---- 5. update / close / remove ---------------------------------------
    def update_case(self) -> None:
        case = self.find(ask_int("Case ID", 0, 10**9))
        case_card(case)
        if case.status == "Closed":
            note("\n  This case is closed. A closed record can't be reopened or closed again.")
            actions = ["Remove this record permanently"]
        else:
            other = "Pending" if case.status == "Open" else "Open"
            actions = [f"Mark as {other}", "Add billed hours", "Close the case (record the outcome)",
                       "Remove this record permanently"]
        print()
        action = actions[ask_choice("What would you like to do?", actions)]

        if action.startswith("Mark as"):
            new_status = action.split()[-1]
            self.firm.update_status(case.case_id, new_status)
            self.changed = True
            ok(f"Case {case.case_id} is now {new_status}.")
        elif action == "Add billed hours":
            hours = ask_int(f"Hours worked at {money(case.attorney.hourly_rate_cents)}/hr", 1, 10_000)
            case.billed_cents += hours * case.attorney.hourly_rate_cents
            self.changed = True
            ok(f"Billed total is now {money(case.billed_cents)}.")
        elif action.startswith("Close"):
            self.close(case)
        elif action.startswith("Remove"):
            if ask_yes_no(f"Delete case {case.case_id} entirely? This can't be undone", False):
                self.firm.remove_case(case.case_id)
                self.changed = True
                ok(f"Case {case.case_id} was removed from all three indexes.")
            else:
                note("Nothing was removed.")

    def close(self, case: Case) -> None:
        outcomes = list(OUTCOMES[case.client_role])
        outcome = outcomes[ask_choice(f"Outcome (our client was the {case.client_role})", outcomes)]
        closed_on = ask_date("Closing date", max(date.today(), case.filed))
        cents = None
        if case.client_role == "Plaintiff" and outcome == "Settled":
            cents = ask_money("Settlement paid to our client")
        try:
            self.firm.close_case(case.case_id, outcome, closed_on, cents)
        except ValueError as err:
            error(f"Not closed: {err}")
            note("The case was left exactly as it was.")
            return
        self.changed = True
        ok(f"Case {case.case_id} closed as {outcome}.")
        case_card(case)

    # ---- 6-9 ---------------------------------------------------------------
    def largest_settlements(self) -> None:
        k = ask_int("How many?", 1, 100, 5)
        start = time.perf_counter()
        top = self.firm.largest_settlements(k)
        seconds = time.perf_counter() - start
        print()
        for rank, c in enumerate(top, 1):
            print(f"  {rank:>3}.  {money(c.settlement.amount_cents):>16}   {c.case_id}  "
                  f"{fit(c.subcase, 20)} {c.client.name}")
        note(f"\n  Found in {took(seconds)} (Quick Sort on every settled case).")

    def caseload(self) -> None:
        start = time.perf_counter()
        load = self.firm.caseload()
        seconds = time.perf_counter() - start
        total = load[ROOT] or 1
        print(f"  {bold(ROOT)}: {load[ROOT]:,} cases")
        for case_type in children(ROOT):
            print(f"  ├─ {bold(case_type)}: {load[case_type]:,} ({load[case_type] / total:.0%})")
            for sub in children(case_type):
                bar = "▇" * round(30 * load[sub] / total)
                print(f"  │    {fit(sub, 22)}{load[sub]:>9,}  {cyan(bar)}")
        note(f"\n  Counted in {took(seconds)} (totals rolled up the case tree).")

    def check(self) -> None:
        print("  Comparing the dictionary, the AVL tree and the client lists...", flush=True)
        start = time.perf_counter()
        try:
            self.firm.check_in_sync()
        except AssertionError as err:
            error(f"Problem found: {err}")
            return
        ok(f"All indexes agree on all {len(self.firm.by_id):,} cases "
           f"({took(time.perf_counter() - start)}).")

    def demo(self) -> None:
        note("The demo loads its own fresh copy of the data, so your changes here aren't affected.")
        n = ask_int("How many cases should the demo use?", 20_000, 1_000_000, 1_000_000)
        from demo import run_demo
        run_demo(max_n=n)


# ---- start-up ---------------------------------------------------------------
def load_firm(max_n: int | None) -> tuple:
    """Make sure there's data, load it, and open every case. Returns (firm, loaded_all)."""
    if not DATA.exists():
        print("\n  No case data yet. Let's create some.")
        sizes = [100_000, 1_000_000]
        n = sizes[ask_choice("How many cases?", ["100,000   (about 2 seconds)",
                                                 "1,000,000 (about 15 seconds, the full dataset)"], 1)]
        print(f"  Creating {n:,} cases...", flush=True)
        start = time.perf_counter()
        save_csv(build_dataset(n))
        ok(f"Created {n:,} cases in {took(time.perf_counter() - start)}.")
    if max_n is None:
        megabytes = DATA.stat().st_size / 1e6
        if megabytes > 50:                      # big file: offer a quicker partial load
            index = ask_choice("Load how many cases?",
                               ["All of them   (about 10 seconds for 1,000,000)",
                                "100,000       (about 1 second; changes can't be saved)"], 1)
            max_n = None if index == 0 else 100_000
    print("  Loading cases...", flush=True)
    start = time.perf_counter()
    cases = load_csv(limit=max_n)
    firm = CaseManager()
    for c in cases:
        firm.open_case(c)
    ok(f"Loaded {len(cases):,} cases in {took(time.perf_counter() - start)}.")
    return firm, max_n is None or len(cases) < max_n


def run_app(max_n: int | None = None) -> None:
    print(bold("\nWelcome to the Law Firm Case Manager."))
    note("Type the number of an option and press Enter. To go back to the menu,")
    note("type 'back' at any question, or choose 0 in a numbered list.")
    try:
        firm, loaded_all = load_firm(max_n)
        App(firm, loaded_all).run()
    except (Back, Quit, KeyboardInterrupt):
        print("\n  Goodbye.\n")


if __name__ == "__main__":
    run_app()
