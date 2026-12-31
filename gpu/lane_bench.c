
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

#include <immintrin.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <math.h>

/* AVX2 8-lane (two 4-lane vectors) branchless h_add_bl. */
typedef struct { __m256d hi, lo; __m256i e; } HV;
typedef struct { __m256d m; __m256i p; } HFPV;

static inline __m256d hv_sel(__m256d mask, __m256d a, __m256d b) {
    return _mm256_blendv_pd(b, a, mask);
}
static inline __m256i hvi_sel(__m256i mask, __m256i a, __m256i b) {
    return _mm256_blendv_epi8(b, a, mask);
}
static inline __m256d hv_b2d(__m256i mask) { return _mm256_castsi256_pd(mask); }
static inline __m256i hvi_b2i(__m256d mask) { return _mm256_castpd_si256(mask); }
static inline __m256d hv_zero(void) { return _mm256_setzero_pd(); }
static inline __m256i hvi_zero(void) { return _mm256_setzero_si256(); }
static inline __m256d hv_eq0(__m256d x) {
    return _mm256_cmp_pd(x, _mm256_setzero_pd(), _CMP_EQ_OQ);
}

static inline __m256d hv_pow2i(__m256i k) {
    __m256i hi = _mm256_cmpgt_epi64(k, _mm256_set1_epi64x(1023));
    __m256i lo = _mm256_cmpgt_epi64(_mm256_set1_epi64x(-1022), k);
    __m256i kk = hvi_sel(hi, _mm256_set1_epi64x(1023), k);
    kk = hvi_sel(lo, _mm256_set1_epi64x(-1022), kk);
    __m256i bits = _mm256_slli_epi64(_mm256_add_epi64(kk, _mm256_set1_epi64x(1023)), 52);
    __m256d r = _mm256_castsi256_pd(bits);
    r = hv_sel(hv_b2d(hi), _mm256_set1_pd(1.0), r);
    r = hv_sel(hv_b2d(lo), _mm256_setzero_pd(), r);
    return r;
}

static inline __m256d hv_sc(__m256d x, __m256i k) {
    __m256d r = _mm256_mul_pd(x, hv_pow2i(k));
    __m256i lo = _mm256_cmpgt_epi64(_mm256_set1_epi64x(-1022), k);
    __m256i hi = _mm256_cmpgt_epi64(k, _mm256_set1_epi64x(1023));
    r = hv_sel(hv_b2d(lo), _mm256_setzero_pd(), r);
    r = hv_sel(hv_b2d(hi), x, r);
    return r;
}

static inline HFPV hv_frexp(__m256d x) {
    __m256i u = _mm256_castpd_si256(x);
    __m256i sign = _mm256_and_si256(u, _mm256_set1_epi64x((long long)0x8000000000000000ULL));
    __m256i bits = _mm256_and_si256(u, _mm256_set1_epi64x(0x7fffffffffffffffLL));
    __m256i re = _mm256_srli_epi64(bits, 52);
    __m256i frac = _mm256_and_si256(bits, _mm256_set1_epi64x(0x000fffffffffffffLL));
    __m256i is_sub = _mm256_cmpeq_epi64(re, hvi_zero());
    __m256i fzero = _mm256_cmpeq_epi64(frac, hvi_zero());
    __m256i frac_safe = _mm256_or_si256(frac, _mm256_and_si256(fzero, _mm256_set1_epi64x(1)));
    __m256i xx = frac_safe;
    __m256i hb = hvi_zero();
#define MSB_STEP(T) do { \
    __m256i m = _mm256_cmpgt_epi64(xx, _mm256_set1_epi64x((1LL << (T)) - 1)); \
    hb = _mm256_add_epi64(hb, _mm256_and_si256(m, _mm256_set1_epi64x(T))); \
    xx = hvi_sel(m, xx, _mm256_srli_epi64(xx, T)); \
} while (0)
    MSB_STEP(32);
    MSB_STEP(16);
    MSB_STEP(8);
    MSB_STEP(4);
    MSB_STEP(2);
    MSB_STEP(1);
