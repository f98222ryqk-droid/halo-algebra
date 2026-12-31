"""Integer-mantissa Halo representation: packed 16-byte I = {hi, lo}.

hi bit 63 = 1 (nonzero tag), bit 62 = sign, bits 61..42 = 20-bit biased
exponent (bias 524288, range [-524288, 524287]), bits 41..0 = top 42 bits of
a 106-bit normalized mantissa; lo = low 64 bits.  Value =
(-1)^sign * (M / 2^106) * 2^e, M in [2^105, 2^106); zero is hi = lo = 0.
This is a separate type from the (double hi, float lo) pair path.  The C
source lives in gpu/intrep_impl.inc.c and is exposed here as C_INTREP.

Scope: the Python class is a reference model on exact Fractions; the C path is
the measured implementation.  INTREP_DEFAULT is True in halo/backend.py: the
packed integer type is the selected default scalar arithmetic path.
"""
from __future__ import annotations

from dataclasses import dataclass
from fractions import Fraction
import math

C_INTREP = r'''/* Packed 16-byte integer-mantissa type.
   Layout of hi (64 bits):
     bit 63      = 1 for every nonzero value (fixed tag)
     bit 62      = sign
     bits 61..42 = biased 20-bit exponent, bias 524288
     bits 41..0  = top 42 bits of a 106-bit normalized mantissa
   lo = low 64 bits of the mantissa.
   Value = (-1)^sign * (M / 2^106) * 2^e, M with bit 105 set and M below 2^106.
   Zero is hi = lo = 0. */
typedef struct { uint64_t hi, lo; } I;

#define I_TAG       0x8000000000000000ULL
#define I_SIGN      0x4000000000000000ULL
#define I_EXP_MASK  0x00000000000fffffULL
#define I_MANT_MASK 0x000003ffffffffffULL
#define I_BIAS      524288
#define I_EMIN      (-524288)
#define I_EMAX      524287

static inline uint64_t i_mask(int b) { return (uint64_t)(-(int64_t)(b != 0)); }
static inline __uint128_t i_mask128(int b) { return (__uint128_t)(-(__int128_t)(b != 0)); }
static inline I i_zero(void) { I z = {0, 0}; return z; }
static inline int i_iszero(I a) { return (a.hi | a.lo) == 0; }
static inline int i_sign(I a) { return (int)((a.hi >> 62) & 1ULL); }
static inline int i_expi(I a) { return (int)((a.hi >> 42) & I_EXP_MASK) - I_BIAS; }
static inline uint64_t i_mh(I a) { return a.hi & I_MANT_MASK; }
static inline I i_pack(int64_t e, int neg, uint64_t mh, uint64_t ml) {
    I r;
    r.hi = I_TAG | ((uint64_t)(neg & 1) << 62) |
           (((uint64_t)(e + I_BIAS) & I_EXP_MASK) << 42) |
           (mh & I_MANT_MASK);
    r.lo = ml;
    return r;
}
static inline I i_sel(int sel, I a, I b) {
    uint64_t m = i_mask(sel);
    I r;
    r.hi = (a.hi & m) | (b.hi & ~m);
    r.lo = (a.lo & m) | (b.lo & ~m);
    return r;
}
static inline I i_neg(I a) {
    uint64_t nz = i_mask(!i_iszero(a));
    a.hi ^= I_SIGN & nz;
    return a;
}

/* Branchless 128-bit word shifts, c from 0 to 127. */
static inline void i_shl_words(uint64_t h, uint64_t l, int c,
                               uint64_t *oh, uint64_t *ol) {
    int b = c & 63;
    uint64_t lo = l << b;
    uint64_t hi = (h << b) | ((l >> 1) >> (63 - b));
    uint64_t ge = 0ULL - (uint64_t)((c >> 6) & 1);
    *oh = (hi & ~ge) | (lo & ge);
    *ol = lo & ~ge;
}
static inline void i_shr_words(uint64_t h, uint64_t l, int c,
                               uint64_t *oh, uint64_t *ol) {
    int b = c & 63;
    uint64_t lo = (l >> b) | ((h << 1) << (63 - b));
    uint64_t hi = h >> b;
    uint64_t ge = 0ULL - (uint64_t)((c >> 6) & 1);
    *oh = hi & ~ge;
    *ol = (lo & ~ge) | (hi & ge);
}
static inline int i_clz128(uint64_t h, uint64_t l) {
    uint64_t hm = i_mask(h != 0);
    uint64_t w = ((h & hm) | ((l | 1ULL) & ~hm)) | 1ULL;
    return __builtin_clzll(w) + (int)(64ULL & ~hm);
}

static __attribute__((noinline, target("bmi2,lzcnt,adx"))) I i_add(I a, I b) {
    /* A zero has hi=lo=0, so it has the minimum biased exponent field and a
       zero mantissa.  No separate zero input mask is needed. */
    uint64_t akey = a.hi & 0x3fffffffffffffffULL;
    uint64_t bkey = b.hi & 0x3fffffffffffffffULL;
    int swap = (bkey > akey) |
        ((bkey == akey) & (b.lo > a.lo));
    uint64_t m = i_mask(swap);
    uint64_t xh = (a.hi ^ b.hi) & m;
    uint64_t xl = (a.lo ^ b.lo) & m;
    uint64_t big_hi = a.hi ^ xh;
    uint64_t sm_hi = b.hi ^ xh;
    uint64_t big_lo = a.lo ^ xl;
    uint64_t sm_lo = b.lo ^ xl;
    uint64_t bigE = (big_hi >> 42) & I_EXP_MASK;
    uint64_t smE = (sm_hi >> 42) & I_EXP_MASK;
    int bn = (int)((big_hi >> 62) & 1ULL);
    int same = (((a.hi ^ b.hi) & I_SIGN) == 0);

    int64_t d64 = (int64_t)bigE - (int64_t)smE;
    int d = (int)((d64 > 110) ? 110 : d64);
    __uint128_t big = ((__uint128_t)(big_hi & I_MANT_MASK) << 64) | big_lo;
    __uint128_t small = ((__uint128_t)(sm_hi & I_MANT_MASK) << 64) | sm_lo;
    __uint128_t shifted = small >> (d & 127);
    __uint128_t lost = small << ((128 - d) & 127);
    uint64_t guard = (uint64_t)(lost >> 127);
    uint64_t llo = (uint64_t)lost;
    uint64_t lhi = (uint64_t)(lost >> 64);
    uint64_t sticky = (uint64_t)((llo | (lhi << 1)) != 0) & i_mask(d != 0);

    __uint128_t sum = big + shifted;
    uint64_t carry = (uint64_t)(sum >> 106);
    uint64_t gb = (guard | sticky) != 0;
    __uint128_t dif = big - shifted - gb;

    uint64_t sum_h = (uint64_t)(sum >> 64), sum_l = (uint64_t)sum;
    uint64_t dif_h = (uint64_t)(dif >> 64), dif_l = (uint64_t)dif;
    int carry_eff = (int)(carry & (uint64_t)same);
    uint64_t cm = i_mask(carry_eff != 0);
    uint64_t add_h = (sum_h & ~cm) | ((sum_h >> 1) & cm);
    uint64_t add_l = (sum_l & ~cm) | (((sum_l >> 1) | ((sum_h & 1ULL) << 63)) & cm);
    uint64_t same_m = i_mask(same);
    uint64_t Mh = (add_h & same_m) | (dif_h & ~same_m);
    uint64_t Ml = (add_l & same_m) | (dif_l & ~same_m);
    uint64_t g_add = (guard & ~cm) | ((sum_l & 1ULL) & cm);
    uint64_t g = (g_add & same_m) | ((guard ^ sticky) & ~same_m);
    uint64_t st = sticky | (guard & cm);
    int64_t e = ((int64_t)bigE - I_BIAS) + (int64_t)carry_eff;

    int zero = ((Mh | Ml) == 0);
    int ch = __builtin_clzll(Mh);
    int c = ch + ((ch >> 6) * __builtin_clzll(Ml | 1ULL)) - 22;
    int nb = c & 63;
    uint64_t lo0 = Ml << nb;
    uint64_t hi0 = (Mh << nb) | ((Ml >> 1) >> (63 - nb));
    uint64_t ge = 0ULL - (uint64_t)((c >> 6) & 1);
    uint64_t Mh2 = (hi0 & ~ge) | (lo0 & ge);
    uint64_t Ml2 = lo0 & ~ge;
    uint64_t gp = (g & 1ULL) << ((c - 1) & 63);
    Mh2 |= gp & i_mask((c >= 65) & (c <= 127));
    Ml2 |= gp & i_mask((c >= 1) & (c <= 64));
    e -= (int64_t)c;
    uint64_t gnew = (g & 1ULL) & (i_mask(c == 0) & 1ULL);
    uint64_t inc = gnew & (st | (Ml2 & 1ULL));
    uint64_t nlo = Ml2 + inc;
    uint64_t cy = (nlo < Ml2);
    uint64_t nhi = Mh2 + cy;
    uint64_t ovf = (nhi >> 42) & 1ULL;
    uint64_t om = i_mask(ovf != 0);
    Mh2 = (nhi & ~om) | ((1ULL << 41) & om);
    Ml2 = nlo & ~om;
    e += (int64_t)ovf;

    uint64_t zm = i_mask(zero);
    I r = i_pack(e, bn, Mh2, Ml2);
    r.hi &= ~zm;
    r.lo &= ~zm;
    return r;
}
static inline I i_sub(I a, I b) { return i_add(a, i_neg(b)); }

static __attribute__((noinline)) I i_mul(I a, I b) {
    uint64_t zm = i_mask(i_iszero(a) | i_iszero(b));
    uint64_t ah = a.hi & I_MANT_MASK, bh = b.hi & I_MANT_MASK;
    __uint128_t p00 = (__uint128_t)a.lo * b.lo;
    __uint128_t p01 = (__uint128_t)a.lo * bh;
    __uint128_t p10 = (__uint128_t)ah * b.lo;
    __uint128_t p11 = (__uint128_t)ah * bh;
    __uint128_t t = (p00 >> 64) + (uint64_t)p01 + (uint64_t)p10;
    uint64_t w0 = (uint64_t)p00;
    uint64_t w1 = (uint64_t)t;
    __uint128_t u = (p01 >> 64) + (p10 >> 64) + p11 + (t >> 64);
    uint64_t w2 = (uint64_t)u;
    uint64_t w3 = (uint64_t)(u >> 64);
    uint64_t top = (w3 >> 19) & 1ULL;
    int s = 41 + (int)top;
    uint64_t rlo = (w1 >> s) | (w2 << ((64 - s) & 63));
    uint64_t rhi = ((w2 >> s) | (w3 << ((64 - s) & 63))) & I_MANT_MASK;
    uint64_t rb = (w1 >> (s - 1)) & 1ULL;
    uint64_t st = (w0 != 0) | ((w1 & ((1ULL << (s - 1)) - 1ULL)) != 0);
    uint64_t inc = rb & (st | (rlo & 1ULL));
    uint64_t nlo = rlo + inc;
    uint64_t cy = (nlo < rlo);
    uint64_t nhi = rhi + cy;
    uint64_t ovf = (nhi >> 42) & 1ULL;
    uint64_t om = i_mask(ovf != 0);
    nhi = (nhi & ~om) | ((1ULL << 41) & om);
    nlo &= ~om;
    int64_t e = (int64_t)i_expi(a) + (int64_t)i_expi(b) - (int64_t)(top ? 0 : 1) + (int64_t)ovf;
    I r = i_pack(e, i_sign(a) ^ i_sign(b), nhi, nlo);
    r.hi &= ~zm;
    r.lo &= ~zm;
    return r;
}

/* Convert double -> packed I (branchless). */
static inline I i_from_double(double x) {
    union { double d; uint64_t u; } v;
    v.d = x;
    uint64_t sign = v.u >> 63;
    uint64_t bits = v.u & 0x7fffffffffffffffULL;
    uint64_t re = bits >> 52;
    uint64_t frac = bits & 0x000fffffffffffffULL;
    int iszero = (bits == 0);
    int is_sub = (re == 0);
    uint64_t sm = i_mask(is_sub);
    int hb = 63 - __builtin_clzll(frac | 1ULL);
    int shift = 52 - hb;
    uint64_t sub_m = (frac << shift) & 0x000fffffffffffffULL;
    uint64_t top = (1ULL << 52) | ((frac & ~sm) | (sub_m & sm));
    int pn = (int)re - 1022;
    int ps = hb - 1073;
    int p = (int)(((uint64_t)(uint32_t)pn & ~sm) | ((uint64_t)(uint32_t)ps & sm));
    I r = i_pack(p, (int)sign, top >> 11, top << 53);
    uint64_t zm = i_mask(iszero);
    r.hi &= ~zm;
    r.lo &= ~zm;
    return r;
}
/* Convert packed I -> double (normal range; branchless masks). */
static inline double i_to_double(I a) {
    int z = i_iszero(a);
    int e = i_expi(a);
    uint64_t top53 = ((a.hi & I_MANT_MASK) << 11) | (a.lo >> 53);
    uint64_t low = a.lo & ((1ULL << 53) - 1ULL);
    uint64_t rb = (low >> 52) & 1ULL;
    uint64_t st = (low & ((1ULL << 52) - 1ULL)) != 0;
    uint64_t inc = rb & (st | (top53 & 1ULL));
    top53 += inc;
    int ovf = (top53 == (1ULL << 53));
    uint64_t om = i_mask(ovf);
    top53 = (top53 & ~om) | ((top53 >> 1) & om);
    e += ovf;
    int expfield = e + 1022;
    int over = (expfield >= 2047);
    int under = (expfield <= 0);
    int ee = over ? 2046 : (under ? 1 : expfield);
    uint64_t frac = top53 & ((1ULL << 52) - 1ULL);
    union { double d; uint64_t u; } v;
    v.u = ((uint64_t)i_sign(a) << 63) | ((uint64_t)ee << 52) | frac;
    uint64_t zm = i_mask(z);
    v.u &= ~zm;
    int out_inf = over & !z;
    v.u = out_inf ? (v.u | 0x7ff0000000000000ULL) : v.u;
    int out_zero = (under | z) & !over;
    uint64_t ozm = i_mask(out_zero);
    v.u &= ~ozm;
    return v.d;
}
/* Division: 106-bit double-double FMA quotient fused into the packed form. */
__attribute__((no_stack_protector))
static __attribute__((noinline)) I i_div(I a, I b) {
    uint64_t zm = i_mask(i_iszero(a) | i_iszero(b));
    uint64_t ah = a.hi & I_MANT_MASK, bh = b.hi & I_MANT_MASK;
    uint64_t a_top = (ah << 11) | (a.lo >> 53);
    uint64_t b_top = (bh << 11) | (b.lo >> 53);
    uint64_t a_tail = a.lo & ((1ULL << 53) - 1ULL);
    uint64_t b_tail = b.lo & ((1ULL << 53) - 1ULL);
    double x0 = (double)(int64_t)a_top * 0x1p-52;
    double x1 = (double)(int64_t)a_tail * 0x1p-105;
    double y0 = (double)(int64_t)b_top * 0x1p-52;
    double y1 = (double)(int64_t)b_tail * 0x1p-105;
    double q0 = x0 / y0;
    double r = __builtin_fma(-q0, y0, x0);
    r = __builtin_fma(-q0, y1, r);
    r += x1;
    double q1 = r / y0;
    union { double d; uint64_t u; } v0, v1;
    v0.d = q0; v1.d = q1;
    uint64_t u0 = v0.u, u1 = v1.u;
    int e0 = (int)((u0 >> 52) & 0x7ffULL);
    int e1 = (int)((u1 >> 52) & 0x7ffULL);
    uint64_t m0 = (1ULL << 52) | (u0 & 0x000fffffffffffffULL);
    uint64_t m1 = (1ULL << 52) | (u1 & 0x000fffffffffffffULL);
    uint64_t q1z = i_mask(((u1 >> 52) & 0x7ffULL) == 0);
    m1 &= ~q1z;
    int d = e0 - e1;
    uint64_t dneg = i_mask(d < 0);
    d = (int)(((uint64_t)(uint32_t)d & ~dneg) | 0ULL);
    d &= 127;
    uint64_t ch, cl;
    i_shr_words(m1 >> 11, m1 << 53, d, &ch, &cl);
    uint64_t dm = i_mask(d >= 106);
    ch &= ~dm; cl &= ~dm;
    int q1neg = (int)(u1 >> 63);
    uint64_t negm = i_mask(q1neg);
    uint64_t q_hi = m0 >> 11, q_lo = m0 << 53;
    uint64_t pai = ch & ~negm, pal = cl & ~negm;
    uint64_t add_hi = q_hi + pai;
    uint64_t add_lo = q_lo + pal;
    uint64_t acy = add_lo < q_lo;
    add_hi += acy;
    uint64_t ovf = (add_hi >> 42) & 1ULL;
    uint64_t add_hi_s = add_hi >> 1;
    uint64_t add_lo_s = (add_lo >> 1) | ((add_hi & 1ULL) << 63);
    uint64_t sub_lo = q_lo - cl;
    uint64_t sby = q_lo < cl;
    uint64_t sub_hi = q_hi - ch - sby;
    uint64_t mhi2 = (add_hi & ~negm) | (sub_hi & negm);
    uint64_t mlo2 = (add_lo & ~negm) | (sub_lo & negm);
    uint64_t omv = i_mask((ovf != 0) & (negm == 0));
    uint64_t mhi3 = (mhi2 & ~omv) | (add_hi_s & omv);
    uint64_t mlo3 = (mlo2 & ~omv) | (add_lo_s & omv);
    uint64_t mhi = mhi3 & I_MANT_MASK;
    uint64_t mlo = mlo3;
    int64_t ebase = (int64_t)i_expi(a) - (int64_t)i_expi(b);
    int64_t e = ebase + (int64_t)e0 - 1022 + (int64_t)(ovf & (1ULL - (uint64_t)(negm != 0)));
    int c = i_clz128(mhi, mlo) - 22;
    uint64_t shh, shl;
    i_shl_words(mhi, mlo, c & 127, &shh, &shl);
    e -= (int64_t)c;
    I r2 = i_pack(e, i_sign(a) ^ i_sign(b), shh, shl);
    r2.hi &= ~zm;
    r2.lo &= ~zm;
    return r2;
}

static inline I i_abs(I a) {
    a.hi &= ~I_SIGN;
    return a;
}
static inline I i_setexp(I x, int64_t e) {
    uint64_t ef = (((uint64_t)(e + I_BIAS)) & I_EXP_MASK) << 42;
    I r;
    r.hi = (x.hi & ~(I_EXP_MASK << 42)) | ef;
    r.lo = x.lo;
    return r;
}
static inline I i_ldexp(I x, long long k) {
    int64_t e = (int64_t)i_expi(x) + (int64_t)k;
    uint64_t z = i_mask(i_iszero(x) | (e < (int64_t)I_EMIN));
    uint64_t mh = i_mask(e > (int64_t)I_EMAX);
    int64_t ec = (int64_t)(((uint64_t)e & ~mh) | ((uint64_t)(int64_t)I_EMAX & mh));
    I r = i_setexp(x, ec);
    r.hi &= ~z;
    r.lo &= ~z;
    return r;
}
static inline int i_cmp(I a, I b) {
    uint64_t ka = a.hi & 0x3fffffffffffffffULL;
    uint64_t kb = b.hi & 0x3fffffffffffffffULL;
    int sa = i_sign(a), sb = i_sign(b);
    uint64_t same = i_mask(sa == sb);
    uint64_t sam = i_mask(sa);
    uint64_t ml = i_mask(ka < kb);
    uint64_t mg = i_mask(ka > kb);
    uint64_t less_same = (ml & ~sam) | (mg & sam);
    uint64_t gt_same = (mg & ~sam) | (ml & sam);
    uint64_t less = (less_same & same) | (i_mask(sa) & ~same);
    uint64_t gt = (gt_same & same) | (i_mask(sb) & ~same);
    return (int)(gt & 1ULL) - (int)(less & 1ULL);
}
static inline double i_seed(int e, double f) {
    union { double d; uint64_t u; } v, w;
    w.d = f * 4503599627370496.0 + 4503599627370496.0;
    v.u = ((uint64_t)(1023 + e) << 52) | (w.u & 0x000fffffffffffffULL);
    return v.d;
}
typedef struct { double h, l; } IDD;
static inline double i_b2d(uint64_t u) { union { double d; uint64_t u; } v; v.u = u; return v.d; }
static inline uint64_t i_d2b(double d) { union { double d; uint64_t u; } v; v.d = d; return v.u; }
static inline void i_two_sum(double a, double b, double *s, double *e) {
    double x = a + b;
    double bv = x - a;
    *e = (a - (x - bv)) + (b - bv);
    *s = x;
}
static inline IDD i_to_dd(I a) {
    uint64_t mh = a.hi & I_MANT_MASK;
    uint64_t top = (mh << 11) | (a.lo >> 53);
    uint64_t bot = a.lo & ((1ULL << 53) - 1ULL);
    int e = i_expi(a);
    uint64_t sg = (a.hi & I_SIGN) << 1;
    uint64_t hb = ((uint64_t)(e - 1 + 1023) << 52) | (top & ((1ULL << 52) - 1ULL));
    int lb = 63 - __builtin_clzll(bot | 1ULL);
    uint64_t fl = (bot << (52 - lb)) & ((1ULL << 52) - 1ULL);
    uint64_t lbits = ((uint64_t)(e - 106 + lb + 1023) << 52) | fl;
    uint64_t bm = i_mask(bot != 0);
    uint64_t zm = i_mask(i_iszero(a));
    IDD r;
    r.h = i_b2d((hb | sg) & ~zm);
    r.l = i_b2d(((lbits | sg) & bm) & ~zm);
    return r;
}
static inline I i_from_dd(double hi, double lo) {
    uint64_t hb = i_d2b(hi), lb = i_d2b(lo);
    uint64_t zm = i_mask(((hb | lb) & 0x7fffffffffffffffULL) == 0);
    double s, e;
    i_two_sum(hi, lo, &s, &e);
    uint64_t sb = i_d2b(s), eb = i_d2b(e);
    uint64_t negb = sb & 0x8000000000000000ULL;
    sb ^= negb; eb ^= negb;
    s = i_b2d(sb); e = i_b2d(eb);
    uint64_t re = (sb >> 52) & 0x7ffULL;
    uint64_t frac = sb & ((1ULL << 52) - 1ULL);
    uint64_t ms = (1ULL << 52) | frac;
    int E = (int)re - 1023;
    int k = 105 - E;
    uint64_t eabs = i_d2b(e);
    uint64_t esign = eabs & 0x8000000000000000ULL;
    uint64_t ebits = eabs & 0x7fffffffffffffffULL;
    uint64_t ezm = i_mask(ebits == 0);
    int ee = (int)((ebits >> 52) & 0x7ffULL);
    int ne = ee + k;
    uint64_t scb = ((uint64_t)(ne & 0x7ff) << 52) | (ebits & ((1ULL << 52) - 1ULL));
    double ua = i_b2d(scb & ~ezm);
    double qd = ua + 4503599627370496.0;
    uint64_t qbits = i_d2b(qd) & ((1ULL << 52) - 1ULL);
    uint64_t qcarry = i_mask(ua >= 4503599627370496.0) & (1ULL << 52);
    uint64_t qabs = (qbits | qcarry) & ~ezm;
    uint64_t qm = i_mask(esign != 0);
    int64_t q = (int64_t)((qabs ^ qm) + (qm & 1ULL));
    __int128_t M = ((__int128_t)ms << 53) + (__int128_t)q;
    __uint128_t Mu = (__uint128_t)M;
    uint64_t ovf = (uint64_t)((Mu >> 106) & 1ULL);
    __uint128_t omask = (__uint128_t)i_mask(ovf != 0);
    __uint128_t Mn = (Mu & ~omask) | ((Mu >> 1) & omask);
    int eI = E + 1 + (int)ovf;
    I r = i_pack(eI, negb != 0, (uint64_t)(Mn >> 64), (uint64_t)Mn);
    r.hi &= ~zm;
    r.lo &= ~zm;
    return r;
}
static inline IDD i_dd_mul(IDD a, IDD b) {
    double p1 = a.h * b.h;
    double p2 = __builtin_fma(a.h, b.h, -p1);
    p2 += a.h * b.l + a.l * b.h;
    IDD r;
    i_two_sum(p1, p2, &r.h, &r.l);
    return r;
}
static inline IDD i_dd_add(IDD a, IDD b) {
    double s, e;
    i_two_sum(a.h, b.h, &s, &e);
    e += a.l + b.l;
    IDD r;
    i_two_sum(s, e, &r.h, &r.l);
    return r;
}
static inline IDD i_dd_sub(IDD a, IDD b) {
    IDD nb = {-b.h, -b.l};
    return i_dd_add(a, nb);
}
static inline IDD i_dd_fma(IDD a, IDD b, IDD c) {
    double p1 = a.h * b.h;
    double p2 = __builtin_fma(a.h, b.h, -p1);
    p2 += a.h * b.l + a.l * b.h;
    double ps, pe, s, e, r1, r2;
    i_two_sum(p1, p2, &ps, &pe);
    i_two_sum(ps, c.h, &s, &e);
    double t = pe + c.l + e;
    i_two_sum(s, t, &r1, &r2);
    IDD r = {r1, r2};
    return r;
}
/* Fused multiply-add through a 106-bit double-double intermediate. */
static __attribute__((noinline)) I i_fma(I a, I b, I c) {
    IDD r = i_dd_fma(i_to_dd(a), i_to_dd(b), i_to_dd(c));
    return i_from_dd(r.h, r.l);
}
static inline I i_recip(I a) {
    return i_div(i_from_double(1.0), a);
}
'''


