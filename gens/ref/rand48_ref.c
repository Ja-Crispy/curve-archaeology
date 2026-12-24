/* rand48_ref.c -- reference vectors for the rand48 family from the SYSTEM libc.
 *
 * Written for curve-archaeology/gens (independent of the Python port). Prints
 * JSON on stdout. Build and run:
 *     gcc -O2 -std=gnu99 -o rand48_ref rand48_ref.c && ./rand48_ref > ../vectors/rand48_runtime.json
 *
 * It exercises: srand48/drand48/lrand48/mrand48, seed48, lcong48, erand48,
 * nrand48, jrand48, the unseeded default state, and the ten NIST-era
 * srand48 arguments (six prime runs: 20 bytes of (int)(drand48()*256) per
 * block; four binary runs: five lrand48() words per block), blocks 1..8000,
 * reported as per-block SHA-256-free digests: we print the first/last blocks
 * and a FNV-1a 64-bit fold of the whole run so the Python port can compare
 * all 8000 blocks without a 1.6 MB JSON.
 */
#include <stdio.h>
#include <stdlib.h>
#include <stdint.h>
#include <string.h>

static uint64_t fnv1a64(uint64_t h, const unsigned char *p, size_t n) {
    for (size_t i = 0; i < n; i++) { h ^= p[i]; h *= 0x100000001b3ULL; }
    return h;
}

static void print_u16x3(const char *key, unsigned short *x) {
    printf("\"%s\": [%u, %u, %u]", key, x[0], x[1], x[2]);
}

