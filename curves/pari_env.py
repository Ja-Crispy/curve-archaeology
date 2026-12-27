"""Configure PARI (via cypari) for point counting.

Call `configure()` once per process. It sets `parisizemax` (PARI grows its
stack up to this) and the data directory holding the `seadata` package
(modular polynomials; without it SEA is 3-4x slower and `ellsea` on large
fields may fall back to Schoof). The data directory comes from, in order:
the `CA_PARI_DATADIR` environment variable, the `PARI_DATADIR=` line of the
scratch `READY` marker written by the environment setup, or PARI's own
default. `info()` reports what is in effect so every count can be
reproduced in the pinned container (CLAUDE.md rule 11).
"""

from __future__ import annotations

import os
from pathlib import Path

DEFAULT_READY = Path("/tmp/claude-0/s/503358631545/scratchpad/READY")
_CONFIGURED: dict | None = None


def _datadir_from_ready(path: Path = DEFAULT_READY) -> str | None:
    if not path.exists():
        return None
    for line in path.read_text().splitlines():
        if line.startswith("PARI_DATADIR="):
            return line.split("=", 1)[1].strip()
    return None


def configure(parisizemax: int = 2_000_000_000, datadir: str | None = None) -> dict:
    """Return {"pari": pari, "datadir": ..., "version": ..., "seadata": bool}."""
    global _CONFIGURED
    if _CONFIGURED is not None:
        return _CONFIGURED
    from cypari import pari
    try:
        pari(f"default(parisizemax, {parisizemax})")
    except Exception:
        pass          # cypari raises on this default but the change takes effect
    datadir = datadir or os.environ.get("CA_PARI_DATADIR") or _datadir_from_ready()
    if datadir:
        pari(f'default(datadir, "{datadir}")')
    version = tuple(int(x) for x in str(pari("version()")).strip("[]").split(","))
    effective = str(pari("default(datadir)")).strip('"')
    seadata = any(Path(effective, f).exists() for f in ("seadata", "sea2", "sea3")) or \
        Path(effective).exists() and any(p.name.startswith("sea") for p in Path(effective).iterdir())
    _CONFIGURED = {"pari": pari, "datadir": effective, "version": version, "seadata": seadata,
                   "parisizemax": parisizemax}
    return _CONFIGURED


def info() -> dict:
    c = configure()
    return {k: v for k, v in c.items() if k != "pari"}
