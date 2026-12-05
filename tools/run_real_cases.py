# REAL-RECORDS RUNNER — version 0.5.0.
#
# Verifies every real-records bundle in generated_real/bundles/
# against expectations_real.json (written before the code):
#   * M, C, R are re-verified with AP2's own SDK (chain + receipt);
#   * B's two ISO 20022 messages are checked for seal integrity
#     (hash + simulated bank signature) and validated against the
#     vendored official XSDs during verification; linkage is by the
#     bundle's fixture execution reference (a fixture convention no
#     standard defines), the booked destination is read from the
#     camt.053 entry, the amount and currency are compared across
#     the closed mandate (minor units) and the camt.053 entry, and
#     finding 3 is judged at the pain.002 AccptncDtTm against the
#     effective approval revision derived from the bank
#     acknowledgment's authenticated revision history;
#   * finding 3 requires a verified AP2 chain (finding mc);
#   * V is an unsigned EPC response body: its finding is asserted
#     level only;
#   * D envelopes are verified as fixture records (payer-signed).
#
# Run: PYTHONPATH=vendor/ap2-sdk python3 tools/run_real_cases.py
# (with the packages in requirements-real.txt installed).
# Writes generated_real/results.json and generated_real/RESULTS_REAL.md.

from __future__ import annotations

import hashlib
import json
import sys
from datetime import datetime
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "verifier"))

from lxml import etree  # noqa: E402
from jwcrypto.jwk import JWK  # noqa: E402

from sim_signing import canonical_json, verify_payload  # noqa: E402

from ap2.sdk.mandate import MandateClient  # noqa: E402
from ap2.sdk.payment_mandate_chain import PaymentMandateChain  # noqa: E402
from ap2.sdk.receipt_wrapper import ReceiptClient  # noqa: E402

GEN = ROOT / "generated_real"
SIM_GEN = ROOT / "generated"
EXECUTION_ID = "exec-2026-0001"
SUPPLIER_ID = "sup-001"
MANDATE_ID = "mandate-2026-001"
IBAN_LABEL = {"GB29NWBK60161331926819": "A",
              "GB94BARC10201530093459": "B",
              "FR1420041010050500013M02606": "C"}
NS_PAIN = {"n": "urn:iso:std:iso:20022:tech:xsd:pain.002.001.10"}
NS_CAMT = {"n": "urn:iso:std:iso:20022:tech:xsd:camt.053.001.08"}
NOT = "not_established"
AMBIG = "ambiguous: more than one record"


def _instant(value):
    """Parse an ISO 8601 time to an instant (v0.5.0, as in the
    simulated verifier). None when missing, unparseable, or
    without a zone offset: such a time is malformed, and every
    comparison uses instants, never text."""
    if not isinstance(value, str) or not value.strip():
        return None
    text = value.strip()
    if text.endswith(("Z", "z")):
        text = text[:-1] + "+00:00"
    try:
        parsed = datetime.fromisoformat(text)
    except ValueError:
        return None
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        return None
    return parsed

_SCHEMAS = {}


def xsd_ok(xml_text, xsd_name):
    if xsd_name not in _SCHEMAS:
        _SCHEMAS[xsd_name] = etree.XMLSchema(
            etree.parse(str(ROOT / "vendor" / "iso20022" / xsd_name)))
    doc = etree.fromstring(xml_text.encode())
    return bool(_SCHEMAS[xsd_name].validate(doc))


def load_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def fixture_pub(role):
    cfg = load_json(SIM_GEN / "config" / "verifier_config.json")
    return cfg["keys"][role]["public_key"]


def verify_fixture_envelope(env, role):
    if env is None or env.get("signer") != role:
        return None
    if not verify_payload(fixture_pub(role), env["payload"],
                          env["signature"]):
        return None
    return env["payload"]


# ---------------------------------------------------------------- AP2

