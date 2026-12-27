/* sweep_core.c -- hot loops for phases/p5/siblings/sweep.py (GOST sibling targets).
 *
 *   sweep_core targets.txt S <seed_lo> <seed_hi> <positions> <class_lo> <class_hi>   small-seed sweep
 *   sweep_core targets.txt D <positions>                                             default (unseeded) streams
 *   sweep_core targets.txt F                                                         window-consistency brute force
 *   sweep_core selftest <class> <seed> <n>                                            print the first n fields (for vectors)
 *
 * targets.txt: one target per line: "<id> <hex bytes>".
 * Output: one JSON object per line on stdout ("hit" records and a final "summary").
 *
 * Generators are transcriptions of the verified gens/ Python ports (rand48 family,
 * rand() table rows, GOST LCGs, MT19937 with its four seedings, BSD/glibc random()
 * TYPE_3) plus the [FS] Delphi/Turbo Pascal Random (134775813, 1, mod 2^32,
 * Random(L) = bits 63..32 of seed*L; Wikipedia LCG table). test_sweep.py checks every
 * class against the Python ports for several seeds.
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
    /* field idx of the layout starting at byte off: forward (rev=0) idx-th field after off;
       reversed (rev=1): fields are consumed from the END of the 8-byte window backwards */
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
        for (int f = 1; f <= 4; f *= 2) for (int e = 0; e < (f == 1 ? 1 : 2); e++) for (int rev = 0; rev < 2; rev++)
            for (int off = 0; off + 8 <= T[t].len; off++) {
                u64 key = 0; int k = 8 / f;
                for (int i = 0; i < k; i++) key = (key << (8 * f)) | target_field(&T[t], off, f, e, rev, i);
                if (NW == CW) { CW *= 2; W = realloc(W, sizeof(Win) * CW); }
                W[NW].key = key; W[NW].t = t; W[NW].f = f; W[NW].e = e; W[NW].rev = rev; W[NW].off = off; NW++;
            }
    }
    u64 sz = 1; while (sz < (u64)NW * 4) sz <<= 1; if (sz < 1024) sz = 1024;
    H = calloc(sz, sizeof(u64)); HMASK = sz - 1;
    for (int i = 0; i < NW; i++) hins(W[i].key ? W[i].key : 1);   /* key 0 is stored as 1 (sentinel) */
}
static inline int probe(u64 key) { return hhas(key ? key : 1); }

/* ------------------------------------------------------------------ generators */
#define MT_N 624
#define MT_M 397
typedef struct {
    int type;            /* 0 lcg32-ish (a,c,m), 1 rand48, 2 mt, 3 random3 */
    const char *name;
    u64 a, c, m; int shift, width, f;
    int seeding;         /* per type */
    u64 dflt; int has_default;
    const char *tag;
    /* state */
    u64 x;               /* lcg / rand48 */
    u32 mt[MT_N]; int mti;
    u32 st[31]; int fp, rp;
} Gen;

