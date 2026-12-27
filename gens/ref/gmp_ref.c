/* gmp_ref.c -- reference vectors from a real libgmp for the GMP generators.
 *
 * Build against the gmp.h + libgmp bundled in the gmpy2 wheel (no system
 * gmp-dev here), see gens/ref/build.sh. Prints JSON.
 *   - gmp_randinit_lc_2exp_size(n) for the table sizes, seed 0/1/2^80+1, urandomb(k)
 *   - gmp_randinit_lc_2exp(a, c, m2exp) explicit
 *   - gmp_randinit_mt / gmp_randinit_default, seed via gmp_randseed_ui and big
 *     seeds, urandomb(k) for k in {1, 31, 32, 33, 64, 65, 100, 192, 256, 521}
 *   - mpz_urandomm(n)
 */
#include <stdio.h>
#include <stdlib.h>
#include <gmp.h>

static void pr_mpz(const char *key, mpz_t z, int comma) {
    char *s = mpz_get_str(NULL, 16, z);
    printf("\"%s\": \"%s\"%s", key, s, comma ? ", " : "");
    free(s);
}

static void dump_urandomb(gmp_randstate_t st, const char *label) {
    const unsigned long ks[] = {1, 7, 31, 32, 33, 48, 64, 65, 100, 163, 192, 256, 521};
    mpz_t z; mpz_init(z);
    printf("    \"%s\": [", label);
    for (size_t i = 0; i < sizeof(ks)/sizeof(ks[0]); i++) {
        mpz_urandomb(z, st, ks[i]);
        char *s = mpz_get_str(NULL, 16, z);
        printf("%s[%lu, \"%s\"]", i ? ", " : "", ks[i], s);
        free(s);
    }
    printf("]");
    mpz_clear(z);
}

int main(void) {
    printf("{\n\"_provenance\": {\"source\": \"libgmp %s via gens/ref/gmp_ref.c\", \"kind\": \"reference runtime\"},\n", gmp_version);
    /* LC by size */
    const unsigned long sizes[] = {16, 32, 50, 64, 100, 128};
    printf("\"lc_2exp_size\": [\n");
    for (size_t i = 0; i < sizeof(sizes)/sizeof(sizes[0]); i++) {
        gmp_randstate_t st;
        gmp_randinit_lc_2exp_size(st, sizes[i]);
        printf("  {\"size\": %lu,\n", sizes[i]);
        gmp_randseed_ui(st, 0); dump_urandomb(st, "seed0"); printf(",\n");
        gmp_randseed_ui(st, 1); dump_urandomb(st, "seed1"); printf(",\n");
        gmp_randseed_ui(st, 123456789UL); dump_urandomb(st, "seed123456789"); printf(",\n");
        { mpz_t big; mpz_init(big); mpz_ui_pow_ui(big, 2, 80); mpz_add_ui(big, big, 1); gmp_randseed(st, big); mpz_clear(big); }
        dump_urandomb(st, "seed_2p80p1"); printf("\n  }%s\n", i + 1 < sizeof(sizes)/sizeof(sizes[0]) ? "," : "");
        gmp_randclear(st);
    }
    printf("],\n");
    /* explicit LC: a=1103515245 c=12345 m2exp=31 (ANSI-like) and a 48-bit rand48-like */
    printf("\"lc_2exp_explicit\": [\n");
    {
        gmp_randstate_t st; mpz_t a; mpz_init_set_ui(a, 1103515245UL);
        gmp_randinit_lc_2exp(st, a, 12345UL, 31);
        printf("  {\"a\": \"%s\", \"c\": 12345, \"m2exp\": 31,\n", "41c64e6d");
        gmp_randseed_ui(st, 1); dump_urandomb(st, "seed1"); printf("\n  },\n");
        gmp_randclear(st);
        mpz_set_str(a, "5DEECE66D", 16);
        gmp_randinit_lc_2exp(st, a, 11UL, 48);
        printf("  {\"a\": \"5deece66d\", \"c\": 11, \"m2exp\": 48,\n");
        gmp_randseed_ui(st, 0x330eUL | (1UL << 16)); dump_urandomb(st, "seed_srand48_1"); printf("\n  }\n");
        gmp_randclear(st); mpz_clear(a);
    }
    printf("],\n");
    /* MT */
    printf("\"mt\": [\n");
    {
        gmp_randstate_t st; gmp_randinit_mt(st);
        printf("  {\"init\": \"gmp_randinit_mt, no seed (default_state table)\",\n");
        dump_urandomb(st, "unseeded"); printf("\n  },\n");
        gmp_randclear(st);
        const unsigned long seeds[] = {0, 1, 5489, 4357, 123456789UL};
        for (size_t i = 0; i < 5; i++) {
            gmp_randinit_default(st);
            gmp_randseed_ui(st, seeds[i]);
            printf("  {\"seed_ui\": %lu,\n", seeds[i]);
            dump_urandomb(st, "urandomb"); printf("\n  },\n");
            gmp_randclear(st);
        }
        gmp_randinit_default(st);
        { mpz_t big; mpz_init(big); mpz_ui_pow_ui(big, 2, 200); mpz_add_ui(big, big, 12345); gmp_randseed(st, big); mpz_clear(big); }
        printf("  {\"seed_big\": \"2^200+12345\",\n");
        dump_urandomb(st, "urandomb"); printf("\n  },\n");
        gmp_randclear(st);
        gmp_randinit_default(st); gmp_randseed_ui(st, 1);
        { mpz_t z, n; mpz_init(z); mpz_init_set_str(n, "fffffffffffffffffffffffffffffffeffffffffffffffff", 16);
          printf("  {\"seed_ui\": 1, \"urandomm_p192\": [");
          for (int k = 0; k < 4; k++) { mpz_urandomm(z, st, n); char *s = mpz_get_str(NULL, 16, z); printf("%s\"%s\"", k ? ", " : "", s); free(s); }
          printf("]}\n"); mpz_clear(z); mpz_clear(n); }
        gmp_randclear(st);
    }
    printf("]\n}\n");
    return 0;
}
