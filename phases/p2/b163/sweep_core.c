/* sweep_core.c -- hot loops for phases/p2/b163/sweep.py (the B-163 seed and its four siblings).
 * Adapted from phases/p5/siblings/sweep_core.c (same generator transcriptions, same window table);
 * new here: f=8 windows, gmp_lc64 (2^64 LCG), pari23_chunk16, GMP-2 random() glue classes, the
 * sign-extended mrand48 long, xsubi48, stage F2 (any-state at every BIT offset), stage R (the ten
 * 1997-98 srand48 streams) and stage X (two-source meet-in-the-middle mixes).
 *
 *   sweep_core targets.txt S <label> <seed_lo> <seed_hi> <positions> <class_lo> <class_hi>
 *   sweep_core targets.txt D <positions>
 *   sweep_core targets.txt R <positions> <srand48_arg>...
 *   sweep_core targets.txt F2 [class_lo class_hi]
 *   sweep_core targets.txt X <P> <centre> <halfwidth> [<centre> <halfwidth> ...]
 *   sweep_core selftest <class> <seed> <n>
 *   sweep_core list
 *
 * targets.txt: one target per line: "<id> <hex bytes>". Output: JSON objects, one per line.
 */
#include <stdio.h>
#include <stdlib.h>
#include <stdint.h>
#include <string.h>
#include <inttypes.h>

typedef uint64_t u64; typedef uint32_t u32; typedef int64_t i64; typedef int32_t i32;

/* ------------------------------------------------------------------ targets + window table */
typedef struct { char id[80]; int len; unsigned char *b; } Target;
static Target *T; static int NT;
typedef struct { u64 key; int t, f, e, rev, off; } Win;
static Win *W; static int NW, CW;
static u64 *H; static u64 HMASK;

static u64 read_field(const unsigned char *p, int f, int e) {
    u64 v = 0;
    if (!e) for (int i = 0; i < f; i++) v = (v << 8) | p[i];
    else    for (int i = f - 1; i >= 0; i--) v = (v << 8) | p[i];
    return v;
}
static u64 target_field(const Target *t, int off, int f, int e, int rev, int idx) {
    int k = 8 / f;
    int pos = rev ? off + (k - 1 - idx) * f : off + idx * f;
    if (pos < 0 || pos + f > t->len) return (u64)-1;
    return read_field(t->b + pos, f, e);
}
static void hins(u64 key) {
    u64 h = (key * 0x9E3779B97F4A7C15ULL) >> 20; h &= HMASK;
    while (H[h] != 0 && H[h] != key) h = (h + 1) & HMASK;
    H[h] = key;
}
static int hhas(u64 key) {
    u64 h = (key * 0x9E3779B97F4A7C15ULL) >> 20; h &= HMASK;
    while (H[h] != 0) { if (H[h] == key) return 1; h = (h + 1) & HMASK; }
    return 0;
}
static void build_windows(void) {
    CW = 1 << 16; W = malloc(sizeof(Win) * CW); NW = 0;
    for (int t = 0; t < NT; t++) {
        for (int f = 1; f <= 8; f *= 2) for (int e = 0; e < (f == 1 ? 1 : 2); e++) for (int rev = 0; rev < (f == 8 ? 1 : 2); rev++)
            for (int off = 0; off + 8 <= T[t].len; off++) {
                u64 key = 0; int k = 8 / f;
                for (int i = 0; i < k; i++) key = (key << (8 * f)) | target_field(&T[t], off, f, e, rev, i);
                if (NW == CW) { CW *= 2; W = realloc(W, sizeof(Win) * CW); }
                W[NW].key = key; W[NW].t = t; W[NW].f = f; W[NW].e = e; W[NW].rev = rev; W[NW].off = off; NW++;
            }
    }
    u64 sz = 1; while (sz < (u64)NW * 4) sz <<= 1; if (sz < 1024) sz = 1024;
    H = calloc(sz, sizeof(u64)); HMASK = sz - 1;
    for (int i = 0; i < NW; i++) hins(W[i].key ? W[i].key : 1);
}
static inline int probe(u64 key) { return hhas(key ? key : 1); }

/* ------------------------------------------------------------------ generators */
#define MT_N 624
#define MT_M 397
typedef struct {
    int type;            /* 0 lcg (a,c,m; m==0 means 2^64), 1 rand48, 2 mt, 3 random3, 4 random3 + GMP-2 glue */
    const char *name;
    u64 a, c, m; int shift, width, f;   /* f = field bytes */
    int seeding;
    u64 dflt; int has_default;
    const char *tag;
    int sext;            /* 1: output sign-extended from `width` bits to 64 (mrand48 stored in a long) */
    int f2;              /* 1: eligible for stage F2 (any-state) */
    u64 x;
    u32 mt[MT_N]; int mti;
    u32 st[31]; int fp, rp;
} Gen;

