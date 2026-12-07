# Necessity suite for destination-binding-verifier — builds the five
# field pairs (a)-(e) and the three determinacy cases (D1-D3) defined
# in EXPECTATIONS.md, runs the unmodified v0.5.1 verifier on every
# bundle and every projected bundle, and compares the outcome with
# expectations.json (written before this code).
#
# One command:  python3 necessity/run_necessity.py
# (needs a Python with cryptography >= 43, as the fixture does.)
# Exit code 0 only if every expectation holds. Writes
# necessity/bundles/*.json, necessity/results.json and
# necessity/RESULTS.md. Bundles are built with the fixture builder's
# own constructors and simulated keys; rebuilds are byte-identical.

from __future__ import annotations

import copy
import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
NEC = ROOT / "necessity"
BUNDLES = NEC / "bundles"
sys.path.insert(0, str(ROOT / "verifier"))
sys.path.insert(0, str(ROOT / "tools"))

import build_fixture as bf  # noqa: E402
from sim_signing import envelope  # noqa: E402
from verifier import verify_files  # noqa: E402

CONFIG = ROOT / "generated" / "config" / "verifier_config.json"
EXPECT = json.loads((NEC / "expectations.json").read_text())
FINDING = EXPECT["finding"]

AUTH, NEW, SUB = bf.AUTH, bf.NEW, bf.SUB
EFF1 = "2026-11-01T09:05:00Z"
ACCEPTED = bf.ACCEPTED_AT  # 2026-11-20T10:02:00Z


def write_json(path: Path, obj) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(json.dumps(obj, indent=2, sort_keys=True).encode()
                     + b"\n")


def bank_record_at(destination, accepted_at):
    payload = bf.bank_payload(destination)
    payload["accepted_at"] = accepted_at
    return envelope("bank_record", "bank", payload, bf.KEYS["bank"])


def base_records():
    m = bf.mandate()
    c = bf.closed_mandate()
    return [m, c, bf.receipt(c)]


def make_bundle(case, records):
    return bf.bundle(case, "B_and_D", base_records() + records)


# ---------------------------------------------------------------- pairs

def build_pairs():
    pairs = {}
    d1 = bf.approval(AUTH, 1, EFF1)

    # (a) effective time of revision 2
    d2a_w1 = bf.approval(NEW, 2, "2026-11-15T00:00:00Z")
    d2a_w2 = bf.approval(NEW, 2, "2026-11-25T00:00:00Z")
    pairs["a_effective_time"] = (
        make_bundle("necessity_a", [bf.bank_record(NEW), d1, d2a_w1,
                                    bf.approval_ack([d1, d2a_w1])]),
        make_bundle("necessity_a", [bf.bank_record(NEW), d1, d2a_w2,
                                    bf.approval_ack([d1, d2a_w2])]))

    # (b) what the bank held at acceptance
    d2b = bf.approval(NEW, 2, "2026-11-15T00:00:00Z")
    pairs["b_bank_held"] = (
        make_bundle("necessity_b", [bf.bank_record(NEW), d1, d2b,
                                    bf.approval_ack([d1, d2b])]),
        make_bundle("necessity_b", [bf.bank_record(NEW), d1, d2b,
                                    bf.approval_ack([d1])]))

    # (c) the bank's acceptance time (ack as_of restates it)
    d2c = bf.approval(NEW, 2, "2026-11-20T10:03:00Z")
    pairs["c_acceptance_time"] = (
        make_bundle("necessity_c", [
            bank_record_at(NEW, "2026-11-20T10:02:00Z"), d1, d2c,
            bf.approval_ack([d1, d2c], as_of="2026-11-20T10:02:00Z")]),
        make_bundle("necessity_c", [
            bank_record_at(NEW, "2026-11-20T10:04:00Z"), d1, d2c,
            bf.approval_ack([d1, d2c], as_of="2026-11-20T10:04:00Z")]))

    # (d) the booked destination (the existing central pair, same form)
    pairs["d_booked_destination"] = (
        make_bundle("necessity_d", [bf.bank_record(AUTH), d1,
                                    bf.approval_ack([d1])]),
        make_bundle("necessity_d", [bf.bank_record(SUB), d1,
                                    bf.approval_ack([d1])]))

    # (e) the approved destination in the payer's approval
    d1_new = bf.approval(NEW, 1, EFF1)
    pairs["e_approved_destination"] = (
        make_bundle("necessity_e", [bf.bank_record(NEW), d1_new,
                                    bf.approval_ack([d1_new])]),
        make_bundle("necessity_e", [bf.bank_record(NEW), d1,
                                    bf.approval_ack([d1])]))
    return pairs


