"""
generator.py - builds the fake firm (clients, attorneys, cases), saves it to
data/cases.csv and loads it back.

  * Repeatable: everything comes from random.Random(SEED), so the same n
    always produces exactly the same data.
  * Filing dates are spread over START..END (about 10.8 years, 3,957 days)
    in RANDOM row order, so the CSV is NOT sorted by date: even the first
    20,000 rows cover almost every date. Case IDs run 100000, 100001, ...
  * Every generated case passes records.check_case.
"""
from __future__ import annotations

import csv
import random
from datetime import date, timedelta
from pathlib import Path

from case_types import CASE_TYPES, case_type_of
from records import OUTCOMES, Attorney, Case, Client, Party, Settlement

DATA = Path(__file__).resolve().parent / "data" / "cases.csv"
SEED = 2026
START, END = date(2016, 1, 1), date(2026, 10, 31)
FIRST_ID = 100_000

FIRST = ("James Mary Robert Patricia John Jennifer Michael Linda David Elizabeth William "
         "Barbara Richard Susan Joseph Jessica Thomas Sarah Charles Karen Daniel Lisa "
         "Matthew Nancy Anthony Betty Mark Sandra Donald Ashley Steven Kimberly Paul Emily "
         "Andrew Donna Joshua Michelle Kenneth Carol Kevin Amanda Brian Melissa George "
         "Deborah Timothy Stephanie Ronald Rebecca Jason Laura Edward Sharon Jeffrey Cynthia "
         "Ryan Kathleen Jacob Amy Gary Angela Nicholas Shirley Eric Anna Jonathan Brenda "
         "Stephen Pamela Larry Emma Justin Nicole Scott Helen Brandon Samantha Benjamin "
         "Katherine Samuel Christine Gregory Debra Alexander Rachel Frank Carolyn Patrick "
         "Janet Raymond Maria Jack Olivia Dennis Heather Jerry Diane Tyler Julie Aaron Joyce "
         "Priya Wei Omar Fatima Mateo Sofia Hiroshi Aisha Dmitri Leila").split()
LAST = ("Smith Johnson Williams Brown Jones Garcia Miller Davis Rodriguez Martinez Hernandez "
        "Lopez Gonzalez Wilson Anderson Thomas Taylor Moore Jackson Martin Lee Perez Thompson "
        "White Harris Sanchez Clark Ramirez Lewis Robinson Walker Young Allen King Wright "
        "Scott Torres Nguyen Hill Flores Green Adams Nelson Baker Hall Rivera Campbell "
        "Mitchell Carter Roberts Gomez Phillips Evans Turner Diaz Parker Cruz Edwards Collins "
        "Reyes Stewart Morris Morales Murphy Cook Rogers Gutierrez Ortiz Morgan Cooper "
        "Peterson Bailey Reed Kelly Howard Ramos Kim Cox Ward Richardson Watson Brooks Chavez "
        "Wood James Bennett Gray Mendoza Ruiz Hughes Price Alvarez Castillo Sanders Patel "
        "Myers Long Ross Foster Jimenez Powell Jenkins Perry Russell Sullivan Bell Coleman "
        "Butler Henderson Barnes Gonzales Fisher Vasquez Simmons Romero Jordan Patterson "
        "Alexander Hamilton Graham Reynolds Griffin Wallace Moreno West Cole Hayes Bryant "
        "Herrera Gibson Ellis Tran Medina Aguilar Stevens Murray Ford Castro Marshall Owens "
        "Harrison Fernandez McDonald Woods Washington Kennedy Wells Vargas Henry Chen Freeman "
        "Webb Tucker Guzman Burns Crawford Olson Simpson Porter Hunter Gordon Mendez Silva "
        "Shaw Snyder Mason Dixon Munoz Hunt Hicks Holmes Palmer Wagner Black Robertson Boyd "
        "Rose Stone Salazar Fox Warren Mills Meyer Rice Schmidt Garza Daniels Ferguson Nichols "
        "Stephens Soto Weaver Ryan Gardner Payne Grant Dunn Kelley Spencer Hawkins Arnold "
        "Pierce Vazquez Hansen Peters Santos Hart Bradley Knight Elliott Cunningham Duncan "
        "Armstrong Hudson Carroll Lane Riley Andrews Alvarado Ray Delgado Berry Perkins "
        "Hoffman Johnston Matthews Pena Richards Contreras Willis Carpenter Lawrence Sandoval").split()
