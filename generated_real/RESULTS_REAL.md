# Real-records results (v0.2.0)

Runs matching expectations: 17/17
Recorded-case checks: {'destination_field_absent': True, 'payee_variation_diff': True}
Protocol checks: {'chain_violations_zero': True, 'receipt_verified': True, 'payloads_identical': True, 'token_bytes_differ': True, 'xsd_all_valid': True}

- rr_ack_later_revision: {'mc': 'established', 'f2': 'established:C', 'f3': 'established', 'f4': 'not_run', 'f5': 'not_established'}
- rr_ack_missing: {'mc': 'established', 'f2': 'established:A', 'f3': 'not_established', 'f4': 'not_run', 'f5': 'not_established'}
- rr_amend_before: {'mc': 'established', 'f2': 'established:C', 'f3': 'established', 'f4': 'not_run', 'f5': 'not_established'}
- rr_amend_between: {'mc': 'established', 'f2': 'established:C', 'f3': 'contradicted', 'f4': 'not_run', 'f5': 'not_established', 'f3_counterfactual_at_booking': 'would_be_established'}
- rr_bank_other_execution: {'mc': 'established', 'f2': 'not_established', 'f3': 'not_established', 'f4': 'not_run', 'f5': 'not_established'}
- rr_central_BD_A: {'mc': 'established', 'f2': 'established:A', 'f3': 'established', 'f4': 'not_run', 'f5': 'not_established'}
- rr_central_BD_B: {'mc': 'established', 'f2': 'established:B', 'f3': 'contradicted', 'f4': 'not_run', 'f5': 'not_established'}
- rr_central_B_A: {'mc': 'established', 'f2': 'established:A', 'f3': 'not_established', 'f4': 'not_run', 'f5': 'not_established'}
- rr_central_B_B: {'mc': 'established', 'f2': 'established:B', 'f3': 'not_established', 'f4': 'not_run', 'f5': 'not_established'}
- rr_central_D_A: {'mc': 'established', 'f2': 'not_established', 'f3': 'not_established', 'f4': 'not_run', 'f5': 'not_established'}
- rr_central_D_B: {'mc': 'established', 'f2': 'not_established', 'f3': 'not_established', 'f4': 'not_run', 'f5': 'not_established'}
- rr_central_neither_A: {'mc': 'established', 'f2': 'not_established', 'f3': 'not_established', 'f4': 'not_run', 'f5': 'not_established'}
- rr_central_neither_B: {'mc': 'established', 'f2': 'not_established', 'f3': 'not_established', 'f4': 'not_run', 'f5': 'not_established'}
- rr_check_match_substituted: {'mc': 'established', 'f2': 'established:B', 'f3': 'contradicted', 'f4': 'match_asserted', 'f5': 'not_established'}
- rr_check_no_match: {'mc': 'established', 'f2': 'established:B', 'f3': 'contradicted', 'f4': 'no_match_asserted', 'f5': 'not_established'}
- rr_receipt_only: {'mc': 'established', 'f2': 'not_established', 'f3': 'not_established', 'f4': 'not_run', 'f5': 'not_established'}
- rr_seal_altered: {'mc': 'established', 'f2': 'not_established', 'f3': 'not_established', 'f4': 'not_run', 'f5': 'not_established', 'seal_check': 'failed'}
