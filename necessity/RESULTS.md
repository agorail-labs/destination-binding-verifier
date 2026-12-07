# Necessity suite — results

Built on destination-binding-verifier v0.5.1, verifier unmodified. Expectations were written before the code (EXPECTATIONS.md, expectations.json). Verdicts are the destination-match finding (`destination_matched_approval_in_force`).

| Field | W1 verdict | W2 verdict | Projected bundles identical | Verdict on the projection | Necessary as defined |
|---|---|---|---|---|---|
| (a) effective time of a revision | established | contradicted | yes | not_established | yes |
| (b) what the bank held at acceptance | established | contradicted | yes | not_established | yes |
| (c) the bank's acceptance time | contradicted | established | yes | not_established | yes |
| (d) the booked destination | established | contradicted | yes | not_established | yes |
| (e) the approved destination in the approval | established | contradicted | yes | not_established | yes |

Determinacy cases (a rule is needed, not a field):

| Case | Rule 1 | Verdict | Rule 2 | Verdict |
|---|---|---|---|---|
| D1 reference event | acceptance time | contradicted | booking time | established |
| D2 equal effective times | highest revision | established | lowest revision | contradicted |
| D3 record order | first / last record | established / contradicted (order-dependent) | verifier: duplicates ambiguous | not_established in both orders |

all_match: true
