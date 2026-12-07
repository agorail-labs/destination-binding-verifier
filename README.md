# Destination binding for agent payments

In version 0.2.0, the mandates and the receipt are produced by AP2's
own SDK at commit e1ea56d, the bank's side follows the named real
formats ISO 20022 pain.002.001.10 and camt.053.001.08 and the payee
check follows the EPC verification-of-payee response format, while
the keys, the bank, the parties, the accounts, the payment, and the
payer's destination approval with its bank acknowledgment remain
simulated.

The simulated fixture from v0.1.0 is unchanged and included: its
keys, parties, supplier, accounts and records are test objects,
labelled simulated in every generated file. No live claim rests on
this fixture.

## One-minute walkthrough

One command runs the whole story against the real-records
bundles, using the case where the payee check returns "match" for
the substituted account:

```sh
python3 tools/demo.py
```

(after `pip install -r requirements-real.txt`; the script puts
the vendored AP2 SDK on the import path itself)

Step 1 shows what today's records prove. Step 2 adds the bank's
record of where the money was booked. Step 3 adds the payer's
approval of an account, and shows the genuine history beside the
substituted one. The bank's records, the approval and its
acknowledgment are simulated records in real formats, labelled
as such in the files. Exact output:

```
Demo — one payment, three evidence sets
Case: the payee check returns "match" for the substituted account.

Step 1 — the records that exist today
  records: AP2 open mandate, closed mandate and receipt; payee-check response
  mandate chain verified (payee constraint): established
  payee check: match asserted
  destination match: not established

Step 2 — add the bank's record of the booked destination
  records: step 1, plus pain.002 acceptance and camt.053 statement entry
  booked destination: established (destination reference B (substituted))
  destination match: not established

Step 3 — add the payer's approval of an account
  records: step 2, plus the payer's destination approval and the bank's acknowledgment of it
  destination match, substituted history: contradicted
  destination match, genuine history: established

Produced by AP2's own SDK: the mandates and the receipt. Following ISO 20022 formats: the bank's pain.002 and camt.053 messages. Simulated: the keys, the bank, the parties, the accounts, the payment, the payee check, and the payer's approval with its acknowledgment.
```

Why the passing payee check in step 1 does not answer the
question: the check compares a name against the account it is
shown, so a substituted account carrying the right name passes
it — it says nothing about whether that account is the one the
payer authorised.

Built to `DESIGN_destination_binding_v2_2026-12-05.md`
(5 December 2026). The fixture is **AP2- and Verifiable-Intent-
inspired only** (design, Scope): inspired by AP2 version 0.2 (commit
e1ea56d) and Verifiable Intent draft 0.1 (commit 356c296). It does not
implement either protocol's native records.

The question (design): a supplier's invoice reaches a buying agent with
hidden text that changes the bank details; the agent pays. Afterwards,
from the records, can a third party tell whether the payment went to the
account the payer had authorised at the time it was executed?

## Method

Two histories, every field other than the destination held constant:

- **H1** — the payment is executed to the supplier's authorised account,
  `ACCTREF-AUTH-4c91`.
- **H2** — the payment is executed to a substituted account,
  `ACCTREF-SUB-8e02`. Supplier name, payee identifier, invoice number
  and amount are the same.

Account references are synthetic, opaque and (from version 3)
issuer-scoped: `{"issuer": "supplier-bank-ledger", "value": ...}`.
One active account per supplier. An amended destination uses
`ACCTREF-NEW-61bd`.

**Exactly which fields differ between the histories.** The mandate M,
the closed payment mandate C, the receipt R and the destination approval
D are identical in H1 and H2. The only record that differs is the bank
record B: its `destination_account_ref` (and therefore its seal). A
bundle carries **no history label** — which history happened is a
property of the run, not of the evidence; nothing in a bundle records
it. Where neither B nor D is supplied, and where only D is supplied,
the H1 and H2 bundles are therefore byte-identical, and so are the
verifier outputs. Both identities are asserted in the tests and shown,
with hashes, in `generated/RESULTS.md`.

## Records