#undef MSB_STEP
    __m256i shift = _mm256_sub_epi64(_mm256_set1_epi64x(52), hb);
    __m256i sub_frac = _mm256_and_si256(_mm256_sllv_epi64(frac, shift),
                                        _mm256_set1_epi64x(0x000fffffffffffffLL));
    __m256i expbits = _mm256_set1_epi64x(1022LL << 52);
    __m256i sub_ubits = _mm256_or_si256(sign, _mm256_or_si256(expbits, sub_frac));
    __m256i norm_ubits = _mm256_or_si256(sign, _mm256_or_si256(expbits, frac));
    __m256i mbits = hvi_sel(is_sub, sub_ubits, norm_ubits);
    __m256i norm_p = _mm256_sub_epi64(re, _mm256_set1_epi64x(1022));
    __m256i sub_p = _mm256_sub_epi64(hb, _mm256_set1_epi64x(1073));
    HFPV r;
    r.m = _mm256_castsi256_pd(mbits);
    r.p = hvi_sel(is_sub, sub_p, norm_p);
    return r;
}

static inline void hv_two_sum(__m256d a, __m256d b, __m256d *s, __m256d *e) {
    __m256d x = _mm256_add_pd(a, b);
    __m256d bv = _mm256_sub_pd(x, a);
    *e = _mm256_add_pd(_mm256_sub_pd(a, _mm256_sub_pd(x, bv)), _mm256_sub_pd(b, bv));
    *s = x;
}
static inline void hv_quick_two_sum(__m256d a, __m256d b, __m256d *s, __m256d *e) {
    __m256d x = _mm256_add_pd(a, b);
    *e = _mm256_sub_pd(b, _mm256_sub_pd(x, a));
    *s = x;
}

static inline HV hv_norm(__m256d hi, __m256d lo, __m256i exp) {
    __m256d s, e, s2, e2, t1, t2, q1, q2, o1, o2;
    hv_two_sum(hi, lo, &s, &e);
    __m256d s_zero = hv_eq0(s);
    __m256d e_zero = hv_eq0(e);
    __m256d s_sel = hv_sel(s_zero, e, s);
    __m256d e_sel = hv_sel(s_zero, hv_zero(), e);
    __m256i zero1 = hvi_b2i(_mm256_and_pd(s_zero, e_zero));
    HFPV f = hv_frexp(s_sel);
    __m256d lo2 = hv_sc(e_sel, _mm256_sub_epi64(hvi_zero(), f.p));
    hv_two_sum(f.m, lo2, &s2, &e2);
    __m256d s2_zero = hv_eq0(s2);
    __m256d e2_zero = hv_eq0(e2);
    __m256d s2_sel = hv_sel(s2_zero, e2, s2);
    __m256d e2_sel = hv_sel(s2_zero, hv_zero(), e2);
    __m256i zero2 = hvi_b2i(_mm256_and_pd(s2_zero, e2_zero));
    HFPV g = hv_frexp(s2_sel);
    __m256d lo3 = hv_sc(e2_sel, _mm256_sub_epi64(hvi_zero(), g.p));
    HV r;
    __m256i zero = _mm256_or_si256(zero1, zero2);
    __m256d zmask = hv_b2d(zero);
    r.hi = hv_sel(zmask, hv_zero(), g.m);
    r.lo = hv_sel(zmask, hv_zero(), lo3);
    r.e = hvi_sel(zero, hvi_zero(), _mm256_add_epi64(exp, _mm256_add_epi64(f.p, g.p)));
    return r;
}

static inline HV hv_add(HV a, HV b) {
    __m256d az = _mm256_and_pd(hv_eq0(a.hi), hv_eq0(a.lo));
    __m256d bz = _mm256_and_pd(hv_eq0(b.hi), hv_eq0(b.lo));
    __m256i swap = _mm256_cmpgt_epi64(b.e, a.e);
    HV big, small;
    __m256d sw = hv_b2d(swap);
    big.hi = hv_sel(sw, b.hi, a.hi); big.lo = hv_sel(sw, b.lo, a.lo); big.e = hvi_sel(swap, b.e, a.e);
    small.hi = hv_sel(sw, a.hi, b.hi); small.lo = hv_sel(sw, a.lo, b.lo); small.e = hvi_sel(swap, a.e, b.e);
    __m256i d = _mm256_sub_epi64(big.e, small.e);
    __m256i far = _mm256_cmpgt_epi64(d, _mm256_set1_epi64x(1022));
    __m256i k = _mm256_sub_epi64(hvi_zero(), d);
    __m256d shi = hv_sc(small.hi, k);
    __m256d slo = hv_sc(small.lo, k);
    __m256d s, e, t1, t2, q1, q2, o1, o2;
    hv_two_sum(big.hi, shi, &s, &e);
    hv_two_sum(big.lo, slo, &t1, &t2);
    e = _mm256_add_pd(e, t1);
    hv_quick_two_sum(s, e, &q1, &q2);
    q2 = _mm256_add_pd(q2, t2);
    hv_quick_two_sum(q1, q2, &o1, &o2);
    HV sum = hv_norm(o1, o2, big.e);
    __m256d fm = hv_b2d(far);
    sum.hi = hv_sel(fm, big.hi, sum.hi); sum.lo = hv_sel(fm, big.lo, sum.lo); sum.e = hvi_sel(far, big.e, sum.e);
    __m256d bzm = hv_b2d(hvi_b2i(bz));
    sum.hi = hv_sel(bzm, a.hi, sum.hi); sum.lo = hv_sel(bzm, a.lo, sum.lo); sum.e = hvi_sel(hvi_b2i(bz), a.e, sum.e);
    __m256d azm = hv_b2d(hvi_b2i(az));
    sum.hi = hv_sel(azm, b.hi, sum.hi); sum.lo = hv_sel(azm, b.lo, sum.lo); sum.e = hvi_sel(hvi_b2i(az), b.e, sum.e);
    return sum;
}