/* seeding codes: lcg: 0 X=s, 1 X=2s+1, 2 X=s but 0->1 ; rand48: 0 srand48, 1 java ; mt: 0 init_genrand 2002, 1 sgenrand 1998, 2 init_1999, 3 init_by_array([s]) ; random3/glue: 0 glibc2 fill, 1 bsd fill */
static Gen G[] = {
 /* type name a c m shift width f seeding dflt has_default tag sext f2 */
 {1, "lrand48",       0x5DEECE66DULL, 0xB, 1ULL<<48, 17, 31, 4, 0, 0x1234ABCD330EULL, 1, "FP", 0, 1},
 {1, "mrand48",       0x5DEECE66DULL, 0xB, 1ULL<<48, 16, 32, 4, 0, 0x1234ABCD330EULL, 1, "FP", 0, 1},
 {1, "mrand48_long64",0x5DEECE66DULL, 0xB, 1ULL<<48, 16, 32, 8, 0, 0x1234ABCD330EULL, 1, "FP", 1, 1},
 {1, "drand48_byte",  0x5DEECE66DULL, 0xB, 1ULL<<48, 40, 8,  1, 0, 0x1234ABCD330EULL, 1, "FP", 0, 0},
 {1, "drand48_16",    0x5DEECE66DULL, 0xB, 1ULL<<48, 32, 16, 2, 0, 0x1234ABCD330EULL, 1, "FP", 0, 0},
 {1, "lrand48_15top", 0x5DEECE66DULL, 0xB, 1ULL<<48, 33, 15, 2, 0, 0x1234ABCD330EULL, 1, "FP", 0, 0},
 {1, "lrand48_lo16",  0x5DEECE66DULL, 0xB, 1ULL<<48, 17, 16, 2, 0, 0x1234ABCD330EULL, 1, "FP", 0, 1},
 {1, "lrand48_lo15",  0x5DEECE66DULL, 0xB, 1ULL<<48, 17, 15, 2, 0, 0x1234ABCD330EULL, 1, "FP", 0, 1},
 {1, "lrand48_lo8",   0x5DEECE66DULL, 0xB, 1ULL<<48, 17, 8,  1, 0, 0x1234ABCD330EULL, 1, "FP", 0, 1},
 {1, "mrand48_lo16",  0x5DEECE66DULL, 0xB, 1ULL<<48, 16, 16, 2, 0, 0x1234ABCD330EULL, 1, "FP", 0, 1},
 {1, "mrand48_lo8",   0x5DEECE66DULL, 0xB, 1ULL<<48, 16, 8,  1, 0, 0x1234ABCD330EULL, 1, "FP", 0, 1},
 {1, "xsubi48",       0x5DEECE66DULL, 0xB, 1ULL<<48, 0,  48, 6, 0, 0x1234ABCD330EULL, 0, "FP", 0, 1},
 {1, "lrand48_glibc0",0x5DEECE66DULL, 0xB, 1ULL<<48, 17, 31, 4, 0, 0, 1, "FP", 0, 0},
 {1, "mrand48_glibc0",0x5DEECE66DULL, 0xB, 1ULL<<48, 16, 32, 4, 0, 0, 1, "FP", 0, 0},
 {1, "mrand48_long64_glibc0",0x5DEECE66DULL, 0xB, 1ULL<<48, 16, 32, 8, 0, 0, 1, "FP", 1, 0},
 {1, "drand48_byte_glibc0",0x5DEECE66DULL, 0xB, 1ULL<<48, 40, 8, 1, 0, 0, 1, "FP", 0, 0},
 {1, "drand48_16_glibc0",0x5DEECE66DULL, 0xB, 1ULL<<48, 32, 16, 2, 0, 0, 1, "FP", 0, 0},
 {1, "java_next32",   0x5DEECE66DULL, 0xB, 1ULL<<48, 16, 32, 4, 1, 0, 0, "FP", 0, 0},
 {0, "ansi15",        1103515245, 12345, 1ULL<<32, 16, 15, 2, 0, 1, 1, "FP", 0, 1},
 {0, "bsd43_31",      1103515245, 12345, 1ULL<<32, 0,  31, 4, 0, 1, 1, "FP", 0, 1},
 {0, "msvc15",        214013, 2531011,   1ULL<<32, 16, 15, 2, 0, 1, 1, "FS", 0, 1},
 {0, "borland15",     22695477, 1,       1ULL<<32, 16, 15, 2, 0, 1, 1, "FS", 0, 1},
 {0, "borland31",     22695477, 1,       1ULL<<32, 0,  31, 4, 0, 1, 1, "FS", 0, 1},
 {0, "delphi32",      134775813, 1,      1ULL<<32, 0,  32, 4, 0, 0, 1, "FS", 0, 1},
 {0, "delphi16",      134775813, 1,      1ULL<<32, 16, 16, 2, 0, 0, 1, "FS", 0, 1},
 {0, "delphi8",       134775813, 1,      1ULL<<32, 24, 8,  1, 0, 0, 1, "FS", 0, 1},
 {0, "vax32",         69069, 1,          1ULL<<32, 0,  32, 4, 0, 1, 1, "FP", 0, 1},
 {0, "minstd0_31",    16807, 0,  (1ULL<<31)-1, 0, 31, 4, 2, 1, 1, "FP", 0, 1},
 {0, "minstd_31",     48271, 0,  (1ULL<<31)-1, 0, 31, 4, 2, 1, 1, "FP", 0, 1},
 {0, "randu31",       65539, 0,  1ULL<<31, 0, 31, 4, 1, 1, 1, "FP-implausible", 0, 1},
 {0, "pari23_31",     1000276549, 12347, 1ULL<<31, 0, 31, 4, 0, 1, 1, "FP", 0, 1},
 {0, "pari23_chunk16",1000276549, 12347, 1ULL<<31, 12, 16, 2, 0, 1, 1, "FP", 0, 1},
 {0, "borosh32",      1812433253, 0,     1ULL<<32, 0, 32, 4, 1, 1, 1, "FP-implausible", 0, 1},
 {0, "gmp_lc64",      0xBAECD515DAF0B49DULL, 1, 0, 32, 32, 4, 0, 0, 1, "FP-implausible", 0, 0},
 {2, "mt19937_2002",  0,0,0, 0, 32, 4, 0, 5489, 1, "FP-implausible", 0, 0},
 {2, "mt19937_1998",  0,0,0, 0, 32, 4, 1, 4357, 1, "FP", 0, 0},
 {2, "mt19937_1999",  0,0,0, 0, 32, 4, 2, 4357, 1, "FP", 0, 0},
 {2, "cpython_mt",    0,0,0, 0, 32, 4, 3, 0, 0, "FP-implausible", 0, 0},
 {3, "glibc_random3", 0,0,0, 0, 31, 4, 0, 1, 1, "FP", 0, 0},
 {3, "bsd_random3",   0,0,0, 0, 31, 4, 1, 1, 1, "FP", 0, 0},
 {4, "gmp2_glue_glibc3",0,0,0, 0, 32, 4, 0, 1, 1, "FP", 0, 0},
 {4, "gmp2_glue_bsd3",0,0,0, 0, 32, 4, 1, 1, 1, "FP", 0, 0},
};
#define NG ((int)(sizeof(G)/sizeof(G[0])))

