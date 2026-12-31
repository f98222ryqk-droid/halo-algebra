#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <math.h>
#include <time.h>

/* Exact dyadic reference.  A finite double x times 2^exp is represented as
   an integer multiple of 2^-SCALE_BITS with a sign; 40 x 64 bits covers the
   whole bounded test domain with margin.  This is the same exact rational
   arithmetic as Python fractions.Fraction for dyadic values. */
#define LIMBS 40
#define SCALE_BITS 1200

typedef struct { uint64_t w[LIMBS]; int neg; } Big;

static inline void big_zero(Big *a) { memset(a, 0, sizeof(*a)); }
static inline int big_is_zero(const Big *a) {
    for (int i = 0; i < LIMBS; ++i) if (a->w[i]) return 0;
    return 1;
}
static int big_cmp_mag(const Big *a, const Big *b) {
    for (int i = LIMBS - 1; i >= 0; --i) {
        if (a->w[i] < b->w[i]) return -1;
        if (a->w[i] > b->w[i]) return 1;
    }
    return 0;
}
static void big_add_mag(Big *a, const Big *b) {
    unsigned __int128 carry = 0;
    for (int i = 0; i < LIMBS; ++i) {
        unsigned __int128 t = (unsigned __int128)a->w[i] + b->w[i] + carry;
        a->w[i] = (uint64_t)t;
        carry = t >> 64;
    }
}
static void big_sub_mag(Big *a, const Big *b) {
    unsigned __int128 borrow = 0;
    for (int i = 0; i < LIMBS; ++i) {
        unsigned __int128 sub = (unsigned __int128)b->w[i] + borrow;
        unsigned __int128 ai = a->w[i];
        if (ai >= sub) { a->w[i] = (uint64_t)(ai - sub); borrow = 0; }
        else { a->w[i] = (uint64_t)(((unsigned __int128)1 << 64) + ai - sub); borrow = 1; }
    }
}
static void big_add_signed(Big *a, const Big *b) {
    if (big_is_zero(b)) return;
    if (big_is_zero(a)) { *a = *b; return; }
    if (a->neg == b->neg) {
        big_add_mag(a, b);
    } else {
        int c = big_cmp_mag(a, b);
        if (c == 0) { big_zero(a); return; }
        if (c > 0) { big_sub_mag(a, b); }
        else { Big t = *b; big_sub_mag(&t, a); t.neg = b->neg; *a = t; }
    }
}
static void big_from_scaled(double x, long long exp, Big *out, int *nonrep) {
    big_zero(out);
    union { double d; uint64_t u; } v;
    v.d = x;
    uint64_t u = v.u;
    int neg = (int)(u >> 63);
    uint64_t expbits = (u >> 52) & 0x7ffu;
    uint64_t frac = u & 0x000fffffffffffffULL;
    if (expbits == 2047) { if (nonrep) *nonrep = 1; return; }
    if (expbits == 0 && frac == 0) return;
    uint64_t mant;
    long long base;
    if (expbits == 0) {
        mant = frac;
        base = SCALE_BITS - 1074;
    } else {
        mant = (1ULL << 52) | frac;
        base = (long long)expbits - 1023 - 52 + SCALE_BITS;
    }
    long long shift = base + exp;
    if (shift >= 0) {
        int word = (int)(shift >> 6);
        int off = (int)(shift & 63);
        if (word < LIMBS) out->w[word] |= mant << off;
        if (off && word + 1 < LIMBS) out->w[word + 1] |= mant >> (64 - off);
    } else {
        long long r = -shift;
        if (r >= 64) {
            if (mant != 0) { if (nonrep) *nonrep = 2; }
        } else {
            uint64_t mask = (1ULL << r) - 1;
            if (mant & mask) { if (nonrep) *nonrep = 3; }
            out->w[0] |= mant >> r;
        }
    }
    out->neg = neg;
}

static uint64_t rng_state = 0x9e3779b97f4a7c15ULL;
static inline uint64_t rnd64(void) {
    uint64_t x = rng_state;
    x ^= x << 13; x ^= x >> 7; x ^= x << 17;
    rng_state = x;
    return x;
}
static inline double mkdouble(int sign, int unb, uint64_t frac) {
    uint64_t bits = ((uint64_t)(sign & 1) << 63)
                  | ((uint64_t)(unb + 1023) << 52)
                  | (frac & 0x000fffffffffffffULL);
    union { double d; uint64_t u; } v;
    v.u = bits;
    return v.d;
}
static inline int rand_unb(void) { return -500 + (int)(rnd64() % 1001); }

static double now_s(void) {
    struct timespec ts;
    clock_gettime(CLOCK_MONOTONIC, &ts);
    return (double)ts.tv_sec + (double)ts.tv_nsec * 1e-9;
}

