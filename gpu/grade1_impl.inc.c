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