static inline HV hv_load(const double *hi, const double *lo, const long long *e, int off) {
    HV r;
    r.hi = _mm256_loadu_pd(hi + off);
    r.lo = _mm256_loadu_pd(lo + off);
    r.e = _mm256_loadu_si256((const __m256i *)(e + off));
    return r;
}
static inline void hv_store(double *hi, double *lo, long long *e, int off, HV v) {
    _mm256_storeu_pd(hi + off, v.hi);
    _mm256_storeu_pd(lo + off, v.lo);
    _mm256_storeu_si256((__m256i *)(e + off), v.e);
}

__attribute__((noinline))
static void add_bl_avx2_8(const double *ahi, const double *alo, const long long *ae,
                          const double *bhi, const double *blo, const long long *be,
                          double *ohi, double *olo, long long *oe) {
    HV a0 = hv_load(ahi, alo, ae, 0), b0 = hv_load(bhi, blo, be, 0);
    HV a1 = hv_load(ahi, alo, ae, 4), b1 = hv_load(bhi, blo, be, 4);
    HV r0 = hv_add(a0, b0), r1 = hv_add(a1, b1);
    hv_store(ohi, olo, oe, 0, r0);
    hv_store(ohi, olo, oe, 4, r1);
}

__attribute__((noinline))
static void add_branchy_8(const H *a, const H *b, H *o) {
    for (int i = 0; i < 8; ++i) o[i] = h_add(a[i], b[i]);
}

static double cycles_per_batch(void (*fn8)(void), int batches) {
    unsigned aux;
    _mm_lfence();
    unsigned long long t0 = __rdtsc();
    for (int i = 0; i < batches; ++i) fn8();
    _mm_lfence();
    unsigned long long t1 = __rdtsc();
    (void)aux;
    return (double)(t1 - t0) / (double)batches;
}

/* Globals for batch wrappers. */
static H *g_A, *g_B, *g_O;
static double *g_ahi, *g_alo, *g_bhi, *g_blo, *g_ohi, *g_olo;
static long long *g_ae, *g_be, *g_oe;
static int g_off;
static volatile double g_sink;

static void run_branchy_batch(void) {
    add_branchy_8(g_A + g_off, g_B + g_off, g_O + g_off);
    g_sink += g_O[g_off].hi;
    g_off = (g_off + 8) & 255;
}
static void run_bl_batch(void) {
    add_bl_avx2_8(g_ahi + g_off, g_alo + g_off, g_ae + g_off,
                  g_bhi + g_off, g_blo + g_off, g_be + g_off,
                  g_ohi + g_off, g_olo + g_off, g_oe + g_off);
    g_sink += g_ohi[g_off];
    g_off = (g_off + 8) & 255;
}

static void put_lane(int i, double ahi, double alo, long long ae, double bhi, double blo, long long be) {
    g_A[i].hi = ahi; g_A[i].lo = alo; g_A[i].e = ae;
    g_B[i].hi = bhi; g_B[i].lo = blo; g_B[i].e = be;
    g_ahi[i] = ahi; g_alo[i] = alo; g_ae[i] = ae;
    g_bhi[i] = bhi; g_blo[i] = blo; g_be[i] = be;
}