int main(void) {
    int i;
    printf("{\n");
    printf("\"_provenance\": {\"source\": \"system libc (glibc) via gens/ref/rand48_ref.c\", \"kind\": \"reference runtime\"},\n");

    /* 1. unseeded default state: illumos DRIVER comment says 4096*drand48() -> 1623, 3442, 1447, 1829, 1305 */
    printf("\"default_4096_drand48\": [");
    for (i = 0; i < 10; i++) printf("%s%d", i ? ", " : "", (int)(4096 * drand48()));
    printf("],\n");

    /* 2. srand48(1): lrand48, mrand48, drand48 first outputs (fresh seeding each) */
    {
        const long seeds[] = {0, 1, 42, 863711343L, 2147483647L, -1L};
        printf("\"srand48\": [\n");
        for (int s = 0; s < 6; s++) {
            long seed = seeds[s];
            printf("  {\"seed\": %ld, ", seed);
            srand48(seed); printf("\"lrand48\": [");
            for (i = 0; i < 8; i++) printf("%s%ld", i ? ", " : "", lrand48());
            printf("], ");
            srand48(seed); printf("\"mrand48\": [");
            for (i = 0; i < 8; i++) printf("%s%ld", i ? ", " : "", mrand48());
            printf("], ");
            srand48(seed); printf("\"drand48_x2p48\": [");
            for (i = 0; i < 8; i++) printf("%s%.0f", i ? ", " : "", drand48() * 281474976710656.0);
            printf("], ");
            srand48(seed); printf("\"byte\": [");
            for (i = 0; i < 24; i++) printf("%s%d", i ? ", " : "", (int)(drand48() * 256));
            printf("]}%s\n", s < 5 ? "," : "");
        }
        printf("],\n");
    }

    /* 3. lrand48()>>23 == (int)(drand48()*256) for the same state */
    {
        int ok = 1;
        for (int s = 0; s < 3; s++) {
            long seed = 863711343L + s;
            unsigned short a[3], b[3];
            srand48(seed); memcpy(a, seed48((unsigned short[]){0,0,0}), 6); seed48(a);
            srand48(seed);
            for (i = 0; i < 1000; i++) {
                memcpy(b, seed48((unsigned short[]){0,0,0}), 6); seed48(b); /* snapshot */
                long l = lrand48() >> 23;
                seed48(b);
                int d = (int)(drand48() * 256);
                if (l != d) ok = 0;
            }
        }
        printf("\"lrand48_shift23_equals_drand48_byte\": %s,\n", ok ? "true" : "false");
    }

    /* 4. seed48 / lcong48 / erand48 / nrand48 / jrand48 */
    {
        unsigned short s16[3] = {0x1234, 0x5678, 0x9abc};
        unsigned short *old;
        srand48(7);
        old = seed48(s16);
        printf("\"seed48\": {\"seed16v\": [%u, %u, %u], ", s16[0], s16[1], s16[2]);
        printf("\"previous_state_returned\": [%u, %u, %u], ", old[0], old[1], old[2]);
        printf("\"lrand48\": [");
        for (i = 0; i < 6; i++) printf("%s%ld", i ? ", " : "", lrand48());
        printf("]},\n");

        unsigned short param[7] = {0x330e, 0xabcd, 0x1234, 0xe66d, 0xdeec, 0x0005, 0x000b};
        lcong48(param);
        printf("\"lcong48_default_params_equals_default_stream\": [");
        for (i = 0; i < 6; i++) printf("%s%ld", i ? ", " : "", lrand48());
        printf("],\n");
        unsigned short param2[7] = {1, 2, 3, 0x1234, 0x5678, 0x0012, 0x4321};
        lcong48(param2);
        printf("\"lcong48\": {\"param\": [1, 2, 3, 4660, 22136, 18, 17185], \"lrand48\": [");
        for (i = 0; i < 6; i++) printf("%s%ld", i ? ", " : "", lrand48());
        printf("], \"mrand48\": [");
        for (i = 0; i < 4; i++) printf("%s%ld", i ? ", " : "", mrand48());
        printf("]},\n");

        unsigned short x[3] = {0x330e, 0x0001, 0x0000}; /* == srand48(1) state */
        printf("\"nrand48_from_srand48_1_state\": [");
        for (i = 0; i < 6; i++) printf("%s%ld", i ? ", " : "", nrand48(x));
        printf("],\n");
        unsigned short y[3] = {0x330e, 0x0001, 0x0000};
        printf("\"jrand48_from_srand48_1_state\": [");
        for (i = 0; i < 6; i++) printf("%s%ld", i ? ", " : "", jrand48(y));
        printf("],\n");
        unsigned short z[3] = {0x330e, 0x0001, 0x0000};
        printf("\"erand48_x2p48_from_srand48_1_state\": [");
        for (i = 0; i < 6; i++) printf("%s%.0f", i ? ", " : "", erand48(z) * 281474976710656.0);
        printf("],\n");
        print_u16x3("xsubi_after_6_erand48", z); printf(",\n");
    }

    /* 5. The NIST-era runs: 8000 blocks each. */
    {
        const long prime_args[6] = {863711343L, 863966734L, 871002724L, 871696354L, 872952608L, 891607927L};
        const long bin_args[4] = {446413329L, 446413432L, 446413509L, 446413564L};
        printf("\"nist_prime_runs\": [\n");
        for (int r = 0; r < 6; r++) {
            unsigned char first[20], blk[20], last[20];
            uint64_t h = 0xcbf29ce484222325ULL;
            srand48(prime_args[r]);
            for (int b = 1; b <= 8000; b++) {
                for (i = 0; i < 20; i++) blk[i] = (unsigned char)(int)(drand48() * 256);
                if (b == 1) memcpy(first, blk, 20);
                if (b == 8000) memcpy(last, blk, 20);
                h = fnv1a64(h, blk, 20);
            }
            printf("  {\"srand48_arg\": %ld, \"blocks\": 8000, \"bytes_per_block\": 20, \"slicing\": \"(int)(drand48()*256)\", \"block1\": \"", prime_args[r]);
            for (i = 0; i < 20; i++) printf("%02x", first[i]);
            printf("\", \"block8000\": \"");
            for (i = 0; i < 20; i++) printf("%02x", last[i]);
            printf("\", \"fnv1a64_all_blocks\": \"%016llx\"}%s\n", (unsigned long long)h, r < 5 ? "," : "");
        }
        printf("],\n\"nist_binary_runs\": [\n");
        for (int r = 0; r < 4; r++) {
            long first[5], w[5], last[5];
            uint64_t h = 0xcbf29ce484222325ULL;
            srand48(bin_args[r]);
            for (int b = 1; b <= 8000; b++) {
                unsigned char buf[20];
                for (i = 0; i < 5; i++) { w[i] = lrand48(); uint32_t v = (uint32_t)w[i]; buf[4*i]=v>>24; buf[4*i+1]=v>>16; buf[4*i+2]=v>>8; buf[4*i+3]=v; }
                if (b == 1) memcpy(first, w, sizeof w);
                if (b == 8000) memcpy(last, w, sizeof w);
                h = fnv1a64(h, buf, 20);
            }
            printf("  {\"srand48_arg\": %ld, \"blocks\": 8000, \"words_per_block\": 5, \"slicing\": \"lrand48()\", \"block1\": [%ld, %ld, %ld, %ld, %ld], \"block8000\": [%ld, %ld, %ld, %ld, %ld], \"fnv1a64_all_blocks_be32\": \"%016llx\"}%s\n",
                   bin_args[r], first[0], first[1], first[2], first[3], first[4], last[0], last[1], last[2], last[3], last[4], (unsigned long long)h, r < 3 ? "," : "");
        }
        printf("]\n}\n");
    }
    return 0;
}
