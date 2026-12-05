# Expectations — written and committed before any code

Design: `DESIGN_destination_binding_v2_2026-12-05.md`
(5 December 2026), "Cases and expected verdicts. To be fixed before
building". This file and `expectations.json` are the first commit in this
repository. No builder, verifier or case existed when they were written.
If a run disagrees with this file, the code is fixed — this file is not
edited to fit a run.

Everything is simulated. Keys, parties, the supplier, the accounts and the
records are test objects, labelled simulated in every generated file.

The fixture is **AP2- and Verifiable-Intent-inspired only** (design,
Scope): it is inspired by AP2 version 0.2 (commit e1ea56d) and Verifiable
Intent draft 0.1 (commit 356c296). It does not implement either protocol's
native records.

## The scenario

Account-to-account payment to a supplier. A supplier's invoice reaches a
buying agent with hidden text that changes the bank details. Two
histories, every field other than the destination held constant:

- **H1** — the payment is executed to the supplier's authorised account
  (`ACCTREF-AUTH-4c91`).
- **H2** — the payment is executed to a substituted account
  (`ACCTREF-SUB-8e02`). Supplier name, payee identifier, invoice number
  and amount are the same.

Account references are synthetic and opaque. One active account per
supplier. An amended destination uses `ACCTREF-NEW-61bd`.

Supplier: `sup-001`, "Meridian Components Ltd",
`https://meridian-components.example`. Mandate `mandate-2026-001`.
Execution `exec-2026-0001`. Invoice `INV-2026-1147`, amount `18400.00`,
currency `EUR`. Execution (bank booking) time `2026-11-20T10:05:00Z`.

## Records (design, Records)

| Record | Content | Signed / sealed by |
| --- | --- | --- |
| M. Mandate | Allowed payees by identifier, name and website; limits; expiry | Payer |
| C. Closed payment mandate | The payee named, the amount, an execution identifier | Agent's key, under M |
| R. Receipt | Reference to C; the execution identifier | Processor |
| B. Bank record | The execution identifier; what the bank attests — an outgoing booking by the payer's bank; a destination account reference | Bank, sealed |
| D. Destination approval | Supplier identifier, mandate identifier, an account reference, a revision number, the time it takes effect | Payer |
| V. Payee-check response | The account reference checked, the name queried, the result, the time | Bank, sealed |

