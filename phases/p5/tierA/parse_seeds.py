"""parse_seeds.py -- parse the two TC26 twisted-Edwards generation seeds BY SCRIPT
(CLAUDE.md rule 1) from the fetched primary source and cross-check against RFC 7836.

Primary source: E. K. Alekseev, V. D. Nikolaev, S. V. Smyshlyaev, "On the security
properties of Russian standardized elliptic curves", Mat. Vopr. Kriptogr. 9:3 (2018)
5-32, DOI 10.4213/mvk260, Appendix C "Curve generation" (pp. 26-27): for each of
id-tc26-gost-3410-2012-256-paramSetA and id-tc26-gost-3410-2012-512-paramSetC the
paper prints `seed` (96 bytes), `H512(seed)` (64 bytes) and the coefficient delta.
Second source: RFC 7836 Appendix A.2 (the published d of each set; d = delta).

Usage (stdlib only; the PDF and RFC are untrusted downloads, run with -I):
    python3 -I parse_seeds.py <mvk260.pdf> <rfc7836.txt> > seeds.json
pdftotext (poppler) must be on PATH; the text layer is regenerated here, never edited.
The Streebog relation itself (H512(seed) == paper's H512, and H512(seed) mod p == d)
is verified by run.py verify-seeds with the gostcrypto package.
"""
from __future__ import annotations

import datetime
import hashlib
import json
import re
import subprocess
import sys

SETS = ["id-tc26-gost-3410-2012-256-paramSetA", "id-tc26-gost-3410-2012-512-paramSetC"]
HEXBYTE_LINE = re.compile(r"^\s*((?:[0-9A-F]{2}\s+){7,}[0-9A-F]{2})\s*$")


def hex_block(lines: list[str], start: int, nbytes: int) -> tuple[str, int]:
    """Collect consecutive 'XX XX ...' lines after `start` until nbytes bytes are read."""
    out, i = [], start
    while len(out) < nbytes:
        m = HEXBYTE_LINE.match(lines[i])
        if m:
            out += m.group(1).split()
        elif out:
            raise ValueError(f"hex block interrupted at line {i + 1}: {lines[i]!r}")
        i += 1
    if len(out) != nbytes:
        raise ValueError(f"expected {nbytes} bytes, got {len(out)}")
    return "".join(out).lower(), i


def parse_paper(pdf_path: str) -> dict:
    pdf = open(pdf_path, "rb").read()
    txt = subprocess.run(["pdftotext", "-layout", pdf_path, "-"], capture_output=True, text=True, check=True).stdout
    lines = txt.splitlines()
    # Appendix C starts at the line 'C Curve generation'
    c0 = next(i for i, l in enumerate(lines) if l.strip() == "C Curve generation")
    c1 = next(i for i, l in enumerate(lines) if l.strip() == "D Embedding degrees")
    sec = lines[c0:c1]
    res = {}
    for name in SETS:
        i = next(k for k, l in enumerate(sec) if l.strip() == f"• {name}:")
        assert sec[i + 1].strip() == "seed :", sec[i + 1]
        seed, j = hex_block(sec, i + 2, 96)
        assert sec[j].strip() == "H512 (seed) :", sec[j]
        h, k = hex_block(sec, j + 1, 64)
        # delta: 'δ = 0x....' possibly broken over lines and with stray spaces inside (TeX kerning)
        k2 = next(m for m in range(k, k + 12) if sec[m].strip().startswith("δ = 0x"))
        dtxt = sec[k2].strip()[len("δ = 0x"):]
        m = k2 + 1
        while m < len(sec) and sec[m].strip() and not sec[m].strip().startswith("•"):
            dtxt += sec[m].strip()
            m += 1
        delta = re.sub(r"[^0-9a-f]", "", dtxt.lower())
        res[name] = {"seed_hex": seed, "H512_seed_hex_paper": h, "delta_hex_paper": delta}
    return {"source": {"citation": "E. K. Alekseev, V. D. Nikolaev, S. V. Smyshlyaev, 'On the security properties of Russian standardized elliptic curves', Mat. Vopr. Kriptogr. 9:3 (2018) 5-32, Appendix C",
                       "doi": "10.4213/mvk260",
                       "url": "https://www.mathnet.ru/php/getFT.phtml?jrnid=mvk&paperid=260&what=fullt&option_lang=rus",
                       "sha256": hashlib.sha256(pdf).hexdigest(), "bytes": len(pdf),
                       "fetched": datetime.date.today().isoformat(), "parser": "phases/p5/tierA/parse_seeds.py (pdftotext -layout)"},
            "sets": res}


def parse_rfc7836_edwards(rfc_path: str) -> dict:
    rfc = open(rfc_path, "rb").read()
    lines = rfc.decode("utf-8", "replace").splitlines()
    out = {}
    for name in SETS:
        i = next(k for k, l in enumerate(lines) if l.strip() == f"Parameter set: {name}")
        ints = []
        k = i + 1
        while len(ints) < 11:
            if lines[k].strip() == "INTEGER":
                k += 1
                hexs = []
                while True:
                    s = lines[k].strip()
                    if re.fullmatch(r"(?:[0-9A-F]{2}\s*)+", s):
                        hexs.append(s.replace(" ", ""))
                        k += 1
                    elif s == "" or s.startswith("Smyshlyaev") or s.startswith("RFC 7836"):
                        k += 1          # page break inside a block
                        if lines[k].strip() in ("INTEGER", "}") or lines[k].strip().startswith("Parameter set"):
                            break
                    else:
                        break
                ints.append(int("".join(hexs), 16))
            else:
                k += 1
        p, a, b, e, d, m, q, x, y, u, v = ints
        out[name] = {"p": hex(p), "a": hex(a), "b": hex(b), "e": hex(e), "d": hex(d), "m": hex(m), "q": hex(q), "x": hex(x), "y": hex(y), "u": hex(u), "v": hex(v)}
    return {"source": {"url": "https://www.rfc-editor.org/rfc/rfc7836.txt", "sha256": hashlib.sha256(rfc).hexdigest(), "section": "Appendix A.2"}, "sets": out}


if __name__ == "__main__":
    paper = parse_paper(sys.argv[1])
    rfc = parse_rfc7836_edwards(sys.argv[2])
    for name in SETS:
        s = paper["sets"][name]
        p = int(rfc["sets"][name]["p"], 16)
        d = int(rfc["sets"][name]["d"], 16)
        s["p_rfc7836"] = hex(p)
        s["d_rfc7836"] = hex(d)
        s["delta_paper_equals_d_rfc7836"] = int(s["delta_hex_paper"], 16) == d
        s["H512_paper_mod_p_equals_d"] = (int(s["H512_seed_hex_paper"], 16) % p) == d
        if name.endswith("256-paramSetA"):   # paper: "last 32 bytes of the output were taken when generating 256-bit curves"
            s["H512_paper_last32_mod_p_equals_d"] = (int(s["H512_seed_hex_paper"][-64:], 16) % p) == d
    json.dump({"paper": paper["source"], "rfc7836": rfc["source"], "sets": paper["sets"], "rfc7836_edwards": rfc["sets"]}, sys.stdout, indent=1)
    print()