static void mt_init_genrand(Gen *g, u32 s) {
    g->mt[0] = s;
    for (int i = 1; i < MT_N; i++) g->mt[i] = 1812433253U * (g->mt[i-1] ^ (g->mt[i-1] >> 30)) + (u32)i;
    g->mti = MT_N;
}
static void mt_seed(Gen *g, u64 seed) {
    u32 s = (u32)seed;
    if (g->seeding == 0) { mt_init_genrand(g, s); }
    else if (g->seeding == 1) { if (s == 0) s = 4357; g->mt[0] = s; for (int i = 1; i < MT_N; i++) g->mt[i] = 69069U * g->mt[i-1]; g->mti = MT_N; }
    else if (g->seeding == 2) { if (s == 0) s = 4357; for (int i = 0; i < MT_N; i++) { u32 w = s & 0xffff0000U; s = 69069U * s + 1; w |= (s & 0xffff0000U) >> 16; s = 69069U * s + 1; g->mt[i] = w; } g->mti = MT_N; }
    else {
        mt_init_genrand(g, 19650218U);
        int i = 1, j = 0, klen = 1; u32 key[1] = { s };
        for (int k = (MT_N > klen ? MT_N : klen); k; k--) {
            g->mt[i] = (g->mt[i] ^ ((g->mt[i-1] ^ (g->mt[i-1] >> 30)) * 1664525U)) + key[j] + (u32)j;
            i++; j++; if (i >= MT_N) { g->mt[0] = g->mt[MT_N-1]; i = 1; } if (j >= klen) j = 0;
        }
        for (int k = MT_N - 1; k; k--) {
            g->mt[i] = (g->mt[i] ^ ((g->mt[i-1] ^ (g->mt[i-1] >> 30)) * 1566083941U)) - (u32)i;
            i++; if (i >= MT_N) { g->mt[0] = g->mt[MT_N-1]; i = 1; }
        }
        g->mt[0] = 0x80000000U; g->mti = MT_N;
    }
}
static inline u32 mt_next(Gen *g) {
    if (g->mti >= MT_N) {
        u32 *mt = g->mt;
        for (int kk = 0; kk < MT_N; kk++) {
            u32 y = (mt[kk] & 0x80000000U) | (mt[(kk + 1) % MT_N] & 0x7fffffffU);
            u32 v = mt[(kk + MT_M) % MT_N] ^ (y >> 1);
            if (y & 1) v ^= 0x9908B0DFU;
            mt[kk] = v;
        }
        g->mti = 0;
    }
    u32 y = g->mt[g->mti++];
    y ^= y >> 11; y ^= (y << 7) & 0x9D2C5680U; y ^= (y << 15) & 0xEFC60000U; y ^= y >> 18;
    return y;
}
static void r3_seed(Gen *g, u64 seed) {
    u32 s = (u32)seed;
    if (g->seeding == 0) {
        if (s == 0) s = 1;
        i32 word = (i32)s; g->st[0] = s;
        for (int i = 1; i < 31; i++) { i32 hi = word / 127773, lo = word % 127773; word = 16807 * lo - 2836 * hi; if (word < 0) word += 2147483647; g->st[i] = (u32)word; }
    } else {
        g->st[0] = s; for (int i = 1; i < 31; i++) g->st[i] = 1103515245U * g->st[i-1] + 12345U;
    }
    g->fp = 3; g->rp = 0;
    for (int i = 0; i < 310; i++) { u32 v = g->st[g->fp] + g->st[g->rp]; g->st[g->fp] = v; if (++g->fp >= 31) { g->fp = 0; g->rp++; } else if (++g->rp >= 31) g->rp = 0; }
}
static inline u32 r3_next(Gen *g) {
    u32 v = g->st[g->fp] + g->st[g->rp]; g->st[g->fp] = v;
    if (++g->fp >= 31) { g->fp = 0; g->rp++; } else if (++g->rp >= 31) g->rp = 0;
    return v >> 1;
}
static inline u64 lcg_mod(const Gen *g, u64 s) { return g->m ? s % g->m : s; }
static void gen_seed(Gen *g, u64 seed) {
    switch (g->type) {
    case 0: if (g->seeding == 1) g->x = lcg_mod(g, 2 * seed + 1); else if (g->seeding == 2) g->x = lcg_mod(g, seed) ? lcg_mod(g, seed) : 1; else g->x = lcg_mod(g, seed); break;
    case 1: g->x = g->seeding == 0 ? (((seed & 0xffffffffULL) << 16) | 0x330E) : ((seed ^ 0x5DEECE66DULL) & ((1ULL<<48)-1)); break;
    case 2: mt_seed(g, seed); break;
    default: r3_seed(g, seed); break;
    }
}
static void gen_set_state(Gen *g, u64 state) {
    if (g->type <= 1) g->x = state; else if (g->type == 2) { if (g->seeding == 1 || g->seeding == 2) mt_seed(g, state); else mt_init_genrand(g, (u32)state); } else r3_seed(g, state);
}
static inline u64 gen_next(Gen *g) {
    u64 v;
    switch (g->type) {
    case 0:
        if (g->m == 0) g->x = g->a * g->x + g->c;
        else if (g->m == (1ULL<<32)) g->x = (u32)(g->a * g->x + g->c);
        else if (g->m == ((1ULL<<31)-1)) g->x = (g->a * g->x) % g->m;
        else g->x = (g->a * g->x + g->c) & (g->m - 1);
        v = (g->x >> g->shift) & (g->width == 64 ? ~0ULL : ((1ULL << g->width) - 1)); break;
    case 1: g->x = (g->a * g->x + g->c) & ((1ULL<<48)-1); v = (g->x >> g->shift) & ((1ULL << g->width) - 1); break;
    case 2: v = mt_next(g); break;
    case 3: v = r3_next(g); break;
    default: { u32 r1 = r3_next(g), r2 = r3_next(g); v = (u32)(r1 ^ (r2 << 1)); break; }
    }
    if (g->sext) v = (u64)(i64)(i32)(u32)v;
    return v;
}

