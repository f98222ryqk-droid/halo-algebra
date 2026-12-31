
#include <stdint.h>
#include <math.h>
typedef struct { double hi; double lo; long long e; } H;

static inline H h_zero(void) { H r = {0.0, 0.0, 0}; return r; }
static inline H h_one(void) { H r = {0.5, 0.0, 1}; return r; }
static inline double h_pow2i(int k) {
    int lo = (k < -1022);
    int hi = (k > 1023);
    int kk = lo ? -1022 : (hi ? 1023 : k);
    union { double d; uint64_t u; } v;
    v.u = ((uint64_t)(1023 + kk)) << 52;
    double r = v.d;
    r = hi ? 1.0 : r;
    r = lo ? 0.0 : r;
    return r;
}
static inline double h_sc(double x, int k) {
    if (k < -1022) return 0.0;
    if (k > 1023) return x;
    return x * h_pow2i(k);
}
static inline void two_sum(double a, double b, double *s, double *e) {
    double x = a + b;
    double bv = x - a;
    *e = (a - (x - bv)) + (b - bv);
    *s = x;
}
static inline void quick_two_sum(double a, double b, double *s, double *e) {
    double x = a + b;
    *e = b - (x - a);
    *s = x;
}
static inline void two_prod(double a, double b, double *p, double *e) {
    double pr = a * b;
    *p = pr;
    *e = fma(a, b, -pr);
}
static inline H h_norm(double hi, double lo, long long exp) {
    H z = {0.0, 0.0, 0};
    if (hi == 0.0 && lo == 0.0) return z;
    double s, e;
    two_sum(hi, lo, &s, &e);
    if (s == 0.0) { if (e == 0.0) return z; s = e; e = 0.0; }
    int p;
    double m = frexp(s, &p);
    double lo2 = h_sc(e, -p);
    double s2, e2;
    two_sum(m, lo2, &s2, &e2);
    if (s2 == 0.0) { if (e2 == 0.0) return z; s2 = e2; e2 = 0.0; }
    int p3;
    double m3 = frexp(s2, &p3);
    double lo3 = h_sc(e2, -p3);
    H r = {m3, lo3, exp + p + p3};
    return r;
}
static inline H h_from_double(double x) {
    H z = {0.0, 0.0, 0};
    if (x == 0.0) return z;
    int e;
    double m = frexp(x, &e);
    H r = {m, 0.0, e};
    return r;
}
static inline double h_to_double(H a) {
    if (a.hi == 0.0 && a.lo == 0.0) return 0.0;
    if (a.e > 1023) return INFINITY;
    if (a.e < -1022) return 0.0;
    return h_sc(a.hi + a.lo, (int)a.e);
}
static inline H h_neg(H a) { H r = {-a.hi, -a.lo, a.e}; return r; }
static inline H h_abs(H a) {
    double sg = copysign(1.0, a.hi);
    H r = {sg * a.hi, sg * a.lo, a.e};
    return r;
}
static inline H h_scale(H a, long long k) { H r = {a.hi, a.lo, a.e + k}; return r; }
static inline H h_add(H a, H b) {
    if (a.hi == 0.0 && a.lo == 0.0) return b;
    if (b.hi == 0.0 && b.lo == 0.0) return a;
    H big = a, small = b;
    if (b.e > a.e) { big = b; small = a; }
    long long d = big.e - small.e;
    if (d > 1022) return big;
    double shi = h_sc(small.hi, -(int)d);
    double slo = h_sc(small.lo, -(int)d);
    double s, e;
    two_sum(big.hi, shi, &s, &e);
    double t1, t2;
    two_sum(big.lo, slo, &t1, &t2);
    e += t1;
    double q1, q2;
    quick_two_sum(s, e, &q1, &q2);
    q2 += t2;
    double o1, o2;
    quick_two_sum(q1, q2, &o1, &o2);
    return h_norm(o1, o2, big.e);
}
static inline H h_sub(H a, H b) { return h_add(a, h_neg(b)); }
static inline H h_mul(H a, H b) {
    if ((a.hi == 0.0 && a.lo == 0.0) || (b.hi == 0.0 && b.lo == 0.0)) return h_zero();
    double p1, p2;
    two_prod(a.hi, b.hi, &p1, &p2);
    p2 += a.hi * b.lo + a.lo * b.hi;
    double q1, q2;
    quick_two_sum(p1, p2, &q1, &q2);
    return h_norm(q1, q2, a.e + b.e);
}
static inline H h_div(H a, H b) {
    if (b.hi == 0.0 && b.lo == 0.0) return h_zero();
    H A = {a.hi, a.lo, 0};
    H B = {b.hi, b.lo, 0};
    double q0 = A.hi / B.hi;
    H q = h_norm(q0, 0.0, 0);
    H r, c;
    /* One exact residual correction after the double quotient is enough
       for the tested 1e-30 relative gate (max 5.916e-33 over 7400 quotients). */
    r = h_sub(A, h_mul(B, q)); c = h_norm(r.hi / B.hi, r.lo / B.hi, r.e); q = h_add(q, c);
    return h_norm(q.hi, q.lo, q.e + (a.e - b.e));
}
static inline double h_seld(int sel, double a, double b) {
    uint64_t m = (uint64_t)(-(long long)(sel != 0));
    union { double d; uint64_t u; } A, B, R;
    A.d = a; B.d = b;
    R.u = (A.u & m) | (B.u & ~m);
    return R.d;
}
static inline long long h_sell(int sel, long long a, long long b) {
    long long m = -(long long)(sel != 0);
    return (a & m) | (b & ~m);
}
static inline H h_sel(int sel, H a, H b) {
    H r;
    r.hi = h_seld(sel, a.hi, b.hi);
    r.lo = h_seld(sel, a.lo, b.lo);
    r.e = h_sell(sel, a.e, b.e);
    return r;
}
static inline double h_pow2_seed(double z) {
    int e = (int)z;
    e -= (z < (double)e);
    double f = z - (double)e;
    union { double d; uint64_t u; } v;
    v.u = ((uint64_t)(1023 + e) << 52) | (uint64_t)(f * 4503599627370496.0);
    return v.d;
}