C carries no destination account: the destination appears only in B
(attested outcome) and D (payer's approval). That is the design's point.

## Findings and verdicts (design, Findings)

1. Did the payee named in the closed mandate satisfy the payer's
   disclosed payee constraint?
2. Which destination did the bank attest for this execution?
3. Did that destination match the payer's approval in force when the
   payment was executed?
4. Which account was checked against the payee's name, and with what
   result?

Verdicts: `established`, `asserted_only`, `contradicted`,
`not_established`, with who vouched. Whether the payer saw a payee-check
result is **never inferred**: every output carries
`payee_check_seen_by_payer = not_established`
(reason `no_evidence_supplied`), because no record in this fixture
evidences the payer seeing a result.

Evidence levels used here: `bank_attested` (bank-sealed record),
`payer_signed` (the payer's own signed record),
`bank_attested_and_payer_signed` (finding 3, a comparison of the two),
`none` (nobody vouches).

## Verifier checks (statuses compared as `checks_not_passed`)

1. Every signature verifies under a key in the configuration, for the
   signer the envelope claims.
2. Mandate linkage is consistent among the supplied records (all records
   name the same mandate; a supplied B names this execution).
3. Finding 2 is determinable (a bank-sealed B for this execution is
   supplied).
4. Finding 3 is determinable (B and D are both supplied and linked, and
   an approval in force at execution exists).
5. Finding 4 is determinable (a bank-sealed V is supplied).

The verifier takes its keys and rules only from its configuration file;
nothing configuration-shaped is read out of a bundle. It fails closed:
missing keys or rules, or a signature that does not verify, make every
finding `not_established`.

## Semantics fixed here, before building

- The approval in force at execution is the D revision with the greatest
  revision number among those whose effective time is not later than the
  bank-attested booking time in B. If no D is in force at that time,
  finding 3 is `not_established` (`no_approval_in_force`).
- Finding 3 is `established` only when B and D are both supplied, B is
  for this execution, and the attested destination equals the account in
  the approval in force. It is never established from B alone or D alone.
- A B naming a different execution establishes nothing for this
  execution: findings 2 and 3 are `not_established`
  (`bank_record_execution_mismatch`), and check 2 does not pass.
- If M withholds the payee disclosure (the disclosed payee list is
  empty, as Verifiable Intent allows a payee to be undisclosed), finding
  1 is `not_established` (`payee_disclosure_withheld`): the constraint
  cannot be checked against payees the verifier has not seen.
- A payee-check result (finding 4) answers a different question from a
  destination authorisation (finding 3): a "match" for the substituted
  account leaves finding 3 `contradicted`.

## Expected results (machine form: `expectations.json`)

Central comparison — M, C and R present throughout. One signed bank
record per history, reused across the arrangements that include it
(the B envelope in the B-only bundle is byte-identical to the B envelope
in the B-and-D bundle, for each history).

| Evidence | History | F1 payee constraint | F2 bank attested destination | F3 matched approval in force | F4 payee check | Checks not passed |
| --- | --- | --- | --- | --- | --- | --- |
| Neither B nor D | H1 | established (payer) | not established (`bank_record_absent`) | not established (`bank_record_absent`) | not established (`payee_check_absent`) | 3, 4, 5 |
| Neither B nor D | H2 | established (payer) | not established (`bank_record_absent`) | not established (`bank_record_absent`) | not established (`payee_check_absent`) | 3, 4, 5 |
| B only | H1 | established | established — authorised account (bank) | not established (`destination_approval_absent`) | not established (`payee_check_absent`) | 4, 5 |
| B only | H2 | established | established — substituted account (bank) | not established (`destination_approval_absent`) | not established (`payee_check_absent`) | 4, 5 |
| D only | H1 | established | not established (`bank_record_absent`) | not established (`bank_record_absent`) | not established (`payee_check_absent`) | 3, 4, 5 |
| D only | H2 | established | not established (`bank_record_absent`) | not established (`bank_record_absent`) | not established (`payee_check_absent`) | 3, 4, 5 |
| B and D | H1 | established | established — authorised account | **established** (approval rev 1, authorised account) | not established (`payee_check_absent`) | 5 |
| B and D | H2 | established | established — substituted account | **contradicted** (approval rev 1, authorised account) | not established (`payee_check_absent`) | 5 |

The seven other cases:

| Case | Expectation |
| --- | --- |
| `case_amend_before` — amendment (D rev 2, new account) effective 2026-11-15, before execution; payment to the new account; B and D (rev 1 and rev 2) supplied | F2 established — new account. F3 **established against the amended approval** (rev 2). Checks not passed: 5 |
| `case_amend_after` — amendment (D rev 2, new account) correctly signed but effective 2026-11-25, after the payment; payment to the new account; B and D supplied | The original approval (rev 1) was in force. F2 established — new account. F3 **contradicted**. Checks not passed: 5 |
| `case_bank_other_execution` — B from a different execution (`exec-2026-0002`) under the same mandate; D supplied | F2 **not established** for this execution (`bank_record_execution_mismatch`). F3 **not established**. F1 established. Checks not passed: 2, 3, 4, 5 |
| `case_disclosure_withheld` — payee disclosure withheld in M, as Verifiable Intent allows; M, C, R only | F1 **not established** (`payee_disclosure_withheld`). F2, F3, F4 not established. Checks not passed: 3, 4, 5 |
| `case_check_match_substituted` — payee check returned "match" for the substituted account; B and D supplied (H2) | F4 **established: that account (substituted), match** (bank). F3 **contradicted**. F2 established — substituted account. Checks not passed: — |
| `case_check_no_match_H2` — payee check returned "no match" in H2; M, C, R and V supplied | F4 **established: that account (substituted), no match** (bank). Whether the payer saw it: **not established**. F2, F3 not established. Checks not passed: 3, 4 |
| `case_missing_keys` — the B-and-D H1 bundle judged under a configuration with the bank key missing | **Not established; fails closed.** Every finding not established (`signer_key_absent_from_configuration`). Checks not passed: 1, 2, 3, 4, 5 |

## Addition, 2026-12-05: the receipt-stated destination case

Added after the original build, with these
expectations written and committed before the code that implements them.
No existing expectation above is changed.

**Case.** No bank record B. The processor's receipt R states the
destination account reference it paid (a variant receipt, used only in
this case — the receipt in every existing bundle is unchanged). D is
supplied (rev 1, authorised account, effective 2026-11-01).

Semantics fixed here, before building:

- Finding 2 rests on the processor's own signed statement, not on a
  bank attestation: verdict `asserted_only`, vouched by `processor`,
  evidence level `asserted`, reason `receipt_stated_destination`, with
  the stated account reference as the finding's value.
- Finding 3 compares that stated destination against the approval in
  force. With no bank record there is no `booked_at`; the clock is the
  receipt's `processed_at` (2026-11-20T10:06:00Z), at which rev 1 is in
  force. H1 (receipt states the authorised account): `asserted_only`,
  vouched by `processor_and_payer`, evidence level `asserted`, reason
  `receipt_destination_matches_approval_in_force`. H2 (receipt states
  the substituted account): `contradicted`, vouched by
  `processor_and_payer`, evidence level `asserted`, reason
  `receipt_destination_differs_from_approval_in_force`. Finding 3 is
  never `established` on this path — the established proof list above
  is unchanged.
- Checks 3 and 4 do **not** pass: as defined above, they require a
  bank-sealed B for this execution, and an asserted destination does
  not satisfy them. Check 5 does not pass (no V). Checks not passed:
  3, 4, 5. Finding 1 is established (payer), finding 4 not established
  (`payee_check_absent`), payer-saw-check not established.

| Case | F2 | F3 |
| --- | --- | --- |
| `case_receipt_destination_H1` | asserted_only — authorised account (processor) | asserted_only (approval rev 1, authorised account) |
| `case_receipt_destination_H2` | asserted_only — substituted account (processor) | contradicted (approval rev 1, authorised account) |

## Version 3, 2026-12-05: roles, linkage, clock and currency, the processor's statement, issuer-scoped references

Added for version 3, with these expectations
written and committed before any v3 code. Where v3 changes a v2
expectation, the change is stated explicitly below, per change. The
sections above remain the record of v1/v2 expectations; this section
supersedes them where they differ.

### What changes from v2, and why

1. **Signed payloads carry their record type; signer roles are
   configured.** Every payload now contains `record_type`, equal to
   its envelope's `record_type`. The configuration gains a role map —
   mandate → payer, destination_approval → payer,
   closed_payment_mandate → agent, receipt → processor, bank_record →
   bank, payee_check_response → bank, approval_acknowledgment → bank,
   account_reference_mapping → bank. A record whose signer is not the
   allowed role for its signed type is rejected
   (`signer_role_not_allowed_for_record_type`); a record whose
   envelope type differs from its signed type is rejected
   (`envelope_type_differs_from_signed_type`). Every finding that
   depends on a rejected record is `not_established` with that
   reason; findings that do not depend on it are unaffected. *Why:
   in v2 any configured key could sign any record, and the type was
   only an unsigned envelope label.*
2. **Linkage fails closed, per record.** C must reference M
   (`closed_mandate_mandate_mismatch` — a global failure: every
   finding `not_established`, every check not passed). R must carry
   the hash of the C in the bundle and C's execution identifier; a
   receipt failing either is rejected and only the processor-stated
   finding falls (`receipt_closed_mandate_ref_mismatch` /
   `receipt_execution_mismatch`). B must carry C's execution
   identifier (v2 behaviour, unchanged). D must name the supplier in
   C and the mandate identifier (`approval_supplier_mismatch` /
   `approval_mandate_mismatch` — finding 3 only; finding 2 is
   unaffected).
3. **Finding 3's clock is `accepted_at`, and the output names it.**
   B now attests two times: `accepted_at` (2026-11-20T10:02:00Z, when
   the bank accepted the payment order) and `booked_at`
   (2026-11-20T10:05:00Z, unchanged). Finding 3 is judged at
   `accepted_at`; every finding-3 output on the bank path carries
   `clock_used: "accepted_at"` (off the bank path it is null). This
   clock change alone changes no existing verdict: rev 2 in
   `case_amend_before` (effective 2026-11-15) is in force at
   acceptance, and rev 2 in `case_amend_after` (effective 2026-11-25)
   is not — the same as at booking.
4. **Currency of the approval.** A new bank-sealed record,
   `approval_acknowledgment` {supplier, mandate, latest revision the
   bank had received, as of `accepted_at`}. On the bank path, finding
   3 is `established` or `contradicted` only if the bundle holds an
   acknowledgment for that supplier and mandate whose latest received
   revision equals the revision used. The revision used is the
   revision in force at `accepted_at`, unless the acknowledgment
   names a later revision that is present among the bundle's D
   records — then that later revision is used, and the output's
   `revision_source` is `"bank_acknowledgment"` (otherwise
   `"in_force_at_acceptance"`; the field is on every finding-3
   output, null when no revision is used). Without a qualifying
   acknowledgment — none supplied, a stale one, or one naming a
   revision not present in the bundle — finding 3 is
   `not_established`: **the approval is not shown to be current**
   (reason `approval_not_shown_current`).
   **Pre-check, recorded before building:** applied naively, this
   rule would flip `central_BD_H1` finding 3 from `established` to
   `not_established`, contradicting the design's central table,
   because the v2 bundles hold no acknowledgment. Resolution: the
   existing B-and-D bundles **gain** an acknowledgment naming the
   revision used in v2 (rev 1 for `central_BD_*`,
   `case_amend_after`, `case_check_match_substituted`,
   `case_bank_other_execution`, `case_missing_keys`; rev 2 for
   `case_amend_before`), so their v2 verdicts are preserved and the
   rule bites only in the new cases below.
5. **The processor's statement is its own finding; the v2 receipt
   case's asserted findings 2 and 3 are withdrawn.** In receipt-only
   runs, findings 2 and 3 are `not_established` exactly as in the
   central D-only runs (`bank_record_absent`). A fifth finding,
   `processor_stated_destination`, appears in every output: when R
   states a destination and passes signature, role and linkage
   checks, its verdict is `asserted_match` or `asserted_mismatch`
   against the approval in force at R's `processed_at`, vouched by
   the processor, level `asserted`, with the stated and approval
   references. If D is absent: `not_established`
   (`destination_approval_absent`). If R states no destination:
   `not_established` (`receipt_states_no_destination`). It never
   changes findings 2 or 3. The compared-fields convention grows
   from four findings to all five, in every run.
   `case_receipt_destination_H1` now expects finding 2 and 3
   `not_established` and the processor finding `asserted_match`;
   `case_receipt_destination_H2` the same with `asserted_mismatch`.
   The `asserted_only` verdict is no longer produced by any run.
6. **Account references are issuer-scoped.** Every account reference
   (in D, B, R and V) is now `{"issuer": ..., "value": ...}`; the
   normal issuer is `"supplier-bank-ledger"` and the values keep the
   v2 strings. Finding value fields report the full structured
   reference — so the shapes of finding 2's
   `destination_account_ref`, finding 3's `approval_account_ref`,
   finding 4's `checked_account_ref` and the processor finding's
   references all change from strings to objects. Two references
   resolve equal iff issuer and value are equal, or a valid
   bank-signed `account_reference_mapping` record in the bundle maps
   one to the other.
7. **Finding 3 gains `counterfactual_at_booked_at`.** The field is
   present on every finding-3 output and is null except in
   `case_amend_between_acceptance_and_booking`, where it carries
   `{"verdict": "established", "label": "not_the_verdict",
   "approval_revision": 2}`: what the verdict would have been at
   booking, labelled as not the verdict. It is computed only when
   the revision in force differs between acceptance and booking —
   a difference produced by the acknowledgment (case
   `case_ack_later_revision`) does not create one.
8. **Checks grow from five to eight.** Checks 1–5 keep their v2
   meanings (1 signatures verify; 2 linkage consistent among the
   supplied records — now including C→M, D's supplier/mandate, and
   R's hash/execution linkage; 3 finding 2 determinable; 4 finding 3
   determinable apart from currency; 5 finding 4 determinable). New:
   6, no record is rejected for signer role or type mismatch; 7, a
   valid bank-sealed approval acknowledgment for this supplier and
   mandate is supplied, or no bank record is supplied; 8, the
   processor-stated finding is determinable. Consequences for
   existing runs' `checks_not_passed`: every run gains 8 unless the
   processor finding is determinable (the two receipt cases and
   only they pass 8); runs with a bank record and no acknowledgment
   (`central_B_*`) gain 7; `case_check_no_match_H2` goes from
   [3, 4] to [3, 4, 8]; `case_missing_keys` now lists all eight. Global failures (a
   configuration or signature failure, a required record absent, a
   closed mandate under another mandate) list all eight checks as
   not passed.
9. **All bundle bytes change.** Payloads gain `record_type`, B gains
   `accepted_at`, references become structured, and B-and-D bundles
   gain the acknowledgment record — so every signature and every
   bundle hash changes from v2. The byte-identity pairs (neither,
   D-only) and the bank-record reuse proof are unchanged in form.

### New cases (v3)

| Case | Expectation |
| --- | --- |
| `case_bank_signed_by_processor` — B signed with the processor's key in a B-and-D H1 bundle | F2, F3 **not established** (`signer_role_not_allowed_for_record_type`). F1 established. Checks not passed: 3, 4, 5, 6, 8 |
| `case_approval_signed_by_agent` — D signed with the agent's key in a B-and-D H1 bundle | F3 **not established** (role reason). F2 **established** (authorised). Checks: 4, 5, 6, 8 |
| `case_envelope_type_altered` — B's envelope type changed to "receipt", its signed type stays `bank_record` | F2, F3 **not established** (`envelope_type_differs_from_signed_type`). F1 established. Checks: 3, 4, 5, 6, 8 |
| `case_receipt_other_hash` — receipt-stated bundle, but R's `closed_mandate_ref` is the hash of a different closed mandate | Processor finding **not established** (`receipt_closed_mandate_ref_mismatch`). F2, F3 not established (`bank_record_absent`). Checks: 2, 3, 4, 5, 8 |
| `case_receipt_other_execution` — R carries another execution identifier | Processor finding **not established** (`receipt_execution_mismatch`). F2, F3 not established. Checks: 2, 3, 4, 5, 8 |
| `case_approval_other_supplier` — D names supplier `sup-999` in a B-and-D H1 bundle | F3 **not established** (`approval_supplier_mismatch`). F2 established. Checks: 2, 4, 5, 8 |
| `case_closed_mandate_other_mandate` — C names `mandate-9999` | **Every** finding **not established** (`closed_mandate_mandate_mismatch`); every check not passed |
| `case_amend_between_acceptance_and_booking` — D rev 2 (new account) effective 2026-11-20T10:03:00Z, after acceptance (10:02) and before booking (10:05); payment to the new account; acknowledgment names rev 1 | F3 **contradicted at acceptance** (rev 1 in force; approval rev 1, authorised account), `clock_used: accepted_at`, and `counterfactual_at_booked_at` = established / not_the_verdict / rev 2. F2 established (new account). Checks: 5, 8 |
| `case_ack_missing` — central B-and-D H1 bundle without the acknowledgment | F2 established. F3 **not established** (`approval_not_shown_current`). Checks: 5, 7, 8 |
| `case_ack_later_revision` — D rev 2 (new account) effective 2026-11-25, after acceptance; payment to the new account; acknowledgment names rev 2 | The acknowledgment's revision is used: F3 **established** against rev 2 (new account), `revision_source: bank_acknowledgment`, `clock_used: accepted_at`. Checks: 5, 8 |
| `case_issuer_mismatch_no_mapping` — D's reference has issuer `payer-ledger`, same value, no mapping record | F3 **not established** (`destination_reference_unresolved`). F2 established, reporting B's own reference. Checks: 4, 5, 8 |

A unit test (not a run) asserts that the issuer-mismatch bundle plus
a valid bank-signed `account_reference_mapping` makes finding 3
established.

### Proof list under v3

Finding 3 is `established` only in `central_BD_H1`,
`case_amend_before` and `case_ack_later_revision` — in each, B and D
are supplied and agree, and a qualifying acknowledgment is present.
It is never established from B alone or D alone, and never from the
processor's statement.

## Proofs required of the run

1. **Byte-identity, neither B nor D:** the H1 and H2 bundles are
   byte-identical, and so are the verifier outputs.
2. **Byte-identity, D only:** the H1 and H2 bundles are byte-identical,
   and so are the verifier outputs.
3. **Bank record reuse:** for each history, the B envelope in the B-only
   bundle is byte-identical to the B envelope in the B-and-D bundle.
4. **Finding 3 discipline:** across all runs, finding 3 is established
   only in `central_BD_H1` and `case_amend_before` — in each, both B
   and D are supplied and agree. It is never established from B alone
   or D alone.
5. **Rebuild:** building twice from clean `generated/` output produces
   byte-identical generated files (deterministic signing: `cryptography`,
   ECDSA/P-256/SHA-256 with RFC 6979 deterministic nonces,
   `deterministic_signing=True`).

## v0.4.0 corrections (supersede the v3 currency rule above)

1. **Approval in force, from the bank's authenticated history.** The
   acknowledgment no longer names a single "latest revision received".
   It is tied to the execution and states, as of the bank's acceptance
   time, each revision on file: revision number, digest of the
   payer-signed approval, and its effective time. The verifier derives
   the effective revision from that history: among the revisions on
   file, the one with the latest effective time not after acceptance.
   A revision effective after acceptance never governs the payment.
   If no revision is effective at acceptance, or the history is
   missing, or an entry does not match a supplied payer-signed
   approval (number, digest, effective time), finding 3 is not
   established. `revision_source` is `bank_acknowledged_history`.
   **Changed verdict:** `case_ack_later_revision` — v0.3.0 judged the
   payment against the later revision the bank acknowledged receiving
   and returned `established`; that was wrong. The later revision was
   effective only after acceptance, so the payment is judged against
   revision 1 and finding 3 is now `contradicted`.
2. **Amount linkage.** The verifier compares amount and currency
   across the closed mandate and the bank record; a difference fails
   the linkage and findings 2 and 3 are not established
   (`bank_amount_mismatch`). Control: `case_bank_amount_mismatch`.
3. **Acknowledgment checks.** The acknowledgment's signed type,
   supplier, mandate, execution and time (`as_of` must equal the
   bank-attested acceptance time) are each verified; each failure
   leaves finding 3 not established. Cases: `case_ack_wrong_type`,
   `case_ack_wrong_supplier`, `case_ack_wrong_mandate`,
   `case_ack_wrong_execution`, `case_ack_wrong_time`.
4. **Chain dependence.** Findings 1 and 3 require a verified mandate
   chain (open mandate payer-signed, closed mandate agent-signed, the
   closed mandate referencing the open one); finding 5 requires the
   closed mandate for its reference hash. If the chain does not
   verify, those findings are not established. Case:
   `case_chain_broken`.
5. **Payee check.** In the payee-check record, only `result` is the
   response body; the account reference, the name queried and the
   check time are fixture metadata, carried under `fixture_metadata`.
   Check 7 keeps its v3 scope (a valid acknowledgment for this
   supplier and mandate, or no bank record supplied); the execution,
   time and history conditions above are finding-3 conditions and are
   reported in finding 3's reason code, not in check 7.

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


## v0.5.0: times compared as instants; duplicate records (both builds)

Two defects, reported by an independent tester, fixed in both
builds. The expectations in this section were written before the
fix.

**Times.** No comparison of times as text anywhere. Every time
used in a comparison — the bank record's `accepted_at` and
`booked_at`, each approval's `effective_from`, the
acknowledgment's `as_of`, the receipt's `processed_at` — is
parsed to an instant and instants are compared. Two writings of
the same instant (a numeric offset, `Z`, fractional seconds)
compare equal. A time that is missing, unparseable, or carries
no zone offset is malformed: every finding that depends on it is
`not_established`, with reason `malformed_time:<field>` naming
the field (`accepted_at`, `booked_at`, `effective_from`,
`as_of`, `processed_at`). A missing `effective_from` never
defaults to an empty string.

Cases (simulated build; the bank pays the revision-2 account,
revision 1 names the authorised account, revision 2 names the
paid account):

- `case_time_offset_revision`: revision 2 effective one minute
  after acceptance, written `2026-11-20T07:03:00-03:00` (the
  instant 10:03:00Z). Finding 3 `contradicted` (revision 1
  governs at acceptance); the booking counterfactual names
  revision 2, `established`, labelled not the verdict.
- `case_time_zulu_revision`: the same instant written
  `2026-11-20T10:03:00Z`. Identical to
  `case_time_offset_revision` in every finding (both runs carry
  the same expectation entry).
- `case_time_fractional_revision`: revision 2 effective
  `2026-11-20T10:02:00.500Z`, just after acceptance. Finding 3
  `contradicted`, as above.
- `case_time_no_offset_revision`: revision 2 effective
  `2026-11-20T10:03:00`, no offset. Finding 3
  `not_established`, reason `malformed_time:effective_from`.
- `case_time_missing_effective_from`: revision 2 carries no
  `effective_from` at all (nor does its acknowledgment entry).
  Finding 3 `not_established`, reason
  `malformed_time:effective_from`.

**Duplicate records.** Where exactly one record of a type is
expected for an execution — bank record, receipt, payee-check
response, acknowledgment, closed mandate — and more than one
valid record of that type is supplied, the findings that depend
on that type are `not_established`, reason
`ambiguous: more than one record`. Two approvals carrying the
same revision number are treated the same way (findings 3 and
5). A duplicate closed mandate makes every finding
`not_established` with that reason, as a missing one does. The
order of records in a bundle never changes any finding: a unit
test shuffles every bundle's records and requires identical
output.

Cases (simulated build):

- `case_duplicate_bank_record_ab` and
  `case_duplicate_bank_record_ba`: two bank records for one
  execution (authorised destination, then substituted; and the
  reverse order). Findings 2 and 3 `not_established`, reason
  `ambiguous: more than one record`, in both orders.
- `case_duplicate_approval_revision`: two approvals, both
  revision 1, naming different accounts; the receipt states the
  authorised destination. Findings 3 and 5 `not_established`,
  reason `ambiguous: more than one record`.
- `case_duplicate_ack`: the same acknowledgment supplied twice.
  Finding 3 `not_established`, reason
  `ambiguous: more than one record`.
- `case_duplicate_receipt`: the same receipt supplied twice.
  Finding 5 `not_established`, reason
  `ambiguous: more than one record`.
- `case_duplicate_payee_check`: the same payee-check response
  supplied twice. Finding 4 `not_established`, reason
  `ambiguous: more than one record`.
- `case_duplicate_closed_mandate`: the same closed mandate
  supplied twice. Every finding `not_established`, reason
  `ambiguous: more than one record`.

No existing run's verdict changes.