/* ------------------------------------------------------------------ hit extension (stages S/D/R) */
static int extend(Gen *g, const Target *t, int off, int f, int e, int rev, int k) {
    int n = 0;
    for (;;) {
        int pos = rev ? off - (n + 1) * f : off + (k + n) * f;
        if (pos < 0 || pos + f > t->len) break;
        if (gen_next(g) != read_field(t->b + pos, f, e)) break;
        n++;
    }
    return k + n;
}
static void report_hits(const char *stage, Gen *g, u64 seed, long pos, u64 key, int kfields) {
    for (int i = 0; i < NW; i++) if (W[i].key == key && W[i].f == g->f) {
        Gen h = *g;
        int matched = extend(&h, &T[W[i].t], W[i].off, W[i].f, W[i].e, W[i].rev, kfields);
        printf("{\"stage\":\"%s\",\"gen\":\"%s\",\"tag\":\"%s\",\"seed\":%" PRIu64 ",\"position\":%ld,\"target\":\"%s\",\"off\":%d,\"f\":%d,\"e\":%d,\"rev\":%d,\"matched_fields\":%d,\"match_bits\":%d}\n",
               stage, g->name, g->tag, seed, pos, T[W[i].t].id, W[i].off, W[i].f, W[i].e, W[i].rev, matched, matched * 8 * W[i].f);
        fflush(stdout);
    }
}
static void run_stream(const char *stage, Gen *g, u64 seed, long positions) {
    int k = 8 / g->f, sh = 8 * g->f; u64 key = 0;          /* f = 8: one 64-bit field per window (a shift by 64 is undefined in C) */
    for (int i = 0; i < k - 1; i++) key = (key << sh) | gen_next(g);
    for (long pos = 0; pos < positions; pos++) {
        key = (sh == 64) ? gen_next(g) : ((key << sh) | gen_next(g));
        if (probe(key)) report_hits(stage, g, seed, pos, key, k);
    }
}

