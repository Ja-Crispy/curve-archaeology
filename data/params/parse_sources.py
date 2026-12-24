#!/usr/bin/env python3
"""Parse every curve constant used by this project out of the pinned PDFs.

    python3 -I data/params/parse_sources.py --dl <download dir> [--out data/params]

The download directory holds the PDFs listed in `SOURCES.json` (fetched by
`fetch_sources.py`; untrusted data, never committed). Each PDF's SHA-256 is
checked against the manifest before it is parsed; a mismatch aborts.

Outputs (all JSON, all integers as `0x...` hex strings plus decimal where the
source gives decimal), one file per family:

  nist_prime.json    P-192/224/256/384/521 from FIPS 186-2 App. 6, the July
                     1999 NIST "Recommended Elliptic Curves", FIPS 186-4 D.1.2,
                     SP 800-186 3.2.1 (each as its own source block)
  nist_binary.json   K-/B-163..571, both bases, SEED, field polynomial, GNB
                     type T, and the App. 6.8 / 6.9 basis-conversion rows
  x962_examples.json ANSI X9.62-1998 draft Annex J.5 prime examples
                     (prime192v1-3, prime239v1-3, prime256v1)
  secg.json          SEC 2 v1.0 and v2.0 secp* curves with seeds
  dual_ec.json       SP 800-90A (2012) Appendix A.1 P and Q
  dsa_examples.json  FIPS 186 (1994) and FIPS 186-1 Appendix 5 SEED/XKEY/KKEY

Every value records the document id, page, and the label text it was read
from. Cross-checking between these files, OpenSSL and std-curves is done by
`crosscheck.py`.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from pdftext import (Line, decode_sec2v1_glyphs, extract_text, fields_to_dict,  # noqa: E402
                     find_line, grab_fields, lines_with_pages, sha256_file)

HERE = Path(__file__).resolve().parent


def hx(v: int) -> str:
    return hex(v)


def rec(f, doc, extra=None) -> dict:
    """A provenance-carrying value record."""
    d = {"hex": hx(f.value), "doc": doc, "page": f.page, "label": f.label,
         "as_printed": f.text}
    if f.kind == "dec":
        d["dec"] = str(f.value)
    if extra:
        d.update(extra)
    return d


# --------------------------------------------------------------------------
# FIPS 186-2 Appendix 6 / NISTReCur (1999) / FIPS 186-4 Appendix D
# --------------------------------------------------------------------------

PRIME_LABELS = {r"p": "dec", r"r": "dec", r"n": "dec", r"s": "hex", r"SEED": "hex",
                r"c": "hex", r"b": "hex", r"G ?x": "hex", r"G ?y": "hex",
                r"\ufffd": "hex"}
BIN_LABELS = {r"a": "dec", r"r": "dec", r"n": "dec", r"s": "hex", r"SEED": "hex",
              r"b": "hex", r"G ?x": "hex", r"G ?y": "hex", r"x": "hex", r"y": "hex",
              r"\ufffd": "hex", r"G\ufffd?": "hex", r"": "hex"}
POSITIONAL = {"\ufffd", "G", "G\ufffd", ""}


def _assign_positional(fs) -> None:
    """NISTReCur's text layer prints `Gx`/`Gy` as `x`/`y` or as a missing
    glyph (U+FFFD); `x`->Gx, `y`->Gy, and a missing glyph takes the first of
    Gx, Gy not yet seen (the documents always print Gx before Gy)."""
    seen = {f.label for f in fs if f.label in ("Gx", "Gy")}
    for f in fs:
        if f.label == "x":
            f.label = "Gx"
        elif f.label == "y":
            f.label = "Gy"
        elif f.label in POSITIONAL:
            f.label = "Gx" if "Gx" not in seen else "Gy"
        seen.add(f.label)


def parse_nist_prime_blocks(lines: list[Line], doc: str) -> dict:
    """`Curve P-nnn` blocks: p, r|n, s|SEED, c, b, Gx, Gy."""
    curves = {}
    i = 0
    while True:
        i = find_line(lines, r"^\s*(?:D\.\d\.\d\.\d\s+)?Curve P-(\d+)\s*:?\s*$", i)
        if i < 0:
            break
        name = "P-" + re.search(r"P-(\d+)", lines[i].text).group(1)
        j = find_line(lines, r"^\s*(?:D\.\d\.\d\.\d\s+)?Curve [PKB]-\d+|APPENDIX|Degree \d+ Binary|D\.1\.3", i + 1)
        if j < 0:
            j = len(lines)
        fs = grab_fields(lines, i + 1, j, PRIME_LABELS)
        # NISTReCur prints Gx/Gy labels as a missing glyph; assign positionally
        _assign_positional(fs)
        d = fields_to_dict(fs)
        if name in curves:        # 186-2 repeats "Curve P-192:" in App 6.1
            i = j
            continue
        if "b" not in d or "c" not in d:
            i = j
            continue
        order = d.get("r") or d.get("n")
        seed = d.get("s") or d.get("SEED")
        curves[name] = {
            "p": rec(d["p"], doc), "n": rec(order, doc), "seed": rec(seed, doc),
            "c": rec(d["c"], doc), "b": rec(d["b"], doc),
            "gx": rec(d["Gx"], doc), "gy": rec(d["Gy"], doc),
            "a": {"hex": hx(d["p"].value - 3), "doc": doc, "label": "a = -3 (stated in text)"},
            "h": {"dec": "1", "doc": doc, "label": "h = 1 (prime order; stated in text)"},
        }
        i = j
    return curves


def parse_nist_binary_blocks(lines: list[Line], doc: str) -> dict:
    """`Degree m Binary Field` headers (T, p(t)) then `Curve K-m` / `Curve B-m`
    blocks with Polynomial Basis / Normal Basis sections."""
    fields_out = {}
    i = 0
    while True:
        i = find_line(lines, r"Degree (\d+) Binary Field", i)
        if i < 0:
            break
        m = int(re.search(r"Degree (\d+)", lines[i].text).group(1))
        j = find_line(lines, r"Degree \d+ Binary Field|APPENDIX 6\.1|D\.2 ", i + 1)
        if j < 0:
            j = len(lines)
        T = None
        exps = None
        for k in range(i, min(i + 8, j)):
            t = lines[k].text
            mt = re.search(r"T\s*=\s*(\d+)", t)
            if mt and T is None:
                T = int(mt.group(1))
            if "p(t)" in t:
                # pypdf scatters the superscripts: "163 7 6 3p(t) = t + t + t + t + 1",
                # "571 10 5p(t) = t + t + t + t 2 + 1" (FIPS 186-2) or
                # "p(t) = t 163 + t 7 + t 6 + t 3 + 1" (FIPS 186-4). Every integer on
                # the line is an exponent except the trailing constant term "+ 1".
                nums = [int(x) for x in re.findall(r"\d+", t)]
                nums = nums[:-1] if nums and nums[-1] == 1 else nums
                if re.search(r"\bte\d*\b", t) or not nums or nums != sorted(nums, reverse=True) or nums[0] != m:
                    # NISTReCur's text layer prints '7' as 'e' and drops '0':
                    # a non-decreasing exponent list is a text-layer defect
                    exps = "unreadable"
                else:
                    exps = nums + [0]
        if T is None or exps is None:
            raise ValueError(f"{doc}: could not read T / p(t) for degree {m}")
        fields_out[m] = {"m": m, "T": T, "poly_exponents": exps,
                         "page": lines[i].page, "doc": doc, "curves": {}}
        # curve blocks inside this field section
        k = i
        while True:
            k = find_line(lines, r"^\s*(?:D\.\d\.\d\.\d\.\d\s+)?Curve ([KB])-(\d+)\s*$", k + 1)
            if k < 0 or k >= j:
                break
            mm = re.search(r"Curve ([KB])-(\d+)", lines[k].text)
            cname = f"{mm.group(1)}-{mm.group(2)}"
            kend = find_line(lines, r"^\s*(?:D\.\d\.\d\.\d\.\d\s+)?Curve [KB]-\d+\s*$|Degree \d+ Binary", k + 1)
            if kend < 0 or kend > j:
                kend = j
            pb = find_line(lines, r"Polynomial Basis", k, re.I)
            nb = find_line(lines, r"Norma[l1] Basis", k, re.I)
            if pb < 0 or nb < 0 or pb > kend or nb > kend:
                raise ValueError(f"{doc}: basis sections missing for {cname}")
            head = fields_to_dict(grab_fields(lines, k + 1, pb, BIN_LABELS))
            pbf = grab_fields(lines, pb + 1, nb, BIN_LABELS)
            nbf = grab_fields(lines, nb + 1, kend, BIN_LABELS)
            for fs in (pbf, nbf):
                _assign_positional(fs)
            pbd, nbd = fields_to_dict(pbf), fields_to_dict(nbf)
            order = head.get("r") or head.get("n")
            entry = {
                "n": rec(order, doc),
                "pb": {"gx": rec(pbd["Gx"], doc), "gy": rec(pbd["Gy"], doc)},
                "nb": {"gx": rec(nbd["Gx"], doc), "gy": rec(nbd["Gy"], doc)},
            }
            if cname.startswith("K"):
                entry["a"] = rec(head["a"], doc)
                entry["b"] = {"hex": "0x1", "doc": doc, "label": "b = 1 (Koblitz; stated in text)"}
                entry["h"] = {"dec": "2" if head["a"].value == 1 else "4", "doc": doc,
                              "label": "h = 2 if a = 1 else 4 (stated in text)"}
            else:
                entry["a"] = {"hex": "0x1", "doc": doc, "label": "a = 1 (stated in text)"}
                entry["h"] = {"dec": "2", "doc": doc, "label": "h = 2 (stated in text)"}
                entry["pb"]["b"] = rec(pbd["b"], doc)
                entry["nb"]["b"] = rec(nbd["b"], doc)
                seed = nbd.get("s") or nbd.get("SEED")
                entry["seed"] = rec(seed, doc)
            fields_out[m]["curves"][cname] = entry
            k = kend - 1
        i = j
    return fields_out


def parse_basis_rows(lines: list[Line], doc: str, which: str) -> dict:
    """App. 6.8 (second-to-last row, PB->NB) and 6.9 (top row, NB->PB)."""
    head = (r"POLYNOMIAL BASIS TO NORMAL BASIS CONVERSION" if which == "pb_to_nb"
            else r"NORMAL BASIS TO POLYNOMIAL BASIS CONVERSION")
    # the heading also appears in the table of contents: take the occurrence
    # that is followed by the "Degree 163:" table within a few lines
    i = -1
    k = -1
    while True:
        k = find_line(lines, head, k + 1, re.I)
        if k < 0:
            break
        d = find_line(lines, r"^\s*Degree 163\s*:", k + 1)
        if 0 <= d - k <= 25:
            i = k
            break
    if i < 0:
        return {}
    j = find_line(lines, r"^\s*Given the (second-to-last|top) row", i + 1)
    rows = {}
    k = i
    while True:
        k = find_line(lines, r"^\s*Degree (\d+)\s*:", k + 1)
        if k < 0 or k >= j:
            break
        m = int(re.search(r"Degree (\d+)", lines[k].text).group(1))
        words = []
        rest = lines[k].text.split(":", 1)[1].split()
        words += [w for w in rest if re.fullmatch(r"[0-9a-fA-F]+", w)]
        for q in range(k + 1, j):
            t = lines[q].text.strip()
            if re.match(r"Degree \d+", t):
                break
            ws = t.split()
            if ws and all(re.fullmatch(r"[0-9a-fA-F]+", w) for w in ws) and not (len(ws) == 1 and len(ws[0]) <= 3):
                words += ws
            elif t == "":
                continue
            else:
                break
        rows[m] = {"hex": hx(int("".join(words), 16)), "as_printed": " ".join(words),
                   "doc": doc, "page": lines[k].page}
    return rows


# --------------------------------------------------------------------------
# ANSI X9.62-1998 draft, Annex J.5
# --------------------------------------------------------------------------

def parse_x962_j5(lines: list[Line], doc: str) -> dict:
    out = {}
    secs = [("J.5.1", 192, "prime192v"), ("J.5.2", 239, "prime239v"), ("J.5.3", 256, "prime256v")]
    for sec, bits, prefix in secs:
        i = find_line(lines, rf"^{re.escape(sec)} .*Examples? with a {bits}-bit Prime\s*$")
        if i < 0:
            raise ValueError(f"{doc}: section {sec} not found")
        j = find_line(lines, r"^J\.5\.\d |^J\.6|^Annex K|^K\.1", i + 1)
        if j < 0:
            j = len(lines)
        pf = fields_to_dict(grab_fields(lines, i, j, {r"p": "dec"}))
        p = pf["p"]
        k = i
        ex = 0
        while True:
            k = find_line(lines, r"^Example (\d+):", k + 1)
            if k < 0 or k >= j:
                break
            ex = int(re.search(r"Example (\d+)", lines[k].text).group(1))
            kend = find_line(lines, r"^Example \d+:|^J\.5\.\d ", k + 1)
            if kend < 0 or kend > j:
                kend = j
            labels = {r"SEED": "hex", r"r": "hex", r"a": "hex", r"b": "hex", r"n": "hex", r"h": "hex"}
            d = fields_to_dict(grab_fields(lines, k, kend, labels))
            g = find_line(lines, r"Base point G", k)
            gend = find_line(lines, r"Order of G", g)
            gwords = []
            for q in range(g + 1, gend):
                gwords += [w for w in lines[q].text.replace(".", " ").split() if re.fullmatch(r"[0-9A-Fa-f]+", w)]
            gh = "".join(gwords)
            name = f"{prefix}{ex}"
            out[name] = {
                "p": rec(p, doc), "seed": rec(d["SEED"], doc), "r": rec(d["r"], doc),
                "a": rec(d["a"], doc), "b": rec(d["b"], doc), "n": rec(d["n"], doc),
                "h": rec(d["h"], doc),
                "g_compressed": {"hex": "0x" + gh.lower(), "doc": doc, "page": lines[g].page,
                                 "label": "Base point G (with point compression)"},
            }
    return out


# --------------------------------------------------------------------------
# SEC 2 v1.0 / v2.0
# --------------------------------------------------------------------------

def parse_sec2(lines: list[Line], doc: str) -> dict:
    out = {}
    i = 0
    while True:
        i = find_line(lines, r"Recommended Parameters (sec[pt]\d+[rk]\d)\s*$", i + 1)
        if i < 0:
            break
        name = re.search(r"(sec[pt]\d+[rk]\d)", lines[i].text).group(1)
        j = find_line(lines, r"Recommended Parameters sec[pt]\d+[rk]\d\s*$|^4 Recommended|^Appendix|^A Properties", i + 1)
        if j < 0:
            j = len(lines)
        labels = {r"p": "hex", r"a": "hex", r"b": "hex", r"S": "hex", r"G": "hex", r"n": "hex", r"h": "hex"}
        fs = grab_fields(lines, i, j, labels)
        gs = [f for f in fs if f.label == "G"]
        d = fields_to_dict(fs)
        if "b" not in d or "n" not in d:
            continue
        entry = {"a": rec(d["a"], doc), "b": rec(d["b"], doc),
                 "n": rec(d["n"], doc), "h": rec(d["h"], doc)}
        if "p" in d:
            entry["p"] = rec(d["p"], doc)
        else:
            fx = find_line(lines, r"^\s*f\(x\)\s*=", i)
            if 0 <= fx < j:
                entry["poly_exponents"] = [int(x) for x in re.findall(r"x\s*(\d+)", lines[fx].text)] + [0]
                entry["m"] = entry["poly_exponents"][0]
            for q in range(i, j):
                if "normal basis" in lines[q].text:
                    entry["seed_basis_note"] = lines[q].text.strip()
        if "S" in d:
            entry["seed"] = rec(d["S"], doc)
        for f in gs:
            v = "".join(f.words)
            if v.startswith("04"):
                half = (len(v) - 2) // 2
                entry["gx"] = {"hex": "0x" + v[2:2 + half].lower(), "doc": doc, "page": f.page, "label": "G (uncompressed)"}
                entry["gy"] = {"hex": "0x" + v[2 + half:].lower(), "doc": doc, "page": f.page, "label": "G (uncompressed)"}
            elif v[:2] in ("02", "03"):
                entry["g_compressed"] = {"hex": "0x" + v.lower(), "doc": doc, "page": f.page, "label": "G (compressed)"}
        out[name] = entry
    return out


# --------------------------------------------------------------------------
# SP 800-186 (2023)
# --------------------------------------------------------------------------

def _sp186_hex_after(lines, start, stop, label) -> tuple[int, int] | None:
    """`label:` then a `(=0x ...)` or `0x...` hex possibly spanning lines."""
    rx = re.compile(r"^\s*" + re.escape(label) + r"\s*:\s*(.*)$")
    for i in range(start, stop):
        m = rx.match(lines[i].text)
        if not m:
            continue
        buf = m.group(1)
        q = i + 1
        while q < stop and "0x" not in buf:
            buf += " " + lines[q].text
            q += 1
        # take text from the first 0x to the closing paren or end of hex words
        mm = re.search(r"0x([0-9a-fA-F ]+)", buf)
        if not mm:
            return None
        words = mm.group(1).split()
        # continuation lines of pure hex
        while q < stop:
            # SP 800-186 B-283 Gx carries a stray "0x" inside the value in the
            # PDF text layer ("... f8cdbecd 0x86b12053"); strip such prefixes
            ws = [re.sub(r"^0x", "", w) for w in lines[q].text.strip().replace(")", " ").split()]
            if ws and all(re.fullmatch(r"[0-9a-fA-F]+", w) for w in ws) and not (len(ws) == 1 and len(ws[0]) <= 3):
                words += ws
                q += 1
            else:
                break
        # the "(=0x...)" form may be followed by ")" on the same line
        words = [w.rstrip(")") for w in words]
        return int("".join(words), 16), lines[i].page
    return None


def parse_sp800_186(lines: list[Line], doc: str) -> dict:
    prime, binary = {}, {}
    i = 0
    while True:
        i = find_line(lines, r"^3\.2\.1\.\d+\.\s+P-(\d+)\s*$", i + 1)
        if i < 0:
            break
        name = "P-" + re.search(r"P-(\d+)", lines[i].text).group(1)
        j = find_line(lines, r"^3\.2\.\d\.\d+\.\s", i + 1)
        if "legacy-use only" in lines[i + 1].text:
            prime[name] = {"legacy_only": True, "doc": doc, "page": lines[i].page}
            continue
        e = {}
        for lab, key in [("p", "p"), ("n", "n"), ("b", "b"), ("Gx", "gx"), ("Gy", "gy"), ("Seed", "seed"), ("c", "c")]:
            r = _sp186_hex_after(lines, i, j, lab)
            if r:
                e[key] = {"hex": hx(r[0]), "doc": doc, "page": r[1], "label": lab}
        prime[name] = e
    i = 0
    while True:
        i = find_line(lines, r"^3\.3\.[12]\.\d+\.\s+Curve ([KB]-\d+)\s*$", i + 1)
        if i < 0:
            break
        name = re.search(r"Curve ([KB]-\d+)", lines[i].text).group(1)
        j = find_line(lines, r"^3\.3\.\d\.\d+\.\s|^3\.4\.|^4\.\s", i + 1)
        if "legacy-use only" in lines[i + 1].text:
            binary[name] = {"legacy_only": True, "doc": doc, "page": lines[i].page}
            continue
        e = {"doc": doc, "page": lines[i].page}
        for q in range(i, j):
            t = lines[q].text
            m = re.match(r"^\s*T:\s*(\d+)", t)
            if m:
                e["T"] = int(m.group(1))
            m = re.match(r"^\s*f\(z\):\s*(.*)$", t)
            if m:
                e["poly_exponents"] = [int(x) for x in re.findall(r"z\s*(\d+)", m.group(1))] + [0]
            m = re.match(r"^\s*h:\s*(\d+)", t)
            if m:
                e["h"] = int(m.group(1))
        r = _sp186_hex_after(lines, i, j, "n")
        e["n"] = {"hex": hx(r[0]), "doc": doc, "page": r[1]}
        pb = find_line(lines, r"^Polynomial basis:", i)
        nb = find_line(lines, r"^Normal basis:", pb)
        for key, lo, hi in (("pb", pb, nb), ("nb", nb, j)):
            e[key] = {}
            for lab, k2 in (("b", "b"), ("Gx", "gx"), ("Gy", "gy")):
                r = _sp186_hex_after(lines, lo, hi, lab)
                if r:
                    e[key][k2] = {"hex": hx(r[0]), "doc": doc, "page": r[1]}
        r = _sp186_hex_after(lines, i, j, "Seed")
        if r:
            e["seed"] = {"hex": hx(r[0]), "doc": doc, "page": r[1]}
        binary[name] = e
    return {"prime": prime, "binary": binary}


# --------------------------------------------------------------------------
# SP 800-90A (2012) Appendix A.1
# --------------------------------------------------------------------------

def parse_sp800_90a(lines: list[Line], doc: str) -> dict:
    out = {}
    i = find_line(lines, r"^A\.1 Constants for the Dual_EC_DRBG\s*$")
    i = find_line(lines, r"^A\.1\.1 Curve P-256", i)   # skip the ToC entry
    while True:
        i = find_line(lines, r"^A\.1\.\d Curve P-(\d+)", i)
        if i < 0:
            break
        name = "P-" + re.search(r"P-(\d+)", lines[i].text).group(1)
        j = find_line(lines, r"^A\.1\.\d Curve P-|^A\.2 Using Alternative", i + 1)
        labels = {r"p": "dec", r"n": "dec", r"b": "hex", r"Px": "hex", r"Py": "hex", r"Qx": "hex", r"Qy": "hex"}
        d = fields_to_dict(grab_fields(lines, i, j, labels))
        out[name] = {k: rec(d[k2], doc) for k, k2 in
                     (("p", "p"), ("n", "n"), ("b", "b"), ("px", "Px"), ("py", "Py"), ("qx", "Qx"), ("qy", "Qy"))}
        i = j
    return out


# --------------------------------------------------------------------------
# FIPS 186 (1994) / FIPS 186-1 (1998) Appendix 5
# --------------------------------------------------------------------------

OCR_FIX = {"l": "1", "I": "1", "O": "0", "o": "0", "S": "5", "B": "8"}


def _hex_words_after(lines, start, stop, label_rx, n_words=5) -> dict | None:
    """`LABEL =` on its own line (or `LABEL:` / `SEED:` prose) then hex words."""
    i = find_line(lines, label_rx, start)
    if i < 0 or i >= stop:
        return None
    words = []
    for q in range(i, min(stop, i + 12)):
        ws = lines[q].text.split()
        if q == i:
            # strip everything up to and including '=' or ':'
            t = re.split(r"[=:]", lines[q].text, maxsplit=1)
            ws = t[1].split() if len(t) > 1 else []
        for w in ws:
            if re.fullmatch(r"[0-9A-Za-z]{8}", w):
                words.append(w)
            elif words:
                break
        if len(words) >= n_words:
            break
    if not words:
        return None
    raw = " ".join(words[:n_words])
    fixed = "".join(OCR_FIX.get(ch, ch) for ch in "".join(words[:n_words]))
    ocr = raw.replace(" ", "") != fixed
    d = {"as_printed": raw, "page": lines[i].page}
    if re.fullmatch(r"[0-9a-fA-F]+", fixed):
        d["hex"] = "0x" + fixed.lower()
    d["ocr_corrected"] = ocr
    return d


def parse_fips186_dsa(lines: list[Line], doc: str) -> dict:
    i = find_line(lines, r"APPENDIX 5\.?\s+EXAMPLE OF THE DSA", 0, re.I)
    j = len(lines)
    out = {"doc": doc, "page": lines[i].page}
    ci = find_line(lines, r"counter was at (\d+)", i)
    out["counter"] = int(re.search(r"counter was at (\d+)", lines[ci].text).group(1))
    out["seed"] = _hex_words_after(lines, i, j, r"160-bit SEED\s*:?\s*$")
    out["xkey"] = _hex_words_after(lines, i, j, r"^\s*(XKEY|XSEED)\s*=")
    out["kkey"] = _hex_words_after(lines, i, j, r"^\s*(KKEY|KSEED)\s*=")
    out["p"] = _hex_words_after(lines, i, j, r"^\s*p\s*=\s*$", 16)
    out["q"] = _hex_words_after(lines, i, j, r"^\s*q\s*=\s*$", 5)
    out["g"] = _hex_words_after(lines, i, j, r"^\s*g\s*=\s*$", 16)
    out["x"] = _hex_words_after(lines, i, j, r"^\s*x\s*=\s*$", 5)
    out["k"] = _hex_words_after(lines, i, j, r"^\s*k\s*=\s*$", 5)
    out["y"] = _hex_words_after(lines, i, j, r"^\s*y\s*=\s*$", 16)
    out["r"] = _hex_words_after(lines, i, j, r"^\s*r\s*=\s*$", 5)
    out["s"] = _hex_words_after(lines, i, j, r"^\s*s\s*=\s*$", 5)
    # the two G-function t values (SHA IV / rotated IV), printed after XKEY/KKEY
    ti = find_line(lines, r"67452301 EFCDAB89 98BADCFE 10325476 C3D2E1F0", i, re.I)
    out["t_for_x"] = lines[ti].text.strip() if ti >= 0 else None
    ti2 = find_line(lines, r"EFCDAB89 98BADCFE 10325476 C3D2E1F0 67452301", i, re.I)
    out["t_for_k"] = lines[ti2].text.strip() if ti2 >= 0 else None
    return out


# --------------------------------------------------------------------------
# driver
# --------------------------------------------------------------------------

def load_doc(dl: Path, work: Path, manifest: dict, key: str) -> list[Line]:
    src = manifest["sources"][key]
    pdf = dl / src["file"]
    got = sha256_file(pdf)
    if got != src["sha256"]:
        raise SystemExit(f"{key}: sha256 mismatch {got} != {src['sha256']}; refusing to parse")
    cache = work / (src["file"] + ".txt")
    if cache.exists():
        text = cache.read_text()
    else:
        text, _ = extract_text(pdf)
        work.mkdir(parents=True, exist_ok=True)
        cache.write_text(text)
    if src.get("glyph_decode") == "sec2v1":
        text = decode_sec2v1_glyphs(text)
    return lines_with_pages(text)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dl", required=True, help="directory holding the pinned PDFs")
    ap.add_argument("--work", default=None, help="text cache dir (default: <dl>/_text)")
    ap.add_argument("--out", default=str(HERE))
    a = ap.parse_args()
    dl, out = Path(a.dl), Path(a.out)
    work = Path(a.work) if a.work else dl / "_text"
    manifest = json.loads((HERE / "SOURCES.json").read_text())
    stamp = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    def prov(*keys):
        return {"parsed_utc": stamp, "parser": "data/params/parse_sources.py",
                "sources": {k: {"sha256": manifest["sources"][k]["sha256"],
                                "url": manifest["sources"][k]["url"]} for k in keys}}

    L = {k: load_doc(dl, work, manifest, k) for k in
         ("fips186-2", "nistrecur-1999", "fips186-4", "sp800-186", "x962-1998-draft",
          "sec2-v1", "sec2-v2", "sp800-90a-2012", "fips186-1994", "fips186-1")}

    nist_prime = {"_provenance": prov("fips186-2", "nistrecur-1999", "fips186-4", "sp800-186"),
                  "fips186-2": parse_nist_prime_blocks(L["fips186-2"], "fips186-2"),
                  "nistrecur-1999": parse_nist_prime_blocks(L["nistrecur-1999"], "nistrecur-1999"),
                  "fips186-4": parse_nist_prime_blocks(L["fips186-4"], "fips186-4"),
                  "sp800-186": parse_sp800_186(L["sp800-186"], "sp800-186")["prime"]}
    (out / "nist_prime.json").write_text(json.dumps(nist_prime, indent=1) + "\n")

    nist_binary = {"_provenance": prov("fips186-2", "nistrecur-1999", "fips186-4", "sp800-186"),
                   "fips186-2": parse_nist_binary_blocks(L["fips186-2"], "fips186-2"),
                   "nistrecur-1999": parse_nist_binary_blocks(L["nistrecur-1999"], "nistrecur-1999"),
                   "fips186-4": parse_nist_binary_blocks(L["fips186-4"], "fips186-4"),
                   "sp800-186": parse_sp800_186(L["sp800-186"], "sp800-186")["binary"],
                   "basis_conversion": {
                       "fips186-2": {"pb_to_nb_second_to_last_row": parse_basis_rows(L["fips186-2"], "fips186-2", "pb_to_nb"),
                                     "nb_to_pb_top_row": parse_basis_rows(L["fips186-2"], "fips186-2", "nb_to_pb")},
                       "fips186-4": {"pb_to_nb_second_to_last_row": parse_basis_rows(L["fips186-4"], "fips186-4", "pb_to_nb"),
                                     "nb_to_pb_top_row": parse_basis_rows(L["fips186-4"], "fips186-4", "nb_to_pb")},
                       "nistrecur-1999": {"pb_to_nb_second_to_last_row": parse_basis_rows(L["nistrecur-1999"], "nistrecur-1999", "pb_to_nb"),
                                          "nb_to_pb_top_row": parse_basis_rows(L["nistrecur-1999"], "nistrecur-1999", "nb_to_pb")}}}
    (out / "nist_binary.json").write_text(json.dumps(nist_binary, indent=1) + "\n")

    x962 = {"_provenance": prov("x962-1998-draft"),
            "x962-1998-draft": parse_x962_j5(L["x962-1998-draft"], "x962-1998-draft")}
    (out / "x962_examples.json").write_text(json.dumps(x962, indent=1) + "\n")

    secg = {"_provenance": prov("sec2-v1", "sec2-v2"),
            "sec2-v1": parse_sec2(L["sec2-v1"], "sec2-v1"),
            "sec2-v2": parse_sec2(L["sec2-v2"], "sec2-v2")}
    (out / "secg.json").write_text(json.dumps(secg, indent=1) + "\n")

    dual = {"_provenance": prov("sp800-90a-2012"),
            "sp800-90a-2012": parse_sp800_90a(L["sp800-90a-2012"], "sp800-90a-2012")}
    (out / "dual_ec.json").write_text(json.dumps(dual, indent=1) + "\n")

    dsa = {"_provenance": prov("fips186-1994", "fips186-1"),
           "fips186-1994": parse_fips186_dsa(L["fips186-1994"], "fips186-1994"),
           "fips186-1": parse_fips186_dsa(L["fips186-1"], "fips186-1")}
    (out / "dsa_examples.json").write_text(json.dumps(dsa, indent=1) + "\n")

    for name in ("nist_prime", "nist_binary", "x962_examples", "secg", "dual_ec", "dsa_examples"):
        print(f"wrote {out / (name + '.json')}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
