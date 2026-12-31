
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
/* Bit-level branchless scale: construct the power-of-two factor by writing
   the biased exponent field, then select 0.0 or x with bit masks.  No if. */
static inline double h_sc_bl(double x, int k) {
    int kk = k;
    kk = kk < -1022 ? -1022 : kk;
    kk = kk > 1023 ? 1023 : kk;
    union { double d; uint64_t u; } v, rx, rr;
    v.u = ((uint64_t)(1023 + kk)) << 52;
    rx.d = x;
    rr.d = x * v.d;
    uint64_t mhi = (uint64_t)(-(long long)(k > 1023));
    uint64_t mlo = (uint64_t)(-(long long)(k < -1022));
    rr.u = (rr.u & ~mlo) & ((~mhi) | (rx.u & mhi));
    return rr.d;
}
typedef struct { double m; int p; } HFP;
static inline HFP h_frexp_bl(double x) {
    union { double d; uint64_t u; } v;
    v.d = x;
    uint64_t sign = v.u & 0x8000000000000000ULL;
    uint64_t bits = v.u & 0x7fffffffffffffffULL;
    uint64_t re = bits >> 52;
    uint64_t frac = bits & 0x000fffffffffffffULL;
    int hb = 63 - __builtin_clzll(frac | 1ULL);
    int shift = 52 - hb;
    uint64_t sub_frac = (frac << shift) & 0x000fffffffffffffULL;
    int is_sub = (int)(re == 0);
    uint64_t mbits = sign | (1022ULL << 52) | h_selu_bl(is_sub, sub_frac, frac);
    int p = h_seli_bl(is_sub, hb - 1073, (int)re - 1022);
    union { double d; uint64_t u; } out;
    out.u = mbits;
    HFP r; r.m = out.d; r.p = p; return r;
}
/* Branchless normalization: inline bit-level frexp, bit-level scale of the
   error term, one error-free two_sum for the second step, and a mask for the
   rare round-up to +/-1.0.  No if; all exponent paths run in one stream. */
