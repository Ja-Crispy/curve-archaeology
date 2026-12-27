# Outreach preparation — Phase 1 (the skipped candidates). NOTHING HAS BEEN SENT.

Prepared 2026-12-26 by the archive agent for the user's decision (CLAUDE.md rule 7: the agent contacts no one; the
user decides on any outreach). Roles and public venues only; no personal contact details. Each ask is the minimal
question that would move the Phase 1 question, with what each possible answer decides and what we can offer.

**The question in one line.** Six `srand48(t)` runs of 1997–98 produced 21 prime-field candidates that pass every
criterion in the X9.62 text (prime order, MOV, `bitlen(n) ≤ bitlen(p)`); 10 were published and 11 passed over —
prime239 run: indices 36, 1562, 2491, 2682, 2863 skipped (2185, 2320, 3048 published); prime192 run: 2198, 5405
skipped (139, 5228, 6013 published); P-256 run: 876 skipped (1842 published); P-224 run: 777, 1485, 5736 skipped
(7026 published). The four binary runs (B-233/283/409/571) skipped nothing. Every deterministic curve feature and
every process model tested so far fails with controls (`reports/phase1.md`). The 1997-11-17 and 1998-09-20 X9.62
drafts carry exactly the seven published example curves (`phases/p1/archive/README.md` §1.1), so if a longer list
ever existed it was **before 17 Nov 1997** or **outside X9.62** (the P-224 run, April 1998 → NIST 1999).

**What we can offer in return (all already public-safe, no secrets):** the frozen 38,900-candidate census with
SHA-256 manifest (`data/candidates/`); the binary-run enumeration showing zero skips (`phases/p1/binary/`); the
pre-registered rule families and mechanism tests with controls (`phases/p1/families/`, `phases/p1/mechanism/`); the
1997-11-17 draft comparison (`phases/p1/archive/x962-1997-11-17_curves.json`); reproduction scripts.

---

## A. Standards-body archivists — ASC X9 (secretariat; X9F1 working group records)
Public venue: ASC X9 (the X9F1 working group; the secretariat was the American Bankers Association in 1997–98).

**Ask (one question):** "In the X9F1 document register, meeting minutes or letter-ballot files between May 1997 and
November 1997, is there any X9.62 working draft or contribution that lists a 192-, 239- or 256-bit prime-field
example curve whose SEED is *not* one of these seven: 3045AE6F…, 31A92EE2…, C4696844…, E43BB460…, E8B40116…,
7D737416…, C49D3608…? In particular: the drafts dated 1997-01-15 and 1997-06-11 (cited in period documents) and
the contribution that first introduced the prime-field examples (autumn 1997)."

**Secondary asks:** (1) a copy, or the table of contents and the example-curve appendix, of the 1997-01-15 and
1997-06-11 drafts; (2) the ballot-comment file on X9.62 from the 1997–98 letter ballot (any comment proposing to add,
drop or replace an example curve); (3) whether the X9F1 minutes record who presented the prime-field curves and
whether a selection was made in the meeting.

**What each answer decides:**
* A draft or contribution lists a seed that is in our skipped set (e.g. prime239 index 36 `seed` from the census
  file) → the program accepted it and a human dropped it: Phase 1 closes as "editorial choice"; the dropped seed's
  index tells us which half of the list was presented.
* It lists a 192/239/256-bit seed that is **not** in the census at all → a second generation stream existed; new
  Phase 2-style target (recover its generator/timestamp).
* The earliest contribution already has exactly the seven → the filter acted before submission, inside the
  generating organisation; the X9F1 route is exhausted and the answer can only come from the NSA-side records or
  people (C/F).
* No records survive → documented negative; nothing further from this route.

## B. IEEE Standards Association — P1363 working-group records (the group is disbanded; IEEE SA holds archives)
**Ask:** "Does any IEEE P1363 draft between D1 (1997) and D13 (November 1999), or the `stds-p1363` reflector
archive for 1997–1999, contain example elliptic-curve domain parameters over prime fields (a SEED with a 192-, 239-
or 256-bit prime), and can the draft register (`P1363/draft.html`) and the `private/` directory listing of
`grouper.ieee.org/groups/1363` as of 1998–2000 be provided?" (Our mirror check: the safecurves mirror holds only the
X9.62 draft of 1998-09-20 from that `private/` directory; the IEEE group evidently mirrored X9.62 drafts for its
members, so the 1997 drafts may have sat there too.)

**Decides:** a P1363 draft with prime-field examples beyond the seven → same as A's first bullet; no examples
anywhere (the expected answer) → P1363 is not a route and the registry can record it as such.

## C. The Anthropic authors (the 2026 "ecdsa-curve-origins" post)
Public venue: the research post and its two printed scripts.

