"""Repeat the interoperability run and check that failures cannot pass silently."""
from pathlib import Path
import os
import shutil
import subprocess
import tempfile

SOURCE = Path(__file__).with_name("Interop.java").resolve()
OPENSSL = shutil.which("openssl")

# The stub is visible only to the test process and its children. Forward the valid
# check, then simulate the selected fault on the first negative control.
STUB = """#!/bin/sh
case " $* " in
  *" -verify "*)
    if [ -f .previous ]; then
      case "$SIMULATE" in
        error) echo 'simulated process failure' >&2; exit 1 ;;
        accept) echo 'Verified OK'; exit 0 ;;
      esac
    fi
    touch .previous ;;
esac
exec "$REAL_OPENSSL" "$@"
"""


def run(mode="normal"):
    if not OPENSSL:
        raise RuntimeError("OpenSSL is unavailable")
    with tempfile.TemporaryDirectory() as tmp:
        base = Path(tmp)
        work = base / "work"
        work.mkdir()
        env = os.environ.copy()
        if mode != "normal":
            stub = base / "openssl"
            stub.write_text(STUB)
            stub.chmod(0o700)
            env.update(PATH=tmp + os.pathsep + env["PATH"],
                       SIMULATE=mode, REAL_OPENSSL=OPENSSL)
        result = subprocess.run(
            ["java", f"-Djava.io.tmpdir={work}", str(SOURCE)],
            capture_output=True, text=True, env=env, timeout=45
        )
        if list(work.glob("ecdsa-interop-*")):
            raise RuntimeError("Temporary key directory was not removed")
        if mode == "normal":
            result.check_returncode()
            lines = result.stdout.splitlines()
            rows = [line.split("\t") for line in lines[3:-1]]
            expected = {(curve, digest, direction, "4", "16")
                        for curve, digest in [("secp256r1", "SHA256"),
                                              ("secp384r1", "SHA384"),
                                              ("secp521r1", "SHA512")]
                        for direction in ("OpenSSL -> SunEC", "SunEC -> OpenSSL")}
            if len(rows) != 6 or set(map(tuple, rows)) != expected or lines[-1] != "PASS":
                raise AssertionError(result.stdout)
            return result.stdout
        reason = {"accept": "message unexpected acceptance=true",
                  "error": "Unexpected OpenSSL verification result"}[mode]
        if not result.returncode or reason not in result.stderr or "PASS" in result.stdout:
            raise AssertionError(f"Unexpected {mode} outcome: {result}")
        return f"PASS: detected simulated {mode} fault and removed temporary files"


if __name__ == "__main__":
    first = run()
    print(first, end="")
    if run() != first:
        raise AssertionError("Run summaries differed")
    print("PASS: repeated all six groups with fresh keys and identical counts")
    print(run("error"))
    print(run("accept"))
