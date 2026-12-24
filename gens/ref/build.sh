#!/usr/bin/env bash
# Regenerate every REFERENCE-RUNTIME vector file in gens/vectors/ from
# installed software (system libc, JDK, libgmp from the gmpy2 wheel, cypari,
# CPython) and -- when the fetched FreeLIP sources are present -- from the
# original lip.c. Spec/source-embedded vectors live in the other JSON files
# and are written by hand from the fetched documents (see research/gens.md).
#
# Usage:  VENV=/path/to/venv LIPDIR=/path/with/lip.c bash gens/ref/build.sh
set -euo pipefail
cd "$(dirname "$0")"
OUT=../vectors
VENV=${VENV:-}
PY=${VENV:+$VENV/bin/python}; PY=${PY:-python3}

echo "[rand48] system libc"
gcc -O2 -std=gnu99 -o /tmp/rand48_ref rand48_ref.c && /tmp/rand48_ref > $OUT/rand48_runtime.json

echo "[rand table] C transcriptions of the fetched rand() sources"
gcc -O2 -std=gnu99 -o /tmp/rand_table_ref rand_table_ref.c && /tmp/rand_table_ref > $OUT/rand_table_runtime.json

echo "[parsed sources] tables and test values extracted from the fetched files (needs DLROOT=scratch download root)"
if [ -n "${DLROOT:-}" ]; then
  python3 -I parse_sources.py "$DLROOT" > $OUT/parsed_sources.json
  python3 -I parse_rfc4357.py "$DLROOT/dl_gens_4/rfc4357.txt" > $OUT/gost_rfc4357.json
else echo "  DLROOT not set; keeping the committed parsed_sources.json / gost_rfc4357.json"; fi

echo "[java]"
if command -v javac >/dev/null; then
  TMPJ=$(mktemp -d); javac -d "$TMPJ" JavaRandomRef.java && java -cp "$TMPJ" JavaRandomRef > $OUT/java_runtime.json; rm -rf "$TMPJ"
else echo "  javac not found; skipped"; fi

echo "[gmp] libgmp from the gmpy2 wheel"
if [ -n "$VENV" ]; then
  SP=$($PY -c "import gmpy2,os;print(os.path.dirname(gmpy2.__file__))")
  LIBDIR=$(dirname "$SP")/gmpy2.libs
  SO=$(ls "$LIBDIR"/libgmp-*.so* | head -1)
  gcc -O2 -I"$SP" -o /tmp/gmp_ref gmp_ref.c "$SO" -Wl,-rpath,"$LIBDIR" && /tmp/gmp_ref > $OUT/gmp_runtime.json
else echo "  VENV not set; skipped"; fi

echo "[python/pari/gmpy2 runtimes]"
$PY runtime_vectors.py > $OUT/runtime_python_pari_gmpy2.json

echo "[freelip] original lip.c"
if [ -n "${LIPDIR:-}" ] && [ -f "$LIPDIR/lip.c" ]; then
  P192=$($PY -c "import json;d=json.load(open('../../data/params/prime_curves_openssl.json'));c=d['curves']['prime192v1'];print(int(c['p'],16) if isinstance(c['p'],str) else c['p'])")
  # FreeLIP 1.1 assumes a 32-bit long for NBITS 26/30: on an LP64 host those builds
  # corrupt the heap (-DSINGLE_MUL) or loop forever (-DSIZEOFLONG=8), and no 32-bit
  # toolchain is installed. The -DALPHA configuration (NBITS=62, 64-bit long) runs,
  # and checks the same 3^121 mod 2^107-1 state update with 62-bit limbs.
  T62=$(mktemp -d); cp "$LIPDIR/lip.c" "$LIPDIR/lip.h" "$T62/"; : > "$T62/lippar.h"
  gcc -O1 -w -DALPHA -I"$T62" -o /tmp/freelip_ref62 freelip_ref.c "$T62/lip.c" -lm && /tmp/freelip_ref62 "$P192" > $OUT/freelip_runtime_nbits62.json
  rm -rf "$T62"
else echo "  LIPDIR not set or lip.c missing; skipped"; fi
echo done
