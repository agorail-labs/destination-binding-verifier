# Runs every case against expectations.json (committed before the build)
# and writes generated/results.json and generated/RESULTS.md.
# Exit code 0 only if every run matches and every proof holds.

from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "verifier"))
from sim_signing import canonical_json  # noqa: E402
from verifier import canonical_output_bytes, verify_files  # noqa: E402

GEN = ROOT / "generated"
EXPECT = json.loads((ROOT / "expectations.json").read_text())


def compared_fields(output):
    return {
        "findings": output["findings"],
        "payee_check_seen_by_payer": output["payee_check_seen_by_payer"],
        "checks_not_passed": [c["check"] for c in output["checks"]
                              if c["status"] == "not_passed"],
    }


def diffs(expected, actual, prefix=""):
    out = []
    if isinstance(expected, dict) and isinstance(actual, dict):
        for k in sorted(set(expected) | set(actual)):
            out += diffs(expected.get(k), actual.get(k), f"{prefix}{k}.")
    elif expected != actual:
        out.append(f"{prefix[:-1]}: expected {expected!r}, got {actual!r}")
    return out


def bank_envelope(bundle_path):
    bundle = json.loads(Path(bundle_path).read_text())
    for env in bundle["records"]:
        if env.get("record_type") == "bank_record":
            return canonical_json(env)
    return None


