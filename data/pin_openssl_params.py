#!/usr/bin/env python3
"""Pin curve parameters from OpenSSL into data/params/, with provenance.

Operating rule 1 (CLAUDE.md): constants are never retyped from memory. This
parses OpenSSL's explicit-parameter output and records what produced it, so
the stored values can always be regenerated and diffed.

    python3 data/pin_openssl_params.py

Writes data/params/prime_curves_openssl.json. A second, independent source
(the SEC 2 / FIPS 186 documents, or the std-curves database) is required by
rule 1 before these values are used for a claim; `source_count` records how
many we have so far.
"""

from __future__ import annotations

import json
import re
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

# OpenSSL's names for the curves of the 1997-98 runs.
CURVES = [
    ("prime192v1", "P-192 / prime192v1 / secp192r1"),
    ("prime192v2", "prime192v2"),
    ("prime192v3", "prime192v3"),
    ("prime239v1", "prime239v1"),
    ("prime239v2", "prime239v2"),
    ("prime239v3", "prime239v3"),
    ("prime256v1", "P-256 / prime256v1 / secp256r1"),
    ("secp224r1", "P-224 / secp224r1"),
    ("secp384r1", "P-384 / secp384r1"),
    ("secp521r1", "P-521 / secp521r1"),
]


def _hex_field(text: str, label: str) -> int | None:
    m = re.search(label + r":\s*((?:\s*[0-9a-f]{2}(?::|\n|$))+)", text, re.S)
    if not m:
        return None
    return int(re.sub(r"[^0-9a-f]", "", m.group(1)), 16)


def extract(name: str) -> dict:
    out = subprocess.run(
        ["openssl", "ecparam", "-name", name, "-param_enc", "explicit",
         "-text", "-noout"],
        capture_output=True, text=True, check=True,
    ).stdout

    p = _hex_field(out, "Prime")
    a = _hex_field(out, "A")
    b = _hex_field(out, "B")
    n = _hex_field(out, "Order")
    gm = re.search(
        r"Generator \(uncompressed\):\s*((?:\s*[0-9a-f]{2}(?::|\n|$))+)", out, re.S)
    gh = re.sub(r"[^0-9a-f]", "", gm.group(1))
    if gh[:2] != "04":
        raise ValueError(f"{name}: generator is not uncompressed")
    half = (len(gh) - 2) // 2
    gx, gy = int(gh[2:2 + half], 16), int(gh[2 + half:], 16)

    sm = re.search(r"Seed:\s*((?:\s*[0-9a-f]{2}(?::|\n|$))+)", out, re.S)
    seed = re.sub(r"[^0-9a-f]", "", sm.group(1)).upper() if sm else None

    # Sanity checks that cost nothing and catch a bad parse immediately.
    if a != p - 3:
        raise ValueError(f"{name}: a != -3 mod p; unexpected for this family")
    if (gy * gy - (gx ** 3 + a * gx + b)) % p != 0:
        raise ValueError(f"{name}: generator is not on the curve")

    return {
        "openssl_name": name,
        "p": hex(p), "a": hex(a), "b": hex(b), "n": hex(n),
        "gx": hex(gx), "gy": hex(gy),
        "seed": seed,
        "p_bits": p.bit_length(), "n_bits": n.bit_length(),
        "p_mod_4": p % 4,
    }


def main() -> int:
    version = subprocess.run(["openssl", "version"], capture_output=True,
                             text=True, check=True).stdout.strip()
    curves = {}
    for name, label in CURVES:
        rec = extract(name)
        rec["label"] = label
        curves[name] = rec
        print(f"  {name:12} p={rec['p_bits']:3}b  seed={rec['seed']}")

    doc = {
        "_provenance": {
            "source": "OpenSSL explicit curve parameters",
            "command": "openssl ecparam -name <curve> -param_enc explicit -text -noout",
            "openssl_version": version,
            "fetched_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "source_count": 1,
            "note": (
                "Operating rule 1 requires a second independent source before "
                "these values back any claim. Cross-check against FIPS 186-2 "
                "Appendix 6 / SEC 2 or the std-curves database and raise "
                "source_count."
            ),
        },
        "curves": curves,
    }
    dest = Path(__file__).resolve().parent / "params" / "prime_curves_openssl.json"
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text(json.dumps(doc, indent=1) + "\n")
    print(f"wrote {dest} ({len(curves)} curves)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
