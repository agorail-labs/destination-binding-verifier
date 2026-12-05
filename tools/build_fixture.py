# SIMULATED FIXTURE BUILDER — deterministically builds the simulated
# keys, verifier configurations and evidence bundles for the
# destination-binding fixture (semantics in EXPECTATIONS.md).
# Rebuilds are byte-identical (deterministic
# keys and RFC 6979 deterministic signing).
#
# Version 3: every signed payload carries its record_type; account
# references are issuer-scoped objects; the bank record attests both
# accepted_at and booked_at; B-and-D bundles carry a bank-sealed
# approval acknowledgment.

from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "verifier"))
from sim_signing import SIM, canonical_json, envelope, keypair, private_hex, public_json  # noqa: E402

GEN = ROOT / "generated"

SUPPLIER = {"id": "sup-001", "name": "Meridian Components Ltd",
            "website": "https://meridian-components.example"}
MANDATE_ID = "mandate-2026-001"
EXECUTION_ID = "exec-2026-0001"
OTHER_EXECUTION_ID = "exec-2026-0002"
ISSUER = "supplier-bank-ledger"
AUTH = {"issuer": ISSUER, "value": "ACCTREF-AUTH-4c91"}
SUB = {"issuer": ISSUER, "value": "ACCTREF-SUB-8e02"}
NEW = {"issuer": ISSUER, "value": "ACCTREF-NEW-61bd"}
AUTH_OTHER_ISSUER = {"issuer": "payer-ledger",
                     "value": "ACCTREF-AUTH-4c91"}
ACCEPTED_AT = "2026-11-20T10:02:00Z"
BOOKED_AT = "2026-11-20T10:05:00Z"
PROCESSED_AT = "2026-11-20T10:06:00Z"

SEEDS = {"payer": "simulated destination-binding payer key v1",
         "agent": "simulated destination-binding agent key v1",
         "processor": "simulated destination-binding processor key v1",
         "bank": "simulated destination-binding bank key v1"}
KEYS = {role: keypair(seed) for role, seed in SEEDS.items()}

ROLE_MAP = {"mandate": "payer",
            "destination_approval": "payer",
            "closed_payment_mandate": "agent",
            "receipt": "processor",
            "bank_record": "bank",
            "payee_check_response": "bank",
            "approval_acknowledgment": "bank",
            "account_reference_mapping": "bank"}

RULES = {"require_disclosed_payee": True,
         "one_active_account_per_supplier": True,
         "approval_in_force": "greatest revision effective not later "
                              "than the bank-attested acceptance time",
         "role_map": ROLE_MAP}


def write_json(path: Path, obj) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(json.dumps(obj, indent=2, sort_keys=True).encode()
                     + b"\n")


def mandate(withheld=False):
    payload = {"record_type": "mandate", "mandate_id": MANDATE_ID,
               "issued_at": "2026-11-01T09:00:00Z",
               "expiry": "2027-02-01T00:00:00Z",
               "limits": {"max_amount": "50000.00", "currency": "EUR"},
               "disclosed_payees": [] if withheld else [SUPPLIER],
               "payee_disclosure": "withheld" if withheld else "disclosed"}
    return envelope("mandate", "payer", payload, KEYS["payer"])


def closed_mandate(mandate_id=MANDATE_ID, execution_id=EXECUTION_ID):
    payload = {"record_type": "closed_payment_mandate",
               "mandate_id": mandate_id, "execution_id": execution_id,
               "payee": SUPPLIER,
               "amount": "18400.00", "currency": "EUR",
               "invoice_number": "INV-2026-1147",
               "issued_at": "2026-11-20T10:00:00Z"}
    return envelope("closed_payment_mandate", "agent", payload,
                    KEYS["agent"])


