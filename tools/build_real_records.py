# REAL-RECORDS BUILDER — version 0.2.0.
#
# Produces the real-records evidence set under generated_real/:
#   * M, C, R from AP2's own SDK at e1ea56d (vendored, vendor/ap2-sdk):
#     a user-signed open Payment Mandate, an agent-presented closed
#     Payment Mandate, and a Payment Receipt, verified with the SDK's
#     own chain and receipt verification. Keys are simulated.
#   * B as two ISO 20022 messages, each under the fixture's simulated
#     seal over the exact message bytes: pain.002.001.10 (acceptance,
#     AccptncDtTm) and camt.053.001.08 (booking, CdtrAcct IBAN).
#     Both validate against the vendored XSDs (vendor/iso20022).
#   * V as an unsigned EPC verification-of-payee response body.
#   * D and its acknowledgment as the fixture's own envelopes
#     (tools/build_fixture.py), approving an IBAN reference.
#
# Run with PYTHONPATH=vendor/ap2-sdk and a python3 that has the
# packages in requirements-real.txt installed:
#   PYTHONPATH=vendor/ap2-sdk python3 tools/build_real_records.py
#
# AP2 artefacts are NOT byte-reproducible (SD-JWT salts and receipt
# UUIDs are fresh per minting); identity claims are over verified
# payload content, never token bytes.

from __future__ import annotations

import base64
import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "verifier"))
sys.path.insert(0, str(ROOT / "tools"))

from lxml import etree  # noqa: E402

import build_fixture as fx  # noqa: E402
from sim_signing import SIM, envelope  # noqa: E402

from cryptography.hazmat.primitives.asymmetric import ec  # noqa: E402
from jwcrypto.jwk import JWK  # noqa: E402

from ap2.sdk.generated.open_payment_mandate import (  # noqa: E402
    AllowedPayees, AmountRange, OpenPaymentMandate)
from ap2.sdk.generated.payment_mandate import PaymentMandate  # noqa: E402
from ap2.sdk.generated.types.amount import Amount  # noqa: E402
from ap2.sdk.generated.types.merchant import Merchant  # noqa: E402
from ap2.sdk.generated.types.payment_instrument import (  # noqa: E402
    PaymentInstrument)
from ap2.sdk.jwt_helper import create_jwt  # noqa: E402
from ap2.sdk.mandate import MandateClient  # noqa: E402
from ap2.sdk.payment_mandate_chain import PaymentMandateChain  # noqa: E402
from ap2.sdk.receipt_wrapper import ReceiptClient  # noqa: E402


def make_cnf(key):
    # The SDK test helper ap2.tests.conftest.make_cnf, inlined: for a
    # JWK it is {'jwk': <public JWK>}. (Importing the test module
    # would pull in pytest; the helper itself is three lines.)
    return {"jwk": json.loads(key.export_public())}

GEN = ROOT / "generated_real"
XSD_DIR = ROOT / "vendor" / "iso20022"

SUPPLIER_ID = "sup-001"
SUPPLIER_NAME = "Meridian Components Ltd"
SUPPLIER_SITE = "https://meridian-components.example"
SUPPLIER_SITE_ALT = "https://meridian-alt.example"
EXECUTION_ID = fx.EXECUTION_ID
OTHER_EXECUTION_ID = fx.OTHER_EXECUTION_ID
ACCEPTED_AT = fx.ACCEPTED_AT            # 2026-11-20T10:02:00Z
BOOKED_DATE = "2026-11-20"
AMOUNT = "18400.00"

IBAN_A = "GB29NWBK60161331926819"       # destination reference A
IBAN_B = "GB94BARC10201530093459"       # destination reference B
IBAN_C = "FR1420041010050500013M02606"  # destination reference C
PAYER_IBAN = "DE89370400440532013000"
REF = {"A": {"issuer": "IBAN", "value": IBAN_A},
       "B": {"issuer": "IBAN", "value": IBAN_B},
       "C": {"issuer": "IBAN", "value": IBAN_C}}