/* ------------------------------------------------------------------ stage F2: any state at every bit offset */
static u64 get_bits(const unsigned char *b, int len, int bitpos, int nbits) {
    u64 v = 0;
    for (int i = 0; i < nbits; i++) {
        int p = bitpos + i; int byte = p >> 3;
        int bit = (byte < len) ? (b[byte] >> (7 - (p & 7))) & 1 : 0;
        v = (v << 1) | bit;
    }
    return v;
}
static u64 bswap_n(u64 v, int nbytes) { u64 r = 0; for (int i = 0; i < nbytes; i++) { r = (r << 8) | (v & 0xff); v >>= 8; } return r; }

typedef struct { u64 key; u32 lo; } TabE;
static int tab_cmp(const void *a, const void *b) { u64 x = ((const TabE *)a)->key, y = ((const TabE *)b)->key; return x < y ? -1 : x > y; }

static int f2_field(const Target *t, int o, int fb, int e, int rev, int nf, int k, u64 *out, int sext, int w) {
    int idx = rev ? nf - 1 - k : k;
    u64 v = get_bits(t->b, t->len, o + idx * fb, fb);
    if (e) v = bswap_n(v, fb / 8);
    if (sext) {                                   /* top fb-w bits must equal bit w-1 */
        u64 top = v >> w; u64 want = (v >> (w - 1)) & 1 ? ((1ULL << (fb - w)) - 1) : 0;
        if (top != want) return 0;
        v &= (1ULL << w) - 1;
    } else if (w < fb && (v >> w)) return 0;      /* zero-top signature */
    *out = v; return 1;
}
static void stage_F2(int clo, int chi) {
    long tests = 0, tests_by_class[64] = {0};
    for (int gi = clo; gi <= chi && gi < NG; gi++) {
        Gen *g0 = &G[gi];
        if (!g0->f2) continue;
        int fb = 8 * g0->f, w = g0->width, s = g0->shift;
        int sb = (g0->type == 1) ? 48 : (g0->m == 0 ? 64 : ((g0->m & (g0->m - 1)) ? 31 : (int)__builtin_ctzll(g0->m)));
        int pow2 = (g0->type == 1) || g0->m == 0 || ((g0->m & (g0->m - 1)) == 0);
        int me_bits = s + w; if (me_bits > sb) me_bits = sb;
        u64 m_eff = me_bits == 64 ? 0 : (1ULL << me_bits), mmask = me_bits == 64 ? ~0ULL : (m_eff - 1);
        int nf_min = 1 + (64 + fb - 1) / fb;
        TabE *tab = NULL; i64 tn = 0; Gen gl = *g0;   /* scratch generator: only .x changes in TRY (types 0/1) */
        if (pow2 && s > 0) {
            tn = 1LL << s; tab = malloc(sizeof(TabE) * tn);
            for (i64 lo = 0; lo < tn; lo++) { tab[lo].key = (g0->a * (u64)lo) & mmask; tab[lo].lo = (u32)lo; }
            qsort(tab, tn, sizeof(TabE), tab_cmp);
        }
        for (int e = 0; e < (fb >= 16 ? 2 : 1); e++) for (int rev = 0; rev < 2; rev++) for (int t = 0; t < NT; t++) {
            int nbits = 8 * T[t].len;
            for (int o = 0; o + fb * nf_min <= nbits; o++) {
                int nf = (nbits - o) / fb;
                tests++; tests_by_class[gi]++;
                u64 fv[64]; int nvalid = 0;          /* fields extracted once per test; nvalid = leading fields passing the signature */
                while (nvalid < nf && f2_field(&T[t], o, fb, e, rev, nf, nvalid, &fv[nvalid], g0->sext, w)) nvalid++;
                if (nvalid < 2) continue;
                u64 v0 = fv[0], v1 = fv[1];
                int best = 0; u64 bestst = 0;
                #define TRY(X0) do { gl.x = (X0); int n = 1; \
                    for (; n < nvalid; n++) { \
                        u64 out = (g0->type == 1) ? ((((gl.a * gl.x + gl.c) & mmask)) >> s) & ((1ULL << w) - 1) : 0; \
                        if (g0->type == 1) gl.x = (gl.a * gl.x + gl.c) & mmask; else { out = gen_next(&gl); if (pow2) out &= (w == 64 ? ~0ULL : ((1ULL << w) - 1)); } \
                        if (out != fv[n]) break; } \
                    if (n > best) { best = n; bestst = (X0); } } while (0)
                if (!pow2) {                         /* odd modulus, full-width window */
                    if (v0 >= g0->m) continue;
                    TRY(v0);
                } else if (s == 0) {
                    TRY(v0 & mmask);
                } else {
                    u64 base = (g0->a * (v0 << s) + g0->c) & mmask;
                    u64 L = ((v1 << s) - base) & mmask, span = 1ULL << s;
                    for (int part = 0; part < 2; part++) {
                        u64 lo_k, hi_k;             /* keys in [lo_k, hi_k) */
                        if (part == 0) { lo_k = L; hi_k = L + span; if (me_bits < 64 && hi_k > m_eff) hi_k = m_eff; if (me_bits == 64 && hi_k < L) hi_k = ~0ULL; }
                        else { if (me_bits == 64 ? (L + span >= L) : (L + span <= m_eff)) break; lo_k = 0; hi_k = L + span; if (me_bits < 64) hi_k -= m_eff; }
                        i64 a_ = 0, b_ = tn;
                        while (a_ < b_) { i64 m_ = (a_ + b_) / 2; if (tab[m_].key < lo_k) a_ = m_ + 1; else b_ = m_; }
                        for (i64 i = a_; i < tn && tab[i].key < hi_k; i++) TRY((v0 << s) | tab[i].lo);
                    }
                }
                if (best >= nf_min)
                    printf("{\"stage\":\"F2\",\"gen\":\"%s\",\"tag\":\"%s\",\"target\":\"%s\",\"bitoff\":%d,\"fb\":%d,\"e\":%d,\"rev\":%d,\"matched_fields\":%d,\"nf\":%d,\"state_mod_meff\":%" PRIu64 ",\"me_bits\":%d,\"match_bits\":%d}\n",
                           g0->name, g0->tag, T[t].id, o, fb, e, rev, best, nf, bestst, me_bits, (best - 1) * w + best * (fb - w));
                #undef TRY
            }
        }
        if (tab) free(tab);
        fprintf(stderr, "F2 done %s tests %ld\n", g0->name, tests_by_class[gi]);
        printf("{\"summary\":\"F2class\",\"gen\":\"%s\",\"state_bits\":%d,\"tests\":%ld}\n", g0->name, sb, tests_by_class[gi]);
    }
    printf("{\"summary\":\"F2\",\"tests\":%ld,\"targets\":%d}\n", tests, NT);
}