**Ask:** "When you enumerated the `srand48` streams, did you see the same 21 acceptable prime-field candidates we
list (indices above), and did you find any document, correspondence or statement explaining why ~half were not
published? Specifically: (i) is the '7 discarded `zrandom` draws' before each May-1997 base point tied to a
primality call in your reconstruction (we find `zprobprime(n,7)` consumes exactly 7 draws)? (ii) did you test the
four **binary** runs for skipped candidates (we find none skipped — is that consistent with your enumeration)?"

**Decides:** a document they hold → ends the question; "no, same numbers, no explanation" → confirms the public
record is exhausted and the binary-run constraint is new (worth stating in the write-up); a disagreement on the 21
→ a census discrepancy to resolve before anything else (rule 5).

## D. The bounty organiser (the "seeds bounty"/"seeds solved" posts)
**Ask:** "Did any bounty submission or follow-up correspondence (with the solvers, NIST or former standards
participants) produce documentary evidence about the unpublished acceptable candidates — a candidate list, a run
log, or a stated criterion — beyond the 'roughly twice as many valid seeds as published' observation? Has anyone
with first-hand knowledge of the 1997 program commented since October 2026?"

**Decides:** yes → obtain and pin it; no → the route is closed; also useful: whether the organiser is willing to
host or forward a precise archival question to standards-committee alumni (the user decides).

## E. The public agent-study author(s) (the October 2026 audit of the 1997 selection evidence)
Public venue: the public repository's pull request on "skipped NIST seed curves and 1997 selection evidence".

**Ask (three precise checks):** (1) "Your 1997-11-17 draft hash — does it equal
`0c231d5176fcf0b239b44732213d281b518a0e16cc6f13f7bd4039ec99807b6e` (archive.org item `x962-11-17-97`)?"
(2) "You report that 'the 1997 formula matches all 21 coefficients' while 'the 1998 formula matches 4/10
published' — which two texts were compared? We find F.3.3.b (1997-11-17, PDF p. 65) and A.3.3.2 (1998-09-20)
word-for-word identical and reproducing 10/10 published `b`; is your '1998 formula' the FIPS 186-2 `w = l−160v−1`
wording?" (3) "Did you obtain the De Win–Mister–Preneel–Wiener 1998 paper's reference [A97] text (the 1997-06-11
draft citation) and any copy of the 1997-01-15 draft?"

**Decides:** (1) same hash → one document, no variant; different → two 1997 PDFs exist, compare curve lists.
(2) clarifies or retracts the formula claim in `registry/prior_art.yaml`. (3) a copy of either earlier draft is the
single most valuable document for Phase 1.

## F. Academic historians and surviving participants of the standard (by role; public venues)
Roles: the X9.62 primary author (who has stated publicly that the seeds arrived "sometime in Fall 1997"); the
Certicom participants who ran the X9F1 ballot and posted X9.62 example curves to IETF lists in 1998; the NIST
editors of the July 1999 recommendation and FIPS 186-2; the former NSA participants in X9F1 / P1363 (one is named
in public as the programmer of the seed code); authors of published histories of ECC standardisation.

**Ask to the X9.62 editor (the one that decides most):** "When the prime-field seeds reached you in Fall 1997, were
they exactly the seven that appear in the 17 Nov 1997 draft (3×192, 3×239, 1×256, with base points), or a longer
list from which the examples were chosen — and did the P-256 base point arrive with the seed?"
**Decides:** "exactly seven" → the filter is on the generating side (NSA program or its operator), the X9F1 route is
closed, and any FOIA must target the NSA records; "a longer list" → editorial choice; if the editor recalls the
reason (e.g. 'we took the first three that verified', 'the smallest `n`', 'one per field we could count') that is the
Phase 1 answer and can be tested against the census at once.

**Ask to the NIST 1999 editors:** "For the July 1999 recommendation, did NIST receive candidate lists or only the
final parameters for P-224/P-384/P-521, and does NIST hold the transmittal?" **Decides:** whether a NIST FOIA can
find anything at all (the 2014 COV summary suggests NIST never held a candidate count).

**Ask to the programmer's colleagues / NSA alumni (only through a public venue or the user):** "Was there a
second check after point counting — a random-point order test, a second primality routine, or a review by a second
person — that rejected about half of the prime-order curves but none of the binary ones?" **Decides:** the
mechanism class (M2/M5 in `reports/phase1.md`) that no public number can decide.

---

### Ordering suggestion (the user decides)
1. Browser fetches that need no contact: Wayback captures of `grouper.ieee.org/groups/1363/P1363/draft.html` and
   `/private/` (1998–2000); eprint 2015/1018. 2. E (cheap, public, resolves a prior-art discrepancy). 3. A (the only
   source that can show a longer list in the X9.62 window). 4. F (the editor's one question). 5. NIST FOIA with the
   precise language in `README.md` §2; NSA FOIA last.
