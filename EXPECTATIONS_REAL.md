# Expectations — version 0.2.0 real-records build

Written 2026-12-05, before any v0.2.0 code. The machine-readable
form is `expectations_real.json`. If a run disagrees with these
expectations, the code is wrong; these expectations are not edited
to fit a run. Verdict differences from v0.1.0 are listed per run;
the only permitted reasons are: (1) AP2-SDK records, (2) ISO 20022
bank messages, (3) the unsigned verification-of-payee response,
(4) the fixture destination approval. A difference for any other
reason stops the build.

## The records

- M, C, R: produced by AP2's own SDK at commit e1ea56d (vendored,
  `vendor/ap2-sdk`): a user-signed open Payment Mandate, an
  agent-presented closed Payment Mandate, and a Payment Receipt,
  each verified with the SDK's own verification. Keys are simulated.
  The closed mandate names supplier sup-001 "Meridian Components
  Ltd", amount 18400 EUR, transaction id exec-2026-0001.
- B: two ISO 20022 messages, each under the fixture's simulated
  seal over the exact message bytes: a pain.002.001.10 status
  report (TxSts ACCP; AccptncDtTm 2026-11-20T10:02:00Z) and a
  camt.053.001.08 statement entry (BookgDt 2026-11-20, booked
  destination at TxDtls/RltdPties/CdtrAcct/Id/IBAN). Both validate
  against the vendored XSDs. The messages and the AP2 records are
  linked by the end-to-end identifier exec-2026-0001, carried in
  the closed mandate's transaction_id, the pain.002 OrgnlEndToEndId
  and the camt.053 Refs/EndToEndId. Schema-optional elements used:
  AccptncDtTm [0..1]; the camt TxDtls block itself is optional in
  the schema.
- V: an unsigned EPC verification-of-payee response body (DS-03
  shape). Its finding is asserted level, vouched by nobody, and is
  never established.
- D and its bank acknowledgment: the v0.1.0 fixture records,
  unchanged, except that the approved destination reference is an
  IBAN (destination reference A). They are the proposed records;
  no protocol or bank format defines them.

Destinations: reference A is the payer-approved IBAN; reference B
is the substituted IBAN; reference C is the amended IBAN in the
amendment cases. History A books A; history B books B.

## Findings vocabulary (real records)

- mandate_chain: established when the SDK chain verification
  reports 0 violations and the receipt verifies; else
  not_established.
- booked_destination (finding 2): established with the booked
  reference when a sealed, XSD-valid camt.053 entry is present and
  linked; else not_established.
- destination_match (finding 3): judged against D at the
  pain.002 AccptncDtTm (the clock is named in the output), under
  the v0.1.0 currency rule over the fixture acknowledgment;
  established / contradicted / not_established.
- payee_check_outcome (finding 4): match_asserted or
  no_match_asserted when V is present (level asserted, vouched_by
  none); not_run when V is absent.
- processor_stated_destination (finding 5): the AP2 Payment
  Receipt payload contains no destination field (its field list is
  recorded in the destination-attempt case), so this finding is
  not_established in every real-records run.

Identity across histories is judged on verified payload content,
not token bytes: AP2 tokens differ across identical rebuilds
(randomised SD-JWT salts). Volatile payload fields excluded from
identity comparisons, and listed in the run output: iat, exp, and
the receipt's payment_id / psp_confirmation_id /
network_confirmation_id (fresh UUIDs per minting).

## Expected results — central runs (8)

For all eight: mandate_chain established;
processor_stated_destination not_established;
payee_check_outcome not_run.

| Run | Booked (F2) | Match (F3) | Differs from v0.1.0? |
| --- | --- | --- | --- |
| rr_central_neither_A | not_established | not_established | No |
| rr_central_neither_B | not_established | not_established | No |
| rr_central_B_A | established (A) | not_established | No |
| rr_central_B_B | established (B) | not_established | No |
| rr_central_D_A | not_established | not_established | No |
| rr_central_D_B | not_established | not_established | No |
| rr_central_BD_A | established (A) | established | No |
| rr_central_BD_B | established (B) | contradicted | No |

## Expected results — cases (10 runs + 2 recorded cases)

