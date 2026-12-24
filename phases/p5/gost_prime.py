#!/usr/bin/env python
"""Standalone reproduction: the GOST R 34.10-2001 CryptoPro-C (= XchB) field prime is
GOST R 34.10-94 Procedure A' (32-bit LCG y <- 97781173*y + c mod 2^32) with t = 256, x0 = 3, c = 0x123.
Needs cypari (PARI factorint).  Run:  python phases/p5/gost_prime.py   (prints every value)."""
import json, os, sys
from cypari import pari
pari.allocatemem(256 << 20, silent=True)
A, M, PS, T = 97781173, 1 << 32, 0x8000000B, 256          # LCG multiplier, modulus, fixed 32-bit prime p_s, bits
HERE = os.path.dirname(os.path.abspath(__file__))
PS_SETS = json.load(open(os.path.join(HERE, "gost_ec_params.json")))["param_sets"]  # parsed from RFC 4357 §11.4
P = int(next(s for s in PS_SETS if s["name"] == "id-GostR3410-2001-CryptoPro-C-ParamSet")["p"], 16)
print(f"target p (RFC 4357 CryptoPro-C/XchB) = {P:#x}  ({P.bit_length()} bits, p mod 4 = {P % 4})")

def ceil_div(a, b): return -(-a // b)

def procedure_A32(x0, c, t, expect=None):       # GOST R 34.10-94 Procedure A' (ceiling in step 9), returns (p, chain, trace)
    ts = [t]
    while ts[-1] >= 33: ts.append(ts[-1] // 2)
    s = len(ts) - 1; p = [0] * (s + 1); p[s] = PS; y0 = x0 % M; trace = []
    for m in range(s - 1, -1, -1):
        rm = ts[m] // 32
        while True:                                                         # step 6: draw rm words
            ys = [y0]
            for _ in range(rm): ys.append((A * ys[-1] + c) % M)
            Y = sum(ys[j] << (32 * j) for j in range(rm)); y0 = ys[rm]       # Y_m uses y_0..y_{rm-1}; step 8
            top = 1 << (ts[m] - 1)
            N = ceil_div(top, p[m + 1]) + (top * Y) // (p[m + 1] << (32 * rm))  # step 9 (ceiling + floor)
            N += N & 1
            k, hit = 0, None
            while p[m + 1] * (N + k) + 1 <= (1 << ts[m]):                   # step 11/12
                pm = p[m + 1] * (N + k) + 1
                if pow(2, p[m + 1] * (N + k), pm) == 1 and pow(2, N + k, pm) != 1: hit = pm; break
                k += 2
            if hit: p[m] = hit; trace.append((ts[m], ys[:rm], N, k)); break
        if expect and p[m] != expect[m]: return None, None, None       # early abort when verifying a candidate
    return p[0], p, trace

# ---- (a) forward -------------------------------------------------------------------------------------------
pf, chain_f, trace = procedure_A32(3, 0x123, T)
print(f"\n(a) forward: Procedure A'(x0=3, c=0x123, t=256) = {pf:#x}\n    equals target: {pf == P}")
for tm, ys, N, k in trace:
    print(f"    level t={tm:3d}: words y = {[hex(y) for y in ys]}  N = {N:#x}  k = {k}")

# ---- (b) backward ------------------------------------------------------------------------------------------
print("\n(b) backward: factor p-1 and walk the half-size prime chain")
def factors(n):
    f = pari.factorint(n); return [(int(f[i, 0]), int(f[i, 1])) for i in range(int(pari.matsize(f)[0]))]
chain, ts = [P], [256, 128, 64, 32]
for m in range(3):
    f = factors(chain[-1] - 1)
    print(f"    p_{m} - 1 = " + " * ".join(f"{q:#x}^{e}" if e > 1 else f"{q:#x}" for q, e in f))
    if m < 2:
        q = [q for q, _ in f if q.bit_length() == ts[m + 1]]; assert len(q) == 1, q; chain.append(q[0])
    else:
        assert (chain[-1] - 1) % PS == 0; chain.append(PS)
for m, pm in enumerate(chain): print(f"    p_{m} = {pm:#x}  ({pm.bit_length()} bits)")
N = [(chain[m] - 1) // chain[m + 1] for m in range(3)]
for m in range(3): print(f"    N_{m} + k_{m} = (p_{m} - 1)/p_{m+1} = {N[m]:#x}")
# Level t=128 (p_1 from p_2): N_1 = ceil(2^127/p_2) + floor(Y/(2 p_2)) (+1 if odd) + k, Y = y_2 + y_3 2^32 + y_4 2^64 + y_5 2^96.
# Hence Y in [F*2p_2, (F+1)*2p_2) for F = N_1 - ceil(2^127/p_2) - j, j = k + parity fix >= 0 -> y_5 and y_4 pinned.
first = ceil_div(1 << 127, chain[2]); G = N[1] - first; D = 2 * chain[2]
print(f"    level 128: ceil(2^127/p_2) = {first:#x};  G = N_1 - that = {G:#x}  (= floor(Y/(2 p_2)) + parity + k)")
ainv = pow(A, -1, M); S = lambda i: (pow(A, i, M * (A - 1)) - 1) // (A - 1) % M       # S_i = (A^i-1)/(A-1) mod 2^32
hits = {}
for j in range(0, 4096):
    F = G - j; lo, hi = F * D, (F + 1) * D                                            # Y interval
    for top64 in range(lo >> 64, ((hi - 1) >> 64) + 1):                               # y_4 + y_5 2^32 (3 candidates at most)
        y4, y5 = top64 & (M - 1), top64 >> 32
        c = (y5 - A * y4) % M                                                         # y_5 = A y_4 + c
        x0 = pow(ainv, 4, M) * (y4 - S(4) * c) % M                                    # y_4 = A^4 x0 + S_4 c  -> x0
        if (x0, c) not in hits and procedure_A32(x0, c, T, expect=chain)[1] == chain: hits[(x0, c)] = (j, y4, y5, c, x0)
print(f"    candidates (j, y_4, y_5, c, x0) reproducing the whole chain: {[(j, hex(a), hex(b), hex(c), hex(x)) for j, a, b, c, x in hits.values()]}")
assert len(hits) == 1
j, y4, y5, c, x0 = next(iter(hits.values()))
print(f"    recovered words: y_4 = {y4:#x}, y_5 = {y5:#x}  ->  c = y_5 - A*y_4 mod 2^32 = {c:#x} = {c}")
seq = [y4]
for i in range(4): seq.insert(0, (seq[0] - c) * ainv % M)                             # step the LCG backwards
print(f"    backwards y_4 -> y_0: {[hex(y) for y in seq]}  ->  x0 = y_0 = {seq[0]:#x} = {seq[0]}")
pb = procedure_A32(x0, c, T)[0]
print(f"    forward from recovered (x0={x0}, c={c:#x}): {pb:#x}\n    equals target: {pb == P}")
sys.exit(0 if (pf == P and pb == P and (x0, c) == (3, 0x123)) else 1)