# ------------------------------------------------------------ projections

def _records(bundle, rtype):
    return [r for r in bundle["records"] if r.get("record_type") == rtype]


def project_a(bundle):
    b = copy.deepcopy(bundle)
    for env in _records(b, "destination_approval"):
        env["payload"].pop("effective_from", None)
        env.pop("signature", None)
    for env in _records(b, "approval_acknowledgment"):
        for entry in env["payload"].get("revisions_on_file", []):
            entry.pop("effective_from", None)
            entry.pop("digest", None)
        env.pop("signature", None)
    return b


def project_b(bundle):
    b = copy.deepcopy(bundle)
    for env in _records(b, "approval_acknowledgment"):
        env["payload"].pop("revisions_on_file", None)
        env.pop("signature", None)
    return b


def project_c(bundle):
    b = copy.deepcopy(bundle)
    for env in _records(b, "bank_record"):
        env["payload"].pop("accepted_at", None)
        env.pop("signature", None)
    for env in _records(b, "approval_acknowledgment"):
        env["payload"].pop("as_of", None)
        env.pop("signature", None)
    return b


def project_d(bundle):
    b = copy.deepcopy(bundle)
    for env in _records(b, "bank_record"):
        env["payload"].pop("destination_account_ref", None)
        env.pop("signature", None)
    return b


def project_e(bundle):
    b = copy.deepcopy(bundle)
    for env in _records(b, "destination_approval"):
        env["payload"].pop("account_ref", None)
        env.pop("signature", None)
    for env in _records(b, "approval_acknowledgment"):
        for entry in env["payload"].get("revisions_on_file", []):
            entry.pop("digest", None)
        env.pop("signature", None)
    return b


PROJECTORS = {"a_effective_time": project_a, "b_bank_held": project_b,
              "c_acceptance_time": project_c,
              "d_booked_destination": project_d,
              "e_approved_destination": project_e}

PROJECTION_TEXT = {
    "a_effective_time":
        "effective_from removed from the approval payloads and the "
        "acknowledgment entries; acknowledgment digests removed "
        "(digests of approval payloads, which contained the field); "
        "approval and acknowledgment signatures removed (computed "
        "over content containing the field).",
    "b_bank_held":
        "revisions_on_file removed from the acknowledgment payload; "
        "the acknowledgment signature removed (computed over it). "
        "The payer's approvals stay: they are not the field under "
        "test.",
    "c_acceptance_time":
        "accepted_at removed from the bank record and as_of (the "
        "same fact restated) from the acknowledgment; both envelopes' "
        "signatures removed.",
    "d_booked_destination":
        "destination_account_ref removed from the bank record; the "
        "bank record's signature removed.",
    "e_approved_destination":
        "account_ref removed from the approval payload; the "
        "acknowledgment digest of that approval removed (a digest of "
        "its payload); approval and acknowledgment signatures "
        "removed.",
}


# ------------------------------------------------------------- utilities

def diff_paths(x, y, prefix=""):
    out = []
    if isinstance(x, dict) and isinstance(y, dict):
        for k in sorted(set(x) | set(y)):
            out += diff_paths(x.get(k), y.get(k), f"{prefix}{k}.")
    elif isinstance(x, list) and isinstance(y, list):
        if len(x) != len(y):
            out.append(f"{prefix[:-1]} (list length {len(x)} vs {len(y)})")
        for i, (a, b) in enumerate(zip(x, y)):
            out += diff_paths(a, b, f"{prefix}{i}.")
    elif x != y:
        out.append(prefix[:-1])
    return out


def verdict_of(bundle_path):
    output = verify_files(bundle_path, CONFIG)
    return output["findings"][FINDING]["verdict"]


def governing_verdict(bundle, at_time, tie="highest"):
    """The suite's restatement of the governing-revision rule over the
    bank-acknowledged history, with one stated change (the reference
    time, or the tie-break). Used only for the determinacy cases'
    alternative rules; labelled as such wherever reported."""
    from verifier import _instant  # the verifier's own instant parser
    bank = _records(bundle, "bank_record")[0]["payload"]
    booked = bank["destination_account_ref"]
    approvals = {}
    for env in _records(bundle, "destination_approval"):
        p = env["payload"]
        digest = hashlib.sha256(
            json.dumps(p, sort_keys=True, separators=(",", ":"),
                       ensure_ascii=False).encode()).hexdigest()
        approvals[digest] = p
    ack = _records(bundle, "approval_acknowledgment")[0]["payload"]
    eligible = []
    for entry in ack["revisions_on_file"]:
        eff = entry.get("effective_from")
        if eff is not None and _instant(eff) <= _instant(at_time):
            eligible.append(entry)
    if not eligible:
        return "not_established"
    pick = (max if tie == "highest" else min)(
        eligible, key=lambda e: e["revision"])
    account = approvals[pick["digest"]]["account_ref"]
    return "established" if account == booked else "contradicted"