JOBS = ("Accountant, Architect, Bank Teller, Business Owner, Chef, Chief Financial Officer, "
        "Civil Engineer, Construction Manager, Consultant, Dentist, Electrician, Financial "
        "Analyst, Graphic Designer, Hedge Fund Manager, HR Manager, Insurance Agent, "
        "Investment Banker, IT Manager, Journalist, Marketing Director, Mechanic, Nurse, "
        "Pharmacist, Physician, Pilot, Police Officer, Professor, Real Estate Agent, Retail "
        "Manager, Sales Representative, Software Engineer, Stockbroker, Teacher, Truck Driver, "
        "Warehouse Supervisor").split(", ")
COMPANIES = ("Northwind Insurance Co., Bluewater Logistics LLC, Summit Health Systems, "
             "Granite Construction Group, Apex Retail Inc., Pioneer Manufacturing Corp., "
             "Harborview Properties LLC, Crescent Auto Group, Liberty Mutual Holdings, "
             "Evergreen Foods Inc., Ironclad Security Services, Meridian Hospital, "
             "Sterling Property Management, Cascade Transport Inc., Keystone Builders LLC, "
             "Redwood Capital Partners, Silverline Pharmaceuticals, Atlas Staffing Group, "
             "Oakmont Development Co., Beacon Medical Devices").split(", ")
REGULATORS = ("U.S. Securities and Exchange Commission", "U.S. Department of Justice",
              "State Attorney General")

# Some practice areas are busier than others (relative weights per subcase).
SUBCASE_WEIGHTS = {
    "Insider Trading": 4, "Accounting Fraud": 3, "Ponzi Scheme": 1, "Market Manipulation": 2,
    "Car Accident": 14, "Medical Malpractice": 6, "Slip and Fall": 8, "Product Liability": 4,
    "Wrongful Termination": 7, "Discrimination": 6, "Wage and Hour": 5, "Harassment": 4,
    "Breach of Contract": 12, "Commercial Lease": 5, "Construction": 4, "Partnership Dispute": 3,
}
OUTCOME_WEIGHTS = {
    "Plaintiff": (45, 12, 10, 18, 15),   # Settled, Won, Lost, Dismissed, Withdrawn
    "Defendant": (35, 15, 15, 35),       # Dismissed, Won, Lost, Settled
}
PLAINTIFF_SHARE = {"Securities Fraud": 0.0, "Personal Injury": 0.75,
                   "Employment": 0.6, "Contract Dispute": 0.5}


def _person(rng: random.Random) -> str:
    return f"{rng.choice(LAST)}, {rng.choice(FIRST)} {rng.choice('ABCDEFGHJKLMNPRSTW')}."


