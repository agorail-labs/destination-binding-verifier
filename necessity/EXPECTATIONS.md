# Necessity suite — expectations, written before the code

Version 0.6.0. Built on destination-binding-verifier v0.5.1, unchanged:
the verifier, the fixture builder and both existing case suites are not
modified. Everything here is simulated, on the same simulated keys,
parties, accounts and payment as the existing fixture. No model was
used; nothing was spent; nothing is pushed or tagged.

## What the suite shows

For each field (a)–(e): two bundles, W1 and W2, valid under the
existing rules, that differ only in that field's value and in
signatures (and acknowledgment digests) that necessarily follow from
it. A projection removes the field, and anything derived only from
it, from every record. The projected bundles must be byte-identical.
The full verifier's destination-match finding
(`destination_matched_approval_in_force`) must differ between W1 and
W2. Run on a projected bundle, the verifier must return
`not_established` — never `established` and never `contradicted`.

If, for any field, the projected bundles cannot be made identical or
the two verdicts do not differ, that field is not necessary as
defined, and the suite reports that as the result for the field.

Three further cases (D1–D3) are determinacy cases, not necessity
pairs: one bundle each where two stated rules give different
verdicts. They show that a rule is needed. They show nothing about
any field.

## Common construction

Unless a case says otherwise, a bundle holds the existing fixture's
records: the open mandate, the closed mandate and the receipt (the
builder's `base`), a bank record, the payer's destination approvals,
and the bank's approval acknowledgment. Accounts: AUTH is the
originally approved account (`ACCTREF-AUTH-4c91`), NEW is revision
2's account (`ACCTREF-NEW-61bd`), SUB is another account
(`ACCTREF-SUB-8e02`). Revision 1 approves AUTH, effective
2026-11-01T09:05:00Z. The bank's acceptance time is
2026-11-20T10:02:00Z and booking 2026-11-20T10:05:00Z unless the
case varies the acceptance time. The verifier's stated rule for the
approval in force is: the greatest revision effective not later than
the bank-attested acceptance time, judged on the bank-acknowledged
history.

Projections: a projection deletes the named field wherever it
occurs. It also deletes, wherever they are computed over content
that included the field, the values derived from that content: the
envelope signature, and the acknowledgment digest of an approval
(which is a digest of the approval's payload). Signatures differ
between W1 and W2 only because the signed content differs in the
field; the comparison that matters is of the projected signed
content, and the projection states plainly which derived values it
removes. Records untouched by a projection keep their signatures,
which are identical in W1 and W2 because their payloads are.

## (a) The effective time of an approval revision

Revision 2 approves NEW. The acknowledgment lists revisions 1 and 2
in both bundles. The booked destination is NEW in both. Issue-side
facts are the same; only revision 2's `effective_from` differs.

- W1: revision 2 effective 2026-11-15T00:00:00Z, before acceptance.
  Expected verdict: **established** (revision 2 in force; booked NEW
  is the approved account).
- W2: revision 2 effective 2026-11-25T00:00:00Z, after acceptance.
  Expected verdict: **contradicted** (revision 1 in force; it
  approves AUTH, not NEW).

Projection: remove `effective_from` from every approval payload and
from every acknowledgment entry; remove the acknowledgment digests
(digests of approval payloads, which contained the field); remove
the signatures of the approval and acknowledgment envelopes.
Expected: projected bundles byte-identical — **yes**. Verdict on
the projection: **not_established**.

## (b) What the bank held at acceptance

Revision 2 approves NEW, effective 2026-11-15T00:00:00Z — before
acceptance — in both bundles. The booked destination is NEW in
both. Only the acknowledgment's `revisions_on_file` differs.

- W1: the acknowledgment lists revisions 1 and 2.
  Expected verdict: **established**.
- W2: the acknowledgment lists revision 1 only.
  Expected verdict: **contradicted** (the bank-attested history in
  force at acceptance is revision 1, which approves AUTH).

Projection: remove `revisions_on_file` from the acknowledgment
payload, and the acknowledgment's signature (computed over it). The
payer's approvals themselves are not the field under test and stay.
Expected: projected bundles byte-identical — **yes**. Verdict on
the projection: **not_established** (no bank-attested history).

## (c) The bank's acceptance time

Revision 2 approves NEW, effective 2026-11-20T10:03:00Z. The
acknowledgment lists revisions 1 and 2 in both. The booked
destination is NEW in both; booking is 2026-11-20T10:05:00Z in
both. Only the acceptance time differs. The acknowledgment's `as_of`
restates the acceptance time by construction (an acknowledgment
whose `as_of` disagreed with the acceptance time would be a
different, invalid bundle), so it changes with it; that is stated
here plainly rather than hidden.

- W1: accepted 2026-11-20T10:02:00Z, before revision 2 takes
  effect. Expected verdict: **contradicted** (revision 1 in force).
- W2: accepted 2026-11-20T10:04:00Z, after revision 2 takes effect.
  Expected verdict: **established** (revision 2 in force).

Projection: remove `accepted_at` from the bank record and `as_of`
from the acknowledgment (the same fact, stated twice), and the
signatures of those two envelopes. Expected: projected bundles
byte-identical — **yes**. Verdict on the projection:
**not_established** (no acceptance time to judge against).

## (d) The booked destination

The existing central pair, in the same form. One revision only:
revision 1 approves AUTH, effective 2026-11-01T09:05:00Z; the
acknowledgment lists revision 1. Only the bank record's
`destination_account_ref` differs.

- W1: booked to AUTH, the approved account.
  Expected verdict: **established**.
- W2: booked to SUB, another account.
  Expected verdict: **contradicted**.

Projection: remove `destination_account_ref` from the bank record
and the bank record's signature. Expected: projected bundles
byte-identical — **yes**. Verdict on the projection:
**not_established**.

## (e) The approved destination in the payer's approval

One revision only, effective 2026-11-01T09:05:00Z. The booked
destination is NEW in both bundles. The acknowledgment lists
revision 1 in both; its digest follows the approval's payload and
therefore differs. Only the approval's `account_ref` differs.

- W1: the approval approves NEW, the booked account.
  Expected verdict: **established**.
- W2: the approval approves AUTH.
  Expected verdict: **contradicted**.

Projection: remove `account_ref` from the approval payload, the
acknowledgment digest of that approval (derived from its payload),
and the signatures of the approval and acknowledgment envelopes.
Expected: projected bundles byte-identical — **yes**. Verdict on
the projection: **not_established**.

## Determinacy cases — a rule is needed, not a field

D1, reference event. Revision 2 approves NEW, effective
2026-11-20T10:03:00Z — after acceptance (10:02) and before booking
(10:05). The acknowledgment lists revisions 1 and 2; booked NEW.
Rule ACCEPTANCE (the verifier's stated rule; judge at the bank's
acceptance time): revision 1 in force, expected verifier verdict
**contradicted**. Rule BOOKING (judge at the booking time):
revision 2 in force, expected verdict under that rule
**established**. The two rules differ on one bundle; a rule for the
reference event is needed.

D2, equal effective times. Revisions 1 and 2 are both effective
2026-11-15T00:00:00Z; revision 1 approves AUTH, revision 2 approves
NEW; the acknowledgment lists both; booked NEW. Rule
HIGHEST-REVISION (the verifier's stated rule): revision 2 governs,
expected verifier verdict **established**. Rule LOWEST-REVISION:
revision 1 governs, expected verdict under that rule
**contradicted**. A tie rule is needed.

D3, record order. The bundle holds two approval records that both
claim revision 2, effective 2026-11-15T00:00:00Z: one approves NEW,
one approves AUTH. Revision 1 approves AUTH (effective
2026-11-01T09:05:00Z); booked NEW; the acknowledgment lists
revision 1 and the NEW revision-2 approval. Rule FIRST-RECORD (the
first revision-2 record governs): **established**. Rule
LAST-RECORD: **contradicted**. The verifier's stated rule treats
duplicate revisions as ambiguous: expected verifier verdict
**not_established**, for both orders of the two records. A rule for
record order and duplicates is needed; the verifier's is the
ambiguity rule.

For D1 and D2, the alternative rule's verdict is computed by the
suite's own small restatement of the governing-revision rule with
the one stated change (reference time, or tie-break), over the
bank-acknowledged history and the booked destination. It is
labelled as the alternative rule's verdict wherever it appears; it
is not a verifier output.