def main():
    config = GEN / "config" / "verifier_config.json"
    config_missing = GEN / "config" / "verifier_config_missing_bank.json"
    results, outputs = {}, {}
    all_ok = True
    for run_id in sorted(EXPECT["runs"]):
        cfg = config_missing if run_id == "case_missing_keys" else config
        output = verify_files(GEN / "bundles" / f"{run_id}_bundle.json", cfg)
        outputs[run_id] = output
        actual = compared_fields(output)
        d = diffs(EXPECT["runs"][run_id], actual)
        results[run_id] = {"match": not d, "diffs": d, "actual": actual,
                           "output_sha256": hashlib.sha256(
                               canonical_output_bytes(output)).hexdigest()}
        all_ok &= not d

    proofs = {}
    for kind in ("bundle_byte_identical_pairs",
                 "output_byte_identical_pairs"):
        for a, b in EXPECT["proofs"][kind]:
            if kind.startswith("bundle"):
                ba = (GEN / "bundles" / f"{a}_bundle.json").read_bytes()
                bb = (GEN / "bundles" / f"{b}_bundle.json").read_bytes()
            else:
                ba = canonical_output_bytes(outputs[a])
                bb = canonical_output_bytes(outputs[b])
            proofs[f"{kind}: {a} == {b}"] = {
                "identical": ba == bb,
                "sha256": hashlib.sha256(ba).hexdigest()}
            all_ok &= ba == bb

    for hist, (only, both) in \
            EXPECT["proofs"]["bank_record_reused_across_arrangements"].items():
        ea = bank_envelope(GEN / "bundles" / f"{only}_bundle.json")
        eb = bank_envelope(GEN / "bundles" / f"{both}_bundle.json")
        proofs[f"bank record reused ({hist}): {only} == {both}"] = {
            "identical": ea == eb, "sha256": hashlib.sha256(ea).hexdigest()}
        all_ok &= ea == eb

    established = sorted(
        run_id for run_id, r in results.items()
        if r["actual"]["findings"]["destination_matched_approval_in_force"]
        ["verdict"] == "established")
    f3_ok = established == sorted(
        EXPECT["proofs"]["finding3_established_only_in"])
    proofs["finding 3 established only where B and D supplied and agree"] = {
        "established_in": established, "as_expected": f3_ok}
    all_ok &= f3_ok
    b_or_d_alone = ["central_B_H1", "central_B_H2",
                    "central_D_H1", "central_D_H2"]
    never_alone = all(
        results[r]["actual"]["findings"]
        ["destination_matched_approval_in_force"]["verdict"] != "established"
        for r in b_or_d_alone)
    proofs["finding 3 never established from B alone or D alone"] = {
        "holds": never_alone}
    all_ok &= never_alone

    # Central table, computed from the outputs above.
    central = []
    for arrangement, h1, h2 in [
            ("neither B nor D", "central_neither_H1", "central_neither_H2"),
            ("B only", "central_B_H1", "central_B_H2"),
            ("D only", "central_D_H1", "central_D_H2"),
            ("B and D", "central_BD_H1", "central_BD_H2")]:
        row = {"arrangement": arrangement,
               "records_identical_across_histories":
                   (GEN / "bundles" / f"{h1}_bundle.json").read_bytes()
                   == (GEN / "bundles" / f"{h2}_bundle.json").read_bytes()}
        for label, run_id in (("H1", h1), ("H2", h2)):
            f = outputs[run_id]["findings"]
            row[f"finding2_{label}"] = (
                f"{f['bank_attested_destination']['verdict']}"
                f" ({f['bank_attested_destination']['destination_account_ref']})")
            row[f"finding3_{label}"] = (
                f"{f['destination_matched_approval_in_force']['verdict']}")
            row[f"vouched_by_{label}"] = (
                f["destination_matched_approval_in_force"]["vouched_by"]
                or f["bank_attested_destination"]["vouched_by"])
        central.append(row)

    payload = {"_simulation": "SIMULATED — case run results, test fixture only.",
               "all_match": all_ok, "runs": results, "proofs": proofs,
               "central_table": central}
    (GEN / "results.json").write_bytes(
        json.dumps(payload, indent=2, sort_keys=True).encode() + b"\n")

    lines = ["# RESULTS — destination binding", "",
             "SIMULATED fixture. Expectations were committed before the "
             "build (commit 1).", "",
             f"**All runs match expectations: {all_ok}**", "",
             "## Central comparison", "",
             "M, C and R are present throughout. Generated by "
             "`tests/run_cases.py` from the bundles and verifier outputs "
             "— not written by hand.", "",
             "| Evidence arrangement | Records identical across "
             "histories | Finding 2 (H1) | Finding 3 (H1) | Finding 2 "
             "(H2) | Finding 3 (H2) | Who vouched |",
             "| --- | --- | --- | --- | --- | --- | --- |"]
    for row in central:
        lines.append(
            f"| {row['arrangement']} | "
            f"{row['records_identical_across_histories']} | "
            f"{row['finding2_H1']} | {row['finding3_H1']} | "
            f"{row['finding2_H2']} | {row['finding3_H2']} | "
            f"{row['vouched_by_H1'] or row['vouched_by_H2']} |")
    rec_names = {"mandate": "open mandate",
                 "closed_payment_mandate": "closed mandate",
                 "receipt": "receipt",
                 "bank_record": "bank record",
                 "payee_check_response": "payee-check response",
                 "approval_acknowledgment": "bank acknowledgment",
                 "account_reference_mapping":
                     "account reference mapping"}
    lines += ["", "## Every run against its expectation", ""]
    for run_id in sorted(results):
        r = results[run_id]
        f = r["actual"]["findings"]
        bundle = json.loads(
            (GEN / "bundles" / f"{run_id}_bundle.json").read_text())
        supplied = []
        for env in bundle["records"]:
            t = env.get("payload", {}).get("record_type")
            if t == "destination_approval":
                supplied.append(
                    f"payer approval rev "
                    f"{env['payload'].get('revision')}")
            elif t in rec_names:
                supplied.append(rec_names[t])
        lines.append(
            f"- `{run_id}` — simulated build — records supplied: "
            f"{', '.join(supplied)} — match: **{r['match']}** — "
            f"F1 payee constraint: "
            f"{f['payee_satisfies_disclosed_constraint']['verdict']} "
            f"({f['payee_satisfies_disclosed_constraint']['vouched_by']}); "
            f"F2 bank attested destination: "
            f"{f['bank_attested_destination']['verdict']} "
            f"({f['bank_attested_destination']['destination_account_ref']}); "
            f"F3 matched approval in force: "
            f"{f['destination_matched_approval_in_force']['verdict']} "
            f"(approval "
            f"{f['destination_matched_approval_in_force']['approval_account_ref']}"
            f" rev "
            f"{f['destination_matched_approval_in_force']['approval_revision']}); "
            f"F4 payee check: {f['payee_check_outcome']['verdict']} "
            f"({f['payee_check_outcome']['checked_account_ref']}, "
            f"{f['payee_check_outcome']['check_result']}); "
            f"F5 processor stated: "
            f"{f['processor_stated_destination']['verdict']} "
            f"({f['processor_stated_destination']['stated_account_ref']}); "
            f"checks not passed: {r['actual']['checks_not_passed']}; "
            f"output SHA-256: `{r['output_sha256']}`")
        for d in r["diffs"]:
            lines.append(f"  - DIFF: {d}")
    lines += ["", "## Proofs", ""]
    for name, proof in proofs.items():
        lines.append(f"- `{name}` — {proof}")
    (GEN / "RESULTS.md").write_text("\n".join(lines) + "\n")
    print("all_match:", all_ok)
    return 0 if all_ok else 1


if __name__ == "__main__":
    sys.exit(main())
