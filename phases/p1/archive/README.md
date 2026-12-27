# phases/p1/archive — Phase 1 Step 6, the archive track (documents, not compute)

Written 2026-12-26 (branch head `5cd8291`). Agent key `archive`. Nothing was sent to anyone; no third party was
contacted (CLAUDE.md rule 7). Every download sits outside the repo in the scratch directories
`dl_archive_1..5/` (untrusted) and was read with `python3 -I` scripts kept here. Notes: `research/archive.md`.

**Question (reports/phase1.md §6):** 21 acceptable prime-field candidates, 10 published, 11 skipped, and the four
binary runs skipped none. Does the documentary record show an editor choosing from a longer list, or a stated
selection criterion?

## Files

| file | what |
| --- | --- |
| `documents.json` | every document tried (80 entries): URL, outcome, HTTP status, sha256 of what was obtained, what it contains, what it decides |
| `x962-1997-11-17_curves.json` | the complete example-curve list of the 1997-11-17 X9.62 draft, parsed by script: 7 prime-field curves (seed, r, a, b, G, n, h, PDF pages) and the 20 binary-field seeds; the comparison with the pinned 1998 values and the census hits |
| `parse_1997_draft.py` | produces the file above from the draft's text layer and compares with `data/params/x962_examples.json` and `data/candidates/*.jsonl`; exits with `ALL PRIME EXAMPLES EQUAL 1998 PINNED: True` |
| `seedscan.py` | scans any text file for 160-bit seeds (5×8 hex groups) and reports every match against the 38,900 census seeds and the 10 pinned published seeds |
| `pdftext.py` | pypdf text-layer dump with page markers (run under `python3 -I` on the untrusted download) |
| `asks.md` | the outreach preparation: per source category, the one question that would decide the Phase 1 question, what each answer decides, what we offer. **Nothing has been sent.** |

Reproduce (text layer → table → comparison):

```
curl -sSL -o DL/x962-11-17-97.pdf https://archive.org/download/x962-11-17-97/x962-11-17-97.pdf
sha256sum DL/x962-11-17-97.pdf      # 0c231d5176fcf0b239b44732213d281b518a0e16cc6f13f7bd4039ec99807b6e
.venv/bin/python -I phases/p1/archive/pdftext.py DL/x962-11-17-97.pdf > SCRATCH/x962_1997.txt
python3 -I phases/p1/archive/parse_1997_draft.py SCRATCH/x962_1997.txt --write
python3 -I phases/p1/archive/seedscan.py SCRATCH/x962_1997.txt
```

## 1. Draft hunt — what was obtained and what each decides