/* ------------------------------------------------------------------ stage X: two-source mixes (meet in the middle) */
typedef struct { u32 key; u32 sidx; u32 p; } Ent;
static int ent_cmp(const void *a, const void *b) { u32 x = ((const Ent *)a)->key, y = ((const Ent *)b)->key; return x < y ? -1 : x > y; }

static void stage_X(int P, int ncentres, u64 *centres, u64 *halfw) {
    long tests = 0; u64 pairs_total = 0;
    for (int ci = 0; ci < ncentres; ci++) {
        u64 S = centres[ci], hw = halfw[ci];
        u64 nseeds = 2 * hw + 1; u64 s0 = S - hw;
        for (int cls = 0; cls < 2; cls++) {            /* 0: lrand48 words (5 x 32-bit BE), 1: drand48 bytes (20) */
            int per = cls == 0 ? P + 4 : P + 19;       /* outputs per seed needed */
            int nfield = cls == 0 ? 5 : 20;
            u32 *outs = malloc(sizeof(u32) * nseeds * per);
            Gen g = G[cls == 0 ? 0 : 3];
            for (u64 i = 0; i < nseeds; i++) { gen_seed(&g, s0 + i); for (int j = 0; j < per; j++) outs[i * per + j] = (u32)gen_next(&g); }
            u64 ne = nseeds * P; Ent *E = malloc(sizeof(Ent) * ne); u64 k = 0;
            for (u64 i = 0; i < nseeds; i++) for (int p = 0; p < P; p++) {
                u32 key = cls == 0 ? outs[i * per + p] : ((outs[i*per+p] << 24) | (outs[i*per+p+1] << 16) | (outs[i*per+p+2] << 8) | outs[i*per+p+3]);
                E[k].key = key; E[k].sidx = (u32)i; E[k].p = p; k++;
            }
            qsort(E, ne, sizeof(Ent), ent_cmp);
            pairs_total += ne * ne;
            int nops = cls == 0 ? 3 : 2;
            for (int t = 0; t < NT; t++) {
                if (T[t].len < 20) continue;
                u32 tf[20]; for (int j = 0; j < nfield; j++) tf[j] = cls == 0 ? (u32)read_field(T[t].b + 4 * j, 4, 0) : T[t].b[j];
                u32 t0key = cls == 0 ? tf[0] : (u32)read_field(T[t].b, 4, 0);
                for (int op = 0; op < nops; op++) {
                    tests++;
                    /* op: cls0: 0 xor, 1 add mod 2^31, 2 add mod 2^32 ; cls1: 0 xor, 1 add mod 256 (per byte) */
                    if (cls == 0 && op == 1 && (t0key >> 31)) continue;
                    for (u64 i = 0; i < ne; i++) {
                        u32 u = E[i].key, v;
                        if (cls == 0) v = op == 0 ? (t0key ^ u) : op == 1 ? ((t0key - u) & 0x7fffffffU) : (t0key - u);
                        else { if (op == 0) v = t0key ^ u; else { v = 0; for (int b = 0; b < 4; b++) { u32 tb = (t0key >> (24 - 8*b)) & 0xff, ub = (u >> (24 - 8*b)) & 0xff; v = (v << 8) | ((tb - ub) & 0xff); } } }
                        if (cls == 0 && op == 1 && (v >> 31)) continue;
                        i64 a_ = 0, b_ = ne;
                        while (a_ < b_) { i64 m_ = (a_ + b_) / 2; if (E[m_].key < v) a_ = m_ + 1; else b_ = m_; }
                        for (i64 j = a_; j < (i64)ne && E[j].key == v; j++) {
                            u32 s1 = E[i].sidx, p1 = E[i].p, s2 = E[j].sidx, p2 = E[j].p; int ok = 1;
                            for (int fidx = (cls == 0 ? 1 : 4); fidx < nfield && ok; fidx++) {
                                u32 x = outs[s1 * per + p1 + fidx], y = outs[s2 * per + p2 + fidx], r;
                                if (cls == 0) r = op == 0 ? (x ^ y) : op == 1 ? ((x + y) & 0x7fffffffU) : (x + y);
                                else r = op == 0 ? (x ^ y) : ((x + y) & 0xff);
                                if (r != tf[fidx]) ok = 0;
                            }
                            if (ok) printf("{\"stage\":\"X\",\"class\":\"%s\",\"op\":%d,\"centre\":%" PRIu64 ",\"s1\":%" PRIu64 ",\"p1\":%u,\"s2\":%" PRIu64 ",\"p2\":%u,\"target\":\"%s\",\"match_bits\":%d}\n",
                                           cls == 0 ? "lrand48_words" : "drand48_bytes", op, S, s0 + s1, p1, s0 + s2, p2, T[t].id, cls == 0 ? 160 : 160);
                        }
                    }
                }
            }
            free(E); free(outs);
        }
        fprintf(stderr, "X done centre %" PRIu64 "\n", S);
    }
    printf("{\"summary\":\"X\",\"tests\":%ld,\"pairs_total\":%.6g,\"P\":%d,\"centres\":%d,\"targets\":%d}\n", tests, (double)pairs_total, P, ncentres, NT);
}

