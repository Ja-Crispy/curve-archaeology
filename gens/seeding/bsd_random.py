"""srandom() table fills for BSD random() (three historical forms).

    bsd    : state[i] = 1103515245 * state[i-1] + 12345   mod 2^32   (4.3BSD random.c)
    libc5  : state[i] = 1103515145 * state[i-1] + 12345   mod 2^32   (Linux libc5; [FS] GSL rng/random.c)
    glibc2 : state[i] = 16807 * state[i-1] mod (2^31-1)   via Schrage  (glibc random_r.c)

Returns the raw table BEFORE the 10*deg warm-up draws (core.bsd_random.BSDRandom.seed does those).
"""

from __future__ import annotations

MASK32 = 0xFFFFFFFF


def fill_bsd(seed: int, deg: int) -> list[int]:
    st = [seed & MASK32]
    for _ in range(1, deg):
        st.append((1103515245 * st[-1] + 12345) & MASK32)
    return st


def fill_libc5(seed: int, deg: int) -> list[int]:
    st = [seed & MASK32]
    for _ in range(1, deg):
        st.append((1103515145 * st[-1] + 12345) & MASK32)
    return st


def fill_glibc2(seed: int, deg: int) -> list[int]:
    """glibc __srandom_r: word is int32; hi = word / 127773, lo = word % 127773
    (C truncating division), word = 16807*lo - 2836*hi, +2147483647 if negative."""
    seed &= MASK32
    if seed == 0:
        seed = 1
    word = seed - (1 << 32) if seed >= (1 << 31) else seed  # int32 view of the seed word
    st = [seed]
    for _ in range(1, deg):
        q, r = abs(word) // 127773, abs(word) % 127773
        if word < 0:
            q, r = -q, -r
        word = 16807 * r - 2836 * q
        if word < 0:
            word += 2147483647
        st.append(word & MASK32)
    return st


INIT_FORMS = {"bsd": fill_bsd, "libc5": fill_libc5, "glibc2": fill_glibc2}


def fill_table(seed: int, deg: int, init: str = "bsd") -> list[int]:
    return INIT_FORMS[init](seed, deg)