def verify_ap2(bundle):
    """Returns (mc, receipt_payload, closed_payload). mc is
    'established' only if the chain verifies with no violations, the
    receipt verifies against the chain-token hash reference, and the
    closed mandate names the fixture supplier."""
    ap2 = bundle["ap2"]
    keys = load_json(GEN / "keys" / "ap2_public_keys.json")["keys"]
    receipt_payload = load_json(
        GEN / "ap2" / "verified_payloads.json")["receipt_payload"]
    try:
        user_pub = JWK.from_json(json.dumps(keys["user"]))
        mpp_pub = JWK.from_json(json.dumps(keys["mpp"]))
        chain_tok = (GEN / ap2["chain_token_file"]).read_text().strip()
        receipt_jwt = (GEN / ap2["receipt_file"]).read_text().strip()
        holder = MandateClient()
        payloads = holder.verify(chain_tok,
                                 key_or_provider=lambda _t: user_pub)
        violations = PaymentMandateChain.parse(payloads).verify()
        # The receipt reference is a hash of the presented chain
        # token.
        reference = hashlib.sha256(chain_tok.encode()).hexdigest()
        receipt_ok = ReceiptClient().verify_receipt(
            receipt_jwt=receipt_jwt, receipt_issuer_public_key=mpp_pub,
            has_reference_in_store_cb=lambda ref: ref == reference,
            is_payment_receipt=True)
        closed = payloads[1]
        ok = (violations == [] and bool(receipt_ok.get("verified"))
              and closed.get("payee", {}).get("id") == SUPPLIER_ID)
        return ("established" if ok else NOT), receipt_payload, closed
    except Exception:
        return NOT, receipt_payload, None


# --------------------------------------------------------------- bank

def check_sealed(xml_text, seal_obj, message_type):
    seal_env = seal_obj["seal"]
    payload = seal_env.get("payload", {})
    if seal_env.get("signer") != "bank":
        return False
    if payload.get("message_type") != message_type:
        return False
    if payload.get("message_sha256") != hashlib.sha256(
            xml_text.encode()).hexdigest():
        return False
    return verify_payload(fixture_pub("bank"), payload,
                          seal_env["signature"])


def read_bank(bundle):
    """Returns (state, data): state in absent|rejected|ok. The
    presented messages are validated against the official XSDs
    here, during verification."""
    bank = bundle.get("bank")
    if not bank:
        return "absent", {}
    camt_xml = bundle.get("camt_xml_override")
    if camt_xml is None:
        camt_xml = (GEN / bank["camt053"]["xml_file"]).read_text()
    pain_xml = (GEN / bank["pain002"]["xml_file"]).read_text()
    camt_seal = load_json(GEN / bank["camt053"]["seal_file"])
    pain_seal = load_json(GEN / bank["pain002"]["seal_file"])
    if not (check_sealed(camt_xml, camt_seal, "camt.053.001.08")
            and check_sealed(pain_xml, pain_seal, "pain.002.001.10")):
        return "rejected", {"seal_check": "failed"}
    if not (xsd_ok(pain_xml, "pain.002.001.10.xsd")
            and xsd_ok(camt_xml, "camt.053.001.08.xsd")):
        return "rejected", {"seal_check": "passed",
                            "xsd_check": "failed"}
    pain = etree.fromstring(pain_xml.encode())
    camt = etree.fromstring(camt_xml.encode())
    amt_el = camt.find(".//n:TxDtls/n:Amt", namespaces=NS_CAMT)
    data = {
        "seal_check": "passed",
        "xsd_check": "passed",
        "accepted_at": pain.findtext(
            ".//n:TxInfAndSts/n:AccptncDtTm", namespaces=NS_PAIN),
        "pain_end_to_end": pain.findtext(
            ".//n:TxInfAndSts/n:OrgnlEndToEndId", namespaces=NS_PAIN),
        "camt_end_to_end": camt.findtext(
            ".//n:TxDtls/n:Refs/n:EndToEndId", namespaces=NS_CAMT),
        "booked_iban": camt.findtext(
            ".//n:TxDtls/n:RltdPties/n:CdtrAcct/n:Id/n:IBAN",
            namespaces=NS_CAMT),
        "booked_dt": camt.findtext(
            ".//n:Ntry/n:BookgDt/n:DtTm", namespaces=NS_CAMT)
            or camt.findtext(
                ".//n:Ntry/n:BookgDt/n:Dt", namespaces=NS_CAMT),
        "bank_amount": None if amt_el is None else amt_el.text,
        "bank_currency": None if amt_el is None
            else amt_el.get("Ccy"),
    }
    return "ok", data