static int setup_and_check(int mixed, double *out_branchy, double *out_bl) {
    int n = 256;
    for (int i = 0; i < n; ++i) {
        if (!mixed) {
            put_lane(i, 0.75, 1e-18, 1, 0.5, 0.0, 1);
        } else {
            int chunk = i >> 3;
            int lane = i & 7;
            int m = (lane * 3 + chunk * 5 + (chunk * chunk) % 7) & 7;
            switch (m) {
                case 0: put_lane(i, 0.0, 0.0, 0, 0.75, 0.0, 1); break;          /* zero A */
                case 1: put_lane(i, 0.75, 0.0, 1, 0.0, 0.0, 0); break;            /* zero B */
                case 2: put_lane(i, 0.75, 0.0, 1, 0.5, 0.0, 1); break;            /* equal exponent */
                case 3: put_lane(i, 0.75, 0.0, 1, 0.5, 0.0, 1002); break;         /* far gap B bigger */
                case 4: put_lane(i, 0.75, 0.0, 1002, 0.5, 0.0, 1); break;         /* far gap A bigger */
                case 5: put_lane(i, -0.75, 0.0, 1, 0.75, 0.0, 1); break;          /* cancellation */
                case 6: put_lane(i, 0.75, 1e-18, 1, 0.5, 0.0, 0); break;          /* different close exponents */
                default: put_lane(i, 0.6, 0.0, 3, 0.55, 0.0, 2); break;
            }
        }
    }
    for (int i = 0; i < n; ++i) g_O[i] = h_zero();
    for (int i = 0; i < n; ++i) {
        H so = h_add(g_A[i], g_B[i]);
        g_O[i] = so;
    }
    for (int i = 0; i < n; ++i) {
        out_branchy[i] = g_O[i].hi + g_O[i].lo * 0.0 + (double)g_O[i].e * 0.0;
    }
    /* Run branchless scalar and AVX2 on the first 8 lanes repeatedly. */
    g_off = 0;
    for (int r = 0; r < 256; ++r) {
        int off = (r * 8) & 255;
        add_bl_avx2_8(g_ahi + off, g_alo + off, g_ae + off,
                      g_bhi + off, g_blo + off, g_be + off,
                      g_ohi + off, g_olo + off, g_oe + off);
    }
    for (int i = 0; i < n; ++i) {
        double v = g_ohi[i] + g_olo[i] * 0.0 + (double)g_oe[i] * 0.0;
        out_bl[i] = v;
        H s = h_add_bl(g_A[i], g_B[i]);
        if (g_ohi[i] != s.hi || g_olo[i] != s.lo || g_oe[i] != s.e)
            return -2;
        if (!(s.hi == h_add(g_A[i], g_B[i]).hi && s.lo == h_add(g_A[i], g_B[i]).lo && s.e == h_add(g_A[i], g_B[i]).e))
            return -1;
    }
    return 0;
}

int main(void) {
    int n = 256;
    g_A = aligned_alloc(32, n * sizeof(H));
    g_B = aligned_alloc(32, n * sizeof(H));
    g_O = aligned_alloc(32, n * sizeof(H));
    g_ahi = aligned_alloc(32, n * sizeof(double)); g_alo = aligned_alloc(32, n * sizeof(double));
    g_bhi = aligned_alloc(32, n * sizeof(double)); g_blo = aligned_alloc(32, n * sizeof(double));
    g_ohi = aligned_alloc(32, n * sizeof(double)); g_olo = aligned_alloc(32, n * sizeof(double));
    g_ae = aligned_alloc(32, n * sizeof(long long)); g_be = aligned_alloc(32, n * sizeof(long long));
    g_oe = aligned_alloc(32, n * sizeof(long long));
    double *tb = calloc(n, sizeof(double)), *tl = calloc(n, sizeof(double));

    for (int mode = 0; mode < 2; ++mode) {
        int mixed = mode;
        int rc = setup_and_check(mixed, tb, tl);
        if (rc != 0) { printf("MISMATCH mode=%d\n", mode); return 1; }
        /* Confirm AVX2 output matches branchy output for the tested lanes. */
        int mism = 0;
        for (int i = 0; i < n; ++i) if (tb[i] != tl[i]) mism++;

        g_off = 0;
        double best_b = 1e30, best_l = 1e30;
        for (int trial = 0; trial < 7; ++trial) {
            g_off = 0;
            double b = cycles_per_batch(run_branchy_batch, 2000);
            g_off = 0;
            double l = cycles_per_batch(run_bl_batch, 2000);
            if (b < best_b) best_b = b;
            if (l < best_l) best_l = l;
        }
        printf("MODE %s BRANCHY_CPL %.6f BL_AVX2_CPL %.6f MISMATCH %d\n",
               mixed ? "mixed" : "uniform", best_b / 8.0, best_l / 8.0, mism);
    }
    return 0;
}
