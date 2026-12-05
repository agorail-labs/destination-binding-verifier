# Unit tests: deterministic signing, fail-closed behaviour, and the
# finding-3 discipline asserted over the built bundles.

from __future__ import annotations

import copy
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "verifier"))
from sim_signing import keypair, sign_payload, verify_payload  # noqa: E402
from verifier import verify, verify_files  # noqa: E402

GEN = ROOT / "generated"
CONFIG = json.loads((GEN / "config" / "verifier_config.json").read_text())


def load(run_id):
    return json.loads(
        (GEN / "bundles" / f"{run_id}_bundle.json").read_text())


class SigningTests(unittest.TestCase):
    def test_deterministic_signing_is_repeatable(self):
        priv = keypair("simulated destination-binding payer key v1")
        payload = {"b": 2, "a": 1}
        self.assertEqual(sign_payload(priv, payload),
                         sign_payload(priv, payload))

    def test_same_seed_same_key(self):
        a = keypair("simulated destination-binding bank key v1")
        b = keypair("simulated destination-binding bank key v1")
        from sim_signing import public_json
        self.assertEqual(public_json(a), public_json(b))

    def test_tampered_payload_does_not_verify(self):
        priv = keypair("simulated destination-binding bank key v1")
        from sim_signing import public_json
        sig = sign_payload(priv, {"result": "match"})
        self.assertFalse(verify_payload(public_json(priv),
                                        {"result": "no_match"}, sig))


class FailClosedTests(unittest.TestCase):
    def test_empty_config_fails_closed(self):
        out = verify(load("central_BD_H1"), {})
        for f in out["findings"].values():
            self.assertEqual(f["verdict"], "not_established")

    def test_config_without_rules_fails_closed(self):
        cfg = {"keys": CONFIG["keys"]}
        out = verify(load("central_BD_H1"), cfg)
        for f in out["findings"].values():
            self.assertEqual(f["verdict"], "not_established")

    def test_tampered_record_fails_closed(self):
        bundle = copy.deepcopy(load("central_BD_H1"))
        for env in bundle["records"]:
            if env["record_type"] == "bank_record":
                env["payload"]["destination_account_ref"] = \
                    "ACCTREF-AUTH-4c91-tampered"
        out = verify(bundle, CONFIG)
        for f in out["findings"].values():
            self.assertEqual(f["verdict"], "not_established")
        self.assertEqual(
            out["findings"]["bank_attested_destination"]["reason_code"],
            "signature_does_not_verify")


class MappingResolutionTests(unittest.TestCase):
    def test_mapping_joins_different_issuers(self):
        # The issuer-mismatch bundle plus a valid bank-signed mapping
        # record makes finding 3 established (EXPECTATIONS.md, v3).
        sys.path.insert(0, str(ROOT / "tools"))
        import build_fixture as bf
        bundle = load("case_issuer_mismatch_no_mapping")
        mapping = bf.envelope(
            "account_reference_mapping", "bank",
            {"record_type": "account_reference_mapping",
             "from_ref": bf.AUTH_OTHER_ISSUER, "to_ref": bf.AUTH,
             "supplier_id": bf.SUPPLIER["id"],
             "mandate_id": bf.MANDATE_ID},
            bf.KEYS["bank"])
        bundle["records"] = bundle["records"] + [mapping]
        out = verify(bundle, CONFIG)
        f3 = out["findings"]["destination_matched_approval_in_force"]
        self.assertEqual(f3["verdict"], "established")
        self.assertEqual(f3["approval_revision"], 1)

    def test_wrong_role_bank_record_rejected(self):
        out = verify_files(
            GEN / "bundles" / "case_bank_signed_by_processor_bundle.json",
            GEN / "config" / "verifier_config.json")
        self.assertEqual(
            out["findings"]["bank_attested_destination"]["reason_code"],
            "signer_role_not_allowed_for_record_type")
        self.assertEqual(
            out["findings"]["payee_satisfies_disclosed_constraint"]
            ["verdict"], "established")


class Finding3DisciplineTests(unittest.TestCase):
    def test_finding3_never_established_from_b_alone_or_d_alone(self):
        for run_id in ("central_B_H1", "central_B_H2",
                       "central_D_H1", "central_D_H2"):
            out = verify_files(GEN / "bundles" / f"{run_id}_bundle.json",
                               GEN / "config" / "verifier_config.json")
            self.assertNotEqual(
                out["findings"]["destination_matched_approval_in_force"]
                ["verdict"], "established", run_id)

    def test_payer_saw_check_result_never_inferred(self):
        for path in sorted((GEN / "bundles").glob("*_bundle.json")):
            cfg = (GEN / "config" / "verifier_config_missing_bank.json"
                   if path.name.startswith("case_missing_keys")
                   else GEN / "config" / "verifier_config.json")
            out = verify_files(path, cfg)
            self.assertEqual(out["payee_check_seen_by_payer"]["verdict"],
                             "not_established", path.name)


class OrderIndependenceTests(unittest.TestCase):
    def test_shuffling_records_never_changes_output(self):
        # v0.5.0: the order of records in a bundle must never
        # change any finding. Every bundle is verified as built
        # and under several shuffles of its records list; the
        # canonical output bytes must be identical.
        import random
        from verifier import canonical_output_bytes
        for path in sorted((GEN / "bundles").glob("*_bundle.json")):
            bundle = json.loads(path.read_text())
            want = canonical_output_bytes(verify(bundle, CONFIG))
            for seed in (1, 7, 42):
                shuffled = copy.deepcopy(bundle)
                random.Random(seed).shuffle(shuffled["records"])
                got = canonical_output_bytes(
                    verify(shuffled, CONFIG))
                self.assertEqual(got, want, f"{path.name} seed {seed}")


if __name__ == "__main__":
    unittest.main()