def amount_matches(closed, bank):
    """The closed mandate's amount is in minor units; the bank entry
    carries the same value in decimal form, in the same currency."""
    if closed is None or bank.get("bank_amount") is None:
        return False
    pa = closed.get("payment_amount", {})
    try:
        return (Decimal(bank["bank_amount"]) * 100
                == Decimal(pa.get("amount", -1))
                and bank["bank_currency"] == pa.get("currency"))
    except Exception:
        return False


# ------------------------------------------------------------- finding3

def eval_ack(ack, approvals, accepted_dt, exec_ref):
    """Judge the fixture acknowledgment. Returns (ok, used approval,
    reason): reason is set only for a malformed time (v0.5.0). The
    effective revision is derived from the acknowledgment's
    authenticated history, as in the simulated verifier."""
    if ack is None:
        return False, None, None
    if ack.get("record_type") != "approval_acknowledgment":
        return False, None, None
    if ack.get("supplier_id") != SUPPLIER_ID:
        return False, None, None
    if ack.get("mandate_id") != MANDATE_ID:
        return False, None, None
    if ack.get("execution_id") != exec_ref:
        return False, None, None
    as_of_dt = _instant(ack.get("as_of"))
    if as_of_dt is None:
        return False, None, "malformed_time:as_of"
    if as_of_dt != accepted_dt:
        return False, None, None
    entries = ack.get("revisions_on_file")
    if not isinstance(entries, list) or not entries:
        return False, None, None
    by_rev = {a.get("revision"): a for a in approvals}
    matched = []
    for e in entries:
        pl = by_rev.get(e.get("revision"))
        if pl is None:
            return False, None, None
        digest = hashlib.sha256(canonical_json(pl)).hexdigest()
        if e.get("digest") != digest:
            return False, None, None
        entry_dt = _instant(e.get("effective_from"))
        approval_dt = _instant(pl.get("effective_from"))
        if entry_dt is None or approval_dt is None:
            return False, None, "malformed_time:effective_from"
        if entry_dt != approval_dt:
            return False, None, None
        matched.append(pl)
    # Governing-revision rule (v0.4.0): as in the simulated
    # verifier — effective times must not decrease as the revision
    # number rises, and the highest-numbered revision effective at
    # or before acceptance governs.
    by_number = sorted(matched, key=lambda pl: pl.get("revision", 0))
    for prev, nxt in zip(by_number, by_number[1:]):
        if _instant(nxt.get("effective_from")) < _instant(
                prev.get("effective_from")):
            return False, None, None
    effective = [pl for pl in by_number
                 if _instant(pl.get("effective_from")) <= accepted_dt]
    if not effective:
        return False, None, None
    used = max(effective, key=lambda pl: pl.get("revision", 0))
    return True, used, None


