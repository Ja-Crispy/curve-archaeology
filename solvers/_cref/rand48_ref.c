/* Reference-runtime vectors for the rand48 family from the system libc.
 * build: gcc -O2 -o rand48_ref rand48_ref.c
 * usage: rand48_ref <seed> <n>  -> n lines: "<lrand48> <mrand48-as-u32> <drand48 top byte>"
 *        each line consumes three successive states (three calls).
 *        rand48_ref seed48 <x0> <x1> <x2> <n> -> n lrand48 values after seed48().
 *        rand48_ref default <n> -> n lrand48 values without seeding.
 */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
int main(int argc, char **argv) {
    long n;
    if (argc >= 3 && strcmp(argv[1], "default") == 0) {
        n = atol(argv[2]);
        for (long i = 0; i < n; i++) printf("%ld\n", lrand48());
        return 0;
    }
    if (argc >= 6 && strcmp(argv[1], "seed48") == 0) {
        unsigned short x[3];
        x[0] = (unsigned short)strtoul(argv[2], 0, 0);
        x[1] = (unsigned short)strtoul(argv[3], 0, 0);
        x[2] = (unsigned short)strtoul(argv[4], 0, 0);
        n = atol(argv[5]);
        seed48(x);
        for (long i = 0; i < n; i++) printf("%ld\n", lrand48());
        return 0;
    }
    if (argc < 3) return 2;
    srand48(strtol(argv[1], 0, 0));
    n = atol(argv[2]);
    for (long i = 0; i < n; i++) {
        long l = lrand48();
        long m = mrand48();
        int b = (int)(drand48() * 256);
        printf("%ld %lu %d\n", l, (unsigned long)(unsigned int)m, b);
    }
    return 0;
}
