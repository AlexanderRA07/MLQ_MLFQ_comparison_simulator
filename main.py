#!/usr/bin/env python3
"""
Entry point: run CPU scheduling simulations and save the report.

Usage:
  python3 main.py              # new run, unique seed derived from run number
  python3 main.py --seed 7     # reproduce run #7 exactly
"""

import sys
import os
from scheduler import run_all
from report import get_next_run_number, write_report


def main():
    # ── Optional reproducibility flag ──────────────────────────────────────
    seed_override = None
    if "--seed" in sys.argv:
        idx = sys.argv.index("--seed")
        try:
            seed_override = int(sys.argv[idx + 1])
        except (IndexError, ValueError):
            print("Usage: python3 main.py --seed <run_number>")
            sys.exit(1)

    if seed_override is not None:
        run_num = seed_override
        print(f"Reproducing run #{run_num} (seed={run_num}) ...")
    else:
        run_num = get_next_run_number()
        print(f"Starting run #{run_num} (seed={run_num}) ...")

    print("Running MLQ and MLFQ simulations across all workload scenarios...")
    results = run_all(run_num)
    print(f"Simulations complete. {len(results)} result sets generated.")

    out_path, final_run_num = write_report(results, run_num)
    print(f"Report written → {out_path}")
    print(f"To reproduce this exact run:  python3 main.py --seed {run_num}")


if __name__ == "__main__":
    main()