def judge_f3(bank_state, bank, approvals, ack, exec_ref,
             dup_revision=False):
    """Returns (verdict, counterfactual, reason): reason is set
    only for a malformed time or a duplicate revision (v0.5.0)."""
    if bank_state != "ok":
        return NOT, None, None
    if bank["pain_end_to_end"] != exec_ref \
            or bank["camt_end_to_end"] != exec_ref:
        return NOT, None, None
    if not approvals or bank["booked_iban"] is None:
        return NOT, None, None
    accepted_at = bank["accepted_at"]
    if accepted_at is None:
        return NOT, None, None
    accepted_dt = _instant(accepted_at)
    if accepted_dt is None:
        return NOT, None, "malformed_time:accepted_at"
    if dup_revision:
        return NOT, None, AMBIG
    ok, used, reason = eval_ack(ack, approvals, accepted_dt, exec_ref)
    if not ok:
        return NOT, None, reason
    booked = bank["booked_iban"]
    verdict = "established" if booked == used["account_ref"]["value"] \
        else "contradicted"
    counterfactual = None
    booked_raw = bank["booked_dt"]
    if booked_raw:
        booked_dt = _instant(booked_raw)
        if booked_dt is None:
            return NOT, None, "malformed_time:booked_at"
        if any(_instant(a.get("effective_from")) is None
               for a in approvals):
            return NOT, None, "malformed_time:effective_from"
        in_force_booked = [a for a in approvals
                           if _instant(a.get("effective_from"))
                           <= booked_dt]
        if in_force_booked:
            current_booked = max(in_force_booked,
                                 key=lambda p: p.get("revision", 0))
            if current_booked.get("revision") != used.get("revision"):
                cf = "established" if booked == current_booked[
                    "account_ref"]["value"] else "contradicted"
                counterfactual = f"would_be_{cf}"
    return verdict, counterfactual, None


# ----------------------------------------------------------------- run

def run_bundle(bundle):
    exec_ref = bundle.get("fixture_execution_ref", EXECUTION_ID)
    mc, receipt_payload, closed = verify_ap2(bundle)
    f5 = NOT
    if any("destination" in k for k in receipt_payload):
        f5 = "stated"
    bank_state, bank = read_bank(bundle)
    approvals = []
    for env in bundle.get("approvals", []):
        payload = verify_fixture_envelope(env, "payer")
        if payload is not None \
                and payload.get("record_type") == "destination_approval" \
                and payload.get("supplier_id") == SUPPLIER_ID \
                and payload.get("mandate_id") == MANDATE_ID:
            approvals.append(payload)
    _revisions = [a.get("revision") for a in approvals]
    dup_revision = len(set(_revisions)) != len(_revisions)
    ack = verify_fixture_envelope(bundle.get("ack"), "bank")
    # With no verified closed mandate there is nothing to compare
    # (finding 3 already falls with the chain); the amount check
    # applies whenever a closed mandate was verified.
    amt_ok = bank_state == "ok" and (
        closed is None or amount_matches(closed, bank))
    if bank_state == "ok" and (bank["pain_end_to_end"] != exec_ref
                               or bank["camt_end_to_end"] != exec_ref
                               or bank["booked_iban"] is None
                               or not amt_ok):
        f2 = NOT
    elif bank_state == "ok":
        f2 = f"established:{IBAN_LABEL.get(bank['booked_iban'], '?')}"
    else:
        f2 = NOT
    if bank_state == "ok" and not amt_ok:
        f3, counterfactual, f3_reason = NOT, None, None
    else:
        f3, counterfactual, f3_reason = judge_f3(
            bank_state, bank, approvals, ack, exec_ref,
            dup_revision=dup_revision)
    # Chain dependence (v0.4.0): finding 3 requires a verified chain.
    if mc != "established":
        f3, counterfactual, f3_reason = NOT, None, None
    v = bundle.get("v")
    if v is None:
        f4 = "not_run"
    elif v.get("partyNameMatch") == "MTCH":
        f4 = "match_asserted"
    elif v.get("partyNameMatch") == "NMTC":
        f4 = "no_match_asserted"
    else:
        f4 = "other_asserted"
    out = {"mc": mc, "f2": f2, "f3": f3, "f4": f4, "f5": f5}
    if f3_reason:
        out["f3_reason"] = f3_reason
    if counterfactual:
        out["f3_counterfactual_at_booking"] = counterfactual
    if bank_state == "rejected":
        out["seal_check"] = bank.get("seal_check", "failed")
        if bank.get("xsd_check") == "failed":
            out["xsd_check"] = "failed"
    if bank_state == "ok" and not amt_ok:
        out["amount_check"] = "failed"
    return out