int main(int argc, char **argv) {
    long long N = (argc > 1) ? atoll(argv[1]) : 100000000LL;
    const char *sample_path = (argc > 2) ? argv[2] : NULL;
    FILE *sf = NULL;
    if (sample_path) sf = fopen(sample_path, "w");
    long long cat_count[8] = {0}, two_bad[8] = {0}, norm_bad[8] = {0}, bound_bad[8] = {0};
    long long nonrep = 0, nonfinite = 0, two_bad_total = 0, norm_bad_total = 0, bound_bad_total = 0;
    double t0 = now_s();
    for (long long i = 0; i < N; ++i) {
        int c = (int)(i & 7);
        int sa = (int)(rnd64() & 1), sb = (int)(rnd64() & 1);
        int ea = rand_unb(), eb = rand_unb();
        uint64_t fa = rnd64(), fb = rnd64();
        double a, b;
        switch (c) {
            case 0:
                a = mkdouble(sa, ea, fa); b = mkdouble(sb, eb, fb); break;
            case 1:
                a = 0.0; b = mkdouble(sb, eb, fb); break;
            case 2:
                a = mkdouble(sa, ea, fa); b = 0.0; break;
            case 3:
                a = 0.0; b = 0.0; break;
            case 4:
                b = mkdouble(sb, ea, fb); a = mkdouble(sa, ea, fa); break;
            case 5: {
                int ehi = -446 + (int)(rnd64() % 947);
                int gapmax = ehi + 500; if (gapmax > 950) gapmax = 950;
                int gap = 54 + (int)(rnd64() % (uint64_t)(gapmax - 53));
                a = mkdouble(sa, ehi, fa);
                b = mkdouble(sb, ehi - gap, fb);
                break;
            }
            case 6: {
                int ehi = -446 + (int)(rnd64() % 947);
                int gapmax = ehi + 500; if (gapmax > 950) gapmax = 950;
                int gap = 54 + (int)(rnd64() % (uint64_t)(gapmax - 53));
                b = mkdouble(sb, ehi, fb);
                a = mkdouble(sa, ehi - gap, fa);
                break;
            }
            default:
                a = mkdouble(0, ea, fa);
                b = mkdouble(1, ea, (fa + (rnd64() & 0xffffULL)) & 0x000fffffffffffffULL);
                break;
        }
        cat_count[c]++;
        if (!isfinite(a) || !isfinite(b)) { nonfinite++; continue; }
        double s, e;
        two_sum(a, b, &s, &e);
        H r = h_norm_bl(a, b, 0);
        if (!isfinite(s) || !isfinite(e) || !isfinite(r.hi) || !isfinite(r.lo)) {
            nonfinite++; continue;
        }
        Big ta, tb, ts, te, trh, trl;
        int nr = 0;
        big_from_scaled(a, 0, &ta, &nr);
        big_from_scaled(b, 0, &tb, &nr);
        big_from_scaled(s, 0, &ts, &nr);
        big_from_scaled(e, 0, &te, &nr);
        Big tot = ta;
        big_add_signed(&tot, &tb);
        Big negs = ts; negs.neg = !negs.neg;
        big_add_signed(&tot, &negs);
        Big nege = te; nege.neg = !nege.neg;
        big_add_signed(&tot, &nege);
        int bad_two = !big_is_zero(&tot);

        big_from_scaled(r.hi, r.e, &trh, &nr);
        big_from_scaled(r.lo, r.e, &trl, &nr);
        Big ntot = ta;
        big_add_signed(&ntot, &tb);
        Big nrh = trh; nrh.neg = !nrh.neg;
        big_add_signed(&ntot, &nrh);
        Big nrl = trl; nrl.neg = !nrl.neg;
        big_add_signed(&ntot, &nrl);
        int bad_norm = !big_is_zero(&ntot);

        int bad_bound = 0;
        if (r.hi == 0.0) {
            if (r.lo != 0.0) bad_bound = 1;
        } else {
            int p;
            frexp(r.hi, &p);
            double bound = ldexp(1.0, p - 54);
            if (fabs(r.lo) > bound) bad_bound = 1;
        }
        if (nr) nonrep++;
        if (bad_two) { two_bad[c]++; two_bad_total++; }
        if (bad_norm) { norm_bad[c]++; norm_bad_total++; }
        if (bad_bound) { bound_bad[c]++; bound_bad_total++; }
        if (sf && i < 5000) {
            union { double d; uint64_t u; } va={a}, vb={b}, vs={s}, ve={e}, vh={r.hi}, vl={r.lo};
            fprintf(sf, "%016llx %016llx %016llx %016llx %016llx %016llx %lld %d\n",
                    (unsigned long long)va.u, (unsigned long long)vb.u,
                    (unsigned long long)vs.u, (unsigned long long)ve.u,
                    (unsigned long long)vh.u, (unsigned long long)vl.u,
                    (long long)r.e, c);
        }
    }
    double dt = now_s() - t0;
    if (sf) fclose(sf);
    printf("N %lld\n", N);
    printf("SECONDS %.3f\n", dt);
    printf("PAIRS_PER_SEC %.6g\n", (double)N / dt);
    printf("TWO_SUM_BAD %lld\n", two_bad_total);
    printf("NORM_BAD %lld\n", norm_bad_total);
    printf("BOUND_BAD %lld\n", bound_bad_total);
    printf("NONFINITE %lld\n", nonfinite);
    printf("NONREPRESENTABLE %lld\n", nonrep);
    for (int c = 0; c < 8; ++c) {
        printf("CAT %d COUNT %lld TWO_BAD %lld NORM_BAD %lld BOUND_BAD %lld\n",
               c, cat_count[c], two_bad[c], norm_bad[c], bound_bad[c]);
    }
    return (two_bad_total || norm_bad_total || bound_bad_total || nonfinite || nonrep) ? 1 : 0;
}
