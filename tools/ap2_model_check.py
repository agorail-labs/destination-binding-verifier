#!/usr/bin/env python3
"""Check, against AP2's own Python models, whether a payment mandate can carry
the destination account of an account-to-account payment.

Usage:
    python3 ap2_model_check.py /path/to/AP2

where /path/to/AP2 is a checkout of https://github.com/google-agentic-commerce/AP2
(this check was written against commit e1ea56d). Requires pydantic 2.

It builds payment mandates with AP2's generated PaymentMandate model, passing a
destination account three ways: as a top-level field, inside the payee, and
inside the payment initiation provider. It then compares what the model keeps.

Exit status 0: the model keeps no destination, and two mandates that differ only
in the destination passed in are identical. Exit status 1: the model keeps a
destination somewhere, so the statement in this repository's README about AP2
needs to be revisited. Exit status 2: the check could not run.
"""
import hashlib
import importlib
import json
import subprocess
import sys
from pathlib import Path


def main() -> int:
    if len(sys.argv) != 2:
        print(__doc__)
        return 2
    root = Path(sys.argv[1]).resolve()
    sdk = root / "code" / "sdk" / "python"
    if not sdk.is_dir():
        print(f"not an AP2 checkout: {sdk} not found")
        return 2
    try:
        commit = subprocess.run(["git", "-C", str(root), "rev-parse", "HEAD"],
                                capture_output=True, text=True, check=True).stdout.strip()
    except Exception:
        commit = "unknown"
    sys.path.insert(0, str(sdk))
    try:
        mod = importlib.import_module("ap2.sdk.generated.payment_mandate")
        model = mod.PaymentMandate
    except Exception as exc:  # the layout or the model changed
        print(f"could not load AP2's PaymentMandate model: {type(exc).__name__}: {exc}")
        return 2

    base = {
        "transaction_id": "example-transaction",
        "payee": {"id": "supplier-001", "name": "Example Supplier Ltd",
                  "website": "https://supplier.example"},
        "pisp": {"legal_name": "Example Initiation Ltd", "brand_name": "ExamplePay",
                 "domain_name": "pisp.example"},
        "payment_amount": {"amount": 125000, "currency": "GBP"},
        "payment_instrument": {"id": "instrument-1", "type": "bank_account"},
    }

    def dump(extra_top=None, extra_payee=None, extra_pisp=None):
        data = json.loads(json.dumps(base))
        if extra_top:
            data.update(extra_top)
        if extra_payee:
            data["payee"].update(extra_payee)
        if extra_pisp:
            data["pisp"].update(extra_pisp)
        return model.model_validate(data).model_dump(mode="json", exclude_none=True)

    ref_a, ref_b = "EXAMPLE-DESTINATION-A", "EXAMPLE-DESTINATION-B"
    none = dump()
    top_a = dump(extra_top={"destination_account": ref_a})
    top_b = dump(extra_top={"destination_account": ref_b})
    payee_a = dump(extra_payee={"account": ref_a})
    pisp_a = dump(extra_pisp={"creditor_account": ref_a})

    def digest(obj):
        return hashlib.sha256(json.dumps(obj, sort_keys=True).encode()).hexdigest()

    kept = [name for name, obj in (("top level", top_a), ("payee", payee_a),
                                   ("initiation provider", pisp_a))
            if ref_a in json.dumps(obj)]
    identical = digest(top_a) == digest(top_b) == digest(none)

    print(f"AP2 commit: {commit}")
    print(f"PaymentMandate fields ({len(model.model_fields)}): {', '.join(model.model_fields)}")
    for attr, label in (("payee", "payee"), ("pisp", "initiation provider"),
                        ("payment_instrument", "payment instrument")):
        ann = model.model_fields[attr].annotation
        inner = [a for a in getattr(ann, "__args__", (ann,)) if hasattr(a, "model_fields")]
        if inner:
            print(f"{label} fields: {', '.join(inner[0].model_fields)}")
    print(f"destination kept when passed at: {', '.join(kept) if kept else 'nowhere'}")
    print(f"mandates built with destination A, destination B and none are identical: {identical}")
    print(f"content digest: {digest(top_a)}")
    if kept or not identical:
        print("RESULT: AP2's model keeps a destination. Revisit the README's statement.")
        return 1
    print("RESULT: AP2's payment mandate model keeps no destination account; a "
          "destination passed in does not reach the mandate's content.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