def records_supplied(bundle):
    parts = ["AP2 open mandate, closed mandate, receipt"]
    if bundle.get("bank"):
        parts.append("bank record (pain.002 status report; "
                     "camt.053 statement entry)")
    for env in bundle.get("approvals", []):
        parts.append(f"payer approval rev "
                     f"{env['payload'].get('revision')}")
    if bundle.get("ack") is not None:
        n = len(bundle["ack"]["payload"].get("revisions_on_file", []))
        parts.append(f"bank acknowledgment (as of acceptance; "
                     f"{n} revision(s) on file)")
    if bundle.get("v") is not None:
        parts.append("payee-check response (unsigned)")
    return "; ".join(parts)


def main():
    expectations = load_json(ROOT / "expectations_real.json")
    results = {}
    mismatches = []
    bundles = {}
    for name in sorted(expectations["runs"]):
        bundle = load_json(GEN / "bundles" / f"{name}.json")
        bundles[name] = bundle
        got = run_bundle(bundle)
        results[name] = got
        exp = expectations["runs"][name]
        for key, want in exp.items():
            if got.get(key) != want:
                mismatches.append(
                    f"{name}.{key}: expected {want}, got {got.get(key)}")
    recorded = load_json(GEN / "ap2" / "recorded_cases.json")
    rec_checks = {
        "destination_field_absent":
            recorded["rr_destination_attempt"]
            ["field_present_in_signed_dump"] is False,
        "payee_variation_diff":
            [".".join([k] + subs) for k, subs in
             recorded["rr_payee_identity_variation"]
             ["payload_diff_subfields"].items()]
            == expectations["recorded_cases"]
            ["rr_payee_identity_variation"]["payload_diff_fields"],
    }
    verification = load_json(GEN / "ap2" / "verification.json")
    xsd = load_json(GEN / "bank" / "xsd_validation.json")["results"]
    proto = expectations["protocol"]
    proto_checks = {
        "chain_violations_zero": len(verification["chain_violations"])
            == proto["chain_violations"],
        "receipt_verified":
            bool(verification["receipt_verify_result"].get("verified"))
            is proto["receipt_verified"],
        "payloads_identical":
            verification["payload_identity_rebuild"]
            ["verified_payloads_equal"]
            is proto["mandate_payloads_identical_across_histories"],
        "token_bytes_differ":
            verification["payload_identity_rebuild"]
            ["token_bytes_equal"]
            is proto["token_bytes_identical_across_histories"],
        "xsd_all_valid": all(xsd.values()) is proto["xsd_valid"],
    }
    passed = (not mismatches) and all(rec_checks.values()) \
        and all(proto_checks.values())
    write = {"runs": results, "mismatches": mismatches,
             "recorded_case_checks": rec_checks,
             "protocol_checks": proto_checks,
             "all_match": passed}
    (GEN / "results.json").write_text(
        json.dumps(write, indent=2, sort_keys=True) + "\n")
    lines = ["# Real-records results (v0.5.0)", "",
             f"Runs matching expectations: "
             f"{len(results) - len(set(m.split('.')[0] for m in mismatches))}"
             f"/{len(results)}",
             f"Recorded-case checks: {rec_checks}",
             f"Protocol checks: {proto_checks}", ""]
    for name in sorted(results):
        lines.append(f"- {name} — real-records build — records "
                     f"supplied: {records_supplied(bundles[name])} "
                     f"— findings: {results[name]}")
    if mismatches:
        lines += ["", "MISMATCHES:"] + [f"- {m}" for m in mismatches]
    (GEN / "RESULTS_REAL.md").write_text("\n".join(lines) + "\n")
    print(json.dumps({"runs": len(results), "mismatches": mismatches,
                      "recorded_case_checks": rec_checks,
                      "protocol_checks": proto_checks,
                      "all_match": passed}, indent=2))


if __name__ == "__main__":
    main()
