# SIMULATED FIXTURE VERIFIER — verifies destination-binding evidence
# arrangements for account-to-account supplier payments (design
# DESIGN_destination_binding_v2_2026-12-05.md; version 3 semantics in
# EXPECTATIONS.md).
# Keys, rules and the signer role map come ONLY from the configuration
# file. Nothing configuration-shaped is read out of a bundle. Fails
# closed.
#
# Findings:
#   1 payee_satisfies_disclosed_constraint
#   2 bank_attested_destination
#   3 destination_matched_approval_in_force (judged at the bank's
#     accepted_at; the approval used is the effective revision in the
#     bank-sealed acknowledgment's authenticated revision history —
#     v0.4.0; see EXPECTATIONS.md)
#   4 payee_check_outcome
#   5 processor_stated_destination (the processor's own statement;
#     never changes findings 2 or 3)
# Whether the payer saw a payee-check result is never inferred.
#
# v0.5.0: times are parsed to instants before any comparison (a
# missing, unparseable or offset-less time is malformed and the
# findings that depend on it are not_established, reason
# malformed_time:<field>); more than one valid record of a type
# that is unique per execution (bank record, receipt, payee-check
# response, acknowledgment, closed mandate), or two approvals
# with the same revision number, is ambiguous (reason
# "ambiguous: more than one record") and no record is chosen by
# position.

from __future__ import annotations

import hashlib
import json
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from sim_signing import SIM, canonical_json, verify_payload  # noqa: E402

EST, CON, NOT, AO = ("established", "contradicted", "not_established",
                     "asserted_only")
ROLE_REASON = "signer_role_not_allowed_for_record_type"
TYPE_REASON = "envelope_type_differs_from_signed_type"
AMBIG = "ambiguous: more than one record"
ALL_CHECKS = [1, 2, 3, 4, 5, 6, 7, 8]


def _instant(value):
    """Parse an ISO 8601 time to an instant (v0.5.0). Returns None
    when the value is missing, unparseable, or carries no zone
    offset: such a time is malformed, and every comparison uses
    instants, never text."""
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


def _malformed(field):
    return f"malformed_time:{field}"


def _base(verdict, vouched_by, level, reason):
    return {"verdict": verdict, "vouched_by": vouched_by,
            "evidence_level": level, "reason_code": reason}


def _f2(verdict, vouched_by, level, reason, dest):
    q = _base(verdict, vouched_by, level, reason)
    q["destination_account_ref"] = dest
    return q


def _f3(verdict, vouched_by, level, reason, acct, rev, clock, source,
        counterfactual):
    q = _base(verdict, vouched_by, level, reason)
    q["approval_account_ref"] = acct
    q["approval_revision"] = rev
    q["clock_used"] = clock
    q["revision_source"] = source
    q["counterfactual_at_booked_at"] = counterfactual
    return q


def _f4(verdict, vouched_by, level, reason, acct, result):
    q = _base(verdict, vouched_by, level, reason)
    q["checked_account_ref"] = acct
    q["check_result"] = result
    return q


def _proc(verdict, vouched_by, level, reason, stated, acct, rev):
    q = _base(verdict, vouched_by, level, reason)
    q["stated_account_ref"] = stated
    q["approval_account_ref"] = acct
    q["approval_revision"] = rev
    return q


def _output(bundle_meta, f1, f2, f3, f4, proc_f, checks_not_passed):
    checks = [{"check": i, "status": "not_passed" if i in checks_not_passed
               else "pass"} for i in range(1, 9)]
    return {"_simulation": SIM, "case": bundle_meta.get("case"),
            "history": bundle_meta.get("history"),
            "arrangement": bundle_meta.get("arrangement"),
            "findings": {
                "payee_satisfies_disclosed_constraint": f1,
                "bank_attested_destination": f2,
                "destination_matched_approval_in_force": f3,
                "payee_check_outcome": f4,
                "processor_stated_destination": proc_f},
            "payee_check_seen_by_payer": {
                "verdict": NOT, "reason_code": "no_evidence_supplied"},
            "checks": checks}


def _all_not(meta, reason):
    return _output(
        meta,
        _base(NOT, None, "none", reason),
        _f2(NOT, None, "none", reason, None),
        _f3(NOT, None, "none", reason, None, None, None, None, None),
        _f4(NOT, None, "none", reason, None, None),
        _proc(NOT, None, "none", reason, None, None, None),
        list(ALL_CHECKS))