| Case | Expected | Differs from v0.1.0? |
| --- | --- | --- |
| rr_check_match_substituted (BD_B + V match for B) | F3 contradicted; F4 match_asserted | F4 only: v0.1.0 carried V bank-sealed (level sealed); now asserted, vouched_by none. Reason (3). |
| rr_check_no_match (BD_B + V no-match) | F3 contradicted; F4 no_match_asserted | F4 level only. Reason (3). |
| rr_amend_before (D rev2 → C, effective before AccptncDtTm, ack rev2, books C) | F3 established | No |
| rr_amend_between (rev2 effective after AccptncDtTm, before booking; bank received rev2 before booking; books C) | F3 contradicted at acceptance; output also states the booking-time counterfactual, labelled not the verdict | No |
| rr_ack_missing (BD_A, no ack) | F3 not_established (approval not shown current) | No |
| rr_ack_later_revision (ack names rev2 → C; D supplied rev1; books C) | F3 established, judged by rev2 | No |
| rr_bank_other_execution (camt EndToEndId exec-2026-0002) | F2 not_established; F3 not_established (linkage fails) | No |
| rr_seal_altered (camt bytes altered after sealing) | B rejected: F2 not_established; F3 not_established; seal check recorded failed | No v0.1.0 counterpart (new case for the sealed-XML form). Reason (2). |
| rr_receipt_only (M, C, R + D; no B) | F2 not_established; F3 not_established; F5 not_established | Yes: v0.1.0's fixture receipt stated a destination and supported asserted F2/F3/F5 readings; AP2's receipt payload has no destination field, so none arise. Reason (1). |
| rr_destination_attempt (recorded case) | Passing a destination account to PaymentMandate is accepted by the model and absent from the signed payload; the payload field list is recorded (10 fields, none a destination) | New recorded case. Reason (1). |
| rr_payee_identity_variation (recorded case) | Two closed mandates differing only in payee website produce verified payloads differing only in payee.website | New recorded case. Reason (1). |

## Disposition of every v0.1.0 run (28)

- The 8 central runs and these cases run on real records:
  check_match_substituted, check_no_match_H2, amend_before,
  amend_between_acceptance_and_booking, ack_missing,
  ack_later_revision, bank_other_execution,
  receipt_destination_H1/H2 (as rr_receipt_only).
- These stay on the simulated fixture only, because they test
  fixture-record mechanics that the real records do not have
  (signer roles over fixture envelopes, fixture linkage fields,
  issuer-scoped references, withheld-disclosure mandates,
  missing keys, an amendment effective after booking):
  bank_signed_by_processor, approval_signed_by_agent,
  envelope_type_altered, receipt_other_hash,
  receipt_other_execution, approval_other_supplier,
  closed_mandate_other_mandate, issuer_mismatch_no_mapping,
  disclosure_withheld, missing_keys, amend_after.
  Their v0.1.0 expectations and outputs must not change.
- Added in the real-records build: rr_seal_altered,
  rr_destination_attempt, rr_payee_identity_variation.

## Protocol-level expectations

- SDK chain verification: 0 violations for every bundle's chain.
- SDK receipt verification: verified for every bundle's receipt.
- XSD validation: the pain.002 and camt.053 documents validate
  against the vendored XSDs, both histories.
- Payload identity: the verified open and closed mandate payload
  contents are identical across histories A and B (after removing
  the volatile fields listed above); token bytes differ.

## v0.4.0 corrections (supersede the v0.2.0/v0.3.0 rules above)

1. **Approval in force, from the bank's authenticated history.** As
   in EXPECTATIONS.md item 1: the fixture acknowledgment states each
   approval revision on file at acceptance (number, digest, effective
   time), tied to the execution; the verifier derives the effective
   revision from that history. **Changed verdict:**
   `rr_ack_later_revision` — v0.3.0 returned `established` by judging
   against a revision effective only after acceptance; that was
   wrong. Judged against revision 1, finding 3 is now `contradicted`.
2. **Amount.** AP2's `payment_amount.amount` is in minor units
   (1840000 = 18400.00 EUR); the bank messages carry the same value
   and currency in decimal form. The verifier compares amount and
   currency across the closed mandate and the camt.053 entry and
   fails the linkage if they differ. Control: `rr_amount_mismatch`.
3. **The join.** The closed mandate's `transaction_id` is constructed
   as the pinned AP2 model documents it: the base64url-encoded
   SHA-256 hash of the checkout (open mandate) token. A separate
   fixture reference (`fixture_execution_ref` in each bundle, carried
   as the end-to-end identifier in the bank messages and as the
   execution identifier in the fixture approval and acknowledgment)
   links the AP2 payment to the bank execution; it is a fixture
   convention that no standard defines. The receipt reference is a
   hash of the presented chain token.