def build_dataset(n: int, seed: int = SEED) -> list[Case]:
    """Create n cases (with their clients and attorneys). Deterministic for a given seed."""
    rng = random.Random(seed)
    days = (END - START).days + 1
    dates = [START + timedelta(days=d) for d in range(days)]    # shared date objects

    clients = [Client(i + 1, _person(rng), rng.choice(JOBS)) for i in range(max(1, n // 5))]
    attorneys_for: dict[str, list[Attorney]] = {}
    for t in CASE_TYPES:
        attorneys_for[t] = [
            Attorney(len(attorneys_for) * 100 + k + 1,
                     f"{rng.choice(LAST)}, {rng.choice(FIRST)}", t,
                     rng.randrange(250, 1205, 5) * 100)        # $250 - $1,200 per hour
            for k in range(30)]

    # A shared pool of people and Party objects: parties repeat across cases,
    # so one immutable Party object can be reused instead of a million copies.
    people = [_person(rng) for _ in range(3_000)]
    party_pool: dict[tuple, Party] = {}

    def party(name, role, kind):
        key = (name, role, kind)
        return party_pool.setdefault(key, Party(name, role, kind))

    subcases = list(SUBCASE_WEIGHTS)
    weights = list(SUBCASE_WEIGHTS.values())
    cases = []
    for i in range(n):
        subcase = rng.choices(subcases, weights)[0]
        ctype = case_type_of(subcase)
        role = "Plaintiff" if rng.random() < PLAINTIFF_SHARE[ctype] else "Defendant"
        attorney = rng.choice(attorneys_for[ctype])
        filed = dates[rng.randrange(days)]

        # How long the case runs; if that ends before END it is already closed.
        length = rng.randint(20, 1_400)
        closed_on = filed + timedelta(days=length)
        if closed_on <= END:
            status = "Closed"
            outcome = rng.choices(OUTCOMES[role], OUTCOME_WEIGHTS[role])[0]
        else:
            status = "Open" if rng.random() < 0.7 else "Pending"
            outcome, closed_on = None, None
        settlement = None
        if role == "Plaintiff" and outcome == "Settled":
            dollars = max(1_000, int(rng.lognormvariate(11.3, 1.1)))
            settlement = Settlement(dollars * 100, closed_on)

        active_days = ((closed_on or END) - filed).days
        hours = int(rng.uniform(5, 40) + active_days * rng.uniform(0.05, 0.25))
        billed = hours * attorney.hourly_rate_cents

        if ctype == "Securities Fraud":
            parties = [party(rng.choice(REGULATORS), "Opposing Party", "Government"),
                       party(rng.choice(people), "Government Attorney", "Person")]
        else:
            company_side = ctype == "Contract Dispute" or role == "Plaintiff"
            parties = [party(rng.choice(COMPANIES), "Opposing Party", "Company")
                       if company_side else
                       party(rng.choice(people), "Opposing Party", "Person")]
            if rng.random() < 0.85:
                parties.append(party(rng.choice(people), "Opposing Counsel", "Person"))
        if status == "Closed" and rng.random() < 0.6:
            parties.append(party("Hon. " + rng.choice(people), "Judge", "Person"))

        cases.append(Case(FIRST_ID + i, rng.choice(clients), attorney, subcase, role, filed,
                          status, billed, parties, outcome, closed_on, settlement))
    return cases


# ---- CSV ------------------------------------------------------------------
HEADER = ["case_id", "client_id", "client_name", "client_job", "attorney_id", "attorney_name",
          "practice_area", "attorney_rate_cents", "subcase", "client_role", "filed", "status",
          "billed_cents", "outcome", "closed_on", "settlement_cents", "parties"]


def save_csv(cases: list[Case], path: Path = DATA) -> None:
    """One row per case. Parties are packed into one column: name|role|kind;..."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(HEADER)
        for c in cases:
            w.writerow([
                c.case_id, c.client.client_id, c.client.name, c.client.job_title,
                c.attorney.attorney_id, c.attorney.name, c.attorney.practice_area,
                c.attorney.hourly_rate_cents, c.subcase, c.client_role, c.filed.isoformat(),
                c.status, c.billed_cents, c.outcome or "",
                c.closed_on.isoformat() if c.closed_on else "",
                c.settlement.amount_cents if c.settlement else "",
                ";".join(f"{p.name}|{p.role}|{p.kind}" for p in c.parties),
            ])


def load_csv(limit: int | None = None, path: Path = DATA) -> list[Case]:
    """
    Read cases back from the CSV (the first `limit` rows, or all of them).
    Each client and attorney becomes ONE shared object, however many cases
    they appear in, so cases_for_client groups them correctly. Dates, parties
    and repeated text are shared the same way, to keep memory down.
    """
    if not path.exists():
        raise FileNotFoundError(f"{path} not found: run `python main.py generate` first")
    clients: dict[int, Client] = {}
    attorneys: dict[int, Attorney] = {}
    dates: dict[str, date] = {}
    parties: dict[str, Party] = {}
    text: dict[str, str] = {}            # one copy of each repeated string

    def day(s):
        if not s:
            return None
        d = dates.get(s)
        if d is None:
            d = dates[s] = date.fromisoformat(s)
        return d

    def same(s):
        return text.setdefault(s, s)

    def party(chunk):
        p = parties.get(chunk)
        if p is None:
            p = parties[chunk] = Party(*chunk.split("|"))
        return p

    cases = []
    with open(path, newline="", encoding="utf-8") as f:
        rows = csv.reader(f)
        next(rows)                       # skip the header
        for row in rows:
            if limit is not None and len(cases) >= limit:
                break
            (case_id, client_id, client_name, client_job, attorney_id, attorney_name,
             practice_area, rate, subcase, role, filed, status, billed, outcome,
             closed_on, settlement_cents, party_field) = row
            cid, aid = int(client_id), int(attorney_id)
            client = clients.get(cid)
            if client is None:
                client = clients[cid] = Client(cid, client_name, same(client_job))
            attorney = attorneys.get(aid)
            if attorney is None:
                attorney = attorneys[aid] = Attorney(aid, attorney_name, same(practice_area),
                                                     int(rate))
            closed = day(closed_on)
            cases.append(Case(
                int(case_id), client, attorney, same(subcase), same(role), day(filed),
                same(status), int(billed),
                [party(chunk) for chunk in party_field.split(";")] if party_field else [],
                same(outcome) if outcome else None, closed,
                Settlement(int(settlement_cents), closed) if settlement_cents else None))
    return cases
