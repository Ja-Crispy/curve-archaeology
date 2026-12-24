/* Independent C implementation of FreeLIP's zrandom (lip.c: zrstarts, zrandom)
 * over unsigned __int128, NOT derived from lip.c's limb arithmetic.
 *   state <- state * 3^121 mod (2^107 - 1), reject state >= p - (p mod b),
 *   return state mod b.           b = RADIX = 2^26 (SINGLE_MUL build).
 * build: gcc -O2 -o zrandom_ref zrandom_ref.c
 * usage: zrandom_ref <seed> <n> [b]  -> n lines of zrandom(b)
 */
#include <stdio.h>
#include <stdlib.h>
typedef unsigned __int128 u128;
static const u128 P = (((u128)1) << 107) - 1;
static u128 mulmod(u128 a, u128 b) {       /* a,b < 2^107: schoolbook in 54-bit halves */
    u128 a0 = a & ((((u128)1) << 54) - 1), a1 = a >> 54;
    u128 b0 = b & ((((u128)1) << 54) - 1), b1 = b >> 54;
    /* a*b = a1 b1 2^108 + (a1 b0 + a0 b1) 2^54 + a0 b0 ; 2^107 == 1 mod P */
    u128 r = (a0 * b0) % P;
    u128 mid = ((a1 * b0) % P + (a0 * b1) % P) % P;
    /* 2^54 mod P == 2^54 */
    for (int i = 0; i < 54; i++) { mid <<= 1; if (mid >= P) mid -= P; }
    r = (r + mid) % P;
    u128 hi = (a1 * b1) % P;                 /* times 2^108 == 2 mod P */
    hi = (hi * 2) % P;
    return (r + hi) % P;
}
static void print128(u128 v) {
    char buf[64]; int i = 63; buf[i] = 0;
    if (v == 0) { printf("0\n"); return; }
    while (v) { buf[--i] = '0' + (int)(v % 10); v /= 10; }
    printf("%s\n", buf + i);
}
int main(int argc, char **argv) {
    if (argc < 3) return 2;
    u128 seed = (u128)strtoull(argv[1], 0, 0) % P;
    long n = atol(argv[2]);
    u128 b = argc > 3 ? (u128)strtoull(argv[3], 0, 0) : (((u128)1) << 26);
    u128 g = 1, base = 3; int e = 121;
    while (e) { if (e & 1) g = mulmod(g, base); base = mulmod(base, base); e >>= 1; }
    u128 bound = P - (P % b);
    for (long i = 0; i < n; i++) {
        do { seed = mulmod(seed, g); } while (seed >= bound);
        print128(seed % b);
    }
    return 0;
}