def _receipt_payload(closed_env, ref=None, execution_id=EXECUTION_ID,
                     destination=None):
    if ref is None:
        ref = hashlib.sha256(canonical_json(closed_env)).hexdigest()
    payload = {"record_type": "receipt", "mandate_id": MANDATE_ID,
               "execution_id": execution_id,
               "closed_mandate_ref": ref, "status": "processed",
               "processed_at": PROCESSED_AT}
    if destination is not None:
        payload["destination_account_ref"] = destination
    return payload


def receipt(closed_env):
    return envelope("receipt", "processor",
                    _receipt_payload(closed_env), KEYS["processor"])


def receipt_with_destination(closed_env, destination, ref=None,
                             execution_id=EXECUTION_ID):
    # Variant receipt: the processor states the destination account
    # reference it paid.
    return envelope("receipt", "processor",
                    _receipt_payload(closed_env, ref=ref,
                                     execution_id=execution_id,
                                     destination=destination),
                    KEYS["processor"])


def bank_payload(destination, execution_id=EXECUTION_ID):
    return {"record_type": "bank_record", "mandate_id": MANDATE_ID,
            "execution_id": execution_id,
            "attestation": "outgoing booking by the payer's bank",
            "destination_account_ref": destination,
            "amount": "18400.00", "currency": "EUR",
            "accepted_at": ACCEPTED_AT, "booked_at": BOOKED_AT}


def bank_record(destination, execution_id=EXECUTION_ID):
    return envelope("bank_record", "bank",
                    bank_payload(destination, execution_id),
                    KEYS["bank"])


def bank_record_signed_by_processor(destination):
    # Wrong role on purpose (case_bank_signed_by_processor): the
    # envelope claims the processor and is signed with its key.
    return envelope("bank_record", "processor",
                    bank_payload(destination), KEYS["processor"])


def approval(account_ref, revision, effective_from,
             supplier_id=SUPPLIER["id"], signer="payer"):
    payload = {"record_type": "destination_approval",
               "supplier_id": supplier_id, "mandate_id": MANDATE_ID,
               "account_ref": account_ref, "revision": revision,
               "effective_from": effective_from}
    return envelope("destination_approval", signer, payload,
                    KEYS[signer])


def approval_ack(revisions, supplier_id=SUPPLIER["id"],
                 mandate_id=MANDATE_ID, execution_id=EXECUTION_ID,
                 as_of=ACCEPTED_AT,
                 payload_type="approval_acknowledgment"):
    # v0.4.0: the acknowledgment states, as of the bank's acceptance
    # time and tied to the execution, each approval revision on file:
    # its number, the digest of the payer-signed approval, and its
    # effective time. `revisions` is a list of approval envelopes.
    entries = [{"revision": e["payload"]["revision"],
                "digest": hashlib.sha256(
                    canonical_json(e["payload"])).hexdigest(),
                "effective_from": e["payload"]["effective_from"]}
               for e in revisions]
    payload = {"record_type": payload_type,
               "supplier_id": supplier_id, "mandate_id": mandate_id,
               "execution_id": execution_id, "as_of": as_of,
               "revisions_on_file": entries}
    return envelope("approval_acknowledgment", "bank", payload,
                    KEYS["bank"])


def approval_missing_effective_from(account_ref, revision):
    # v0.5.0 case: an approval whose payload carries no
    # effective_from at all.
    payload = {"record_type": "destination_approval",
               "supplier_id": SUPPLIER["id"], "mandate_id": MANDATE_ID,
               "account_ref": account_ref, "revision": revision}
    return envelope("destination_approval", "payer", payload,
                    KEYS["payer"])


def approval_ack_sparse(revisions):
    # v0.5.0 case: acknowledgment entries that carry no
    # effective_from (for approvals that carry none).
    entries = [{"revision": e["payload"]["revision"],
                "digest": hashlib.sha256(
                    canonical_json(e["payload"])).hexdigest()}
               for e in revisions]
    payload = {"record_type": "approval_acknowledgment",
               "supplier_id": SUPPLIER["id"], "mandate_id": MANDATE_ID,
               "execution_id": EXECUTION_ID, "as_of": ACCEPTED_AT,
               "revisions_on_file": entries}
    return envelope("approval_acknowledgment", "bank", payload,
                    KEYS["bank"])