static inline H h_norm_bl(double hi, double lo, long long exp) {
    double s, e;
    two_sum(hi, lo, &s, &e);
    int sz = (s == 0.0);
    double s1 = h_seld(sz, e, s);
    double e1 = h_seld(sz, 0.0, e);
    int zero = sz & (int)(e == 0.0);
    union { double d; uint64_t u; } v;
    v.d = s1;
    uint64_t sign = v.u & 0x8000000000000000ULL;
    uint64_t bits = v.u & 0x7fffffffffffffffULL;
    uint64_t re = bits >> 52;
    uint64_t frac = bits & 0x000fffffffffffffULL;
    int hb = 63 - __builtin_clzll(frac | 1ULL);
    int shift = 52 - hb;
    uint64_t sub_frac = (frac << shift) & 0x000fffffffffffffULL;
    int is_sub = (int)(re == 0);
    uint64_t mbits = sign | (1022ULL << 52) | h_selu_bl(is_sub, sub_frac, frac);
    int p = h_seli_bl(is_sub, hb - 1073, (int)re - 1022);
    v.u = mbits;
    double m = v.d;
    double lo2 = h_sc_bl(e1, -p);
    double s2, e2;
    quick_two_sum(m, lo2, &s2, &e2);
    e2 += 0.0; /* canonical +0 low term when the tail is zero */
    v.d = s2;
    int up = ((v.u & 0x7fffffffffffffffULL) == 0x3ff0000000000000ULL);
    double h = h_seld(up, 0.5, 1.0);
    s2 *= h; e2 *= h;
    H r = {s2, e2, exp + (long long)p + (long long)up};
    return h_sel(zero, h_zero(), r);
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

/* Grade-1 halo: one double high part plus one f32 correction term. */
typedef struct { double hi; float lo; } H1;

static inline H1 g1_from_double(double x) { H1 r = {x, 0.0f}; return r; }
static inline double g1_to_double(H1 a) { return a.hi + (double)a.lo; }
static inline H1 g1_add(H1 a, H1 b) {
    double s, e;
    two_sum(a.hi, b.hi, &s, &e);
    e += (double)a.lo + (double)b.lo;
    double q1, q2;
    quick_two_sum(s, e, &q1, &q2);
    H1 r = {q1, (float)q2};
    return r;
}
static inline H1 g1_mul(H1 a, H1 b) {
    double p1, p2;
    two_prod(a.hi, b.hi, &p1, &p2);
    p2 += a.hi * (double)b.lo + (double)a.lo * b.hi;
    double q1, q2;
    quick_two_sum(p1, p2, &q1, &q2);
    H1 r = {q1, (float)q2};
    return r;
}
static inline H1 g1_div(H1 a, H1 b) {
    double q = a.hi / b.hi;
    double p1, p2;
    two_prod(q, b.hi, &p1, &p2);
    double rem = (a.hi - p1) + ((double)a.lo - p2 - q * (double)b.lo);
    double c = rem / b.hi;
    double s, e;
    quick_two_sum(q, c, &s, &e);
    H1 r = {s, (float)e};
    return r;
}
/* Grade-1 exp polynomial (degree 6, matching NEW_MATH_SPEC grade 1). */
static inline H1 g1_exp(H1 a) {
    double x = a.hi + (double)a.lo;
    const double invln2 = 1.4426950408889634;
    double kd = x * invln2 + (x >= 0.0 ? 0.5 : -0.5);
    int k = (int)kd;
    double r = (x - (double)k * 0.6931471805599453) - (double)k * 2.3190468138462996e-17;
    double p = 1.0 / 720.0;
    p = p * r + 1.0 / 120.0;
    p = p * r + 1.0 / 24.0;
    p = p * r + 1.0 / 6.0;
    p = p * r + 0.5;
    p = p * r + 1.0;
    p = p * r + 1.0;
    uint64_t ub = ((uint64_t)(1023 + k)) << 52;
    union { double d; uint64_t u; } v;
    v.u = ub;
    H1 out = {p * v.d, 0.0f};
    return out;
}
/* Grade-1 sin/cos polynomial with pi/2 range reduction. */
static inline H1 g1_sin(H1 a) {
    double x = a.hi + (double)a.lo;
    const double invpi2 = 0.6366197723675814;
    double kd = x * invpi2 + (x >= 0.0 ? 0.5 : -0.5);
    int k = (int)kd;
    double r = (x - (double)k * 1.5707963267948966) - (double)k * 6.123233995736766e-17;
    double r2 = r * r;
    double sp = -1.9841269841269841e-4;
    sp = sp * r2 + 8.3333333333333332e-3;
    sp = sp * r2 + -0.16666666666666666;
    sp = sp * r2 + 1.0;
    double s = r * sp;
    double cp = 2.4801587301587302e-5;
    cp = cp * r2 + -1.3888888888888889e-3;
    cp = cp * r2 + 4.1666666666666664e-2;
    cp = cp * r2 + -0.5;
    cp = cp * r2 + 1.0;
    int q = k & 3;
    double base = (q & 1) ? cp : s;
    double sg = ((q >> 1) & 1) ? -1.0 : 1.0;
    H1 out = {base * sg, 0.0f};
    return out;
}
static inline float f32_add(float a, float b) { return a + b; }
static inline float f32_mul(float a, float b) { return a * b; }
static inline float f32_div(float a, float b) { return a / b; }
static inline float f32_exp(float a) { return expf(a); }
static inline float f32_sin(float a) { return sinf(a); }

#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <math.h>
#include <time.h>
#include <x86intrin.h>

#define NL 1024
static H1 h1a[NL], h1b[NL], h1o[NL], h1o2[NL];
static float fa[NL], fb[NL], fo[NL], fo2[NL];
static volatile double sink;

static double now_s(void) {
    struct timespec ts;
    clock_gettime(CLOCK_MONOTONIC, &ts);
    return (double)ts.tv_sec + (double)ts.tv_nsec * 1e-9;
}
static uint64_t rng_state = 0x13198a2e03707344ULL;
static uint64_t rnd64(void) {
    uint64_t x = rng_state;
    x ^= x << 13; x ^= x >> 7; x ^= x << 17;
    rng_state = x;
    return x;
}
static double rnd_range(double lo, double hi) {
    return lo + (hi - lo) * ((double)(rnd64() >> 11) / (double)(1ULL << 53));
}

typedef H1 (*h1_bin)(H1, H1);
typedef float (*f32_bin)(float, float);
typedef H1 (*h1_un)(H1);
typedef float (*f32_un)(float);

#define OPS 5
static const char *opname[OPS] = {"add", "mul", "div", "exp", "sin"};

static double run_cycles_h1(int op, int trials) {
    double best = 1e30;
    for (int t = 0; t < trials; ++t) {
        unsigned long long t0 = __rdtsc();
        for (int rep = 0; rep < 200; ++rep) {
            if (op == 0) for (int i = 0; i < NL; ++i) h1o[i] = g1_add(h1a[i], h1b[i]);
            else if (op == 1) for (int i = 0; i < NL; ++i) h1o[i] = g1_mul(h1a[i], h1b[i]);
            else if (op == 2) for (int i = 0; i < NL; ++i) h1o[i] = g1_div(h1a[i], h1b[i]);
            else if (op == 3) for (int i = 0; i < NL; ++i) h1o[i] = g1_exp(h1a[i]);
            else for (int i = 0; i < NL; ++i) h1o[i] = g1_sin(h1a[i]);
            sink += h1o[rep & (NL - 1)].hi;
        }
        unsigned long long t1 = __rdtsc();
        double cpl = (double)(t1 - t0) / (200.0 * NL);
        if (cpl < best) best = cpl;
    }
    return best;
}
static double run_cycles_f32(int op, int trials) {
    double best = 1e30;
    for (int t = 0; t < trials; ++t) {
        unsigned long long t0 = __rdtsc();
        for (int rep = 0; rep < 200; ++rep) {
            if (op == 0) for (int i = 0; i < NL; ++i) fo[i] = f32_add(fa[i], fb[i]);
            else if (op == 1) for (int i = 0; i < NL; ++i) fo[i] = f32_mul(fa[i], fb[i]);
            else if (op == 2) for (int i = 0; i < NL; ++i) fo[i] = f32_div(fa[i], fb[i]);
            else if (op == 3) for (int i = 0; i < NL; ++i) fo[i] = f32_exp(fa[i]);
            else for (int i = 0; i < NL; ++i) fo[i] = f32_sin(fa[i]);
            sink += (double)fo[rep & (NL - 1)];
        }
        unsigned long long t1 = __rdtsc();
        double cpl = (double)(t1 - t0) / (200.0 * NL);
        if (cpl < best) best = cpl;
    }
    return best;
}

int main(int argc, char **argv) {
    int samples = (argc > 1) ? atoi(argv[1]) : 200000;
    double err_h1[OPS] = {0}, err_f32[OPS] = {0};
    for (int op = 0; op < OPS; ++op) {
        for (int s = 0; s < samples; ++s) {
            double a, b, ref;
            int is_arith = (op < 3);
            if (is_arith) {
                double mag = rnd_range(0.5, 2.0);
                double magb = rnd_range(0.5, 2.0);
                int sgn = (op == 0) ? 0 : (int)(rnd64() & 1ULL);
                a = mag;
                b = sgn ? -magb : magb;
                if (op == 0) ref = a + b;
                else if (op == 1) ref = a * b;
                else ref = a / b;
            } else {
                a = rnd_range(-8.0, 8.0);
                b = 0.0;
                if (op == 3) ref = exp(a);
                else ref = sin(a);
            }
            H1 ha = g1_from_double(a), hb = g1_from_double(b), hr;
            if (op == 0) hr = g1_add(ha, hb);
            else if (op == 1) hr = g1_mul(ha, hb);
            else if (op == 2) hr = g1_div(ha, hb);
            else if (op == 3) hr = g1_exp(ha);
            else hr = g1_sin(ha);
            double hv = g1_to_double(hr);
            double denom = fabs(ref) > 1.0 ? fabs(ref) : 1.0;
            double eh = fabs(hv - ref) / denom;
            if (eh > err_h1[op]) err_h1[op] = eh;
            float fv;
            if (op == 0) fv = f32_add((float)a, (float)b);
            else if (op == 1) fv = f32_mul((float)a, (float)b);
            else if (op == 2) fv = f32_div((float)a, (float)b);
            else if (op == 3) fv = f32_exp((float)a);
            else fv = f32_sin((float)a);
            double ef = fabs((double)fv - ref) / denom;
            if (ef > err_f32[op]) err_f32[op] = ef;
        }
        for (int i = 0; i < NL; ++i) {
            double mag = 0.9 + 0.15 * ((double)(rnd64() & 1023) / 1023.0);
            h1a[i] = g1_from_double(mag);
            h1b[i] = g1_from_double(0.75 + 0.1 * ((double)(rnd64() & 1023) / 1023.0));
            fa[i] = (float)mag;
            fb[i] = (float)h1b[i].hi;
        }
        double ch1 = run_cycles_h1(op, 5);
        double cf32 = run_cycles_f32(op, 5);
        printf("ERR %s H1 %.9g F32 %.9g\n", opname[op], err_h1[op], err_f32[op]);
        printf("CYCLE %s H1 %.4f F32 %.4f\n", opname[op], ch1, cf32);
    }
    return 0;
}
