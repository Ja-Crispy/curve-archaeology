#!/usr/bin/env bash
# Curve Archaeology — compute environment setup (verified 2026-12-24).
# Creates ./.venv with cypari (PARI 2.15.x), fpylll, gmpy2, numpy, pyyaml and installs
# PARI's seadata package into ./.paridata/data. Idempotent. Run from the repo root:
#   bash scripts/setup_env.sh
# Afterwards:  . .venv/bin/activate ; export CA_PARI_DATADIR="$PWD/.paridata/data"
set -euo pipefail
cd "$(dirname "$0")/.."
ROOT="$PWD"

if [ ! -x .venv/bin/python ]; then python3 -m venv .venv; fi
. .venv/bin/activate
pip install -q --upgrade pip
pip install -q cypari gmpy2 numpy pyyaml cysignals fpylll pypdf gostcrypto

# seadata: the PARI host frequently resets connections; the Debian orig tarball is the same 19.2 MB file.
if [ ! -d .paridata/data/seadata ]; then
  mkdir -p .paridata/dl .paridata/data
  ok=0
  for url in \
    "https://pari.math.u-bordeaux.fr/pub/pari/packages/seadata.tgz" \
    "https://deb.debian.org/debian/pool/main/p/pari-seadata/pari-seadata_0.20090618.orig.tar.gz"; do
    if curl -sSL --retry 2 --retry-delay 3 -o .paridata/dl/seadata.tgz "$url" && [ -s .paridata/dl/seadata.tgz ]; then ok=1; break; fi
  done
  [ "$ok" = 1 ] || { echo "seadata download failed from all mirrors" >&2; exit 1; }
  rm -rf .paridata/x && mkdir -p .paridata/x
  tar -xzf .paridata/dl/seadata.tgz --no-same-owner -C .paridata/x
  src="$(find .paridata/x -type d -name seadata | head -1)"
  rm -rf .paridata/data/seadata && cp -r "$src" .paridata/data/seadata && rm -rf .paridata/x
fi

export CA_PARI_DATADIR="$ROOT/.paridata/data"
.venv/bin/python - <<'EOF'
import os, time
from cypari import pari
try: pari('default(parisizemax, 2000000000)')
except Exception: pass
pari('default(datadir, "%s")' % os.environ["CA_PARI_DATADIR"])
p = 2**192 - 2**64 - 1; b = 0x64210519e59c80e70fa7e9ab72243049feb8deecc146b9b1
t0 = time.time(); n = int(pari.ellsea(pari.ellinit([-3, b], p)))
assert hex(n) == "0xffffffffffffffffffffffff99def836146bc9b1b4d22831", "P-192 order mismatch"
import fpylll, gmpy2
print("setup OK: PARI", pari.version(), "| P-192 full count %.2fs" % (time.time() - t0),
      "| fpylll", fpylll.__version__, "| gmpy2", gmpy2.version())
EOF
echo 'export CA_PARI_DATADIR="'"$ROOT"'/.paridata/data"' > .venv/ca_env.sh
echo "Activate with:  . .venv/bin/activate && . .venv/ca_env.sh"