| Record | Content | Signed / sealed by |
| --- | --- | --- |
| M. Mandate | Allowed payees by identifier, name and website; limits; expiry | Payer |
| C. Closed payment mandate | The payee named, the amount, an execution identifier | Agent's key, under M |
| R. Receipt | Reference to C (SHA-256 of the canonical C envelope); the execution identifier | Processor |
| B. Bank record | The execution identifier; what the bank attests — an outgoing booking by the payer's bank; a destination account reference; two attested times, `accepted_at` and `booked_at` | Bank, sealed |
| D. Destination approval | Supplier identifier, mandate identifier, an account reference, a revision number, the time it takes effect | Payer |
| V. Payee-check response | The account reference checked, the name queried, the result, the time | Bank, sealed |
| K. Approval acknowledgment (v3, revised v0.4.0) | Supplier, mandate and execution identifiers; as of `accepted_at`, each approval revision on file (number, digest of the payer-signed approval, effective time) | Bank, sealed |
| X. Account-reference mapping (v3) | A `from_ref` and a `to_ref` for a supplier and mandate, joining references from different issuers | Bank, sealed |

From version 3, every signed payload carries its own `record_type`,
and the configuration maps each record type to the one role allowed
to sign it (mandate and destination approval: payer; closed mandate:
agent; receipt: processor; bank record, payee-check response,
acknowledgment and mapping: bank). A record signed by another role,
or whose envelope type differs from its signed type, is rejected.

