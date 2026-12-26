"""X9.62 / FIPS 186 verifiable curve generation, prime and binary.

Modules: params (pinned constants), prime (seed -> b over GF(p), acceptance
criteria), gf2m + binary (GF(2^m), Gaussian normal basis, seed -> b),
ec + basepoint (A.3.1/D.3.1 reference), dsa_fips186 (DSA example cross-check).
Run `python3 -m x962.test_x962` from the repository root.
"""