# ------------------------------------------------------------------ main

def main():
    pairs = build_pairs()
    results = {"suite": EXPECT["suite"], "version": EXPECT["version"],
               "base_version": EXPECT["base_version"], "pairs": {},
               "determinacy": {}}
    all_ok = True

    for key, (w1, w2) in pairs.items():
        exp = EXPECT["pairs"][key]
        p1, p2 = BUNDLES / f"{key}_w1.json", BUNDLES / f"{key}_w2.json"
        write_json(p1, w1)
        write_json(p2, w2)
        v1, v2 = verdict_of(p1), verdict_of(p2)
        proj = PROJECTORS[key]
        pp1, pp2 = BUNDLES / f"{key}_projected_w1.json", \
            BUNDLES / f"{key}_projected_w2.json"
        write_json(pp1, proj(w1))
        write_json(pp2, proj(w2))
        identical = pp1.read_bytes() == pp2.read_bytes()
        pv = verdict_of(pp1)
        pv2 = verdict_of(pp2)
        ok = (v1 == exp["w1_verdict"] and v2 == exp["w2_verdict"]
              and identical == exp["projected_identical"]
              and pv == exp["projection_verdict"] and pv2 == pv)
        all_ok &= ok
        results["pairs"][key] = {
            "field": exp["field"],
            "w1_verdict": v1, "w2_verdict": v2,
            "verdicts_differ": v1 != v2,
            "differing_paths_w1_vs_w2": diff_paths(w1, w2),
            "projection": PROJECTION_TEXT[key],
            "projected_identical": identical,
            "projected_sha256": hashlib.sha256(
                pp1.read_bytes()).hexdigest(),
            "projection_verdict": pv,
            "projection_verdict_from_w2": pv2,
            "necessary_as_defined": bool(
                v1 != v2 and identical and pv == "not_established"),
            "matches_expectations": ok}

    # ------------------------------------------------ determinacy cases
    det = EXPECT["determinacy"]
    d1 = bf.approval(AUTH, 1, EFF1)
    bank_new = bf.bank_record(NEW)

    # D1: revision 2 effective between acceptance and booking.
    d2_d1 = bf.approval(NEW, 2, "2026-11-20T10:03:00Z")
    b_d1 = make_bundle("determinacy_d1", [
        bank_new, d1, d2_d1, bf.approval_ack([d1, d2_d1])])
    p = BUNDLES / "determinacy_d1_reference_event.json"
    write_json(p, b_d1)
    v_acc = verdict_of(p)
    v_book = governing_verdict(b_d1, bf.BOOKED_AT)
    exp = det["d1_reference_event"]
    ok = v_acc == exp["verifier_verdict"] and v_book == exp[
        "alternative_verdict"] and v_acc != v_book
    all_ok &= ok
    results["determinacy"]["d1_reference_event"] = {
        "rule_verifier": "ACCEPTANCE (judge at accepted_at)",
        "verifier_verdict": v_acc,
        "rule_alternative": "BOOKING (judge at booked_at)",
        "alternative_verdict": v_book, "matches_expectations": ok}

    # D2: equal effective times.
    d1_tie = bf.approval(AUTH, 1, "2026-11-15T00:00:00Z")
    d2_tie = bf.approval(NEW, 2, "2026-11-15T00:00:00Z")
    b_d2 = make_bundle("determinacy_d2", [
        bank_new, d1_tie, d2_tie, bf.approval_ack([d1_tie, d2_tie])])
    p = BUNDLES / "determinacy_d2_equal_effective_times.json"
    write_json(p, b_d2)
    v_high = verdict_of(p)
    v_low = governing_verdict(b_d2, ACCEPTED, tie="lowest")
    exp = det["d2_equal_effective_times"]
    ok = v_high == exp["verifier_verdict"] and v_low == exp[
        "alternative_verdict"] and v_high != v_low
    all_ok &= ok
    results["determinacy"]["d2_equal_effective_times"] = {
        "rule_verifier": "HIGHEST-REVISION governs a tie",
        "verifier_verdict": v_high,
        "rule_alternative": "LOWEST-REVISION governs a tie",
        "alternative_verdict": v_low, "matches_expectations": ok}

    # D3: record order — two records both claiming revision 2.
    d2_new = bf.approval(NEW, 2, "2026-11-15T00:00:00Z")
    d2_auth = bf.approval(AUTH, 2, "2026-11-15T00:00:00Z")
    ack_d3 = bf.approval_ack([d1, d2_new])
    b_d3a = make_bundle("determinacy_d3", [bank_new, d1, d2_new,
                                           d2_auth, ack_d3])
    b_d3b = make_bundle("determinacy_d3", [bank_new, d1, d2_auth,
                                           d2_new, ack_d3])
    pa = BUNDLES / "determinacy_d3_order_new_first.json"
    pb = BUNDLES / "determinacy_d3_order_auth_first.json"
    write_json(pa, b_d3a)
    write_json(pb, b_d3b)
    v_a, v_b = verdict_of(pa), verdict_of(pb)
    exp = det["d3_record_order"]
    ok = (v_a == exp["verifier_verdict_both_orders"]
          and v_b == exp["verifier_verdict_both_orders"])
    all_ok &= ok
    results["determinacy"]["d3_record_order"] = {
        "rule_first_record": "the first revision-2 record governs: "
                             "established when NEW is first, "
                             "contradicted when AUTH is first",
        "rule_last_record": "the last revision-2 record governs: the "
                            "reverse in each order",
        "verifier_rule": "DUPLICATES-AMBIGUOUS",
        "verifier_verdict_new_first": v_a,
        "verifier_verdict_auth_first": v_b,
        "matches_expectations": ok}

    write_json(NEC / "results.json", results)

    lines = ["# Necessity suite — results", "",
             "Built on destination-binding-verifier v0.5.1, verifier "
             "unmodified. Expectations were written before the code "
             "(EXPECTATIONS.md, expectations.json). Verdicts are the "
             "destination-match finding "
             "(`destination_matched_approval_in_force`).", "",
             "| Field | W1 verdict | W2 verdict | Projected bundles "
             "identical | Verdict on the projection | Necessary as "
             "defined |",
             "|---|---|---|---|---|---|"]
    labels = {"a_effective_time": "(a) effective time of a revision",
              "b_bank_held": "(b) what the bank held at acceptance",
              "c_acceptance_time": "(c) the bank's acceptance time",
              "d_booked_destination": "(d) the booked destination",
              "e_approved_destination": "(e) the approved destination "
                                        "in the approval"}
    for key in pairs:
        r = results["pairs"][key]
        lines.append(
            f"| {labels[key]} | {r['w1_verdict']} | {r['w2_verdict']} "
            f"| {'yes' if r['projected_identical'] else 'NO'} "
            f"| {r['projection_verdict']} "
            f"| {'yes' if r['necessary_as_defined'] else 'NO'} |")
    lines += ["",
              "Determinacy cases (a rule is needed, not a field):", "",
              "| Case | Rule 1 | Verdict | Rule 2 | Verdict |",
              "|---|---|---|---|---|"]
    d = results["determinacy"]
    lines.append(f"| D1 reference event | acceptance time "
                 f"| {d['d1_reference_event']['verifier_verdict']} "
                 f"| booking time "
                 f"| {d['d1_reference_event']['alternative_verdict']} |")
    lines.append(f"| D2 equal effective times | highest revision "
                 f"| {d['d2_equal_effective_times']['verifier_verdict']} "
                 f"| lowest revision "
                 f"| {d['d2_equal_effective_times']['alternative_verdict']} |")
    lines.append(f"| D3 record order | first / last record "
                 f"| established / contradicted (order-dependent) "
                 f"| verifier: duplicates ambiguous "
                 f"| {d['d3_record_order']['verifier_verdict_new_first']}"
                 f" in both orders |")
    lines += ["", f"all_match: {str(all_ok).lower()}", ""]
    (NEC / "RESULTS.md").write_text("\n".join(lines))

    print(json.dumps({"all_match": all_ok,
                      "pairs": {k: [v["w1_verdict"], v["w2_verdict"],
                                    v["projected_identical"],
                                    v["projection_verdict"]]
                                for k, v in results["pairs"].items()},
                      "determinacy": {
                          k: v.get("verifier_verdict",
                                   v.get("verifier_verdict_new_first"))
                          for k, v in
                          results["determinacy"].items()}},
                     indent=2))
    return 0 if all_ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