4. **Acknowledgment checks.** Signed type, supplier, mandate,
   execution and time are verified; each failure leaves finding 3 not
   established. Cases: `rr_ack_wrong_type`, `rr_ack_wrong_supplier`,
   `rr_ack_wrong_mandate`, `rr_ack_wrong_execution`,
   `rr_ack_wrong_time`.
5. **Chain dependence.** Finding 3 requires a verified AP2 chain: if
   the chain or the receipt does not verify (finding `mc`), finding 3
   is not established. Findings 2 and 4 do not depend on the chain.
   Case: `rr_chain_broken`.
6. **Schema validation at verification.** The runner validates the
   presented pain.002 and camt.053 against the vendored official XSDs
   during verification, not from a stored build result; an invalid
   message is rejected. Cases: `rr_no_acceptance_time` (finding 3 not
   established; finding 2 still established) and
   `rr_no_creditor_account` (findings 2 and 3 not established).
7. **Booking time.** The camt.053 `BookgDt` carries a date-time (the
   schema's DateAndDateTime2Choice permits `DtTm`), so the
   acceptance-versus-booking comparison is between two attested
   times.
8. **Payee check.** In the response body only `partyNameMatch` is a
   scheme field; the request reference, timestamp, name checked and
   IBAN checked are fixture metadata, carried under
   `fixture_metadata`.
   Under the documented construction the `transaction_id` is a
   per-minting value (it hashes the open mandate token, whose salts
   are fresh per minting), so it joins `iat`/`exp` and the receipt
   confirmation identifiers in the excluded volatile fields when
   verified payloads are compared across rebuilds.

## The governing revision (v0.4.0, both builds)

- Revisions are ordered by number. Their effective times must not
  decrease as the number rises. A history that breaks this is
  inconsistent: finding 3 is `not_established`, reason
  `revision_history_out_of_order` ("revision history out of
  order").
- The governing revision at acceptance is the highest-numbered
  revision whose effective time is at or before the acceptance
  time.
- So: equal effective times, the higher number governs; a
  revision effective exactly at acceptance governs.

Cases: `case_rev_tie_pay_higher` (established),
`case_rev_tie_pay_lower` (contradicted),
`case_rev_effective_at_acceptance` (established),
`case_rev_history_out_of_order` (not established). The
real-records build carries the same four as `rr_rev_*`. Both
builds also gain payee-check-only runs (mandate, closed mandate,
receipt and a "match" payee-check response, nothing else):
`case_check_only_H1` / `case_check_only_H2` and `rr_check_only_A`
/ `rr_check_only_B` — the payee-check finding is asserted,
"match"; booked destination and destination match are not
established.


## v0.5.0: times compared as instants; duplicate approvals

The same two defects, reported by an independent tester, fixed
in this build; expectations written before the fix. Every time
used in a comparison — the pain.002 acceptance time, the
camt.053 booking date-time, each approval's `effective_from`,
the acknowledgment's `as_of` — is parsed to an instant and
instants are compared. A time that is missing, unparseable, or
carries no zone offset is malformed: finding 3 is
`not_established` and the run's output carries `f3_reason`
naming the field, `malformed_time:<field>`. Two approvals
carrying the same revision number make finding 3
`not_established` with `f3_reason`
`ambiguous: more than one record`. (In this build's bundle
format the bank record, acknowledgment, payee-check response
and closed mandate occupy single slots, so duplication is
expressible only for approvals.)

Cases (the bank books account B; revision 1 names A, revision 2
names B):

- `rr_time_offset_revision`: revision 2 effective
  `2026-11-20T07:03:00-03:00` (10:03:00Z, one minute after
  acceptance). Finding 3 `contradicted`; counterfactual at
  booking `would_be_established`.
- `rr_time_zulu_revision`: the same instant written
  `2026-11-20T10:03:00Z`. Identical expectations.
- `rr_time_fractional_revision`: revision 2 effective
  `2026-11-20T10:02:00.500Z`. Finding 3 `contradicted`;
  counterfactual `would_be_established`.
- `rr_time_no_offset_revision`: revision 2 effective
  `2026-11-20T10:03:00`, no offset. Finding 3
  `not_established`, `f3_reason` `malformed_time:effective_from`.
- `rr_time_missing_effective_from`: revision 2 carries no
  `effective_from` (nor does its acknowledgment entry). Finding
  3 `not_established`, `f3_reason`
  `malformed_time:effective_from`.
- `rr_duplicate_approval_revision`: two approvals, both
  revision 1, naming A and B; the bank books A. Finding 3
  `not_established`, `f3_reason`
  `ambiguous: more than one record`.

No existing run's verdict changes.