def _resolution(a, b, mappings, supplier_id, mandate_id):
    """How two issuer-scoped references stand to each other:
    "equal" (identical, or joined by a valid bank-signed mapping),
    "different" (same issuer, different value — a plain mismatch),
    "unresolved" (different issuers and no mapping joins them)."""
    if a == b:
        return "equal"
    for m in mappings:
        p = m["payload"]
        if p.get("supplier_id") != supplier_id:
            continue
        if p.get("mandate_id") != mandate_id:
            continue
        if (p.get("from_ref") == a and p.get("to_ref") == b) or \
                (p.get("from_ref") == b and p.get("to_ref") == a):
            return "equal"
    if isinstance(a, dict) and isinstance(b, dict) \
            and a.get("issuer") != b.get("issuer"):
        return "unresolved"
    return "different"


def verify(bundle: dict, config: dict) -> dict:
    meta = {"case": bundle.get("case"), "history": bundle.get("history"),
            "arrangement": bundle.get("arrangement")}

    # Configuration completeness: fail closed before examining records.
    keys = config.get("keys")
    role_map = config.get("role_map")
    if not isinstance(keys, dict) or not keys or not config.get("rules") \
            or not isinstance(role_map, dict) or not role_map:
        return _all_not(meta, "configuration_incomplete")

    records = bundle.get("records", [])

    # Check 1: every signature verifies under a key in the configuration,
    # for the signer the envelope claims.
    for env in records:
        entry = keys.get(env.get("signer"))
        if entry is None:
            return _all_not(meta, "signer_key_absent_from_configuration")
        if not verify_payload(entry["public_key"], env.get("payload", {}),
                              env.get("signature", "")):
            return _all_not(meta, "signature_does_not_verify")

    # Record classification (v3): the signed payload names its type.
    # A record is rejected if its envelope type differs from its signed
    # type, or if its signer is not the one role the configuration
    # allows for that type. Rejected records are excluded from use;
    # findings that depend on them fall with the rejection reason.
    valid, rejected = [], {}
    for idx, env in enumerate(records):
        payload = env.get("payload", {})
        ptype = payload.get("record_type")
        if ptype is None or env.get("record_type") != ptype:
            rejected[idx] = TYPE_REASON
        elif role_map.get(ptype) != env.get("signer"):
            rejected[idx] = ROLE_REASON
        else:
            valid.append(env)
    any_rejected = bool(rejected)

    def supplied(record_type):
        """(first envelope of this signed type, its rejection reason)."""
        for idx, env in enumerate(records):
            if env.get("payload", {}).get("record_type") == record_type:
                return env, rejected.get(idx)
        return None, None

    def valid_of(record_type):
        return [e for e in valid
                if e["payload"].get("record_type") == record_type]

    mandate, m_rej = supplied("mandate")
    closed, c_rej = supplied("closed_payment_mandate")
    if mandate is None or closed is None:
        return _all_not(meta, "required_record_absent")
    if m_rej is not None:
        return _all_not(meta, m_rej)
    if c_rej is not None:
        return _all_not(meta, c_rej)
    if len(valid_of("closed_payment_mandate")) > 1:
        # v0.5.0: exactly one closed mandate is expected for an
        # execution; more than one is ambiguous, as a missing one
        # is fatal.
        return _all_not(meta, AMBIG)
    mandate = valid_of("mandate")[0]
    closed = valid_of("closed_payment_mandate")[0]

    m = mandate["payload"]
    c = closed["payload"]
    mandate_id = m["mandate_id"]
    execution_id = c["execution_id"]
    supplier_id = c.get("payee", {}).get("id")

    # Linkage (check 2): C must reference M — a global failure.
    if c.get("mandate_id") != mandate_id:
        return _all_not(meta, "closed_mandate_mandate_mismatch")

    bank, bank_rej = supplied("bank_record")
    bank_valid = valid_of("bank_record")
    # v0.5.0: more than one valid record of a type that is unique
    # per execution is ambiguous; no record is chosen by position.
    bank_ambig = len(bank_valid) > 1
    bank = bank_valid[0] if bank_valid and not bank_ambig else None
    bank_mismatch = False
    if bank is not None and \
            bank["payload"].get("execution_id") != execution_id:
        bank_mismatch = True

    approvals = valid_of("destination_approval")
    _, d_rej = supplied("destination_approval")
    d_supplier_mismatch = any(
        a["payload"].get("supplier_id") != supplier_id
        for a in approvals)
    d_mandate_mismatch = any(
        a["payload"].get("mandate_id") != mandate_id for a in approvals)
    _revisions = [a["payload"].get("revision") for a in approvals]
    dup_revision = len(set(_revisions)) != len(_revisions)

    receipt, r_rej = supplied("receipt")
    receipt_valid = valid_of("receipt")
    receipt_ambig = len(receipt_valid) > 1
    receipt = receipt_valid[0] if receipt_valid \
        and not receipt_ambig else None
    r_ref_mismatch = r_exec_mismatch = False
    if receipt is not None:
        expected_ref = hashlib.sha256(
            canonical_json(closed)).hexdigest()
        r_ref_mismatch = receipt["payload"].get(
            "closed_mandate_ref") != expected_ref
        r_exec_mismatch = receipt["payload"].get(
            "execution_id") != execution_id

    check_resp, v_rej = supplied("payee_check_response")
    check_valid = valid_of("payee_check_response")
    check_ambig = len(check_valid) > 1
    check_resp = check_valid[0] if check_valid \
        and not check_ambig else None
    ack_ambig = len(valid_of("approval_acknowledgment")) > 1

    ack_idx = next(
        (i for i, e in enumerate(records)
         if e.get("record_type") == "approval_acknowledgment"
         or e.get("payload", {}).get("record_type")
         == "approval_acknowledgment"), None)
    ack_env = records[ack_idx] if ack_idx is not None else None
    ack_rej = rejected.get(ack_idx) if ack_idx is not None else None
    mappings = valid_of("account_reference_mapping")

    def eval_ack(accepted_dt):
        """Judge the bank's acknowledgment. Returns (state, reason,
        effective approval payload). state: ok | absent | rejected |
        invalid. The effective revision is derived from the
        acknowledgment's authenticated history: among the revisions
        on file at acceptance, the one with the latest effective time
        not after acceptance. A revision effective after acceptance
        never governs. Times are compared as instants (v0.5.0)."""
        if ack_env is None:
            return "absent", "approval_not_shown_current", None
        if ack_rej is not None:
            return "rejected", ack_rej, None
        if ack_ambig:
            return "invalid", AMBIG, None
        p = ack_env["payload"]
        if p.get("supplier_id") != supplier_id:
            return "invalid", "ack_supplier_mismatch", None
        if p.get("mandate_id") != mandate_id:
            return "invalid", "ack_mandate_mismatch", None
        if p.get("execution_id") != execution_id:
            return "invalid", "ack_execution_mismatch", None
        as_of_dt = _instant(p.get("as_of"))
        if as_of_dt is None:
            return "invalid", _malformed("as_of"), None
        if as_of_dt != accepted_dt:
            return "invalid", "ack_time_mismatch", None
        entries = p.get("revisions_on_file")
        if not isinstance(entries, list) or not entries:
            return "invalid", "approval_not_shown_current", None
        by_rev = {a["payload"].get("revision"): a["payload"]
                  for a in approvals}
        matched = []
        for e in entries:
            pl = by_rev.get(e.get("revision"))
            if pl is None:
                return "invalid", "ack_history_inconsistent", None
            digest = hashlib.sha256(canonical_json(pl)).hexdigest()
            if e.get("digest") != digest:
                return "invalid", "ack_history_inconsistent", None
            entry_dt = _instant(e.get("effective_from"))
            approval_dt = _instant(pl.get("effective_from"))
            if entry_dt is None or approval_dt is None:
                return "invalid", _malformed("effective_from"), None
            if entry_dt != approval_dt:
                return "invalid", "ack_history_inconsistent", None
            matched.append(pl)
        # Governing-revision rule (v0.4.0): revisions are ordered
        # by number and their effective times must not decrease as
        # the number rises; a history that breaks this is
        # inconsistent. The governing revision is the
        # highest-numbered one effective at or before acceptance.
        by_number = sorted(matched, key=lambda pl: pl.get("revision", 0))
        for prev, nxt in zip(by_number, by_number[1:]):
            if _instant(nxt.get("effective_from")) < _instant(
                    prev.get("effective_from")):
                return "invalid", "revision_history_out_of_order", \
                    None
        effective = [pl for pl in by_number
                     if _instant(pl.get("effective_from"))
                     <= accepted_dt]
        if not effective:
            return "invalid", "no_revision_effective_at_acceptance", \
                None
        used = max(effective, key=lambda pl: pl.get("revision", 0))
        return "ok", None, used

    # Check 2 (linkage among supplied records). Rejected records are
    # judged by check 6, not here; their payloads still count for
    # linkage where a payload is present.
    linkage_ok = True
    for env in records:
        p = env.get("payload", {})
        if "mandate_id" in p and p.get("record_type") != "mandate" \
                and p["mandate_id"] != mandate_id:
            linkage_ok = False
    # Every supplied bank record must name this execution (v0.5.0:
    # not only the first — record order never changes a finding).
    for env in records:
        p = env.get("payload", {})
        if p.get("record_type") == "bank_record" and \
                p.get("execution_id") != execution_id:
            linkage_ok = False
    if d_supplier_mismatch or d_mandate_mismatch:
        linkage_ok = False
    if r_ref_mismatch or r_exec_mismatch:
        linkage_ok = False
    # Amount linkage (v0.4.0): the bank record must carry the closed
    # mandate's amount and currency.
    amount_mismatch = False
    if bank is not None and not bank_mismatch:
        bp = bank["payload"]
        if bp.get("amount") != c.get("amount") \
                or bp.get("currency") != c.get("currency"):
            amount_mismatch = True
    if amount_mismatch:
        linkage_ok = False

    not_passed = set()
    if not linkage_ok:
        not_passed.add(2)
    if any_rejected:
        not_passed.add(6)

    # Finding 1: payee in C against M's disclosed payees.
    disclosed = m.get("disclosed_payees")
    if not disclosed:
        f1 = _base(NOT, None, "none", "payee_disclosure_withheld")
    else:
        payee = c.get("payee", {})
        matched = any(
            payee.get("id") == d.get("id")
            and payee.get("name") == d.get("name")
            and payee.get("website") == d.get("website")
            for d in disclosed)
        if matched:
            f1 = _base(EST, "payer", "payer_signed",
                       "payee_matches_disclosed_constraint")
        else:
            f1 = _base(CON, "payer", "payer_signed",
                       "payee_not_in_disclosed_constraint")

    # Finding 2: the destination the bank attested for this execution.
    bank_path = bank is not None and not bank_mismatch
    if bank_ambig:
        f2 = _f2(NOT, None, "none", AMBIG, None)
        not_passed.add(3)
    elif bank_rej is not None:
        f2 = _f2(NOT, None, "none", bank_rej, None)
        not_passed.add(3)
    elif bank is None:
        f2 = _f2(NOT, None, "none", "bank_record_absent", None)
        not_passed.add(3)
    elif bank_mismatch:
        f2 = _f2(NOT, None, "none", "bank_record_execution_mismatch",
                 None)
        not_passed.add(3)
    elif amount_mismatch:
        f2 = _f2(NOT, None, "none", "bank_amount_mismatch", None)
        not_passed.add(3)
    else:
        f2 = _f2(EST, "bank", "bank_attested",
                 "bank_attested_destination_for_execution",
                 bank["payload"].get("destination_account_ref"))

    # Finding 3: attested destination against the approval in force at
    # the bank-attested acceptance time, shown current by the bank's
    # acknowledgment.
    f3 = None
    if bank_ambig:
        f3 = _f3(NOT, None, "none", AMBIG, None, None, None, None,
                 None)
        not_passed.add(4)
    elif bank_rej is not None:
        f3 = _f3(NOT, None, "none", bank_rej, None, None, None, None,
                 None)
        not_passed.add(4)
    elif bank is None:
        f3 = _f3(NOT, None, "none", "bank_record_absent", None, None,
                 None, None, None)
        not_passed.add(4)
    elif bank_mismatch:
        f3 = _f3(NOT, None, "none", "bank_record_execution_mismatch",
                 None, None, None, None, None)
        not_passed.add(4)
    elif amount_mismatch:
        f3 = _f3(NOT, None, "none", "bank_amount_mismatch",
                 None, None, None, None, None)
        not_passed.add(4)
    else:
        accepted_dt = _instant(bank["payload"].get("accepted_at"))
        booked_dt = _instant(bank["payload"].get("booked_at"))
        if accepted_dt is None:
            f3 = _f3(NOT, None, "none", _malformed("accepted_at"),
                     None, None, "accepted_at", None, None)
            not_passed.add(4)
        elif not approvals:
            reason = d_rej if d_rej is not None \
                else "destination_approval_absent"
            f3 = _f3(NOT, None, "none", reason, None, None,
                     "accepted_at", None, None)
            not_passed.add(4)
        elif d_supplier_mismatch:
            f3 = _f3(NOT, None, "none", "approval_supplier_mismatch",
                     None, None, "accepted_at", None, None)
            not_passed.add(4)
        elif d_mandate_mismatch:
            f3 = _f3(NOT, None, "none", "approval_mandate_mismatch",
                     None, None, "accepted_at", None, None)
            not_passed.add(4)
        elif dup_revision:
            f3 = _f3(NOT, None, "none", AMBIG, None, None,
                     "accepted_at", None, None)
            not_passed.add(4)
        else:
            state, reason, used = eval_ack(accepted_dt)
            if state != "ok":
                f3 = _f3(NOT, None, "none", reason, None, None,
                         "accepted_at", None, None)
            elif booked_dt is None:
                f3 = _f3(NOT, None, "none", _malformed("booked_at"),
                         None, None, "accepted_at", None, None)
                not_passed.add(4)
            elif any(_instant(a["payload"].get("effective_from"))
                     is None for a in approvals):
                f3 = _f3(NOT, None, "none",
                         _malformed("effective_from"), None, None,
                         "accepted_at", None, None)
                not_passed.add(4)
            else:
                dest = bank["payload"].get("destination_account_ref")
                if _resolution(dest, used.get("account_ref"),
                               mappings, supplier_id,
                               mandate_id) == "unresolved":
                    f3 = _f3(NOT, None, "none",
                             "destination_reference_unresolved",
                             None, None, "accepted_at", None, None)
                    not_passed.add(4)
                else:
                    # Counterfactual at booking (never the verdict):
                    # a different supplied revision in force at
                    # booked_at than the effective one at acceptance.
                    counterfactual = None
                    in_force_booked = [
                        a["payload"] for a in approvals
                        if _instant(a["payload"].get("effective_from"))
                        <= booked_dt]
                    if in_force_booked:
                        current_booked = max(
                            in_force_booked,
                            key=lambda p: p.get("revision", 0))
                        if current_booked.get("revision") != \
                                used.get("revision"):
                            cf_status = _resolution(
                                dest,
                                current_booked.get("account_ref"),
                                mappings, supplier_id, mandate_id)
                            counterfactual = {
                                "verdict": EST if cf_status == "equal"
                                else CON,
                                "label": "not_the_verdict",
                                "approval_revision":
                                    current_booked.get("revision")}
                    if _resolution(dest, used.get("account_ref"),
                                   mappings, supplier_id,
                                   mandate_id) == "equal":
                        f3 = _f3(
                            EST, "bank_and_payer",
                            "bank_attested_and_payer_signed",
                            "destination_matches_approval_in_force",
                            used.get("account_ref"),
                            used.get("revision"), "accepted_at",
                            "bank_acknowledged_history",
                            counterfactual)
                    else:
                        f3 = _f3(
                            CON, "bank_and_payer",
                            "bank_attested_and_payer_signed",
                            "destination_differs_from_approval"
                            "_in_force",
                            used.get("account_ref"),
                            used.get("revision"), "accepted_at",
                            "bank_acknowledged_history",
                            counterfactual)

    # Check 7 (v3 scope): a valid acknowledgment for this supplier
    # and mandate, or no bank record supplied at all. The execution,
    # time and history conditions are finding-3 conditions (eval_ack),
    # not part of this check.
    raw_bank_any, _ = supplied("bank_record")
    ack_for_case = (
        ack_env is not None and ack_rej is None
        and ack_env["payload"].get("supplier_id") == supplier_id
        and ack_env["payload"].get("mandate_id") == mandate_id)
    if raw_bank_any is not None and not ack_for_case:
        not_passed.add(7)

    # Finding 4: the payee check, as its own finding.
    if v_rej is not None:
        f4 = _f4(NOT, None, "none", v_rej, None, None)
        not_passed.add(5)
    elif check_ambig:
        f4 = _f4(NOT, None, "none", AMBIG, None, None)
        not_passed.add(5)
    elif check_resp is None:
        f4 = _f4(NOT, None, "none", "payee_check_absent", None, None)
        not_passed.add(5)
    else:
        v = check_resp["payload"]
        f4 = _f4(EST, "bank", "bank_attested", "payee_check_recorded",
                 v.get("fixture_metadata", {}).get("account_ref"),
                 v.get("result"))

    # Finding 5: the processor's own statement. It never changes
    # findings 2 or 3.
    if r_rej is not None:
        proc_f = _proc(NOT, None, "none", r_rej, None, None, None)
    elif receipt_ambig:
        proc_f = _proc(NOT, None, "none", AMBIG, None, None, None)
    elif receipt is None:
        proc_f = _proc(NOT, None, "none", "receipt_absent", None, None,
                       None)
    elif r_ref_mismatch:
        proc_f = _proc(NOT, None, "none",
                       "receipt_closed_mandate_ref_mismatch",
                       None, None, None)
    elif r_exec_mismatch:
        proc_f = _proc(NOT, None, "none", "receipt_execution_mismatch",
                       None, None, None)
    else:
        stated = receipt["payload"].get("destination_account_ref")
        if stated is None:
            proc_f = _proc(NOT, None, "none",
                           "receipt_states_no_destination",
                           None, None, None)
        elif not approvals:
            reason = d_rej if d_rej is not None \
                else "destination_approval_absent"
            proc_f = _proc(NOT, None, "none", reason, stated, None,
                           None)
        elif dup_revision:
            proc_f = _proc(NOT, None, "none", AMBIG, stated, None,
                           None)
        else:
            processed_dt = _instant(
                receipt["payload"].get("processed_at"))
            if processed_dt is None:
                proc_f = _proc(NOT, None, "none",
                               _malformed("processed_at"), stated,
                               None, None)
            elif any(_instant(a["payload"].get("effective_from"))
                     is None for a in approvals):
                proc_f = _proc(NOT, None, "none",
                               _malformed("effective_from"), stated,
                               None, None)
            else:
                in_force = [a["payload"] for a in approvals
                            if _instant(a["payload"].get(
                                "effective_from")) <= processed_dt]
                if not in_force:
                    proc_f = _proc(NOT, None, "none",
                                   "no_approval_in_force", stated,
                                   None, None)
                else:
                    current = max(in_force,
                                  key=lambda p: p.get("revision", 0))
                    status = _resolution(
                        stated, current.get("account_ref"),
                        mappings, supplier_id, mandate_id)
                    if status == "unresolved":
                        proc_f = _proc(
                            NOT, None, "none",
                            "destination_reference_unresolved",
                            stated, None, None)
                    elif status == "equal":
                        proc_f = _proc(
                            "asserted_match", "processor", "asserted",
                            "processor_statement_matches_approval"
                            "_in_force",
                            stated, current.get("account_ref"),
                            current.get("revision"))
                    else:
                        proc_f = _proc(
                            "asserted_mismatch", "processor",
                            "asserted",
                            "processor_statement_differs_from_approval"
                            "_in_force",
                            stated, current.get("account_ref"),
                            current.get("revision"))
    if proc_f["verdict"] not in ("asserted_match", "asserted_mismatch"):
        not_passed.add(8)

    return _output(meta, f1, f2, f3, f4, proc_f, sorted(not_passed))


def verify_files(bundle_path, config_path) -> dict:
    bundle = json.loads(Path(bundle_path).read_text())
    config = json.loads(Path(config_path).read_text())
    return verify(bundle, config)


def canonical_output_bytes(output: dict) -> bytes:
    return canonical_json(output)


if __name__ == "__main__":
    print(json.dumps(verify_files(sys.argv[1], sys.argv[2]),
                     indent=2, sort_keys=True))