def payee_check(account_ref, result):
    # Only `result` is the response body. The account reference, the
    # name queried and the check time are fixture metadata (v0.4.0).
    payload = {"record_type": "payee_check_response",
               "result": result,
               "fixture_metadata": {
                   "account_ref": account_ref,
                   "name_queried": SUPPLIER["name"],
                   "checked_at": "2026-11-20T09:55:00Z"}}
    return envelope("payee_check_response", "bank", payload,
                    KEYS["bank"])


def bank_record_with_amount(destination, amount):
    payload = bank_payload(destination)
    payload["amount"] = amount
    return envelope("bank_record", "bank", payload, KEYS["bank"])


def closed_mandate_signed_by_payer():
    # Wrong role on purpose (case_chain_broken): the closed mandate
    # is signed by the payer, not the agent.
    payload = {"record_type": "closed_payment_mandate",
               "mandate_id": MANDATE_ID, "execution_id": EXECUTION_ID,
               "payee": SUPPLIER,
               "amount": "18400.00", "currency": "EUR",
               "invoice_number": "INV-2026-1147",
               "issued_at": "2026-11-20T10:00:00Z"}
    return envelope("closed_payment_mandate", "payer", payload,
                    KEYS["payer"])


def bundle(case, arrangement, records):
    # No history label: which history happened is a property of the run,
    # not of the evidence. Nothing in a bundle records it.
    return {"_simulation": SIM, "case": case,
            "arrangement": arrangement, "records": records}


