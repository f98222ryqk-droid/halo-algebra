#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <math.h>
#include <time.h>

static uint64_t rng_state = 0x243f6a8885a308d3ULL;
static inline uint64_t rnd64(void) {
    uint64_t x = rng_state;
    x ^= x << 13; x ^= x >> 7; x ^= x << 17;
    rng_state = x;
    return x;
}
static inline double mk(uint64_t u) {
    double d; memcpy(&d, &u, 8); return d;
}
static inline uint64_t bits(double d) {
    uint64_t u; memcpy(&u, &d, 8); return u;
}
static inline double rand_normal(int emin, int emax) {
    int e = emin + (int)(rnd64() % (uint64_t)(emax - emin + 1));
    uint64_t s = (rnd64() & 1ULL) << 63;
    uint64_t f = rnd64() & 0x000fffffffffffffULL;
    return mk(s | ((uint64_t)(e + 1023) << 52) | f);
}
static inline double rand_subnormal(void) {
    uint64_t s = (rnd64() & 1ULL) << 63;
    uint64_t f = rnd64() & 0x000fffffffffffffULL;
    if (f == 0) f = 1;
    return mk(s | f);
}
static inline double rand_huge_raw(void) {
    int e = 2040 + (int)(rnd64() % 7); /* 2040..2046 */
    uint64_t s = (rnd64() & 1ULL) << 63;
    uint64_t f = rnd64() & 0x000fffffffffffffULL;
    return mk(s | ((uint64_t)e << 52) | f);
}
static inline double rand_tiny_raw(void) {
    int e = (int)(rnd64() % 20); /* 0..19, mostly subnormal/tiny normal */
    uint64_t s = (rnd64() & 1ULL) << 63;
    uint64_t f = rnd64() & 0x000fffffffffffffULL;
    if (e == 0 && f == 0) f = 1;
    return mk(s | ((uint64_t)e << 52) | f);
}
static inline int same_H(H a, H b) {
    return bits(a.hi) == bits(b.hi) && bits(a.lo) == bits(b.lo) && a.e == b.e;
}
static inline long long rand_exp(void) {
    int sel = (int)(rnd64() % 8);
    if (sel == 0) return (long long)(rnd64() % 2001) - 1000;
    if (sel == 1) return ((long long)(rnd64() % 2000001) - 1000000) * 1000LL;
    if (sel == 2) return (long long)(rnd64() % 2001) - 1000 + 1022;
    if (sel == 3) return -1000000000LL + (long long)(rnd64() % 2000000001ULL);
    return (long long)(rnd64() % 200001) - 100000;
}

