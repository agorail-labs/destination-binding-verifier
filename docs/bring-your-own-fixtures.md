# Bring your own fixtures

How to run the verifier (`verifier/verifier.py`, via
`tools/verify_bundle.py`) on records of your own, in your own
environment, with your own keys.

```sh
python3 tools/verify_bundle.py path/to/bundle.json
python3 tools/verify_bundle.py path/to/bundle.json --json
python3 tools/verify_bundle.py path/to/bundle.json \
    --config path/to/your_config.json
```

Text output prints the five findings with their evidence level
and who vouches for them; `--json` prints the full verifier
output. The exit code is 0 when the bundle was verified (whatever
the findings) and 1 when the input cannot be read or is
malformed. The verifier fails closed: a record that is present
but invalid (bad signature, wrong signer for its type, payload
record type not matching its envelope) is rejected, and the
findings it would have supported fall to `not_established`.

## The input: a bundle

A bundle is one JSON object:

| field | required | notes |
|---|---|---|
| `records` | yes | a list of signed record envelopes (below) |
| `case`, `arrangement`, `history` | no | labels, copied into the output |
| `_simulation` | no | a label; the fixture's own bundles carry one |

Each record is an envelope:

| field | required | notes |
|---|---|---|
| `record_type` | yes | one of the types below |
| `signer` | yes | a role name; the configuration's role map must assign this role to this record type |
| `payload` | yes | the record's fields; `payload.record_type` must equal the envelope's |
| `signature` | yes | a signature over the canonical form of the payload, verifiable with the signer's configured public key |

### Record types and their payload fields

**`mandate`** (signer: payer) — the payer's authorisation.
Required: `mandate_id`, `disclosed_payees` (a list of payee
objects with `id`, `name`, `website`), `payee_disclosure`
(`"disclosed"` or `"withheld"`), `limits` (`max_amount`,
`currency`), `expiry`, `issued_at`.

**`closed_payment_mandate`** (signer: agent) — the execution
instruction. Required: `mandate_id`, `execution_id`, `payee`
(same shape as above), `amount`, `currency`, `invoice_number`,
`issued_at`.

**`receipt`** (signer: processor) — the processor's statement.
Required: `mandate_id`, `execution_id`, `closed_mandate_ref`
(the hash of the closed mandate it answers), `status`,
`processed_at`. Optional: `destination_account_ref` — finding 5
reports what the processor stated, at asserted level, only when
this field is present.

**`bank_record`** (signer: bank) — the bank's attestation of the
booking. Required: `mandate_id`, `execution_id`,
`destination_account_ref` (`{"issuer": ..., "value": ...}`),
`accepted_at`, `booked_at`, `amount`, `currency`, `attestation`.
The `amount` and `currency` must match the closed mandate's;
a difference fails the linkage and findings 2 and 3 are not
established.

**`destination_approval`** (signer: payer) — the proposed record:
the payer's approval of one destination for one supplier.
Required: `mandate_id`, `supplier_id`, `account_ref` (same shape
as `destination_account_ref`), `revision` (integer),
`effective_from`.

**`approval_acknowledgment`** (signer: bank) — the bank's
statement, as of its acceptance time and tied to the execution,
of each approval revision it holds. Required: `mandate_id`,
`supplier_id`, `execution_id`, `as_of` (the bank record's
`accepted_at`), and `revisions_on_file`: a list of
`{"revision", "digest", "effective_from"}`, where `digest` is the
SHA-256 of the canonical form of the payer-signed approval with
that revision. The verifier derives the effective revision from
this history: among the revisions on file, the one with the
latest `effective_from` not after acceptance. A revision
effective after acceptance never governs the payment.

**`payee_check_response`** (signer: bank) — a payee-name check
result. Required: `result` (`"match"` or `"no_match"`) and
`fixture_metadata` carrying `account_ref`, `name_queried` and
`checked_at` — only `result` is the response body; the rest is
fixture metadata. Whatever its result, this record supports
asserted-level findings only.

Which records a bundle needs depends on the question: the
verifier judges each finding from the records present, and a
missing record leaves its finding `not_established` — that is
the point of the exercise. `examples/minimal_bundle.json` is a
complete small bundle (mandate, closed mandate, receipt, bank
record, approval, acknowledgment) that verifies with every
central finding established.

## Mapping your own records into this shape

- **Your mandate** becomes `mandate` + `closed_payment_mandate`:
  the authorisation (who may be paid, up to what) and the
  instruction for one execution. Link them with `mandate_id`;
  link everything for one execution with `execution_id`.
- **Your receipt** becomes `receipt`; put the hash of your closed
  mandate in `closed_mandate_ref`. If your receipt states a
  destination, map it to `destination_account_ref` and expect
  finding 5 to report it as asserted, not established.
- **Your bank record** is whatever your account-servicing
  institution attests about the booking: the destination account
  reference, the acceptance time and the booking time. Both
  times matter — finding 3 is judged at the acceptance time.
- **Your approval** becomes `destination_approval` +
  `approval_acknowledgment`. If your process has no approval
  record, that absence is itself the result: finding 3 stays
  `not_established`, which is the gap this fixture demonstrates.
- **Account references** are issuer-scoped objects
  (`{"issuer": ..., "value": ...}`). If two issuers name the same
  account differently, the configuration's role map can carry an
  `account_reference_mapping` record, signed by the bank, that
  states the equivalence; without it, different issuers do not
  resolve to the same account.

## Supplying your own keys

The configuration file (default
`generated/config/verifier_config.json`) carries:

- `keys`: for each role (`payer`, `agent`, `processor`, `bank`),
  a `public_key` object in the format `verifier/sim_signing.py`
  uses (an EC P-256 JWK: `kty`, `crv`, `x`, `y`). Replace these
  with your own public keys; the verifier never sees a private
  key — signing happens wherever you produce your records.
- `role_map`: which role must sign each record type. Keep it
  aligned with your own signing arrangements; a record signed by
  the wrong role is rejected.
- `rules`: `approval_in_force` (how the approval in force at
  acceptance is selected), `one_active_account_per_supplier`,
  `require_disclosed_payee`.

Point `--config` at your configuration and the same verifier
runs on your records unchanged.

## Checking bundles in CI

`examples/verify-bundles.yml` is an example GitHub Actions
workflow: it runs the verifier over a folder of bundles and
fails when a bundle's destination-match verdict differs from the
expected verdicts file. It is an example to copy into your own
repository; it is not enabled on this one.