/* ------------------------------------------------------------------ main */
static void load_targets(const char *path) {
    FILE *fp = fopen(path, "r"); if (!fp) { perror(path); exit(1); }
    int cap = 8192; T = malloc(sizeof(Target) * cap); NT = 0;
    char id[80], hex[70000];
    while (fscanf(fp, "%79s %69999s", id, hex) == 2) {
        if (NT == cap) { cap *= 2; T = realloc(T, sizeof(Target) * cap); }
        int n = strlen(hex) / 2; T[NT].len = n; T[NT].b = malloc(n); strcpy(T[NT].id, id);
        for (int i = 0; i < n; i++) { unsigned v; sscanf(hex + 2 * i, "%2x", &v); T[NT].b[i] = v; }
        NT++;
    }
    fclose(fp);
}
int main(int argc, char **argv) {
    if (argc >= 2 && !strcmp(argv[1], "selftest")) {
        int gi = atoi(argv[2]); u64 seed = strtoull(argv[3], 0, 0); int n = atoi(argv[4]);
        gen_seed(&G[gi], seed); printf("%s", G[gi].name);
        for (int i = 0; i < n; i++) printf(" %" PRIu64, gen_next(&G[gi])); printf("\n"); return 0;
    }
    if (argc >= 2 && !strcmp(argv[1], "list")) { for (int i = 0; i < NG; i++) printf("%d %s f=%d w=%d default=%d f2=%d sext=%d\n", i, G[i].name, G[i].f, G[i].width, G[i].has_default, G[i].f2, G[i].sext); return 0; }
    if (argc < 3) { fprintf(stderr, "usage\n"); return 2; }
    load_targets(argv[1]); build_windows();
    const char *stage = argv[2];
    if (!strcmp(stage, "S")) {
        const char *label = argv[3];
        u64 lo = strtoull(argv[4], 0, 0), hi = strtoull(argv[5], 0, 0); long positions = atol(argv[6]);
        int clo = atoi(argv[7]), chi = atoi(argv[8]); long classes = 0;
        for (int gi = clo; gi <= chi && gi < NG; gi++) {
            if (strstr(G[gi].name, "glibc0") || !strcmp(G[gi].name, "xsubi48")) continue;
            classes++;
            for (u64 s = lo; s < hi; s++) { gen_seed(&G[gi], s); run_stream(label, &G[gi], s, positions); }
            fprintf(stderr, "%s done %s\n", label, G[gi].name);
        }
        printf("{\"summary\":\"%s\",\"classes\":%ld,\"seed_lo\":%" PRIu64 ",\"seed_hi\":%" PRIu64 ",\"seeds\":%" PRIu64 ",\"positions\":%ld,\"windows\":%d,\"targets\":%d}\n", label, classes, lo, hi, hi - lo, positions, NW, NT);
    } else if (!strcmp(stage, "D")) {
        long positions = atol(argv[3]); int streams = 0;
        for (int gi = 0; gi < NG; gi++) if (G[gi].has_default) {
            streams++; gen_set_state(&G[gi], G[gi].dflt); run_stream("D", &G[gi], G[gi].dflt, positions);
        }
        printf("{\"summary\":\"D\",\"streams\":%d,\"positions\":%ld,\"windows\":%d,\"targets\":%d}\n", streams, positions, NW, NT);
    } else if (!strcmp(stage, "R")) {
        long positions = atol(argv[3]); int streams = 0;
        for (int i = 4; i < argc; i++) {
            u64 arg = strtoull(argv[i], 0, 0);
            for (int gi = 0; gi < NG; gi++) if (!strcmp(G[gi].name, "lrand48") || !strcmp(G[gi].name, "mrand48") || !strcmp(G[gi].name, "drand48_byte")) {
                streams++; gen_seed(&G[gi], arg); run_stream("R", &G[gi], arg, positions);
            }
        }
        printf("{\"summary\":\"R\",\"streams\":%d,\"positions\":%ld,\"windows\":%d,\"targets\":%d}\n", streams, positions, NW, NT);
    } else if (!strcmp(stage, "F2")) {
        int clo = argc > 3 ? atoi(argv[3]) : 0, chi = argc > 4 ? atoi(argv[4]) : NG - 1;
        stage_F2(clo, chi);
    } else if (!strcmp(stage, "X")) {
        int P = atoi(argv[3]); int nc = (argc - 4) / 2; u64 *c = malloc(sizeof(u64) * nc), *h = malloc(sizeof(u64) * nc);
        for (int i = 0; i < nc; i++) { c[i] = strtoull(argv[4 + 2 * i], 0, 0); h[i] = strtoull(argv[5 + 2 * i], 0, 0); }
        stage_X(P, nc, c, h);
    }
    return 0;
}