@dataclass
class IntRep:
    hi: int
    lo: int
    MANT_MASK = (1 << 42) - 1
    BIAS = 524288

    @property
    def sign(self) -> int:
        return (self.hi >> 62) & 1

    @property
    def e(self) -> int:
        return ((self.hi >> 42) & 0xfffff) - self.BIAS

    @property
    def mantissa(self) -> int:
        return ((self.hi & self.MANT_MASK) << 64) | self.lo

    @property
    def value(self) -> Fraction:
        m = self.mantissa
        if m == 0:
            return Fraction(0)
        v = Fraction(m, 1 << 106) * (Fraction(2) ** self.e)
        return -v if self.sign else v

    @staticmethod
    def from_fraction(x: Fraction) -> "IntRep":
        x = Fraction(x)
        if x == 0:
            return IntRep(0, 0)
        neg = 1 if x < 0 else 0
        x = abs(x)
        e = x.numerator.bit_length() - x.denominator.bit_length() + 1
        m = x * Fraction(1 << 106) / (Fraction(2) ** e)
        while m >= (1 << 106):
            m /= 2
            e += 1
        while m < (1 << 105):
            m *= 2
            e -= 1
        q = m.numerator // m.denominator
        rem = m - q
        if rem > Fraction(1, 2) or (rem == Fraction(1, 2) and (q & 1)):
            q += 1
        if q == (1 << 106):
            q >>= 1
            e += 1
        field = e + IntRep.BIAS
        if not (0 <= field < (1 << 20)):
            raise OverflowError("exponent outside packed 20-bit range")
        hi = (1 << 63) | (neg << 62) | (field << 42) | (q >> 64)
        return IntRep(hi, q & ((1 << 64) - 1))

    @staticmethod
    def from_double(x: float) -> "IntRep":
        return IntRep.from_fraction(Fraction(x))

    def to_double(self) -> float:
        if self.mantissa == 0:
            return 0.0
        v = math.ldexp(self.mantissa / float(1 << 106), self.e)
        return -v if self.sign else v

    def _binop(self, other: "IntRep", op: str) -> "IntRep":
        a, b = self.value, other.value
        if op == "add":
            r = a + b
        elif op == "sub":
            r = a - b
        elif op == "mul":
            r = a * b
        elif op == "div":
            r = Fraction(0) if b == 0 else a / b
        else:
            raise ValueError(op)
        return IntRep.from_fraction(r)

    def __add__(self, other: "IntRep") -> "IntRep":
        return self._binop(other, "add")

    def __sub__(self, other: "IntRep") -> "IntRep":
        return self._binop(other, "sub")

    def __mul__(self, other: "IntRep") -> "IntRep":
        return self._binop(other, "mul")

    def __truediv__(self, other: "IntRep") -> "IntRep":
        return self._binop(other, "div")
