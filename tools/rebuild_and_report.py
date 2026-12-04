# Rebuilds the fixture, runs every case against expectations, and
# prints exactly the four-row central comparison table to stdout.
# The full run record is written to generated/RESULTS.md as usual.

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def main() -> int:
    py = sys.executable
    subprocess.run([py, str(ROOT / "tools" / "build_fixture.py")],
                   check=True, capture_output=True)
    run = subprocess.run([py, str(ROOT / "tests" / "run_cases.py")],
                         capture_output=True, text=True)
    if run.returncode != 0:
        sys.stderr.write(run.stdout + run.stderr)
        return run.returncode
    results = json.loads((ROOT / "generated" / "results.json")
                         .read_text())
    print("| Evidence arrangement | Records identical across histories "
          "| Finding 2 (H1) | Finding 3 (H1) | Finding 2 (H2) | "
          "Finding 3 (H2) | Who vouched |")
    print("| --- | --- | --- | --- | --- | --- | --- |")
    for row in results["central_table"]:
        print(f"| {row['arrangement']} | "
              f"{row['records_identical_across_histories']} | "
              f"{row['finding2_H1']} | {row['finding3_H1']} | "
              f"{row['finding2_H2']} | {row['finding3_H2']} | "
              f"{row['vouched_by_H1'] or row['vouched_by_H2']} |")
    return 0


if __name__ == "__main__":
    sys.exit(main())
