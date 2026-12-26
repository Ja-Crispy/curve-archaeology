/* freelip_ref.c -- drive the ORIGINAL FreeLIP lip.c to produce zrandom vectors.
 *
 * Build (lip.c/lip.h/lippar.h are the fetched FreeLIP 1.1 sources, see
 * research/gens.md for URL + SHA-256; they are NOT stored in the repo):
 *     gcc -O1 -w -DSINGLE_MUL -I$LIPDIR -o freelip_ref26 freelip_ref.c $LIPDIR/lip.c
 *     gcc -O1 -w             -I$LIPDIR -o freelip_ref30 freelip_ref.c $LIPDIR/lip.c
 * Prints JSON: for each seed, the first 12 values of zrandom(RADIX), the
 * value of zrandom(1000) after them, and zrandomb(p) for the P-192 prime.
 */
#include <stdio.h>
#include <stdlib.h>
#include "lip.h"

int main(int argc, char **argv) {
    long seeds[] = {7157891, 1, 2, 20000, 20420, 20507, 20509, 20512, 20517, 12345678};
    int nseeds = sizeof(seeds) / sizeof(seeds[0]);
    verylong p = 0, a = 0;
    /* P-192 prime, decimal, read from argv[1] so no constant lives here */
    if (argc < 2) { fprintf(stderr, "usage: %s <p decimal>\n", argv[0]); return 2; }
    zsread(argv[1], &p);
    printf("{\"nbits\": %d, \"radix\": %ld, \"seeds\": [\n", NBITS, (long)RADIX);
    for (int s = 0; s < nseeds; s++) {
        zrstarts(seeds[s]);
        printf("  {\"seed\": %ld, \"zrandom_radix\": [", seeds[s]);
        for (int i = 0; i < 12; i++) printf("%s%ld", i ? ", " : "", zrandom(RADIX));
        printf("], \"zrandom_1000_next\": %ld, ", zrandom(1000));
        zrandomb(p, &a);
        printf("\"zrandomb_p_next\": \"");
        zwrite(a); /* decimal, to stdout */
        printf("\"}%s\n", s < nseeds - 1 ? "," : "");
    }
    /* unseeded default: first call without zrstarts uses 7157891 */
    printf("]}\n");
    return 0;
}
