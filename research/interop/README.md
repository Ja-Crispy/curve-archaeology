# ECDSA signature interoperability

This is a standalone functional check of two installed signature providers. It makes no claim about parameter origins, generator history, key strength or the project's research gates.

## Protocol recorded before the first run

Run OpenSSL and Java SunEC in both signing directions using the named curves P-256, P-384 and P-521 with SHA-256, SHA-384 and SHA-512 respectively. Use DER signatures and PEM public keys containing SubjectPublicKeyInfo. Generate fresh signing and unrelated same-curve keys for each direction and curve.

For each pairing, sign four messages including an empty message, UTF-8 text with mixed line endings, all 256 byte values and a binary message spanning 8 KiB. The opposite provider must accept the original and separately reject a one-byte message change, a one-bit signature change, a different public key and a different digest. This gives 24 expected acceptances and 96 expected rejections. A broken subprocess or key import is an error. It cannot count as a successful rejection.

## Run

Use a POSIX environment with JDK 21 and OpenSSL 3 on PATH. From the repository root run

```sh
java research/interop/Interop.java
```

The program exits nonzero on any mismatch or execution error. Rows contain counts and runtime versions. No network access, external packages or existing keys are required. All OpenSSL files are temporary and Java private keys stay in memory. Only the expected outcomes are repeatable since keys and signatures are fresh on each run.