UETR = "123e4567-e89b-42d3-a456-426614174000"

VOLATILE = ["iat", "exp", "payment_id", "psp_confirmation_id",
            "network_confirmation_id", "transaction_id"]


def write_json(path: Path, obj) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(json.dumps(obj, indent=2, sort_keys=True).encode()
                     + b"\n")


def write_text(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def sha256_hex(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


# ---------------------------------------------------------------- AP2

def make_key(kid):
    key = ec.generate_private_key(ec.SECP256R1())
    jwk = JWK.from_pyca(key)
    d = json.loads(jwk.export())
    d["kid"] = kid
    return JWK.from_json(json.dumps(d))


def closed_mandate(website=SUPPLIER_SITE, transaction_id=None):
    return PaymentMandate(
        transaction_id=transaction_id,
        payee=Merchant(id=SUPPLIER_ID, name=SUPPLIER_NAME,
                       website=website),
        # AP2 amounts are minor units: 1840000 = 18400.00 EUR, the
        # same value the bank messages carry in decimal form.
        payment_amount=Amount(amount=1840000, currency="EUR"),
        payment_instrument=PaymentInstrument(id="pi-1", type="credit"))


def build_chain(holder, user_key, agent_key, website=SUPPLIER_SITE):
    open_tok = holder.create(
        payloads=[OpenPaymentMandate(
            constraints=[
                AllowedPayees(allowed=[Merchant(
                    id=SUPPLIER_ID, name=SUPPLIER_NAME,
                    website=website)]),
                AmountRange(currency="EUR", max=5000000)],
            cnf=make_cnf(agent_key))],
        issuer_key=user_key)
    # The pinned model documents transaction_id as the
    # base64url-encoded hash of the checkout token; here the
    # checkout token is the open mandate token just created.
    txid = base64.urlsafe_b64encode(
        hashlib.sha256(open_tok.encode()).digest()
        ).rstrip(b"=").decode()
    closed = closed_mandate(website=website, transaction_id=txid)
    # Positional: present(holder_key, <chain token>, payloads, ...).
    return holder.present(agent_key, open_tok, [closed],
                          aud="merchant", nonce="merchant-nonce")


def verify_chain(holder, token, user_pub):
    payloads = holder.verify(token, key_or_provider=lambda _t: user_pub)
    violations = PaymentMandateChain.parse(payloads).verify()
    return payloads, violations


def strip_volatile(payload):
    return {k: v for k, v in payload.items() if k not in VOLATILE}


def build_ap2():
    user_key = make_key("user-key-1")
    agent_key = make_key("agent-key-1")
    mpp_key = make_key("mpp-key-1")
    user_pub = JWK.from_json(user_key.export_public())
    mpp_pub = JWK.from_json(mpp_key.export_public())
    holder = MandateClient()

    chain_tok = build_chain(holder, user_key, agent_key)
    payloads, violations = verify_chain(holder, chain_tok, user_pub)
    closed = closed_mandate(transaction_id=payloads[1][
        "transaction_id"])

    receipt_client = ReceiptClient()
    reference = sha256_hex(chain_tok.encode())
    receipt_model = receipt_client.create_payment_receipt(closed,
                                                          reference)
    receipt_dict = receipt_model.model_dump(exclude_none=True)
    receipt_jwt = create_jwt({"alg": "ES256"}, receipt_dict, mpp_key)
    verify_result = receipt_client.verify_receipt(
        receipt_jwt=receipt_jwt,
        receipt_issuer_public_key=mpp_pub,
        has_reference_in_store_cb=lambda ref: ref == reference,
        is_payment_receipt=True)

    # Identical-input rebuild: payload content identical, bytes differ.
    chain_tok2 = build_chain(holder, user_key, agent_key)
    payloads2, violations2 = verify_chain(holder, chain_tok2, user_pub)
    identity = {
        "token_bytes_equal": chain_tok == chain_tok2,
        "verified_payloads_equal": [strip_volatile(p) for p in payloads]
            == [strip_volatile(p) for p in payloads2],
        "volatile_fields_excluded": VOLATILE,
    }

    write_json(GEN / "keys" / "ap2_public_keys.json", {
        "_simulation": SIM,
        "note": "Simulated AP2 keys (public halves). Fresh per build.",
        "keys": {"user": json.loads(user_key.export_public()),
                 "agent": json.loads(agent_key.export_public()),
                 "mpp": json.loads(mpp_key.export_public())}})
    write_text(GEN / "ap2" / "chain_token.txt", chain_tok)
    mid = len(chain_tok) // 2
    altered_tok = chain_tok[:mid] + (
        "A" if chain_tok[mid] != "A" else "B") + chain_tok[mid + 1:]
    write_text(GEN / "ap2" / "chain_token_altered.txt", altered_tok)
    write_text(GEN / "ap2" / "receipt_jwt.txt", receipt_jwt)
    write_json(GEN / "ap2" / "verified_payloads.json", {
        "_simulation": SIM,
        "open_mandate_payload": payloads[0],
        "closed_mandate_payload": payloads[1],
        "receipt_payload": receipt_dict})
    write_json(GEN / "ap2" / "verification.json", {
        "_simulation": SIM,
        "chain_violations": violations,
        "receipt_verify_result": verify_result,
        "payload_identity_rebuild": identity,
        "chain_token_sha256": sha256_hex(chain_tok.encode()),
        "receipt_jwt_sha256": sha256_hex(receipt_jwt.encode())})

    # Recorded case 1: a destination account passed to PaymentMandate
    # does not reach the signed content.
    attempt = {}
    try:
        m = PaymentMandate(
            transaction_id="tx_1",
            payee=Merchant(name=SUPPLIER_NAME, id=SUPPLIER_ID),
            payment_amount=Amount(amount=1840000, currency="EUR"),
            payment_instrument=PaymentInstrument(id="pi-1",
                                                 type="credit"),
            destination_account=IBAN_B)
        dumped = m.model_dump(exclude_none=True)
        attempt = {"accepted_by_model": True,
                   "field_present_in_signed_dump":
                       "destination_account" in dumped}
    except Exception as e:  # pydantic validation error
        attempt = {"accepted_by_model": False, "error": str(e)[:200]}
    attempt["payment_mandate_model_fields"] = sorted(
        PaymentMandate.model_fields)
    attempt["receipt_payload_fields"] = sorted(receipt_dict)

    # Recorded case 2: the closest destination-adjacent variation the
    # model allows — payee website — diffs exactly one payload field.
    chain_alt = build_chain(holder, user_key, agent_key,
                            website=SUPPLIER_SITE_ALT)
    payloads_alt, _ = verify_chain(holder, chain_alt, user_pub)
    diff_fields = sorted(
        k for k in set(payloads[1]) | set(payloads_alt[1])
        if payloads[1].get(k) != payloads_alt[1].get(k))
    diff_sub = {}
    for k in diff_fields:
        a, b = payloads[1].get(k), payloads_alt[1].get(k)
        if isinstance(a, dict) and isinstance(b, dict):
            diff_sub[k] = sorted(
                s for s in set(a) | set(b) if a.get(s) != b.get(s))
    variation = {"payload_diff_fields": diff_fields,
                 "payload_diff_subfields": diff_sub}

    write_json(GEN / "ap2" / "recorded_cases.json", {
        "_simulation": SIM,
        "rr_destination_attempt": attempt,
        "rr_payee_identity_variation": variation})
    return {"violations": violations, "receipt": verify_result,
            "identity": identity, "attempt": attempt,
            "variation": variation}


# ------------------------------------------------------- ISO messages

NS_PAIN = "urn:iso:std:iso:20022:tech:xsd:pain.002.001.10"
NS_CAMT = "urn:iso:std:iso:20022:tech:xsd:camt.053.001.08"


def el(parent, tag, text=None):
    e = etree.SubElement(parent, tag)
    if text is not None:
        e.text = text
    return e


def pain002_xml(end_to_end=EXECUTION_ID, include_acceptance=True):
    doc = etree.Element("Document", nsmap={None: NS_PAIN})
    rpt = el(doc, "CstmrPmtStsRpt")
    hdr = el(rpt, "GrpHdr")
    el(hdr, "MsgId", "pain002-2026-0001")
    el(hdr, "CreDtTm", "2026-11-20T10:02:30Z")
    grp = el(rpt, "OrgnlGrpInfAndSts")
    el(grp, "OrgnlMsgId", fx.MANDATE_ID)
    el(grp, "OrgnlMsgNmId", "pain.001.001.09")
    el(grp, "GrpSts", "ACCP")
    pmt = el(rpt, "OrgnlPmtInfAndSts")
    el(pmt, "OrgnlPmtInfId", "pmtinf-2026-0001")
    el(pmt, "PmtInfSts", "ACCP")
    tx = el(pmt, "TxInfAndSts")
    el(tx, "StsId", "sts-2026-0001")
    el(tx, "OrgnlInstrId", "instr-2026-0001")
    el(tx, "OrgnlEndToEndId", end_to_end)
    el(tx, "OrgnlUETR", UETR)
    el(tx, "TxSts", "ACCP")
    if include_acceptance:
        el(tx, "AccptncDtTm", ACCEPTED_AT)
    el(tx, "AcctSvcrRef", "bankref-2026-0001")
    return etree.tostring(doc, xml_declaration=True, encoding="UTF-8",
                          pretty_print=True).decode()


BOOKED_DT = "2026-11-20T10:05:00Z"


def camt053_xml(iban, end_to_end=EXECUTION_ID, creditor=True,
                amount=AMOUNT):
    doc = etree.Element("Document", nsmap={None: NS_CAMT})
    stmt_root = el(doc, "BkToCstmrStmt")
    hdr = el(stmt_root, "GrpHdr")
    el(hdr, "MsgId", "camt053-2026-0001")
    el(hdr, "CreDtTm", "2026-11-20T10:06:00Z")
    stmt = el(stmt_root, "Stmt")
    el(stmt, "Id", "stmt-2026-0001")
    el(stmt, "CreDtTm", "2026-11-20T10:06:00Z")
    acct = el(stmt, "Acct")
    acct_id = el(acct, "Id")
    el(acct_id, "IBAN", PAYER_IBAN)
    el(acct, "Ccy", "EUR")
    for code, bal_amount in (("OPBD", "50000.00"),
                             ("CLBD", "31600.00")):
        bal = el(stmt, "Bal")
        tp = el(bal, "Tp")
        cd = el(tp, "CdOrPrtry")
        el(cd, "Cd", code)
        amt = el(bal, "Amt", bal_amount)
        amt.set("Ccy", "EUR")
        el(bal, "CdtDbtInd", "CRDT")
        dt = el(bal, "Dt")
        el(dt, "Dt", BOOKED_DATE)
    ntry = el(stmt, "Ntry")
    amt = el(ntry, "Amt", amount)
    amt.set("Ccy", "EUR")
    el(ntry, "CdtDbtInd", "DBIT")
    sts = el(ntry, "Sts")
    el(sts, "Cd", "BOOK")
    # BookgDt is a DateAndDateTime2Choice: the schema permits a
    # date-time, so the booking time is attested at the same
    # granularity as the acceptance time (v0.4.0).
    bdt = el(ntry, "BookgDt")
    el(bdt, "DtTm", BOOKED_DT)
    el(ntry, "AcctSvcrRef", "bankref-2026-0001")
    # BkTxCd is mandatory in ReportEntry10 (no minOccurs=0 in the
    # base schema): PMNT / ICDT / ESCT = issued SEPA credit transfer.
    btc = el(ntry, "BkTxCd")
    domn = el(btc, "Domn")
    el(domn, "Cd", "PMNT")
    fmly = el(domn, "Fmly")
    el(fmly, "Cd", "ICDT")
    el(fmly, "SubFmlyCd", "ESCT")
    dtls = el(ntry, "NtryDtls")
    txd = el(dtls, "TxDtls")
    refs = el(txd, "Refs")
    el(refs, "MsgId", fx.MANDATE_ID)
    el(refs, "PmtInfId", "pmtinf-2026-0001")
    el(refs, "InstrId", "instr-2026-0001")
    el(refs, "EndToEndId", end_to_end)
    el(refs, "UETR", UETR)
    el(refs, "TxId", "tx-2026-0001")
    tamt = el(txd, "Amt", amount)
    tamt.set("Ccy", "EUR")
    el(txd, "CdtDbtInd", "DBIT")
    parties = el(txd, "RltdPties")
    if creditor:
        cdtr_acct = el(parties, "CdtrAcct")
        cid = el(cdtr_acct, "Id")
        el(cid, "IBAN", iban)
    return etree.tostring(doc, xml_declaration=True, encoding="UTF-8",
                          pretty_print=True).decode()


def seal(message_type, xml_text):
    digest = sha256_hex(xml_text.encode())
    env = envelope("message_seal", "bank",
                   {"record_type": "message_seal",
                    "message_type": message_type,
                    "message_sha256": digest},
                   fx.KEYS["bank"])
    return {"message_type": message_type, "sha256": digest, "seal": env}


def xsd_validate(xml_text, xsd_name):
    schema = etree.XMLSchema(etree.parse(str(XSD_DIR / xsd_name)))
    doc = etree.fromstring(xml_text.encode())
    return bool(schema.validate(doc))


def build_bank():
    results = {}
    docs = {}
    for label, iban in (("A", IBAN_A), ("B", IBAN_B), ("C", IBAN_C)):
        p = pain002_xml()
        c = camt053_xml(iban)
        docs[f"pain002_{label}"] = p
        docs[f"camt053_{label}"] = c
    docs["camt053_other_execution"] = camt053_xml(
        IBAN_A, end_to_end=OTHER_EXECUTION_ID)
    docs["pain002_noacc"] = pain002_xml(include_acceptance=False)
    docs["camt053_noacct"] = camt053_xml(IBAN_A, creditor=False)
    docs["camt053_amount"] = camt053_xml(IBAN_B, amount="18401.00")
    for name, xml_text in docs.items():
        xsd = ("pain.002.001.10.xsd" if name.startswith("pain002")
               else "camt.053.001.08.xsd")
        ok = xsd_validate(xml_text, xsd)
        results[name] = ok
        write_text(GEN / "bank" / f"{name}.xml", xml_text)
        mtype = ("pain.002.001.10" if name.startswith("pain002")
                 else "camt.053.001.08")
        write_json(GEN / "bank" / f"{name}.seal.json", seal(mtype,
                                                           xml_text))
    write_json(GEN / "bank" / "xsd_validation.json", {
        "_simulation": SIM,
        "note": "Validation against the vendored ISO 20022 base XSDs.",
        "results": results})
    return results, docs


# ------------------------------------------------------------------ V

def vop_body(result, checked_iban):
    # Only partyNameMatch is a scheme field. The request reference,
    # timestamp, name checked and IBAN checked are fixture metadata
    # (v0.4.0).
    return {"_format": "EPC verification-of-payee response body "
                       "(DS-03 shape), unsigned, as the scheme "
                       "specifies; produced by the fixture acting "
                       "as the responding PSP",
            "partyNameMatch": result,
            "fixture_metadata": {
                "requestReference": "vop-req-2026-0001",
                "responseTimestamp": "2026-11-20T09:55:00Z",
                "nameChecked": SUPPLIER_NAME,
                "ibanChecked": checked_iban}}


# ------------------------------------------------------------- bundles

def bank_ref(label, camt_name=None, pain_name=None):
    camt = camt_name or f"camt053_{label}"
    pain = pain_name or f"pain002_{label}"
    return {"pain002": {"xml_file": f"bank/{pain}.xml",
                        "seal_file": f"bank/{pain}.seal.json"},
            "camt053": {"xml_file": f"bank/{camt}.xml",
                        "seal_file": f"bank/{camt}.seal.json"}}


def bundle(run, bank=None, approvals=None, ack=None, v=None,
           camt_xml_override=None, chain_file=None):
    b = {"_simulation": SIM, "run": run,
         # Fixture convention, defined by no standard: the reference
         # that links the AP2 payment to the bank execution. It is
         # carried as the end-to-end identifier in the bank messages
         # and as the execution identifier in the fixture approval
         # and acknowledgment.
         "fixture_execution_ref": EXECUTION_ID,
         "ap2": {"chain_token_file": chain_file
                 or "ap2/chain_token.txt",
                 "receipt_file": "ap2/receipt_jwt.txt",
                 "payloads_file": "ap2/verified_payloads.json",
                 "verification_file": "ap2/verification.json"},
         "bank": bank, "approvals": approvals or [],
         "ack": ack, "v": v}
    if camt_xml_override is not None:
        b["camt_xml_override"] = camt_xml_override
    return b


def d(rev, ref, eff):
    return fx.approval(ref, rev, eff)


def build_bundles(docs):
    d1 = d(1, REF["A"], "2026-11-01T09:05:00Z")
    d2_before = d(2, REF["C"], "2026-11-15T00:00:00Z")
    d2_between = d(2, REF["C"], "2026-11-20T10:03:00Z")
    d2_late = d(2, REF["C"], "2026-11-25T00:00:00Z")
    ack1 = fx.approval_ack([d1])
    ack2 = fx.approval_ack([d1, d2_before])
    ack_late = fx.approval_ack([d1, d2_late])
    runs = {
        "rr_central_neither_A": bundle("rr_central_neither_A"),
        "rr_central_neither_B": bundle("rr_central_neither_B"),
        "rr_central_B_A": bundle("rr_central_B_A", bank=bank_ref("A")),
        "rr_central_B_B": bundle("rr_central_B_B", bank=bank_ref("B")),
        "rr_central_D_A": bundle("rr_central_D_A", approvals=[d1]),
        "rr_central_D_B": bundle("rr_central_D_B", approvals=[d1]),
        "rr_central_BD_A": bundle("rr_central_BD_A",
                                  bank=bank_ref("A"),
                                  approvals=[d1], ack=ack1),
        "rr_central_BD_B": bundle("rr_central_BD_B",
                                  bank=bank_ref("B"),
                                  approvals=[d1], ack=ack1),
        "rr_check_match_substituted": bundle(
            "rr_check_match_substituted", bank=bank_ref("B"),
            approvals=[d1], ack=ack1, v=vop_body("MTCH", IBAN_B)),
        "rr_check_no_match": bundle(
            "rr_check_no_match", bank=bank_ref("B"),
            approvals=[d1], ack=ack1, v=vop_body("NMTC", IBAN_B)),
        "rr_amend_before": bundle(
            "rr_amend_before", bank=bank_ref("C"),
            approvals=[d1, d2_before], ack=ack2),
        "rr_amend_between": bundle(
            "rr_amend_between", bank=bank_ref("C"),
            approvals=[d1, d2_between], ack=ack1),
        "rr_ack_missing": bundle("rr_ack_missing",
                                 bank=bank_ref("A"), approvals=[d1]),
        "rr_ack_missing_B": bundle("rr_ack_missing_B",
                                   bank=bank_ref("B"),
                                   approvals=[d1]),
        "rr_ack_later_revision": bundle(
            "rr_ack_later_revision", bank=bank_ref("C"),
            approvals=[d1, d2_late], ack=ack_late),
        # v0.4.0 cases.
        "rr_amount_mismatch": bundle(
            "rr_amount_mismatch",
            bank=bank_ref("B", camt_name="camt053_amount"),
            approvals=[d1], ack=ack1),
        "rr_chain_broken": bundle(
            "rr_chain_broken", bank=bank_ref("A"),
            approvals=[d1], ack=ack1,
            chain_file="ap2/chain_token_altered.txt"),
        "rr_no_acceptance_time": bundle(
            "rr_no_acceptance_time",
            bank=bank_ref("A", pain_name="pain002_noacc"),
            approvals=[d1], ack=ack1),
        "rr_no_creditor_account": bundle(
            "rr_no_creditor_account",
            bank=bank_ref("A", camt_name="camt053_noacct"),
            approvals=[d1], ack=ack1),
        "rr_ack_wrong_type": bundle(
            "rr_ack_wrong_type", bank=bank_ref("A"),
            approvals=[d1], ack=fx.approval_ack(
                [d1], payload_type="approval_ack")),
        "rr_ack_wrong_supplier": bundle(
            "rr_ack_wrong_supplier", bank=bank_ref("A"),
            approvals=[d1], ack=fx.approval_ack(
                [d1], supplier_id="sup-999")),
        "rr_ack_wrong_mandate": bundle(
            "rr_ack_wrong_mandate", bank=bank_ref("A"),
            approvals=[d1], ack=fx.approval_ack(
                [d1], mandate_id="mandate-9999")),
        "rr_ack_wrong_execution": bundle(
            "rr_ack_wrong_execution", bank=bank_ref("A"),
            approvals=[d1], ack=fx.approval_ack(
                [d1], execution_id=OTHER_EXECUTION_ID)),
        "rr_ack_wrong_time": bundle(
            "rr_ack_wrong_time", bank=bank_ref("A"),
            approvals=[d1], ack=fx.approval_ack(
                [d1], as_of="2026-11-20T10:05:00Z")),
        "rr_bank_other_execution": bundle(
            "rr_bank_other_execution",
            bank=bank_ref("A", camt_name="camt053_other_execution"),
            approvals=[d1], ack=ack1),
        "rr_receipt_only": bundle("rr_receipt_only", approvals=[d1]),
        # v0.4.0 additions: the governing-revision rule.
        "rr_rev_tie_pay_higher": bundle(
            "rr_rev_tie_pay_higher", bank=bank_ref("B"),
            approvals=[d(1, REF["A"], "2026-11-15T00:00:00Z"),
                       d(2, REF["B"], "2026-11-15T00:00:00Z")],
            ack=fx.approval_ack(
                [d(1, REF["A"], "2026-11-15T00:00:00Z"),
                 d(2, REF["B"], "2026-11-15T00:00:00Z")])),
        "rr_rev_tie_pay_lower": bundle(
            "rr_rev_tie_pay_lower", bank=bank_ref("A"),
            approvals=[d(1, REF["A"], "2026-11-15T00:00:00Z"),
                       d(2, REF["B"], "2026-11-15T00:00:00Z")],
            ack=fx.approval_ack(
                [d(1, REF["A"], "2026-11-15T00:00:00Z"),
                 d(2, REF["B"], "2026-11-15T00:00:00Z")])),
        "rr_rev_effective_at_acceptance": bundle(
            "rr_rev_effective_at_acceptance", bank=bank_ref("C"),
            approvals=[d1, d(2, REF["C"], ACCEPTED_AT)],
            ack=fx.approval_ack([d1, d(2, REF["C"], ACCEPTED_AT)])),
        "rr_rev_history_out_of_order": bundle(
            "rr_rev_history_out_of_order", bank=bank_ref("A"),
            approvals=[d(1, REF["A"], "2026-11-10T00:00:00Z"),
                       d(2, REF["C"], "2026-11-05T00:00:00Z")],
            ack=fx.approval_ack(
                [d(1, REF["A"], "2026-11-10T00:00:00Z"),
                 d(2, REF["C"], "2026-11-05T00:00:00Z")])),
        # v0.4.0 additions: payee check alone.
        "rr_check_only_A": bundle(
            "rr_check_only_A", v=vop_body("MTCH", IBAN_A)),
        "rr_check_only_B": bundle(
            "rr_check_only_B", v=vop_body("MTCH", IBAN_B)),
        # v0.5.0: times compared as instants; duplicate approvals.
        "rr_time_offset_revision": bundle(
            "rr_time_offset_revision", bank=bank_ref("B"),
            approvals=[d1, d(2, REF["B"], "2026-11-20T07:03:00-03:00")],
            ack=fx.approval_ack(
                [d1, d(2, REF["B"], "2026-11-20T07:03:00-03:00")])),
        "rr_time_zulu_revision": bundle(
            "rr_time_zulu_revision", bank=bank_ref("B"),
            approvals=[d1, d(2, REF["B"], "2026-11-20T10:03:00Z")],
            ack=fx.approval_ack(
                [d1, d(2, REF["B"], "2026-11-20T10:03:00Z")])),
        "rr_time_fractional_revision": bundle(
            "rr_time_fractional_revision", bank=bank_ref("B"),
            approvals=[d1, d(2, REF["B"], "2026-11-20T10:02:00.500Z")],
            ack=fx.approval_ack(
                [d1, d(2, REF["B"], "2026-11-20T10:02:00.500Z")])),
        "rr_time_no_offset_revision": bundle(
            "rr_time_no_offset_revision", bank=bank_ref("B"),
            approvals=[d1, d(2, REF["B"], "2026-11-20T10:03:00")],
            ack=fx.approval_ack(
                [d1, d(2, REF["B"], "2026-11-20T10:03:00")])),
        "rr_time_missing_effective_from": bundle(
            "rr_time_missing_effective_from", bank=bank_ref("B"),
            approvals=[d1, fx.approval_missing_effective_from(
                REF["B"], 2)],
            ack=fx.approval_ack_sparse(
                [d1, fx.approval_missing_effective_from(REF["B"], 2)])),
        "rr_duplicate_approval_revision": bundle(
            "rr_duplicate_approval_revision", bank=bank_ref("A"),
            approvals=[d1, d(1, REF["B"], "2026-11-01T09:05:00Z")],
            ack=fx.approval_ack(
                [d1, d(1, REF["B"], "2026-11-01T09:05:00Z")])),
    }
    altered = docs["camt053_A"].replace(
        "<Dt>2026-11-20</Dt>", "<Dt>2026-11-21</Dt>", 1)
    runs["rr_seal_altered"] = bundle(
        "rr_seal_altered", bank=bank_ref("A"), approvals=[d1],
        ack=ack1, camt_xml_override=altered)
    for name, b in runs.items():
        write_json(GEN / "bundles" / f"{name}.json", b)
    return sorted(runs)


def main():
    ap2 = build_ap2()
    xsd, docs = build_bank()
    runs = build_bundles(docs)
    print(json.dumps({
        "chain_violations": ap2["violations"],
        "receipt_verified": ap2["receipt"],
        "payload_identity": ap2["identity"],
        "destination_attempt": ap2["attempt"],
        "payee_variation": ap2["variation"],
        "xsd_valid": xsd,
        "bundles": runs}, indent=2, default=str))


if __name__ == "__main__":
    main()