int main(int argc, char **argv) {
    long long N = (argc > 1) ? atoll(argv[1]) : 10000000LL;
    long long norm_bad = 0, add_bad = 0;
    long long cat_norm[10] = {0}, cat_add[10] = {0};
    long long first_norm = -1, first_add = -1;
    H first_na = {0}, first_nb = {0}, first_aa = {0}, first_ab = {0};
    H first_nx = {0}, first_ax = {0};
    for (long long i = 0; i < N; ++i) {
        int c = (int)(i % 10);
        double hi = 0.0, lo = 0.0;
        long long e = rand_exp();
        switch (c) {
            case 0: hi = rand_normal(-200, 200); lo = rand_normal(-200, 200) * 1e-12; break;
            case 1: {
                uint64_t sa = (rnd64() & 1ULL) << 63, sb = (rnd64() & 1ULL) << 63;
                hi = mk(sa); lo = mk(sb); break;
            }
            case 2: hi = rand_subnormal(); lo = rand_subnormal(); break;
            case 3: hi = rand_huge_raw(); lo = rand_normal(-200, 200); break;
            case 4: hi = rand_tiny_raw(); lo = rand_tiny_raw(); break;
            case 5: hi = rand_normal(-100, 100); lo = -hi; break;
            case 6: hi = rand_normal(-100, 100); lo = -hi + rand_normal(-100, -40); break;
            case 7: hi = rand_normal(-100, 100); lo = rand_normal(-100, 100) * 1e-17; break;
            case 8: hi = rand_normal(-1022, 1023); lo = rand_normal(-1022, 1023) * 1e-16; break;
            default: hi = rand_normal(-50, 50); lo = rand_normal(-50, 50); break;
        }
        H x = {hi, lo, e};
        H r1 = h_norm(hi, lo, e);
        H r2 = h_norm_bl(hi, lo, e);
        if (!same_H(r1, r2)) {
            norm_bad++; cat_norm[c]++;
            if (first_norm < 0) { first_norm = i; first_nx = x; first_na = r1; first_nb = r2; }
        }
        H a, b;
        switch (c) {
            case 0: a = (H){rand_normal(-10, 10), rand_normal(-10, 10) * 1e-17, rand_exp()};
                    b = (H){rand_normal(-10, 10), rand_normal(-10, 10) * 1e-17, rand_exp()}; break;
            case 1: a = (H){0.0, 0.0, rand_exp()}; b = (H){rand_normal(-10, 10), 0.0, rand_exp()}; break;
            case 2: a = (H){rand_subnormal(), rand_subnormal(), rand_exp()}; b = (H){rand_subnormal(), rand_subnormal(), rand_exp()}; break;
            case 3: a = (H){rand_huge_raw(), 0.0, rand_exp()}; b = (H){rand_normal(-10, 10), 0.0, rand_exp()}; break;
            case 4: a = (H){rand_tiny_raw(), 0.0, rand_exp()}; b = (H){rand_tiny_raw(), 0.0, rand_exp()}; break;
            case 5: { double p = rand_normal(-10, 10); long long ee = rand_exp(); a = (H){p, 0.0, ee}; b = (H){-p, 0.0, ee}; break; }
            case 6: { double p = rand_normal(-10, 10); long long ee = rand_exp(); a = (H){p, 0.0, ee}; b = (H){-p, 1e-17, ee}; break; }
            case 7: { long long ee = rand_exp(); a = (H){rand_normal(-10, 10), 0.0, ee}; b = (H){rand_normal(-10, 10), 0.0, ee - 1022}; break; }
            case 8: { long long ee = rand_exp(); a = (H){rand_normal(-10, 10), 0.0, ee}; b = (H){rand_normal(-10, 10), 0.0, ee - 1500}; break; }
            default: a = (H){rand_normal(-10, 10), 0.0, rand_exp()}; b = (H){rand_normal(-10, 10), 0.0, rand_exp()}; break;
        }
        H s1 = h_add(a, b);
        H s2 = h_add_bl(a, b);
        if (!same_H(s1, s2)) {
            add_bad++; cat_add[c]++;
            if (first_add < 0) { first_add = i; first_ax = a; first_aa = s1; first_ab = s2; }
        }
    }
    printf("N %lld\n", N);
    printf("NORM_BAD %lld\n", norm_bad);
    printf("ADD_BAD %lld\n", add_bad);
    for (int c = 0; c < 10; ++c) printf("CAT %d NORM_BAD %lld ADD_BAD %lld\n", c, cat_norm[c], cat_add[c]);
    if (first_norm >= 0) {
        printf("FIRST_NORM i=%lld in=(%016llx,%016llx,%lld) branchy=(%016llx,%016llx,%lld) bl=(%016llx,%016llx,%lld)\n",
               first_norm, (unsigned long long)bits(first_nx.hi), (unsigned long long)bits(first_nx.lo), first_nx.e,
               (unsigned long long)bits(first_na.hi), (unsigned long long)bits(first_na.lo), first_na.e,
               (unsigned long long)bits(first_nb.hi), (unsigned long long)bits(first_nb.lo), first_nb.e);
    }
    if (first_add >= 0) {
        printf("FIRST_ADD i=%lld in=(%016llx,%016llx,%lld) branchy=(%016llx,%016llx,%lld) bl=(%016llx,%016llx,%lld)\n",
               first_add, (unsigned long long)bits(first_ax.hi), (unsigned long long)bits(first_ax.lo), first_ax.e,
               (unsigned long long)bits(first_aa.hi), (unsigned long long)bits(first_aa.lo), first_aa.e,
               (unsigned long long)bits(first_ab.hi), (unsigned long long)bits(first_ab.lo), first_ab.e);
    }
    return (norm_bad || add_bad) ? 1 : 0;
}
