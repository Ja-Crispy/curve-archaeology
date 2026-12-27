"""Curve parameters for the solver acceptance tests, pinned from OpenSSL.

Operating rule 1: no constants from memory. Everything the solvers compare
against (p, Gx, SEED) is parsed by script from

    openssl ecparam -name <curve> -param_enc explicit -text -noout

and written to `solvers/params_openssl.json` with the OpenSSL version and
fetch date. `solvers/tests.py` re-parses OpenSSL at test time and fails if
the JSON disagrees, and also checks the seed strings the lead quoted in the
task brief against this output before they are used. The repository-wide
second source (std-curves / FIPS 186-2) lives in `data/params/` (another
builder's directory) -- this file is deliberately a private copy so
`solvers/` stays self-contained.
"""

from __future__ import annotations

import json
import os
import re
import subprocess
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
JSON_PATH = HERE / "params_openssl.json"

# OpenSSL name -> (label, FreeLIP-era base point?)
CURVES = {
    "prime192v1": "P-192 / secp192r1",
    "prime192v2": "X9.62 prime192v2",
    "prime192v3": "X9.62 prime192v3",
    "prime239v1": "X9.62 prime239v1",
    "prime239v2": "X9.62 prime239v2",
    "prime239v3": "X9.62 prime239v3",
    "secp224r1": "P-224",
    "prime256v1": "P-256 / secp256r1",
    "secp384r1": "P-384",
    "secp521r1": "P-521",
}

_FIELDS = ("Prime", "A", "B", "Generator", "Order", "Seed", "Cofactor")


def _hexblob(lines: list[str]) -> str:
    return "".join(l.strip().replace(":", "") for l in lines)


def parse_openssl_explicit(text: str) -> dict:
    """Parse the `-text` output of `openssl ecparam -param_enc explicit`."""
    out: dict = {}
    cur = None
    buf: list[str] = []

    def flush():
        nonlocal cur, buf
        if cur is not None:
            out[cur] = _hexblob(buf)
        cur, buf = None, []

    for line in text.splitlines():
        m = re.match(r"^\s*([A-Za-z]+)(?: \((\w+)\))?:\s*(.*)$", line)
        if m and m.group(1) in _FIELDS:
            flush()
            key = m.group(1)
            rest = m.group(3).strip()
            if key == "Cofactor":
                out["Cofactor"] = int(rest.split()[0])
                continue
            cur = key
            if rest:
                buf.append(rest)
        elif cur is not None and re.match(r"^\s+[0-9a-f:]+\s*$", line):
            buf.append(line)
        else:
            flush()
    flush()
    return out


def fetch_openssl(name: str) -> dict:
    txt = subprocess.run(
        ["openssl", "ecparam", "-name", name, "-param_enc", "explicit",
         "-text", "-noout"], check=True, capture_output=True, text=True).stdout
    d = parse_openssl_explicit(txt)
    gen = d["Generator"]
    assert gen.startswith("04"), gen
    body = gen[2:]
    half = len(body) // 2
    p = int(d["Prime"], 16)
    return {
        "openssl_name": name,
        "label": CURVES[name],
        "p": hex(p),
        "a": hex(int(d["A"], 16)),
        "b": hex(int(d["B"], 16)),
        "gx": hex(int(body[:half], 16)),
        "gy": hex(int(body[half:], 16)),
        "n": hex(int(d["Order"], 16)),
        "seed": d.get("Seed", "").upper(),
        "p_bits": p.bit_length(),
    }


def openssl_version() -> str:
    return subprocess.run(["openssl", "version"], check=True,
                          capture_output=True, text=True).stdout.strip()


def build() -> dict:
    return {
        "_provenance": {
            "source": "OpenSSL explicit curve parameters (reference runtime)",
            "command": "openssl ecparam -name <curve> -param_enc explicit -text -noout",
            "openssl_version": openssl_version(),
            "fetched_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "parser": "solvers/_params.py",
            "note": "Private copy for solvers/; cross-check vs data/params and std-curves is the lead's job.",
        },
        "curves": {name: fetch_openssl(name) for name in CURVES},
    }


def load(refresh: bool = False) -> dict:
    """Load the pinned JSON (writing it on first use)."""
    if refresh or not JSON_PATH.exists():
        data = build()
        JSON_PATH.write_text(json.dumps(data, indent=1) + "\n")
        return data
    return json.loads(JSON_PATH.read_text())


def curve(name: str) -> dict:
    c = dict(load()["curves"][name])
    for k in ("p", "a", "b", "gx", "gy", "n"):
        c[k] = int(c[k], 16)
    return c


if __name__ == "__main__":
    d = load(refresh=True)
    print(f"wrote {JSON_PATH} ({d['_provenance']['openssl_version']})")
    for n, c in d["curves"].items():
        print(f"  {n:11} {c['p_bits']:4d} bits  seed={c['seed']}")
