# Necessity suite — destination-binding-verifier 0.6.0

For each of five fields, this suite shows by construction that the
verifier cannot do without it: two bundles that are byte-identical
once the field is removed, and that the full verifier judges
differently while the field is present. Three further cases are
determinacy cases: they show that a rule is needed (for the
reference event, for equal effective times, and for record order),
not that a field is.

Everything is simulated, on the existing fixture's simulated keys,
parties, accounts and payment. The verifier and both existing case
suites are unmodified; this directory is the only addition in
0.6.0.

## Run it

```sh
python3 necessity/run_necessity.py
```

(Use a Python with `cryptography >= 43`, as the fixture requires.)
The command rebuilds every bundle deterministically, runs the
verifier on each W1, each W2 and each projected bundle, compares
every outcome with `expectations.json` — written before the code,
with its reasoning in `EXPECTATIONS.md` — and exits 0 only if all
of it matches. It writes `bundles/`, `results.json` (including, for
each pair, the exact paths at which W1 and W2 differ) and
`RESULTS.md` (the results table).

## The projection convention

A projection deletes the field wherever it occurs, and also deletes
the values derived from content that contained it: the envelope
signature, and the acknowledgment digest of an approval (a digest
of the approval's payload). Signatures differ between W1 and W2
only because the signed content differs in the field; the
comparison that matters is of the projected signed content. Each
projection is stated in full in `EXPECTATIONS.md` and in
`results.json`.