### 1.1 ANSI X9.62 working draft, 1997-11-17 — OBTAINED `[FP]`
archive.org item `x962-11-17-97`, PDF sha256 `0c231d5176fcf0b239b44732213d281b518a0e16cc6f13f7bd4039ec99807b6e`
(matches the hash cited in the task), 591,731 bytes, 103 pages, cover "Accredited Standards Committee X9 November 17,
1997 … Working Draft … X9.62-199x". PDF metadata: title `Microsoft Word - X9-62-11-24-…`, created 1997-12-11 with
Acrobat Distiller 3.01 — i.e. the file is a Word document named for 24 Nov 1997, distilled on 11 Dec 1997, with the
17 Nov cover date. The public agent study (`registry/prior_art.yaml` `agent-study-2026`, item (c) "fetch, hash and pin
the 1997-11-17 draft") is thereby **reproduced**: same hash.

**Example curves (Appendix H, PDF pp. 97–101 / printed 89–93 for H.5; pp. 89–97 for H.4):**

| section | field | seeds | identical to 1998-09-20 J.4/J.5? |
| --- | --- | --- | --- |
| H.5.1 "3 Examples With a 192-bit Prime" | p192 | `3045AE6F…` (prime192v1, census index 139), `31A92EE2…` (v2, 6013), `C4696844…` (v3, 5228) | yes — p, seed, r, a, b, n, G all equal `[C]` |
| H.5.2 "3 Examples With a 239-bit Prime" | p239 | `E43BB460…` (prime239v1, 2185), `E8B40116…` (v2, 2320), `7D737416…` (v3, 3048) | yes `[C]` |
| H.5.3 "1 Example With a 256-bit Prime" | p256 | `C49D3608…` (prime256v1 = P-256, 1842) with the final base point (uncompressed x, y) | yes `[C]` |
| H.4.1–H.4.10 | 2^163…2^431 | 14 seeded curves + 6 with "seed = NO" (m = 176, 208, 272, 304, 368, 431) | the 21-seed set is identical (`seedscan.py`); H.4 header says 163/191/239/359 "generated verifiably at random", 176/208/272/304/368 "using the Weil Theorem", 431 "at random (but not using the method)" |

`seedscan.py` over the whole 1997 text (191 distinct 40-hex tokens) and the whole 1998 text (190): **exactly seven
tokens hit the census, and they are the seven published seeds.** No seed of a skipped candidate (prime239 36, 1562,
2491, 2682, 2863; prime192 2198, 5405; P-256 876) and no unknown seed appears in either draft.

**What this decides.** Between 1997-11-17 and 1998-09-20 the X9.62 example list did not change by a single curve.
"Dropped by an editor" is therefore **not supported for the X9.62 window after 17 Nov 1997**. It does *not* cover
May–Nov 1997: the prime192/prime239 streams ran on 1997-05-15/18 and the P-256 stream on 1997-08-16, and the
X9.62 primary author has stated publicly that the seeds were handed over "sometime in Fall 1997" (§2). The decisive
documents are therefore the drafts and submissions **between 1997-06-11 and 1997-11-17** — none is public (§1.3).

**Selection criteria text (F.3.2, PDF pp. 63–64 / printed 55–56) `[FP]`:** step 3 near-primality (`u = hn`, `h`
l_max-smooth, `n ≥ r_min`), step 4 MOV condition with `B ≥ 20` and the Anomalous condition, step 5 find a point of
order `n`. Notes: `r_min > 2^160`, `l_max` "typically … 255". **No upper bound on `n`, no "prime order", no length
rule** — the same as the 1998 A.3.2 (PROPOSAL Appendix B). The 1997 text also says (Note 5) "Cryptographically
suitable elliptic curves over fields as large as F_2^196 can be randomly generated in about 5 hours on a
workstation" — the point-counting cost the committee expected in 1997.

**Hash-length formula (F.3.3.b, PDF p. 65 / printed 57) `[FP]`:** "Let t = ⌈log2 p⌉, s = ⌊(t−1)/160⌋, and
h = t − 160·s. … 2. Compute H = SHA-1(SEED), and let c0 denote the bit string of length h bits obtained by taking
the h rightmost bits of H. 3. Let W0 denote the bit string of length h bits obtained by setting the leftmost bit of
c0 to 0. (This ensures that r < p.) 4. For i from 1 to s do: Compute Wi = SHA-1((SEED + i) mod 2^g). …" (OCR and
pypdf agree). This is **word-for-word the 1998 A.3.3.2** text. The prior-art item
`hash-length-formula-draft-difference` ("the 1997 and 1998 X9.62 drafts differ in the formula; one reproduces all
21 b values, the other only some") is **refuted for the 1997-11-17 / 1998-09-20 pair**; `research/x962.md` §4 already
showed this reading reproduces 10/10 published `b`. (The public PR that makes the claim may be comparing against the
FIPS 186-2 wording `w = l − 160v − 1`; it cannot be checked from here — its page is reachable only through a
summariser.)

### 1.2 ANSI X9.62 working draft, 1998-09-20 — pinned, plus two new copies `[FP]`
The safecurves mirror also serves the PostScript source `x9-62-09-20-98.ps` (sha256 `9399a905…`, 2.7 MB,
`%%CreationDate: 15:27 1/12/1999`, `%%Title: Microsoft Word - x9-62-09-20-`) and a GitHub-pages mirror
(`waybackscene.github.io`) serves a byte-identical PDF (`6cb44495…`). CiteSeerX's copy could not be fetched
(connection reset).

### 1.3 Earlier and intermediate drafts — NOT obtained; existence and dates attested
| draft date | attested by (fetched, hashed) | status |
| --- | --- | --- |
| 1996-06-21 | NIST SP 800-15 (Jan 1998) references, printed p. 4-2: "[X9.62] Working Draft … X9.62-199x … June 21, 1996" | not located anywhere public |
| 1997-01-15 | USPS IBIP Performance Criteria (draft 2000-02-23): "Working Draft, January 15, 1997" | not located |
| 1997-06-11 | De Win–Mister–Preneel–Wiener, ANTS-III 1998, ref. [A97] — second-hand (the public PR); Springer PDF: HTTP 503 | not located |
| **1997-11-17** | obtained (§1.1) | — |
| 1998-06-18 | draft-ietf-openpgp-ecc (Aug 1998) references: "ANSI X9.62 Working Draft, June 18, 1998"; also "IEEE P1363 Working Draft, July, 1998" and "X9.63 Working Draft, July 5, 1998" | not located |
| 1998-09-20 | pinned | — |
| X9.62-1998 approved Jan 1999 | search-engine snippet of a Feb-1999 FIPS 186 docket comment (not fetched: 502) | secondary |

Period context `[FP]`: the Certicom X9.F.1 slides at the 20th NISSC (Oct 1997) list "X9.62 ECDSA … (ballot)" and name
"Government – NSA, NIST, CSE" among the members — the draft was at letter ballot in autumn 1997, so the Fall-1997
curve submission went into a document that was being balloted, which is where ballot-comment files would record it.
An IETF ipsec message of 1998-03-08 (Certicom) says "The curves found in X9.62 are examples listed in an informative
appendix" — no hint of a longer list.

### 1.4 IEEE P1363 drafts — only an Annex-A excerpt obtained
`P1363/D9 Annex A` (1999-02-08, 10 pages, cinvestav course mirror, sha256 `33b559f5…`) contains no SEED and no example
curves. The D13 Annex A course mirror (just.edu.jo) is behind a WAF ("Request Rejected"). No full P1363 draft (D1–D13,
1997–1999) is on archive.org, the safecurves mirror, or Arquivo.pt (47 captures of `grouper.ieee.org/groups/1363/*`,
all 2011 or later). The original site is gone (404) and web.archive.org is unreachable from this sandbox. Jablon's
2001 overview (NIST-hosted) gives the timeline: first meeting Jan 1994, split into P1363/P1363a in 1997, first ballot
early 1999, approved Jan 2000. `[MU]` The approved IEEE 1363-2000 contains no example curves; whether any 1997–98
P1363 draft did is unverified (ask in `asks.md`).

### 1.5 X9F1 / P1363 mailing lists and minutes — not public
ASC X9's site has only a members-only document portal; the `stds-p1363` list archive lived on the dead grouper site.
Nothing found by search. This is an archivist question (`asks.md` §A).

### 1.6 The archive gap, by run
The X9.62 drafts can only ever bear on the runs whose curves were X9.62 examples: **prime192 (5 acceptable, 3
published, 2 skipped), prime239 (8/3/5), P-256 (2/1/1)** — 8 of the 11 skips. The **P-224 run (4/1/3)** and the
P-384/P-521 runs (1/1/0 each) never appeared in any X9.62 draft; their first public appearance is NIST's July 1999
recommendation ("generated and reviewed by the government"). For those, the only documentary route is NIST/NSA
(§2, FOIA).

## 2. Public statements on selection (quoted only where they bear on criteria or candidate count)

| source (fetched, sha256 in `documents.json`) | statement |
| --- | --- |
| NIST, Recommended Elliptic Curves for Federal Government Use, July 1999, §1.4 `[FP]` | "Pseudo-random curves are those whose coefficients are generated from the output of a seeded cryptographic hash. … The pseudo-random curves are generated via the SHA-1 based method given in the ANSI X9.62 and IEEE P1363 standards." (FIPS 186-2 App. 6 repeats this.) No count of seeds, no actor named. |
| NIST CSRC page, Aug 1999 (mirror) `[FS]` | "These curves have been generated and reviewed by the government and include key sizes that are commensurate with the AES …" |
| NIST SP 800-186 (2023) App. C.2.1.1 `[FP]` | "The NIST prime curves were generated using the procedure in Appendix C.3.1 with hdigest = 160 and SHA-1 … 2. The parameter b was derived in a hard-to-invert way … from a pseudorandom Seed value so that the following conditions were satisfied simultaneously: a. 4a³ + 27b² ≠ 0 …; b. The curve has prime order n, which implies that h = 1; and c. The curve satisfies the cryptographic criteria in Appendix C.1." — the first NIST text to state **prime order** as a condition (2023; absent from X9.62 1997/1998 and FIPS 186-2). No history section on 1997–99. |
| NIST briefing to the Committee of Visitors, 2014-05-29 (D. Moody slides) `[FP]` | "Curve Selection … 1) Select a seed and generate the elliptic curve 2) Check if curve is secure against known attacks. If vulnerable, go to step 1 and repeat. Note: Very likely need to choose many seeds. The curves were generated by the NSA. The seeds and curve parameters are published." |
| NIST VCAT report, July 2014, COV meeting summary `[FP]` | "a set of 15 recommended elliptic curves generated by NSA … The NIST curves were generated from a seed using a one-way function (SHA-1), following an algorithm described in ANS X9.62. NIST has verified that this is how the parameters were generated. … **While NIST could not say how many seeds were attempted during the generation process**, the presenter noted that the research community is still not aware of any sufficiently large class of weak curves to make this practical." |
| NIST COV briefing book, 2014 `[FP]` | "three sets of curves generated using the algorithms in the ANS X9.62 and IEEE P1363 standards. However, the provenance of the curves was not fully specified …" |
| NIST ECC workshop page, 2015 `[FP]` | "The provenance of the curves was not fully specified, leading to recent public concerns …" |
| X9.62 primary author, quoted on the Weis post (2023) `[FS]` | "Jerry Solinas did provide the seeds to me sometime in Fall 1997. At the time, I was the primary author of the ANSI X9.62 ECDSA standard, and Jerry was attending the standards meetings as an NSA representative. I don't know if Jerry selected the seeds himself, but in any case he was the person who contributed the seeds to the ANSI standards committee." |
| NSA representative's 2014 emails to a researcher, quoted on the same post `[FS]` | "We built all the seeds via hashing (SHA-1, I think) from the ASCII representation of a humorous message. … I believe there was a counter rather than multiple hashing … It was Bob Reiter who actually wrote the code, and he doesn't remember the details either. Nor were we able to find archives from so long ago." — note this recollection (a hashed phrase) is contradicted by the 2026 drand48 result; the "counter" and "code written by a second person" are consistent with a program run. |
| Weis post, FOIA note `[FS]` | "In 2018, I tried to submit FOIA requests to both NIST and the NSA for any documents related to the choice of elliptic curves over prime fields. NIST claimed they had no documentation and the NSA ceased responding." |
| Koblitz–Menezes, "A Riddle Wrapped in an Enigma" (2015/2016) | **not obtainable from this sandbox** (eprint 403; no author mirror found). Known second-hand to discuss the NSA representative's role (p. 8). The user can download it from a browser. |
| NIST FOIA release to the COV (5 zips, 110 PDFs) `[FP]` | checked: entirely ANSI X9.82 / SP 800-90 / Dual_EC_DRBG material (2003–2007); **nothing on 1997–99 curve selection**. Of interest to Phase 4-DualEC: "Section A.2.1 Generating Alternative P,Q.pdf", "Presentation DualEC DRBG.pdf", "Dual_EC_DRBG-ANS X9.82, Part 3 Draft March 2004.pdf". |

Net: no public NIST/NSA statement names a selection criterion beyond X9.62's, and NIST has said on the record
(2014) that it does not know how many seeds were attempted — consistent with NIST never having held a candidate list.

### FOIA avenues (preparation only — the user decides)
Previous attempts (2018, public): NIST "no documentation"; NSA no response. What is different now: the generator,
the exact run timestamps and the candidate indices are known, so a request can name records precisely instead of
"documents related to the choice of elliptic curves". Request language (role-level; addresses on the agencies' FOIA
pages, `documents.json` ids `nist-foia-page`, `foia-gov`):

* **NIST (DoC FOIA, NIST FOIA Office):** "All records, 1997-01-01 to 2000-02-15, concerning the selection, receipt,
  review or verification of the elliptic curves published in 'Recommended Elliptic Curves for Federal Government Use'
  (July 1999) and FIPS 186-2 Appendix 6, including: any list of candidate curves or candidate SEED values; the
  transmittal from NSA of the curve parameters; drafts of the July 1999 document and of its Appendix 6; the FIPS
  186 revision docket comments received in response to the 1998-12-15 Federal Register notice (98-33167) that
  mention elliptic curves; and NIST's own verification records referred to in the 2014 COV summary ('NIST has
  verified that this is how the parameters were generated')." Add the ten seeds and the six `srand48` timestamps
  as identifiers so a records search can match them.
* **NSA (NSA/CSS FOIA Office; portal reachable from a browser, not from this sandbox):** "Records of the generation
  of the elliptic-curve domain parameters contributed to ANSI X9F1 (X9.62) in autumn 1997 and to NIST in 1999,
  including source code, run logs, candidate lists and acceptance/rejection notes of the program that produced the
  published SEED values from `srand48()` seeded with the Unix times 863711343, 863966734, 871002724, 871696354,
  872952608 and 891607927 (1997-05-15 … 1998-04-03 UTC), and correspondence with ANSI X9F1 or NIST about which
  candidate curves to publish." A second, narrower request: "the point-counting software and its output for the
  curves over the 192-, 224-, 239-, 256-, 384- and 521-bit NIST/X9.62 primes, 1997–1998".
* Expect exemptions (b)(3)/(b)(1) from NSA; the value of a NIST request is a records search tied to the 1999
  transmittal, which the 2018 request did not name.

## 3. Outreach preparation
`asks.md`. Nothing sent.

## 4. Suggested registry/prior-art updates (for the lead; `registry/` is not this agent's directory)
* `agent-study-2026` reverify item (c): done — the 1997-11-17 draft is fetched and hashed (`0c231d51…`); its curve
  list equals the 1998 list; add the hash to `data/params/SOURCES.json` (owner: x962) as `x962-1997-draft`.
* `hash-length-formula-draft-difference`: `claimed-positive-unverified` → **refuted** for the 1997-11-17 vs
  1998-09-20 pair (identical F.3.3.b / A.3.3.2 text; the 1998 reading reproduces 10/10).
* `blocked_sources`: add link.springer.com (503), citeseerx (reset), eprint (403 confirmed again), nsa.gov (403),
  archive.org Wayback availability API (429); note that `archive.org/download` and `archive.org/metadata` work.
* New prior-art row: the VCAT/COV 2014 statement "NIST could not say how many seeds were attempted" (primary
  source, sha256 `d22e14c8…`).

## 5. What is blocked from this sandbox (and what the user can do from a browser)
web.archive.org (every endpoint), eprint.iacr.org (Koblitz–Menezes 2015/1018), CiteSeerX, Springer (De Win 1998,
the 1997-06-11 citation), the GitHub page/API of the public agent-study repository, IETF mail-archive *search*,
nsa.gov, the just.edu.jo P1363 D13 Annex A mirror, Google Groups (sci.crypt June 1999 posts on the NIST
announcement). The two items most worth a browser fetch: Wayback captures of
`http://grouper.ieee.org/groups/1363/P1363/draft.html` and `…/private/` (1998–2000) — the P1363 draft register and
possibly the X9.62 drafts of 1997-01-15/06-11 that the IEEE group mirrored for its members — and eprint 2015/1018.
