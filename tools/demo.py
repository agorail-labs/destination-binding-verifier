# DEMO — one story in three steps, run against the real-records
# bundles by the real-records verifier (tools/run_real_cases.py).
# No arguments; prints a short labelled block per step. Every
# verdict printed is read from the verifier's output for the
# bundle shown; nothing here is canned.
#
# The case is rr_check_match_substituted: the payee check returns
# "match" for the substituted account. Steps add records to the
# same bundle:
#   step 1 — the records that exist today (AP2 mandate chain,
#            receipt, payee-check response);
#   step 2 — plus the bank's two ISO 20022 messages;
#   step 3 — plus the payer's destination approval and the bank's
#            acknowledgment of it.
# The genuine history (rr_central_BD_A) is shown beside step 3.
#
# Run: python3 tools/demo.py
# (with the packages in requirements-real.txt installed; this
# script puts vendor/ap2-sdk on the import path itself).

from __future__ import annotations

import copy
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(ROOT / "vendor" / "ap2-sdk"))

try:
    import run_real_cases as runner  # noqa: E402
except ImportError:
    print("Missing dependencies: install them with: "
          "pip install -r requirements-real.txt")
    raise SystemExit(1)

GEN = ROOT / "generated_real"
CASE = "rr_check_match_substituted"
GENUINE = "rr_central_BD_A"


def load(run_id):
    return json.loads(
        (GEN / "bundles" / f"{run_id}.json").read_text(encoding="utf-8"))


def compute():
    """Returns the verifier's finding maps for the three steps and
    for the genuine history, in story order."""
    full = load(CASE)
    step1 = {k: v for k, v in full.items()
             if k not in ("bank", "approvals", "ack")}
    step2 = {k: v for k, v in full.items()
             if k not in ("approvals", "ack")}
    step3 = copy.deepcopy(full)
    genuine = load(GENUINE)
    return (runner.run_bundle(step1), runner.run_bundle(step2),
            runner.run_bundle(step3), runner.run_bundle(genuine))


F2_LABEL = {"A": "destination reference A (authorised)",
            "B": "destination reference B (substituted)"}


def main() -> int:
    s1, s2, s3, genuine = compute()
    print("Demo — one payment, three evidence sets")
    print("Case: the payee check returns \"match\" for the "
          "substituted account.")
    print()
    print("Step 1 — the records that exist today")
    print("  records: AP2 open mandate, closed mandate and receipt; "
          "payee-check response")
    print(f"  mandate chain verified (payee constraint): {s1['mc']}")
    print(f"  payee check: {s1['f4'].replace('_', ' ')}")
    print(f"  destination match: {s1['f3'].replace('_', ' ')}")
    print()
    print("Step 2 — add the bank's record of the booked destination")
    print("  records: step 1, plus pain.002 acceptance and camt.053 "
          "statement entry")
    booked = s2["f2"].split(":", 1)[1] if ":" in s2["f2"] else None
    print(f"  booked destination: {s2['f2'].split(':')[0].replace('_', ' ')}"
          + (f" ({F2_LABEL.get(booked, booked)})" if booked else ""))
    print(f"  destination match: {s2['f3'].replace('_', ' ')}")
    print()
    print("Step 3 — add the payer's approval of an account")
    print("  records: step 2, plus the payer's destination approval "
          "and the bank's acknowledgment of it")
    print(f"  destination match, substituted history: "
          f"{s3['f3'].replace('_', ' ')}")
    print(f"  destination match, genuine history: "
          f"{genuine['f3'].replace('_', ' ')}")
    print()
    print("Produced by AP2's own SDK: the mandates and the receipt. "
          "Following ISO 20022 formats: the bank's pain.002 and "
          "camt.053 messages. Simulated: the keys, the bank, the "
          "parties, the accounts, the payment, the payee check, and "
          "the payer's approval with its acknowledgment.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