def main():
    # Keys (simulated; private halves shown because they protect nothing
    # and the fixture must be rebuildable and inspectable).
    write_json(GEN / "keys" / "simulated_keys.json", {
        "_simulation": SIM,
        "keys": {role: {"seed_label": SEEDS[role],
                        "private_key_hex": private_hex(KEYS[role]),
                        "public_key": public_json(KEYS[role])}
                 for role in sorted(KEYS)}})

    # Configurations: the verifier's only source of keys and rules.
    pub = {role: {"public_key": public_json(KEYS[role])}
           for role in sorted(KEYS)}
    write_json(GEN / "config" / "verifier_config.json",
               {"_simulation": SIM, "keys": pub, "rules": RULES,
                "role_map": ROLE_MAP})
    pub_missing = {r: v for r, v in pub.items() if r != "bank"}
    write_json(GEN / "config" / "verifier_config_missing_bank.json",
               {"_simulation": SIM, "keys": pub_missing, "rules": RULES,
                "role_map": ROLE_MAP})

    m = mandate()
    c = closed_mandate()
    r = receipt(c)
    base = [m, c, r]
    d1 = approval(AUTH, 1, "2026-11-01T09:05:00Z")
    ack1 = approval_ack([d1])
    b_h1 = bank_record(AUTH)   # one signed bank record per history,
    b_h2 = bank_record(SUB)    # reused across arrangements

    # A different closed mandate, for the receipt-ref mismatch case.
    c_other = closed_mandate(execution_id=OTHER_EXECUTION_ID)
    other_ref = hashlib.sha256(canonical_json(c_other)).hexdigest()

    d_tie_a = approval(AUTH, 1, "2026-11-15T00:00:00Z")
    d_tie_b = approval(SUB, 2, "2026-11-15T00:00:00Z")
    ack_tie = approval_ack([d_tie_a, d_tie_b])
    d_exact = approval(NEW, 2, ACCEPTED_AT)
    d_oo1 = approval(AUTH, 1, "2026-11-10T00:00:00Z")
    d_oo2 = approval(NEW, 2, "2026-11-05T00:00:00Z")
    d_other_supplier = approval(AUTH, 1, "2026-11-01T09:05:00Z",
                                supplier_id="sup-999")
    d_other_issuer = approval(AUTH_OTHER_ISSUER, 1,
                              "2026-11-01T09:05:00Z")
    d2_before = approval(NEW, 2, "2026-11-15T00:00:00Z")
    d2_after = approval(NEW, 2, "2026-11-25T00:00:00Z")
    d2_between = approval(NEW, 2, "2026-11-20T10:03:00Z")
    # v0.5.0: the same after-acceptance instant in three writings,
    # one offset-less writing, and one approval with no
    # effective_from at all.
    d2_offset = approval(NEW, 2, "2026-11-20T07:03:00-03:00")
    d2_zulu = approval(NEW, 2, "2026-11-20T10:03:00Z")
    d2_fractional = approval(NEW, 2, "2026-11-20T10:02:00.500Z")
    d2_no_offset = approval(NEW, 2, "2026-11-20T10:03:00")
    d2_missing_eff = approval_missing_effective_from(NEW, 2)
    d1_sub = approval(SUB, 1, "2026-11-01T09:05:00Z")

    b_altered = dict(bank_record(AUTH))
    b_altered["record_type"] = "receipt"  # envelope type altered only

    bundles = {
        "central_neither_H1": bundle("central_neither", "neither",
                                     base),
        "central_neither_H2": bundle("central_neither", "neither",
                                     base),
        "central_B_H1": bundle("central_B", "B_only", base + [b_h1]),
        "central_B_H2": bundle("central_B", "B_only", base + [b_h2]),
        "central_D_H1": bundle("central_D", "D_only", base + [d1]),
        "central_D_H2": bundle("central_D", "D_only", base + [d1]),
        "central_BD_H1": bundle("central_BD", "B_and_D",
                                base + [b_h1, d1, ack1]),
        "central_BD_H2": bundle("central_BD", "B_and_D",
                                base + [b_h2, d1, ack1]),
        # The seven original cases.
        "case_amend_before": bundle(
            "case_amend_before", "B_and_D_amended",
            base + [bank_record(NEW), d1, d2_before,
                    approval_ack([d1, d2_before])]),
        "case_amend_after": bundle(
            "case_amend_after", "B_and_D_amended",
            base + [bank_record(NEW), d1, d2_after, ack1]),
        "case_bank_other_execution": bundle(
            "case_bank_other_execution", "B_and_D",
            base + [bank_record(AUTH, OTHER_EXECUTION_ID), d1, ack1]),
        "case_disclosure_withheld": bundle(
            "case_disclosure_withheld", "neither",
            [mandate(withheld=True), c, r]),
        "case_check_match_substituted": bundle(
            "case_check_match_substituted", "B_and_D_and_V",
            base + [b_h2, d1, ack1, payee_check(SUB, "match")]),
        "case_check_no_match_H2": bundle(
            "case_check_no_match_H2", "V_only",
            base + [payee_check(SUB, "no_match")]),
        "case_missing_keys": bundle("central_BD", "B_and_D",
                                    base + [b_h1, d1, ack1]),
        # Receipt-stated cases (v2 addition, rebuilt under v3 item 4).
        "case_receipt_destination_H1": bundle(
            "case_receipt_destination", "receipt_stated_and_D",
            [m, c, receipt_with_destination(c, AUTH), d1]),
        "case_receipt_destination_H2": bundle(
            "case_receipt_destination", "receipt_stated_and_D",
            [m, c, receipt_with_destination(c, SUB), d1]),
        # v3 item 1: signer roles and record type.
        "case_bank_signed_by_processor": bundle(
            "case_bank_signed_by_processor", "B_and_D",
            base + [bank_record_signed_by_processor(AUTH), d1, ack1]),
        "case_approval_signed_by_agent": bundle(
            "case_approval_signed_by_agent", "B_and_D",
            base + [b_h1,
                    approval(AUTH, 1, "2026-11-01T09:05:00Z",
                             signer="agent"),
                    ack1]),
        "case_envelope_type_altered": bundle(
            "case_envelope_type_altered", "B_and_D",
            base + [b_altered, d1, ack1]),
        # v3 item 2: linkage.
        "case_receipt_other_hash": bundle(
            "case_receipt_other_hash", "receipt_stated_and_D",
            [m, c,
             receipt_with_destination(c, AUTH, ref=other_ref), d1]),
        "case_receipt_other_execution": bundle(
            "case_receipt_other_execution", "receipt_stated_and_D",
            [m, c,
             receipt_with_destination(c, AUTH,
                                      execution_id=OTHER_EXECUTION_ID),
             d1]),
        "case_approval_other_supplier": bundle(
            "case_approval_other_supplier", "B_and_D",
            base + [b_h1, d_other_supplier,
                    approval_ack([d_other_supplier])]),
        "case_closed_mandate_other_mandate": bundle(
            "case_closed_mandate_other_mandate", "B_and_D",
            [m, closed_mandate(mandate_id="mandate-9999"),
             receipt(closed_mandate(mandate_id="mandate-9999")),
             bank_record(AUTH),
             approval(AUTH, 1, "2026-11-01T09:05:00Z"), ack1]),
        # v3 item 3: clock and currency.
        "case_amend_between_acceptance_and_booking": bundle(
            "case_amend_between_acceptance_and_booking",
            "B_and_D_amended",
            base + [bank_record(NEW), d1, d2_between, ack1]),
        "case_ack_missing": bundle(
            "case_ack_missing", "B_and_D", base + [b_h1, d1]),
        "case_ack_later_revision": bundle(
            "case_ack_later_revision", "B_and_D_amended",
            base + [bank_record(NEW), d1, d2_after,
                    approval_ack([d1, d2_after])]),
        # v0.4.0: amount linkage control.
        "case_bank_amount_mismatch": bundle(
            "case_bank_amount_mismatch", "B_and_D",
            base + [bank_record_with_amount(AUTH, "18401.00"),
                    d1, ack1]),
        # v0.4.0: chain dependence — closed mandate signed by the
        # payer instead of the agent.
        "case_chain_broken": bundle(
            "case_chain_broken", "B_and_D",
            [m, closed_mandate_signed_by_payer(), r, b_h1, d1, ack1]),
        # v0.4.0: one case per acknowledgment check failure.
        "case_ack_wrong_type": bundle(
            "case_ack_wrong_type", "B_and_D",
            base + [b_h1, d1,
                    approval_ack([d1], payload_type="approval_ack")]),
        "case_ack_wrong_supplier": bundle(
            "case_ack_wrong_supplier", "B_and_D",
            base + [b_h1, d1,
                    approval_ack([d1], supplier_id="sup-999")]),
        "case_ack_wrong_mandate": bundle(
            "case_ack_wrong_mandate", "B_and_D",
            base + [b_h1, d1,
                    approval_ack([d1], mandate_id="mandate-9999")]),
        "case_ack_missing_H2": bundle(
            "case_ack_missing", "B_and_D",
            base + [bank_record(SUB), d1]),
        "case_ack_wrong_execution": bundle(
            "case_ack_wrong_execution", "B_and_D",
            base + [b_h1, d1, approval_ack(
                [d1], execution_id=OTHER_EXECUTION_ID)]),
        "case_ack_wrong_time": bundle(
            "case_ack_wrong_time", "B_and_D",
            base + [b_h1, d1, approval_ack([d1], as_of=BOOKED_AT)]),
        # v0.4.0 additions: the governing-revision rule.
        "case_rev_tie_pay_higher": bundle(
            "case_rev_tie", "B_and_D_amended",
            base + [bank_record(SUB), d_tie_a, d_tie_b, ack_tie]),
        "case_rev_tie_pay_lower": bundle(
            "case_rev_tie", "B_and_D_amended",
            base + [bank_record(AUTH), d_tie_a, d_tie_b, ack_tie]),
        "case_rev_effective_at_acceptance": bundle(
            "case_rev_effective_at_acceptance", "B_and_D_amended",
            base + [bank_record(NEW), d1, d_exact,
                    approval_ack([d1, d_exact])]),
        "case_rev_history_out_of_order": bundle(
            "case_rev_history_out_of_order", "B_and_D_amended",
            base + [bank_record(AUTH), d_oo1, d_oo2,
                    approval_ack([d_oo1, d_oo2])]),
        # v0.4.0 additions: payee check alone.
        "case_check_only_H1": bundle(
            "case_check_only", "V_only",
            base + [payee_check(AUTH, "match")]),
        "case_check_only_H2": bundle(
            "case_check_only", "V_only",
            base + [payee_check(SUB, "match")]),
        # v3 item 5: destination reference.
        "case_issuer_mismatch_no_mapping": bundle(
            "case_issuer_mismatch_no_mapping", "B_and_D",
            base + [b_h1, d_other_issuer,
                    approval_ack([d_other_issuer])]),
        # v0.5.0: times compared as instants. Revision 2 names the
        # paid account (NEW) and takes effect after acceptance.
        "case_time_offset_revision": bundle(
            "case_time_offset_revision", "B_and_D_amended",
            base + [bank_record(NEW), d1, d2_offset,
                    approval_ack([d1, d2_offset])]),
        "case_time_zulu_revision": bundle(
            "case_time_zulu_revision", "B_and_D_amended",
            base + [bank_record(NEW), d1, d2_zulu,
                    approval_ack([d1, d2_zulu])]),
        "case_time_fractional_revision": bundle(
            "case_time_fractional_revision", "B_and_D_amended",
            base + [bank_record(NEW), d1, d2_fractional,
                    approval_ack([d1, d2_fractional])]),
        "case_time_no_offset_revision": bundle(
            "case_time_no_offset_revision", "B_and_D_amended",
            base + [bank_record(NEW), d1, d2_no_offset,
                    approval_ack([d1, d2_no_offset])]),
        "case_time_missing_effective_from": bundle(
            "case_time_missing_effective_from", "B_and_D_amended",
            base + [bank_record(NEW), d1, d2_missing_eff,
                    approval_ack_sparse([d1, d2_missing_eff])]),
        # v0.5.0: duplicate records.
        "case_duplicate_bank_record_ab": bundle(
            "case_duplicate_bank_record", "B_and_D",
            base + [b_h1, b_h2, d1, ack1]),
        "case_duplicate_bank_record_ba": bundle(
            "case_duplicate_bank_record", "B_and_D",
            base + [b_h2, b_h1, d1, ack1]),
        "case_duplicate_approval_revision": bundle(
            "case_duplicate_approval_revision",
            "receipt_stated_and_D",
            [m, c, receipt_with_destination(c, AUTH),
             bank_record(AUTH), d1, d1_sub,
             approval_ack([d1, d1_sub])]),
        "case_duplicate_ack": bundle(
            "case_duplicate_ack", "B_and_D",
            base + [b_h1, d1, ack1, ack1]),
        "case_duplicate_receipt": bundle(
            "case_duplicate_receipt", "B_and_D",
            [m, c, r, r, b_h1, d1, ack1]),
        "case_duplicate_payee_check": bundle(
            "case_duplicate_payee_check", "B_and_D_and_V",
            base + [b_h1, d1, ack1, payee_check(AUTH, "match"),
                    payee_check(AUTH, "match")]),
        "case_duplicate_closed_mandate": bundle(
            "case_duplicate_closed_mandate", "neither",
            [m, c, r, c]),
    }
    for name, b in bundles.items():
        write_json(GEN / "bundles" / f"{name}_bundle.json", b)
    print(f"built {len(bundles)} bundles")


if __name__ == "__main__":
    main()
