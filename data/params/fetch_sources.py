#!/usr/bin/env python3
"""Fetch (or verify) the primary-source documents and write SOURCES.json.

    python3 data/params/fetch_sources.py --dl <dir> [--no-fetch] [--write]

With `--no-fetch` the files already in <dir> are hashed and checked against
the expected SHA-256; with `--write` the manifest is (re)written with the
observed size, page count, PDF metadata and fetch date. Downloads are
untrusted data: <dir> must be a fresh directory outside the repository
(agent brief rule 7); only this manifest and the parsed JSON are committed.

The expected hashes were established by the 2026-11-10 review (PROPOSAL.md
Phase 0 table) and re-verified here on 2026-12-24. A mismatch is an error:
either the publisher re-rendered the file (record the new hash *and* keep
the old one) or the fetch was tampered with.
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from pdftext import sha256_file  # noqa: E402

HERE = Path(__file__).resolve().parent

# key -> (file name, URL, expected sha256 (full, or prefix if only that was known), description, sections used)
SOURCES = {
    "fips186-2": dict(
        file="fips186-2.pdf",
        url="https://csrc.nist.gov/files/pubs/fips/186-2/final/docs/fips186-2.pdf",
        title="FIPS PUB 186-2, Digital Signature Standard (DSS), 2000-01-27",
        sections={"App. 6": "Recommended elliptic curves (pp. 28-48 of the PDF: P-192..P-521 with s, c, b, G; K-/B-163..571 in both bases)",
                  "App. 6.2": "Normal bases: squaring = right circular shift, multiplication rule F(u,v)",
                  "App. 6.4/6.5": "Generation/verification of pseudo-random curves, prime case (v = floor((l-1)/160), w = l-160v-1)",
                  "App. 6.6/6.7": "Generation/verification, binary case (w = m-160v)",
                  "App. 6.8/6.9": "Basis conversion matrices: second-to-last row (PB->NB) and top row (NB->PB)"}),
    "x962-1998-draft": dict(
        file="x9-62-09-20-98.pdf",
        url="https://safecurves.cr.yp.to/grouper.ieee.org/groups/1363/private/x9-62-09-20-98.pdf",
        title="ANSI X9.62-1998 working draft dated 1998-09-20 (IEEE P1363 mirror via safecurves.cr.yp.to)",
        sections={"A.1.1/A.1.2": "MOV condition (B >= 20) and anomalous condition",
                  "A.2.1/A.2.2": "Miller-Rabin T >= 50; near-primality (lmax-smooth cofactor, rmin)",
                  "A.3.1": "Finding a point of large prime order (G = hR)",
                  "A.3.2": "Selecting an appropriate curve and point (acceptance criteria)",
                  "A.3.3.1/A.3.3.2": "Verifiably random curve, binary and prime case (s = floor((t-1)/160), h = t-160s, W0 = h rightmost bits with leftmost bit set to 0)",
                  "D.3.1": "Finding a point on an elliptic curve",
                  "J.5": "Sample curves over Fp: 3x192, 3x239, 1x256 with SEED, r, a, b, G, n, h"}),
    "fips186-4": dict(
        file="fips186-4.pdf",
        url="https://nvlpubs.nist.gov/nistpubs/FIPS/NIST.FIPS.186-4.pdf",
        title="FIPS PUB 186-4, Digital Signature Standard (DSS), July 2013",
        sections={"D.1.2": "Curves over prime fields (p, n, SEED, c, b, Gx, Gy)",
                  "D.1.3": "Curves over binary fields (both bases)",
                  "D.3": "Basis conversion rows (second-to-last row / top row)"}),
    "sp800-186": dict(
        file="sp800-186.pdf",
        url="https://nvlpubs.nist.gov/nistpubs/SpecialPublications/NIST.SP.800-186.pdf",
        title="NIST SP 800-186, Recommendations for Discrete Logarithm-based Cryptography: Elliptic Curve Domain Parameters, February 2023",
        sections={"3.2.1": "Weierstrass curves P-224..P-521 (P-192 legacy-only, no values) with Seed and c",
                  "3.3": "Binary curves K-/B-233..571 (163-bit curves legacy-only, no values), polynomial and (Gaussian) normal basis, T"}),
    "sec2-v1": dict(
        file="sec2-v1.pdf",
        url="https://www.secg.org/SEC2-Ver-1.0.pdf",
        title="SEC 2: Recommended Elliptic Curve Domain Parameters, Version 1.0, 2000-09-20",
        glyph_decode="sec2v1",
        sections={"2.x.y": "secp112r1..secp521r1 with p, a, b, S (seed), G, n, h; typewriter font is glyph-named (/B<letter>), decoded by code-point rule in pdftext.decode_sec2v1_glyphs"}),
    "sec2-v2": dict(
        file="sec2-v2.pdf",
        url="https://www.secg.org/sec2-v2.pdf",
        title="SEC 2: Recommended Elliptic Curve Domain Parameters, Version 2.0, 2010-01-27",
        sections={"2.x.y": "secp192k1..secp521r1 with p, a, b, S, G, n, h", "3.x.y": "sect curves (polynomial basis; seed noted as chosen in normal basis)"}),
    "nistrecur-1999": dict(
        file="NISTReCur.pdf",
        url="https://csrc.nist.rip/groups/ST/toolkit/documents/dss/NISTReCur.pdf",
        title="NIST, Recommended Elliptic Curves for Federal Government Use, July 1999 (PDF created 1999-07-16, DVILASER/PS + Distiller 3.01)",
        sections={"whole": "Same curve tables as FIPS 186-2 App. 6 (Gx/Gy labels are missing glyphs in the text layer; assigned positionally)"}),
    "sp800-90a-2012": dict(
        file="sp800-90a-2012.pdf",
        url="https://nvlpubs.nist.gov/nistpubs/Legacy/SP/nistspecialpublication800-90a.pdf",
        title="NIST SP 800-90A, Recommendation for Random Number Generation Using Deterministic Random Bit Generators, January 2012 (the version containing Dual_EC_DRBG)",
        sections={"App. A.1": "Dual_EC_DRBG constants: p, n, b, Px, Py, Qx, Qy for P-256, P-384, P-521"}),
    "fips186-1994": dict(
        file="fips186.pdf",
        url="https://nvlpubs.nist.gov/nistpubs/Legacy/FIPS/fipspub186.pdf",
        title="FIPS PUB 186, Digital Signature Standard, 1994-05-19 (Internet Archive scan, OCR text layer)",
        sections={"App. 5": "Example of the DSA: SEED (counter 38), XSEED, KSEED, t, p, q, g, x, k, y, r, s (OCR text; values flagged ocr_corrected where l/I/O were read as digits)"}),
    "fips186-1": dict(
        file="fips186-1.pdf",
        url="https://csrc.nist.gov/files/pubs/fips/186-1/final/docs/fips186-1.pdf",
        title="FIPS PUB 186-1, Digital Signature Standard (DSS), 1998-12-15",
        sections={"App. 5": "Example of the DSA: SEED (counter 105), XKEY, KKEY, t, p, q, g, x, k, y, r, s"}),
}

EXPECTED_SHA256 = {
    "fips186-2": "7384ae9ddbf8e36e",
    "x962-1998-draft": "6cb44495bf816008",
    "fips186-1994": "1ee5bf0d397dbd51",
    "fips186-1": "b2701fb61cb7fd3e",
    "sp800-186": "53c7cf3340528aaa",
    "sec2-v1": "d1b16728ad83888f",
    "sec2-v2": "87b8f3703364ed5b",
    "nistrecur-1999": "5920a161d9706d39",
    # not hashed by the 2026-11-10 review; first pinned 2026-12-24
    "fips186-4": None,
    "sp800-90a-2012": None,
}


def fetch(url: str, dest: Path) -> None:
    subprocess.run(["curl", "-sSL", "--max-time", "600", "-A", "Mozilla/5.0", "-o", str(dest), url], check=True)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dl", required=True)
    ap.add_argument("--no-fetch", action="store_true")
    ap.add_argument("--write", action="store_true", help="rewrite SOURCES.json")
    a = ap.parse_args()
    dl = Path(a.dl)
    dl.mkdir(parents=True, exist_ok=True)
    existing = {}
    mpath = HERE / "SOURCES.json"
    if mpath.exists():
        existing = json.loads(mpath.read_text()).get("sources", {})
    now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    out = {}
    ok = True
    for key, src in SOURCES.items():
        dest = dl / src["file"]
        if not a.no_fetch:
            fetch(src["url"], dest)
        h = sha256_file(dest)
        exp = EXPECTED_SHA256[key]
        prev = existing.get(key, {}).get("sha256")
        status = "ok"
        if exp and not h.startswith(exp):
            status = f"MISMATCH expected prefix {exp}"
            ok = False
        if prev and prev != h:
            status = f"MISMATCH previously pinned {prev}"
            ok = False
        entry = {**{k: v for k, v in src.items()}, "sha256": h, "size": dest.stat().st_size,
                 "fetched_utc": existing.get(key, {}).get("fetched_utc", now) if a.no_fetch else now,
                 "verified_utc": now, "expected_sha256_prefix": exp}
        try:
            import pypdf
            r = pypdf.PdfReader(str(dest))
            entry["pages"] = len(r.pages)
            entry["pdf_metadata"] = {k: str(v) for k, v in (r.metadata or {}).items()}
        except Exception as e:  # pragma: no cover
            entry["pages"] = None
            entry["pdf_metadata_error"] = str(e)
        out[key] = entry
        print(f"{key:18} {h[:16]}  {entry['size']:9d} B  {status}")
    if a.write:
        doc = {"_note": "Primary-source manifest (CLAUDE.md rule 1). Files live outside the repo; "
                        "re-fetch with fetch_sources.py and verify the sha256 before parsing.",
               "generated_utc": now, "sources": out}
        mpath.write_text(json.dumps(doc, indent=1) + "\n")
        print(f"wrote {mpath}")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