/* seeding codes: lcg: 0 X=s, 1 X=2s+1 (odd), 2 X=s but 0->1 ; rand48: 0 srand48, 1 java ; mt: 0 init_genrand 2002, 1 sgenrand 1998, 2 init_1999, 3 init_by_array([s]) ; random3: 0 glibc2 fill, 1 bsd fill */
static Gen G[] = {
 /* type name a c m shift width f seeding dflt has_default tag */
 {1, "lrand48",      0x5DEECE66DULL, 0xB, 1ULL<<48, 17, 31, 4, 0, 0x1234ABCD330EULL, 1, "FP"},
 {1, "mrand48",      0x5DEECE66DULL, 0xB, 1ULL<<48, 16, 32, 4, 0, 0x1234ABCD330EULL, 1, "FP"},
 {1, "drand48_byte", 0x5DEECE66DULL, 0xB, 1ULL<<48, 40, 8,  1, 0, 0x1234ABCD330EULL, 1, "FP"},
 {1, "lrand48_glibc0",0x5DEECE66DULL, 0xB, 1ULL<<48, 17, 31, 4, 0, 0, 1, "FP"},
 {1, "mrand48_glibc0",0x5DEECE66DULL, 0xB, 1ULL<<48, 16, 32, 4, 0, 0, 1, "FP"},
 {1, "drand48_byte_glibc0",0x5DEECE66DULL, 0xB, 1ULL<<48, 40, 8, 1, 0, 0, 1, "FP"},
 {1, "java_next32",  0x5DEECE66DULL, 0xB, 1ULL<<48, 16, 32, 4, 1, 0, 0, "FP"},
 {0, "ansi15",       1103515245, 12345, 1ULL<<32, 16, 15, 2, 0, 1, 1, "FP"},
 {0, "bsd43_31",     1103515245, 12345, 1ULL<<32, 0,  31, 4, 0, 1, 1, "FP"},
 {0, "msvc15",       214013, 2531011,   1ULL<<32, 16, 15, 2, 0, 1, 1, "FS"},
 {0, "borland15",    22695477, 1,       1ULL<<32, 16, 15, 2, 0, 1, 1, "FS"},
 {0, "borland31",    22695477, 1,       1ULL<<32, 0,  31, 4, 0, 1, 1, "FS"},
 {0, "delphi32",     134775813, 1,      1ULL<<32, 0,  32, 4, 0, 0, 1, "FS"},
 {0, "delphi16",     134775813, 1,      1ULL<<32, 16, 16, 2, 0, 0, 1, "FS"},
 {0, "delphi8",      134775813, 1,      1ULL<<32, 24, 8,  1, 0, 0, 1, "FS"},
 {0, "vax32",        69069, 1,          1ULL<<32, 0,  32, 4, 0, 1, 1, "FP"},
 {0, "minstd0_31",   16807, 0,  (1ULL<<31)-1, 0, 31, 4, 2, 1, 1, "FP"},
 {0, "minstd_31",    48271, 0,  (1ULL<<31)-1, 0, 31, 4, 2, 1, 1, "FP"},
 {0, "randu31",      65539, 0,  1ULL<<31, 0, 31, 4, 1, 1, 1, "FP-implausible"},
 {0, "pari23_31",    1000276549, 12347, 1ULL<<31, 0, 31, 4, 0, 1, 1, "FP"},
 {0, "borosh32",     1812433253, 0,     1ULL<<32, 0, 32, 4, 1, 1, 1, "FP-implausible"},
 {0, "gost16_c0x123",19381, 0x123,      1ULL<<16, 0, 16, 2, 0, 0, 0, "FP"},
 {0, "gost32_c0x123",97781173, 0x123,   1ULL<<32, 0, 32, 4, 0, 0, 0, "FP"},
 {0, "gost32_c1",    97781173, 1,       1ULL<<32, 0, 32, 4, 0, 0, 0, "FP"},
 {0, "gost32_c0",    97781173, 0,       1ULL<<32, 0, 32, 4, 0, 0, 0, "FP"},
 {2, "mt19937_2002", 0,0,0, 0, 32, 4, 0, 5489, 1, "FP"},
 {2, "mt19937_1998", 0,0,0, 0, 32, 4, 1, 4357, 1, "FP"},
 {2, "mt19937_1999", 0,0,0, 0, 32, 4, 2, 4357, 1, "FP"},
 {2, "cpython_mt",   0,0,0, 0, 32, 4, 3, 0, 0, "FP"},
 {3, "glibc_random3",0,0,0, 0, 31, 4, 0, 1, 1, "FP"},
 {3, "bsd_random3",  0,0,0, 0, 31, 4, 1, 1, 1, "FP"},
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
    else { /* init_by_array([s]) */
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
    if (g->seeding == 0) {      /* glibc2: 16807 via Schrage on int32 word; seed 0 -> 1 */
        if (s == 0) s = 1;
        i32 word = (i32)s; g->st[0] = s;
        for (int i = 1; i < 31; i++) { i32 hi = word / 127773, lo = word % 127773; word = 16807 * lo - 2836 * hi; if (word < 0) word += 2147483647; g->st[i] = (u32)word; }
    } else {                    /* 4.3BSD: 1103515245 x + 12345 */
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
static void gen_seed(Gen *g, u64 seed) {
    switch (g->type) {
    case 0: if (g->seeding == 1) g->x = (2 * seed + 1) % g->m; else if (g->seeding == 2) g->x = (seed % g->m) ? seed % g->m : 1; else g->x = seed % g->m; break;
    case 1: g->x = g->seeding == 0 ? (((seed & 0xffffffffULL) << 16) | 0x330E) : ((seed ^ 0x5DEECE66DULL) & ((1ULL<<48)-1)); break;
    case 2: mt_seed(g, seed); break;
    case 3: r3_seed(g, seed); break;
    }
}
static void gen_set_state(Gen *g, u64 state) {   /* default streams / stage F */
    if (g->type <= 1) g->x = state; else if (g->type == 2) { if (g->seeding == 1 || g->seeding == 2) mt_seed(g, state); else mt_init_genrand(g, (u32)state); } else r3_seed(g, state);
}
static inline u64 gen_next(Gen *g) {
    switch (g->type) {
    case 0: {
        if (g->m == (1ULL<<32)) g->x = (u32)(g->a * g->x + g->c);
        else if (g->m == ((1ULL<<31)-1)) g->x = (g->a * g->x) % g->m;
        else g->x = (g->a * g->x + g->c) & (g->m - 1);
        return (g->x >> g->shift) & ((1ULL << g->width) - 1); }
    case 1: g->x = (g->a * g->x + g->c) & ((1ULL<<48)-1); return (g->x >> g->shift) & ((1ULL << g->width) - 1);
    case 2: return mt_next(g);
    default: return r3_next(g);
    }
}

/* ------------------------------------------------------------------ hit extension */
static int extend(Gen *g, const Target *t, int off, int f, int e, int rev, int k) {
    /* generator positioned right after the window of k fields; count further matching fields */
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
        Gen h = *g;          /* copy state to extend */
        int matched = extend(&h, &T[W[i].t], W[i].off, W[i].f, W[i].e, W[i].rev, kfields);
        printf("{\"stage\":\"%s\",\"gen\":\"%s\",\"tag\":\"%s\",\"seed\":%" PRIu64 ",\"position\":%ld,\"target\":\"%s\",\"off\":%d,\"f\":%d,\"e\":%d,\"rev\":%d,\"matched_fields\":%d,\"match_bits\":%d}\n",
               stage, g->name, g->tag, seed, pos, T[W[i].t].id, W[i].off, W[i].f, W[i].e, W[i].rev, matched, matched * 8 * W[i].f);
        fflush(stdout);
    }
}

/* ------------------------------------------------------------------ stages S and D */
static void run_stream(const char *stage, Gen *g, u64 seed, long positions) {
    int k = 8 / g->f, sh = 8 * g->f; u64 key = 0;
    for (int i = 0; i < k - 1; i++) key = (key << sh) | gen_next(g);
    for (long pos = 0; pos < positions; pos++) {
        key = (key << sh) | gen_next(g);
        if (probe(key)) report_hits(stage, g, seed, pos, key, k);
    }
}

/* ------------------------------------------------------------------ stage F: window consistency */
static int bits_of(u64 m) { int b = 0; while ((1ULL << b) < m) b++; return b; }   /* 2^31-1 -> 31 */
static inline int fpos(int len, int o, int f, int rev, int n) { return rev ? len - o - (n + 1) * f : o + n * f; }
static int check_forward(Gen *g, const Target *t, int off, int f, int e, int rev, int nf) {
    int n = 1;
    for (;;) {
        int pos = fpos(t->len, off, f, rev, n);        /* layout: field n; rev=1 walks backwards from the end-offset */
        if (pos < 0 || pos + f > t->len) break;
        if (gen_next(g) != read_field(t->b + pos, f, e)) break;
        n++;
    }
    return n;
}

typedef struct { u64 key; u32 lo; } TabE;
typedef struct { TabE *e; i64 n; int built; } Tab;
static Tab TABS[64];
static int tab_cmp(const void *a, const void *b) { u64 x = ((const TabE *)a)->key, y = ((const TabE *)b)->key; return x < y ? -1 : x > y; }
static Tab *get_tab(int gi, u64 a, u64 m, int hid_lo) {
    Tab *tb = &TABS[gi];
    if (!tb->built) {
        tb->n = 1LL << hid_lo; tb->e = malloc(sizeof(TabE) * tb->n);
        for (i64 lo = 0; lo < tb->n; lo++) { tb->e[lo].key = (a * (u64)lo) & (m - 1); tb->e[lo].lo = (u32)lo; }
        qsort(tb->e, tb->n, sizeof(TabE), tab_cmp); tb->built = 1;
    }
    return tb;
}
static void stage_F(void) {
    long tests = 0;
    /* delphi8 table: sorted (a*z mod 2^32) << 24 | z for z < 2^24 */
    static u64 *tab = NULL; const u32 A8 = 134775813U; const int HID8 = 24;
    for (int t = 0; t < NT; t++) {
        for (int gi = 0; gi < NG; gi++) {
            Gen *g0 = &G[gi];
            if (g0->type >= 2) continue;                       /* large-state: stages S/D only */
            if (g0->type == 1 && g0->shift == 40) continue;    /* drand48 byte: lattice path in Python */
            if (strstr(g0->name, "glibc0")) continue;          /* same window as the SysV rows */
            if (!strcmp(g0->name, "java_next32")) continue;    /* same window as mrand48 */
            int f = g0->f, w = g0->width, sb = (g0->type == 1) ? 48 : bits_of(g0->m);
            int pow2 = (g0->m & (g0->m - 1)) == 0 || g0->type == 1;
            int hid_lo = g0->shift, hid_hi = sb - g0->shift - w;
            for (int e = 0; e < (f == 1 ? 1 : 2); e++) for (int rev = 0; rev < 2; rev++) {
                int nf = T[t].len / f;                         /* layout: nf whole fields from byte offset o */
                for (int o = 0; o + 8 <= T[t].len; o++) {
                    nf = (T[t].len - o) / f; if (nf < 3) continue;
                    tests++;
                    /* first field of the layout */
                    int pos0 = fpos(T[t].len, o, f, rev, 0);
                    u64 v0 = read_field(T[t].b + pos0, f, e);
                    if (v0 >> w) continue;                     /* zero-top signature violated */
                    int best = 0; u64 bestst = 0;
                    if (!strcmp(g0->name, "delphi8")) {
                        if (!tab) { tab = malloc(sizeof(u64) << HID8); for (u32 z = 0; z < (1U << HID8); z++) tab[z] = ((u64)(u32)(A8 * z) << 24) | z;
                                    int cmp(const void *a, const void *b) { u64 x = *(const u64 *)a, y = *(const u64 *)b; return x < y ? -1 : x > y; } qsort(tab, 1ULL << HID8, sizeof(u64), cmp); }
                        int pos1 = fpos(T[t].len, o, f, rev, 1); u64 v1 = read_field(T[t].b + pos1, 1, 0);
                        u32 base = (u32)(A8 * (u32)(v0 << 24) + 1);
                        u32 L = (u32)((v1 << 24) - base);      /* need a*z in [L, L + 2^24) mod 2^32 */
                        for (int part = 0; part < 2; part++) {
                            u64 lo = part == 0 ? L : 0, hi;
                            if (part == 0) { hi = (u64)L + (1ULL << 24); if (hi > (1ULL << 32)) hi = 1ULL << 32; }
                            else { if ((u64)L + (1ULL << 24) <= (1ULL << 32)) break; hi = (u64)L + (1ULL << 24) - (1ULL << 32); }
                            /* binary search first entry >= lo<<24 */
                            u64 a_ = 0, b_ = 1ULL << HID8; while (a_ < b_) { u64 m_ = (a_ + b_) / 2; if ((tab[m_] >> 24) < lo) a_ = m_ + 1; else b_ = m_; }
                            for (u64 i = a_; i < (1ULL << HID8) && (tab[i] >> 24) < hi; i++) {
                                u32 z = (u32)(tab[i] & 0xffffff);
                                Gen g = *g0; g.x = (v0 << 24) | z;
                                int n = check_forward(&g, &T[t], o, f, e, rev, nf);
                                if (n > best) { best = n; bestst = g.x; }
                            }
                        }
                    } else if (pow2) {
                        /* sorted-table solver (generalisation of the delphi8 trick): state = (hi << (shift+w)) | (v0 << shift) | lo;
                           X1 = a*state + c must have window v1: a*lo mod m in [L - base, L - base + 2^shift) for each candidate
                           high part hi' of X1 (free high bits). Table of (a*lo mod m, lo) sorted by key, built once per generator. */
                        int pos1 = fpos(T[t].len, o, f, rev, 1); u64 v1 = read_field(T[t].b + pos1, f, e);
                        if (v1 >> w) continue;
                        u64 m = (g0->type == 1) ? (1ULL << 48) : g0->m;
                        Tab *tb = get_tab(gi, g0->a, m, hid_lo);
                        u64 nhi = 1ULL << hid_hi, span = 1ULL << hid_lo;
                        for (u64 hi = 0; hi < nhi; hi++) {
                            u64 base = (g0->a * ((hi << (g0->shift + w)) | (v0 << g0->shift)) + g0->c) & (m - 1);
                            for (u64 hi1 = 0; hi1 < nhi; hi1++) {
                                u64 L = (((hi1 << (g0->shift + w)) | (v1 << g0->shift)) - base) & (m - 1);
                                for (int part = 0; part < 2; part++) {
                                    u64 lo_k, hi_k;
                                    if (part == 0) { lo_k = L; hi_k = L + span; if (hi_k > m) hi_k = m; }
                                    else { if (L + span <= m) break; lo_k = 0; hi_k = L + span - m; }
                                    i64 a_ = 0, b_ = tb->n;
                                    while (a_ < b_) { i64 m_ = (a_ + b_) / 2; if (tb->e[m_].key < lo_k) a_ = m_ + 1; else b_ = m_; }
                                    for (i64 i = a_; i < tb->n && tb->e[i].key < hi_k; i++) {
                                        Gen g = *g0; g.x = (hi << (g0->shift + w)) | (v0 << g0->shift) | tb->e[i].lo;
                                        int n = check_forward(&g, &T[t], o, f, e, rev, nf);
                                        if (n > best) { best = n; bestst = g.x; }
                                    }
                                }
                            }
                        }
                    } else {                                   /* odd modulus, full-width window */
                        if (v0 >= g0->m) continue;
                        Gen g = *g0; g.x = v0; best = check_forward(&g, &T[t], o, f, e, rev, nf); bestst = v0;
                    }
                    int need = 1 + 8 / f;                       /* first field + 64 bits */
                    if (best >= need)
                        printf("{\"stage\":\"F\",\"gen\":\"%s\",\"tag\":\"%s\",\"target\":\"%s\",\"off\":%d,\"f\":%d,\"e\":%d,\"rev\":%d,\"matched_fields\":%d,\"state\":%" PRIu64 ",\"match_bits\":%d}\n",
                               g0->name, g0->tag, T[t].id, o, f, e, rev, best, bestst, (best - 1) * w + best * (8 * f - w));
                }
            }
        }
    }
    printf("{\"summary\":\"F\",\"tests\":%ld,\"targets\":%d}\n", tests, NT);
}

/* ------------------------------------------------------------------ main */
static void load_targets(const char *path) {
    FILE *fp = fopen(path, "r"); if (!fp) { perror(path); exit(1); }
    T = malloc(sizeof(Target) * 8192); NT = 0;
    char id[80], hex[70000];
    while (fscanf(fp, "%79s %69999s", id, hex) == 2) {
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
    if (argc >= 2 && !strcmp(argv[1], "list")) { for (int i = 0; i < NG; i++) printf("%d %s f=%d w=%d default=%d\n", i, G[i].name, G[i].f, G[i].width, G[i].has_default); return 0; }
    if (argc < 3) { fprintf(stderr, "usage\n"); return 2; }
    load_targets(argv[1]); build_windows();
    const char *stage = argv[2];
    if (!strcmp(stage, "S")) {
        u64 lo = strtoull(argv[3], 0, 0), hi = strtoull(argv[4], 0, 0); long positions = atol(argv[5]);
        int clo = atoi(argv[6]), chi = atoi(argv[7]); long classes = 0;
        for (int gi = clo; gi <= chi && gi < NG; gi++) {
            if (strstr(G[gi].name, "glibc0")) continue;        /* same stream family as the SysV rows */
            classes++;
            for (u64 s = lo; s < hi; s++) { gen_seed(&G[gi], s); run_stream("S", &G[gi], s, positions); }
            fprintf(stderr, "S done %s\n", G[gi].name);
        }
        printf("{\"summary\":\"S\",\"classes\":%ld,\"seeds\":%" PRIu64 ",\"positions\":%ld,\"windows\":%d,\"targets\":%d}\n", classes, hi - lo, positions, NW, NT);
    } else if (!strcmp(stage, "D")) {
        long positions = atol(argv[3]); int streams = 0;
        for (int gi = 0; gi < NG; gi++) if (G[gi].has_default) {
            streams++; gen_set_state(&G[gi], G[gi].dflt); run_stream("D", &G[gi], G[gi].dflt, positions);
        }
        printf("{\"summary\":\"D\",\"streams\":%d,\"positions\":%ld,\"windows\":%d,\"targets\":%d}\n", streams, positions, NW, NT);
    } else if (!strcmp(stage, "F")) {
        stage_F();
    }
    return 0;
}
