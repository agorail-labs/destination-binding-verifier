#!/usr/bin/env python3
# VERIFY ONE BUNDLE — runs the simulated-fixture verifier
# (verifier/verifier.py) on any bundle in the documented input
# format (docs/bring-your-own-fixtures.md) and prints the five
# findings as text, or the full verifier output with --json.
#
#   python3 tools/verify_bundle.py path/to/bundle.json
#   python3 tools/verify_bundle.py path/to/bundle.json --json
#   python3 tools/verify_bundle.py path/to/bundle.json \
#       --config path/to/your_verifier_config.json
#
# The configuration carries the verification keys and the role
# map; the default is this repository's fixture configuration.
# Exit code is 0 when the bundle was verified (whatever the
# findings), 1 when the bundle or configuration cannot be read
# or the verifier rejects the input as malformed.

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "verifier"))
sys.path.insert(0, str(ROOT / "vendor" / "ap2-sdk"))

try:
    from verifier import verify  # noqa: E402
except ImportError:
    print("Missing dependencies: install them with: "
          "pip install -r requirements.txt")
    raise SystemExit(1)

FINDING_ORDER = [
    ("payee_satisfies_disclosed_constraint", "1 payee constraint"),
    ("bank_attested_destination", "2 booked destination"),
    ("destination_matched_approval_in_force", "3 destination match"),
    ("payee_check_outcome", "4 payee check"),
    ("processor_stated_destination", "5 processor-stated destination"),
]


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("bundle", help="path to a bundle JSON file")
    ap.add_argument("--config", default=str(
        ROOT / "generated" / "config" / "verifier_config.json"),
        help="verifier configuration (keys, role map, rules)")
    ap.add_argument("--json", action="store_true",
                    help="print the full verifier output as JSON")
    args = ap.parse_args()
    try:
        bundle = json.loads(Path(args.bundle).read_text(encoding="utf-8"))
        config = json.loads(Path(args.config).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        print(f"cannot read input: {exc}", file=sys.stderr)
        return 1
    try:
        out = verify(bundle, config)
    except Exception as exc:  # malformed bundle: fail closed
        print(f"verifier rejected the bundle: {exc}", file=sys.stderr)
        return 1
    if args.json:
        print(json.dumps(out, indent=2, sort_keys=True))
        return 0
    findings = out["findings"]
    for key, label in FINDING_ORDER:
        f = findings[key]
        line = f"{label}: {f['verdict']}"
        extras = []
        if f.get("evidence_level"):
            extras.append(f"level {f['evidence_level']}")
        if f.get("vouched_by"):
            extras.append(f"vouched by {f['vouched_by']}")
        if extras:
            line += " (" + ", ".join(extras) + ")"
        print(line)
    not_passed = [str(c["check"]) for c in out["checks"]
                  if c.get("status") == "not_passed"]
    if not_passed:
        print("checks not passed: " + ", ".join(not_passed))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