static inline int h_seli_bl(int sel, int a, int b) {
    int m = -(int)(sel != 0);
    return (a & m) | (b & ~m);
}
static inline uint64_t h_selu_bl(int sel, uint64_t a, uint64_t b) {
    uint64_t m = (uint64_t)(-(long long)(sel != 0));
    return (a & m) | (b & ~m);
}
static inline double h_pow2i_bl(int k) {
    int kk = h_seli_bl(k > 1023, 1023, k);
    kk = h_seli_bl(k < -1022, -1022, kk);
    union { double d; uint64_t u; } v;
    v.u = ((uint64_t)(1023 + kk)) << 52;
    double r = h_seld(k > 1023, 1.0, v.d);
    r = h_seld(k < -1022, 0.0, r);
    return r;
}
static inline double h_sc_bl(double x, int k) {
    double r = x * h_pow2i_bl(k);
    r = h_seld(k < -1022, 0.0, r);
    r = h_seld(k > 1023, x, r);
    return r;
}
typedef struct { double m; int p; } HFP;
static inline HFP h_frexp_bl(double x) {
    union { double d; uint64_t u; } v;
    v.d = x;
    uint64_t sign = v.u & 0x8000000000000000ULL;
    uint64_t bits = v.u & 0x7fffffffffffffffULL;
    uint64_t re = bits >> 52;
    uint64_t frac = bits & 0x000fffffffffffffULL;
    int is_sub = (int)(re == 0);
    uint64_t frac_safe = frac | (uint64_t)(frac == 0);
    int lz = __builtin_clzll(frac_safe);
    int hb = 63 - lz;
    int shift = 52 - hb;
    uint64_t sub_frac = (frac << shift) & 0x000fffffffffffffULL;
    uint64_t sub_bits = sign | (1022ULL << 52) | sub_frac;
    uint64_t norm_bits = sign | (1022ULL << 52) | frac;
    int norm_p = (int)re - 1022;
    int sub_p = hb - 1073;
    uint64_t mbits = h_selu_bl(is_sub, sub_bits, norm_bits);
    int p = h_seli_bl(is_sub, sub_p, norm_p);
    union { double d; uint64_t u; } out;
    out.u = mbits;
    HFP r; r.m = out.d; r.p = p; return r;
}
static inline H h_norm_bl(double hi, double lo, long long exp) {
    H z = {0.0, 0.0, 0};
    double s, e;
    two_sum(hi, lo, &s, &e);
    int s_zero = (s == 0.0);
    int e_zero = (e == 0.0);
    double s_sel = h_seld(s_zero, e, s);
    double e_sel = h_seld(s_zero, 0.0, e);
    int zero1 = s_zero & e_zero;
    HFP f = h_frexp_bl(s_sel);
    double lo2 = h_sc_bl(e_sel, -f.p);
    double s2, e2;
    two_sum(f.m, lo2, &s2, &e2);
    int s2_zero = (s2 == 0.0);
    int e2_zero = (e2 == 0.0);
    double s2_sel = h_seld(s2_zero, e2, s2);
    double e2_sel = h_seld(s2_zero, 0.0, e2);
    int zero2 = s2_zero & e2_zero;
    HFP g = h_frexp_bl(s2_sel);
    double lo3 = h_sc_bl(e2_sel, -g.p);
    H r = {g.m, lo3, exp + (long long)f.p + (long long)g.p};
    r = h_sel(zero1 | zero2, z, r);
    return r;
}
static inline H h_add_bl(H a, H b) {
    int az = (a.hi == 0.0) & (a.lo == 0.0);
    int bz = (b.hi == 0.0) & (b.lo == 0.0);
    int swap = (b.e > a.e);
    H big = h_sel(swap, b, a);
    H small = h_sel(swap, a, b);
    long long d = big.e - small.e;
    int far = (d > 1022);
    int k = (int)(-d);
    double shi = h_sc_bl(small.hi, k);
    double slo = h_sc_bl(small.lo, k);
    double s, e, t1, t2, q1, q2, o1, o2;
    two_sum(big.hi, shi, &s, &e);
    two_sum(big.lo, slo, &t1, &t2);
    e += t1;
    quick_two_sum(s, e, &q1, &q2);
    q2 += t2;
    quick_two_sum(q1, q2, &o1, &o2);
    H sum = h_norm_bl(o1, o2, big.e);
    sum = h_sel(far, big, sum);
    sum = h_sel(bz, a, sum);
    sum = h_sel(az, b, sum);
    return sum;
}
static inline H h_sub_bl(H a, H b) { return h_add_bl(a, h_neg(b)); }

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