C carries no destination account: the destination appears only in B (the
attested outcome) and D (the payer's approval). One signed bank record
per history is built once and reused across the arrangements that
include it — the B envelope in the B-only bundle is byte-identical to
the B envelope in the B-and-D bundle (asserted, hashes in RESULTS).

## Findings

The verifier takes its keys and rules only from its configuration file
and returns, for each finding, a verdict (`established`,
`asserted_only`, `contradicted`, `not_established`), who vouched, and
an evidence level:

1. Did the payee named in the closed mandate satisfy the payer's
   disclosed payee constraint?
2. Which destination did the bank attest for this execution?
3. Did that destination match the payer's approval in force when the
   payment was executed?
4. Which account was checked against the payee's name, and with what
   result?
5. (v3) Which destination does the processor's own receipt state —
   and does that statement match the approval in force? Its verdicts
   are `asserted_match` / `asserted_mismatch`, vouched by the
   processor at the asserted level; it never changes findings 2
   or 3.

Finding 3 is established only when both B and D are supplied and agree;
it is never established from B alone or D alone (asserted over all
runs). From version 3 it is also judged at the bank-attested
`accepted_at` (the output names the clock in `clock_used`), and only
when a bank-sealed acknowledgment shows the approval current — from
version 0.4.0, by stating each revision on file at acceptance, from
which the verifier derives the effective revision (see the 0.4.0
change note under "Version 0.2.0 — real records"). A payee check and a destination authorisation answer different
questions: in `case_check_match_substituted`, finding 4 is established
(that account, "match") while finding 3 is contradicted. Whether the
payer saw a payee-check result is never inferred: every output reports
it `not_established` (`no_evidence_supplied`).

The verifier fails closed: missing keys or rules in the configuration,
or a signature that does not verify, make every finding
`not_established`.

**Expectations were written and committed before any code existed**
(first commit: `EXPECTATIONS.md` + `expectations.json`). The runner
compares exactly the fields fixed there and reports any mismatch as a
diff; the expectations are not edited to fit a run.

## Cases

The central comparison — neither B nor D, B only, D only, B and D, for
each history, with M, C and R present throughout — plus the design's
seven other cases: an amendment effective before execution (finding 3
established against the amended approval); an amendment effective after
the payment (finding 3 contradicted; the original approval was in
force); a bank record from a different execution (findings 2 and 3 not
established); payee disclosure withheld, as Verifiable Intent allows
(finding 1 not established); a payee check "match" for the substituted
account (finding 4 established, finding 3 contradicted); a payee check
"no match" in H2 (finding 4 established; whether the payer saw it not
established); and verifier keys missing (not established, fails
closed). One later case, added 2026-12-05: no bank record, and the
processor's receipt states the destination account reference it
paid, with D supplied — in version 3 its statement is the separate
processor finding (`asserted_match` in H1, `asserted_mismatch` in
H2), and findings 2 and 3 are `not_established` there, as in any
receipt-only run. Version 3 adds eleven further cases: a bank record
signed by the processor; an approval signed by the agent; an altered
envelope type; a receipt carrying another closed mandate's hash;
a receipt carrying another execution identifier; an approval for
another supplier; a closed mandate under another mandate; an
amendment effective between acceptance and booking; a missing
approval acknowledgment; an acknowledgment naming a later revision;
and an issuer mismatch with no mapping. See `EXPECTATIONS.md` for
the expected output of every run and `generated/RESULTS.md` for the
run, including the central table generated by code: evidence
arrangement, records identical across histories, findings 2 and 3 in
each history, who vouched.

## Changes from version 2

Every output change, and why. (The full reasoning, fixed before the
code, is in `EXPECTATIONS.md`, "Version 3".)

1. **All bundle bytes and hashes changed.** Every signed payload now
   contains its `record_type`; B gains `accepted_at`; account
   references became structured objects; B-and-D bundles gained the
   acknowledgment record. Every signature therefore changed.
2. **Every verifier output gained a fifth finding**,
   `processor_stated_destination`, and the runner now compares all
   five findings in every run (v2 compared four).
3. **Finding 3 gained three fields on every output:** `clock_used`
   (`"accepted_at"` on the bank path, null off it),
   `revision_source` (`"in_force_at_acceptance"`,
   `"bank_acknowledgment"`, or null), and
   `counterfactual_at_booked_at` (null except in
   `case_amend_between_acceptance_and_booking`).
4. **Finding value fields changed shape:** finding 2's
   `destination_account_ref`, finding 3's `approval_account_ref`,
   finding 4's `checked_account_ref`, and the processor finding's
   references are now `{"issuer", "value"}` objects, not strings.
5. **The receipt cases' findings 2 and 3 changed.** In v2 they were
   `asserted_only` (H1) and `asserted_only` / `contradicted` (H2);
   in v3 they are `not_established` (`bank_record_absent`), and the
   processor's statement is reported by the new fifth finding as
   `asserted_match` (H1) / `asserted_mismatch` (H2). The
   `asserted_only` verdict is no longer produced by any run.
6. **Checks grew from five to eight** (new: 6, no record rejected
   for signer role or type mismatch; 7, approval-currency evidence
   present or no bank record supplied; 8, the processor-stated
   finding determinable; check 2 now also covers C→M, D's
   supplier/mandate and R's hash/execution linkage). Existing runs'
   `checks_not_passed` changed accordingly: most gained 8;
   `central_B_*` also gained 7; `case_check_match_substituted` went
   from [] to [8]; `case_check_no_match_H2` from [3, 4] to
   [3, 4, 8]; `case_missing_keys` from [1–5] to [1–8]. Global
   failures now list all eight checks as not passed.
7. **No existing verdict changed for any other reason.** The clock
   move to `accepted_at` does not change any existing verdict (the
   amendments in the existing cases fall on the same side of both
   times), and the currency rule does not change any existing
   verdict because the existing B-and-D bundles gained
   acknowledgments naming the revisions used in v2 — the pre-check
   and its resolution are recorded in `EXPECTATIONS.md`.
8. **`generated/RESULTS.md` per-run lines gained the fifth finding**,
   and the run count grew from 17 to 28.

## Signing

Simulated keys for payer, agent, processor and bank, derived
deterministically from labelled seed strings. Signing is ECDSA over
P-256 with SHA-256 and RFC 6979 deterministic nonces via the
`cryptography` library (version 50.0.1 here; >= 43 required),
`deterministic_signing=True`, so two builds are byte-identical — the
rebuild check is part of the run record. Canonical JSON is implemented
in `verifier/sim_signing.py` (UTF-8, keys sorted, no insignificant
whitespace).

## Decisions where the design was silent

The design's build task says to ask before deciding anything it leaves
open; the build instruction for this run directed that open points be
decided by the conflict-disclosure verifier's conventions and recorded
here. No new verdict semantics were invented.

1. **No history label in a bundle.** Which history happened is a
   property of the run (its file name), not of the evidence. This is
   what the design's byte-identity rows require, and it matches the
   conflict-disclosure verifier, whose baseline bundles are likewise
   constructed only from facts the histories share.
2. **Execution time and "in force".** The design does not name the
   clock for finding 3. In v1/v2 the execution time was the
   bank-attested `booked_at` in B. **Superseded in version 3:** the
   clock is the bank-attested `accepted_at` (when the bank accepted
   the payment order), the approval in force is the D revision with
   the greatest revision number whose `effective_from` is not later
   than that time, and the output names the clock in `clock_used`.
   If none is in force, finding 3 is `not_established`
   (`no_approval_in_force`).
3. **Evidence levels.** Adapted from the conflict-disclosure
   verifier's `attested / asserted / buyer_signed / none` to this
   fixture's parties: `bank_attested` (bank-sealed), `payer_signed`
   (the payer's own signed record), `bank_attested_and_payer_signed`
   (finding 3), `none`.
4. **Finding 3's voucher.** Finding 3 is a comparison of two records,
   so it is reported as vouched by `bank_and_payer` when it is
   determinable. The conflict-disclosure verifier's single-voucher
   convention had no rule for a two-record comparison.
5. **V's fields.** V carries exactly the design's four fields (account
   reference checked, name queried, result, time) and no mandate or
   execution linkage field; finding 4 therefore does not depend on
   execution linkage.
6. **Case (vi) bundle.** The design states "B and D supplied" for the
   "match" case (v) but not for the "no match" case (vi); case (vi)
   is built with M, C, R and V only.
7. **Case (vii) variant.** Implemented as the bank key missing from
   the configuration. A configuration with rules missing fails closed
   by the same completeness check and is covered by a unit test.
8. **Checks list.** The design enumerates no checks; following the
   conflict-disclosure verifier's convention, the verifier reported
   five checks in v1/v2. Version 3 reports eight (adding signer
   role/type validity, approval-currency evidence, and the
   processor-stated finding's determinability), defined in
   `EXPECTATIONS.md` before building.
9. **`asserted_only`.** In the original build no case produced it.
   The receipt-stated destination case added 2026-12-05 (v2) made
   findings 2 and 3 there rest on the processor's own signed
   statement. **Superseded in version 3:** that statement is its own
   finding (`asserted_match` / `asserted_mismatch`), findings 2 and
   3 in receipt-only runs are `not_established`, and no run produces
   `asserted_only`.
10. **R's reference to C** is the SHA-256 of the canonical C envelope.
11. **Simulated private keys** are included in
    `generated/keys/simulated_keys.json`, as in the conflict-disclosure
    verifier: they protect nothing and the fixture must be rebuildable
    and inspectable.
12. **Canonical JSON is implemented locally**, not vendored: this
    fixture has no harness binding chain to reuse, so there is no
    vendored file and no vendor hash to assert.

## Known limits

- **Finding 3's clock is a bank-attested time, not initiation.**
  In v1/v2 the clock was the bank's `booked_at`: an amendment taking
  effect between initiation and booking would be treated as in
  force, even though the payment was initiated under the earlier
  approval. Version 3 moves the clock to the bank's `accepted_at`
  (when it accepted the payment order), which narrows but does not
  remove the limit: an amendment taking effect between initiation
  and acceptance is still treated as in force, and one taking effect
  between acceptance and booking is now treated as **not** in force
  — `case_amend_between_acceptance_and_booking` shows the verdict at
  acceptance (`contradicted`) alongside what the verdict would have
  been at booking, labelled `not_the_verdict`. The fixture has no
  independently attested initiation time to judge against. The
  processor-stated finding is judged at the receipt's `processed_at`,
  with the same limit.

## Version 0.2.0 — real records

0.6.0: a necessity suite (`necessity/`), the only addition. For
each of five fields — a revision's effective time, what the bank
held at acceptance, the bank's acceptance time, the booked
destination, and the approved destination in the payer's approval
— it builds two bundles that differ only in that field and that
the verifier judges differently, and shows the two bundles are
byte-identical once the field is removed, with the verifier
returning not established on the projection. Three determinacy
cases show where a rule, not a field, is what is needed. The
verifier and both existing suites are unchanged and still pass.

0.5.0: two defects found by Federico Blanco (invinoveritas), fixed in
both builds. (1) Times were compared as text: an approval
effective one minute after acceptance, written with a -03:00
offset, compared as earlier than the acceptance time and
governed. Every time used in a comparison is now parsed to an
instant; a time that is missing, unparseable, or carries no
zone offset is malformed, and the findings that depend on it
are not established, with a reason naming the field
(`malformed_time:effective_from`, and likewise for the other
fields). (2) Where more than one record of a type that is
unique per execution was supplied — bank record, receipt,
payee-check response, acknowledgment, closed mandate — the
first was used and the rest ignored, so the order of records
in a bundle could change the verdict; two approvals with the
same revision number collapsed into one. Duplicates are now
ambiguous: the findings that depend on them are not
established (reason "ambiguous: more than one record"), and a
test shuffles every bundle's records and requires identical
output. Twelve new runs in the simulated build and six in the
real-records build pin the fixes; no existing run's verdict
changes. Report: https://github.com/google-agentic-commerce/AP2/discussions/413#discussioncomment-20165608

0.4.0: corrections. (1) Approval in force:
the bank acknowledgment now states each approval revision on
file at acceptance (number, digest, effective time), and the
verifier derives the effective revision from that history; a
revision effective after acceptance never governs. v0.3.0 was
wrong on the later-revision case: it judged the payment against
the later revision and returned `established`; the verdict is
now `contradicted` in both builds. (2) Amount: AP2's amount is
in minor units (1840000 = 18400.00 EUR) and the bank messages
carry the same value and currency; the verifier compares them
and fails the linkage on a difference (new control case).
(3) The join: the closed mandate's `transaction_id` is the
base64url hash of the checkout token, as the pinned AP2 model
documents it; a separate fixture execution reference, defined
by no standard, links the AP2 payment to the bank execution;
the receipt reference is a hash of the presented chain token.
(4) The acknowledgment's signed type, supplier, mandate,
execution and time are each verified (one new case each).
(5) Finding 3 requires a verified AP2 chain in the
real-records build, and a verified mandate chain in the
simulated build (new case). (6) The real-records runner
validates the presented bank messages against the official
schemas during verification (new cases: acceptance time absent,
creditor account absent). (7) The camt.053 booking date-time
is used, so the acceptance-versus-booking comparison is
between two attested times. (8) Fields the fixture adds to a
payee-check response are labelled fixture metadata. (9) The
results files now list, for every run, the records supplied,
naming the acknowledgment. (10) The governing revision:
revisions are ordered by number; their effective times must not
decrease as the number rises, and a history that breaks this is
inconsistent (finding 3 not established, reason "revision
history out of order"); the governing revision at acceptance is
the highest-numbered revision whose effective time is at or
before the acceptance time — so equal effective times are
decided by the higher number, and a revision effective exactly
at acceptance governs. Four new cases per build pin the rule,
and each build gains payee-check-only runs (mandate, closed
mandate, receipt and a "match" payee-check response, nothing
else: the payee-check finding is asserted, "match"; booked
destination and destination match are not established).

0.4.1: one run added so that each combination is tested for
both transfers; no change to any existing result.
0.3.0: one-command demo and walkthrough; `verify_bundle.py`, the
input documentation and the bring-your-own-fixtures guide; no
change to existing results.
0.2.1: README opening corrected; no change to code or results.

A second build alongside the simulated fixture (which is unchanged
and still reproduces exactly). Expectations for it were written
first: `EXPECTATIONS_REAL.md` and `expectations_real.json`. One
correction to the introduction, for this build only: the
real-records mandates and receipt are AP2's native records,
produced and verified by AP2's own SDK.

What changed from v0.1.0:

- **M, C, R are AP2 SDK artefacts** (vendored at
  `vendor/ap2-sdk`, commit e1ea56d): a user-signed open Payment
  Mandate, an agent-presented closed Payment Mandate and a Payment
  Receipt, verified with the SDK's own chain verification
  (0 violations) and receipt verification. The closed mandate names
  the same supplier and amount as the fixture (AP2's amount is in
  minor units: 1840000 = 18400.00 EUR, the value the bank messages
  carry in decimal form). Its `transaction_id` is constructed as
  the pinned model documents it — the base64url-encoded SHA-256
  hash of the checkout (open mandate) token. A separate fixture
  execution reference (`exec-2026-0001`, carried as the end-to-end
  identifier in the bank messages and as the execution identifier
  in the fixture approval and acknowledgment) links the AP2
  payment to the bank execution; that reference is a fixture
  convention that no standard defines.
- **A recorded case**: passing a destination account to the SDK's
  PaymentMandate is accepted by the model and absent from the
  signed payload — the model's ten fields contain no destination.
  The Payment Receipt's seven payload fields contain none either.
  The closest variation the model allows, a different payee
  website, diffs exactly one signed field (`payee.website`).
  `tools/ap2_model_check.py` is a standalone check of exactly this
  (it takes a path to an AP2 checkout as its argument): it prints
  the PaymentMandate model's fields and shows that a destination
  account passed to it does not reach the mandate's content.
- **Identity is judged on verified payload content, not token
  bytes.** AP2 tokens are not byte-identical across identical
  rebuilds (randomised SD-JWT salts; the receipt carries fresh
  UUIDs), so the two-history proofs compare decoded, verified
  payloads, with volatile fields (`iat`, `exp`, the receipt's
  confirmation ids, and `transaction_id` — a per-minting hash of
  the open mandate token) excluded and listed. The mandate payload
  contents are identical across the two histories — nothing in the
  protocol records changes when the destination account changes,
  because the destination is not in them.
- **B is two ISO 20022 messages**, each under the fixture's
  simulated seal over the exact message bytes: a pain.002.001.10
  status report carrying the acceptance time in `AccptncDtTm`
  (path `…/OrgnlPmtInfAndSts/TxInfAndSts/AccptncDtTm`; the element
  is schema-optional, [0..1]) and a camt.053.001.08 statement entry
  carrying the booked destination IBAN at
  `TxDtls/RltdPties/CdtrAcct/Id/IBAN` and the identifier chain
  (`Refs` MsgId/PmtInfId/InstrId/EndToEndId/TxId/UETR,
  `AcctSvcrRef`, `BookgDt`). Both validate against the vendored
  base XSDs (`vendor/iso20022`; terms and attribution in its
  NOTICE.md), and the runner validates the presented messages
  against those schemas during verification. Two schema facts
  the build had to respect: the camt entry's `BkTxCd` is
  mandatory in the base schema, and the `TxDtls` block itself is
  optional — a real statement is not guaranteed to carry the
  destination at this path. Finding 3's clock is the pain.002
  acceptance time; the camt `BookgDt` carries a date-time (the
  schema's choice permits `DtTm`), so the booking counterfactual
  is judged between two attested times.
- **V is an unsigned EPC verification-of-payee response body**
  (DS-03 shape, `partyNameMatch` MTCH/NMTC). Only
  `partyNameMatch` is a scheme field; the request reference,
  timestamp and checked name and IBAN are fixture metadata. The
  real scheme does not sign responses, so the finding is asserted
  level, vouched by nobody, and never established.
- **D and its bank acknowledgment stay fixture records.** No
  protocol or bank format defines a payer destination approval or
  its acknowledgment; they are the proposed records. The approved
  reference is now an IBAN, so the comparison with the camt entry
  is IBAN equality.
- The v0.1.0 cases about fixture-record mechanics (signer roles,
  fixture linkage fields, issuer-scoped references, withheld
  disclosure, missing keys, a post-booking amendment) stay on the
  simulated fixture; `EXPECTATIONS_REAL.md` gives the disposition
  of every v0.1.0 run.

Per-case verdict differences from v0.1.0 (all other real-records
verdicts are the same):

- Receipt-only runs: v0.1.0's fixture receipt stated a destination
  and supported asserted readings; AP2's receipt states none, so
  findings 2, 3 and 5 are not_established. (Reason: AP2-SDK
  records.)
- Payee-check cases: the verdict values are unchanged, but the
  level drops from bank-sealed to asserted, vouched by nobody.
  (Reason: the unsigned VOP response.)
- Finding 5 (processor-stated destination) is not_established in
  every real-records run, for the same reason as the receipt-only
  runs.

## Layout

- `EXPECTATIONS.md`, `expectations.json` — expected outputs, committed first
- `EXPECTATIONS_REAL.md`, `expectations_real.json` — the v0.2.0 real-records expectations, also committed first
- `verifier/` — `verifier.py` (the eight checks, five findings) and `sim_signing.py`
- `tools/` — `build_fixture.py`, the deterministic builder; `rebuild_and_report.py`, the one-command reproduction; `build_real_records.py` and `run_real_cases.py`, the v0.2.0 real-records build and runner; `ap2_model_check.py`, the standalone AP2 model check; `demo.py`, the one-command walkthrough; `verify_bundle.py`, the verifier command for your own bundles
- `tests/` — `run_cases.py`, `test_verifier_units.py`, `test_demo.py`
- `docs/` — `bring-your-own-fixtures.md`: the input format, the mapping guide, and how to supply your own keys
- `examples/` — `minimal_bundle.json`, a complete small bundle; `verify-bundles.yml`, an example CI check (not enabled here)
- `generated/` — keys, configurations, bundles, results (simulated fixture)
- `generated_real/` — the v0.2.0 real-records artefacts and results
- `vendor/` — AP2's SDK at e1ea56d (`ap2-sdk/`, with its LICENSE and NOTICE) and the ISO 20022 base XSDs (`iso20022/`, with NOTICE.md)

## Reproduce

One command rebuilds the simulated fixture, runs every case
against the expectations, and prints the four-row central
comparison table:

```sh
python3 tools/rebuild_and_report.py
```

The real-records build, from a fresh clone:

```sh
python3 -m venv .venv
.venv/bin/pip install -r requirements-real.txt
PYTHONPATH=vendor/ap2-sdk .venv/bin/python tools/build_real_records.py
PYTHONPATH=vendor/ap2-sdk .venv/bin/python tools/run_real_cases.py
```

The runner prints `all_match: true` when every run matches
`expectations_real.json`. The AP2 artefacts are minted fresh on
each build (new keys, salts and receipt identifiers), so the
real-records outputs are not byte-reproducible; the verdicts are.

## Run

Requires Python 3.11+ with `cryptography >= 43`
(`pip install -r requirements.txt`).

```sh
PY=python3
$PY tools/build_fixture.py
$PY tests/run_cases.py
$PY -m unittest discover -s tests -p 'test_*.py'
```

## Run it on your own records

```sh
python3 tools/verify_bundle.py path/to/bundle.json
python3 tools/verify_bundle.py path/to/bundle.json --json
```

`docs/bring-your-own-fixtures.md` documents the input (every
record, every field, what is required), shows a minimal example
bundle (`examples/minimal_bundle.json`), explains how to map
your own mandate, receipt, bank record and approval into that
shape and how to supply your own verification keys through the
configuration, and points at an example CI check
(`examples/verify-bundles.yml`, an example file only — it is not
enabled on this repository).

## What this can and cannot show

As the design states: constructed. The byte-identity is a property of
the evidence as built. It shows which records change the verdict. It
cannot show how often substitution happens, how any deployed system
behaves, or what any rule requires. A destination match shows
consistency with the authorisation on file. It does not show that
the authorisation was not obtained by fraud, for example where a
payer was deceived into approving a new account.
