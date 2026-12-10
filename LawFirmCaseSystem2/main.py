"""
main.py - the one command for everything. Run from the project's top folder:

    python main.py                        # the interactive menu (start here)
    python main.py gui                    # the same database in a web browser
    python main.py generate               # build data/cases.csv (1,000,000 cases)
    python main.py generate --n 20000     # a small dataset for quick testing
    python main.py benchmark              # run every experiment -> results/results.csv
    python main.py benchmark --max-n 20000 --repeats 1   # quick trial run
    python main.py plot                   # charts -> results/figures/
    python main.py demo                   # scripted walkthrough of the database (all cases)
    python main.py demo --max-n 1000000   # the same million, with the size written out
"""
import argparse
import time

from generator import build_dataset, save_csv


def cmd_generate(n: int) -> None:
    start = time.perf_counter()
    save_csv(build_dataset(n))
    print(f"{n:,} cases written in {time.perf_counter() - start:.1f} s")


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Law Firm Case Management System. Run with no command for the menu.")
    parser.add_argument("command", nargs="?", default="app",
                        choices=["app", "gui", "generate", "benchmark", "plot", "demo"],
                        help="what to run (default: app, the interactive menu)")
    parser.add_argument("--port", type=int, default=8000, help="web port for the gui")
    parser.add_argument("--n", type=int, default=1_000_000, help="cases to generate")
    parser.add_argument("--max-n", type=int, default=None,
                        help="cap the number of cases (app, gui, benchmark and demo)")
    parser.add_argument("--repeats", type=int, default=5, help="runs per measurement")
    args = parser.parse_args()

    if args.command == "app":
        from app import run_app
        run_app(max_n=args.max_n)
    elif args.command == "gui":
        from gui import run_gui
        run_gui(max_n=args.max_n, port=args.port)
    elif args.command == "generate":
        cmd_generate(args.n)
    elif args.command == "benchmark":
        from experiments import run_all
        run_all(max_n=args.max_n, repeats=args.repeats)
    elif args.command == "plot":
        from plots import make_charts
        make_charts()
    elif args.command == "demo":
        from demo import run_demo
        run_demo(max_n=args.max_n)


if __name__ == "__main__":
    main()
