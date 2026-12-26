/* rand_table_ref.c -- compile the fetched rand() recurrences as C (a second
 * implementation path, with C integer semantics) and print 10 outputs for
 * seeds 1 and 12345 for each row of gens/core/lcg.py RAND_TABLE.
 * Each function is a transcription of the fetched source named in the comment.
 *   gcc -O2 -std=gnu99 -o rand_table_ref rand_table_ref.c && ./rand_table_ref > ../vectors/rand_table_runtime.json
 */
#include <stdio.h>
#include <stdint.h>

/* C89 §4.10.2.2 example (port70.net c89-draft) */
static unsigned long c89_next = 1;
static int c89_rand(void) { c89_next = c89_next * 1103515245 + 12345; return (unsigned int)(c89_next/65536) % 32768; }
/* V7 libc/gen/rand.c: long randx; return ((randx = randx*1103515245 + 12345)>>16) & 077777 -- int32 arithmetic */
static int32_t v7_randx = 1;
static int v7_rand(void) { v7_randx = (int32_t)((uint32_t)v7_randx * 1103515245u + 12345u); return (v7_randx >> 16) & 077777; }
/* 4.3BSD compat-4.1/rand.c: return ((randx = randx * 1103515245 + 12345) & 0x7fffffff) */
static int32_t bsd_randx = 1;
static int bsd_rand(void) { bsd_randx = (int32_t)((uint32_t)bsd_randx * 1103515245u + 12345u); return bsd_randx & 0x7fffffff; }
/* Wine msvcrt misc.c: seed = seed * 214013 + 2531011; return (seed >> 16) & RAND_MAX(0x7fff) */
static unsigned int ms_seed = 1;
static int ms_rand(void) { ms_seed = ms_seed * 214013 + 2531011; return (ms_seed >> 16) & 0x7fff; }
/* Open Watcom clib rand.c: *randptr = *randptr * 1103515245 + 12345; return (int)((*randptr >> 16) & 0x7FFF) */
static unsigned int wc_seed = 1;
static int wc_rand(void) { wc_seed = wc_seed * 1103515245 + 12345; return (int)((wc_seed >> 16) & 0x7FFF); }
/* glibc rand_r.c */
static int glibc_rand_r(unsigned int *seed) {
    unsigned int next = *seed; int result;
    next *= 1103515245; next += 12345; result = (unsigned int)(next / 65536) % 2048;
    next *= 1103515245; next += 12345; result <<= 10; result ^= (unsigned int)(next / 65536) % 1024;
    next *= 1103515245; next += 12345; result <<= 10; result ^= (unsigned int)(next / 65536) % 1024;
    *seed = next; return result;
}
/* FreeBSD 12 stdlib/rand.c do_rand */
static int fb_do_rand(unsigned long *ctx) {
    long hi, lo, x;
    x = (*ctx % 0x7ffffffe) + 1; hi = x / 127773; lo = x % 127773; x = 16807 * lo - 2836 * hi;
    if (x < 0) x += 0x7fffffff; x--; *ctx = x; return (x);
}
/* Borland (Wikipedia LCG table only): 22695477 * x + 1 mod 2^32, bits 30..16 */
static uint32_t bc_seed = 1;
static int bc_rand(void) { bc_seed = bc_seed * 22695477u + 1u; return (bc_seed >> 16) & 0x7fff; }

static void run(const char *name, int (*f)(void), uint32_t *var32, unsigned long *varl, int32_t *var32s, int last) {
    long seeds[2] = {1, 12345};
    printf("  \"%s\": {", name);
    for (int s = 0; s < 2; s++) {
        if (var32) *var32 = (uint32_t)seeds[s];
        if (varl) *varl = (unsigned long)seeds[s];
        if (var32s) *var32s = (int32_t)seeds[s];
        printf("\"seed%ld\": [", seeds[s]);
        for (int i = 0; i < 10; i++) printf("%s%d", i ? ", " : "", f());
        printf("]%s", s == 0 ? ", " : "");
    }
    printf("}%s\n", last ? "" : ",");
}

int main(void) {
    printf("{\n\"_provenance\": {\"source\": \"gens/ref/rand_table_ref.c compiled with gcc: C transcriptions of the fetched rand() sources\", \"kind\": \"reference C build\"},\n");
    run("ansi_c", c89_rand, NULL, &c89_next, NULL, 0);
    run("v7", v7_rand, NULL, NULL, &v7_randx, 0);
    run("bsd43_rand", bsd_rand, NULL, NULL, &bsd_randx, 0);
    run("msvc", ms_rand, &ms_seed, NULL, NULL, 0);
    run("watcom", wc_rand, &wc_seed, NULL, NULL, 0);
    run("borland_rand", bc_rand, &bc_seed, NULL, NULL, 0);
    { unsigned int s; long seeds[2] = {1, 12345};
      printf("  \"glibc_rand_r\": {");
      for (int k = 0; k < 2; k++) { s = (unsigned)seeds[k]; printf("\"seed%ld\": [", seeds[k]);
        for (int i = 0; i < 10; i++) printf("%s%d", i ? ", " : "", glibc_rand_r(&s)); printf("]%s", k == 0 ? ", " : ""); }
      printf("},\n"); }
    { unsigned long c; long seeds[3] = {0, 1, 12345};
      printf("  \"freebsd12\": {");
      for (int k = 0; k < 3; k++) { c = (unsigned long)seeds[k]; printf("\"seed%ld\": [", seeds[k]);
        for (int i = 0; i < 10; i++) printf("%s%d", i ? ", " : "", fb_do_rand(&c)); printf("]%s", k < 2 ? ", " : ""); }
      printf("}\n"); }
    printf("}\n");
    return 0;
}
