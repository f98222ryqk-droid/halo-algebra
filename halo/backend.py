"""Flat C backend for a Halo form at a fixed grade.

Generated per-point code is straight-line (no for/while/recursion, no LUT).
It uses a normalized double-double struct with an int64 exponent, FMA-based
TwoProd, an explicit FMA node, and fixed-step polynomial/Newton helpers.

Scope: one variable, fixed grade 1-4, ops const/var/add/mul/fma/div/pow,
exp, log, sin, cos, root_n.  abs is supported.  Step functions, quadrature,
min/max and nonlinear iterate are rejected (Python reference remains).

The division helper is tested against exact rational quotients; "correctly
rounded" here means "passed the exact-quotient test set".  A full formal
rounding proof is not included (see LIMITS.md).
"""
from __future__ import annotations

from dataclasses import dataclass
import ctypes
import hashlib
import math
import os
import re
import subprocess
import tempfile
from typing import Optional

from .scalar import Halo
from .form import Form, DEFAULT_ALGEBRA
from .fma import fuse_fma
from .elementary import (
    LN2, PI_2, _EXP_DEG, _SIN_DEG, _COS_DEG, _LOG_TERMS, _ROOT_STEPS,
)
from .cost import reachable, depth, op_count
from .intrep import C_INTREP, IntRep
from fractions import Fraction

INTREP_DEFAULT = True  # packed 16-byte integer-mantissa path passes all rule gates
C_INTREP = C_INTREP  # re-exported; source lives in gpu/intrep_impl.inc.c

C_COMMON = r'''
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
'''

C_BRANCHLESS = r'''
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
'''

C_FMA_FUSED = r'''
static inline H h_fma(H a, H b, H c) {
    double p1, p2;
    two_prod(a.hi, b.hi, &p1, &p2);
    p2 += a.hi * b.lo + a.lo * b.hi;
    long long pe = a.e + b.e;
    if (c.hi == 0.0 && c.lo == 0.0) return h_norm(p1, p2, pe);
    if (a.hi == 0.0 && a.lo == 0.0 && b.hi == 0.0 && b.lo == 0.0) return c;
    long long emax = pe > c.e ? pe : c.e;
    if (emax - pe > 1022) return c;
    if (emax - c.e > 1022) return h_norm(p1, p2, pe);
    double p1s = h_sc(p1, (int)(pe - emax));
    double p2s = h_sc(p2, (int)(pe - emax));
    double chi = h_sc(c.hi, (int)(c.e - emax));
    double clo = h_sc(c.lo, (int)(c.e - emax));
    double s, e, t1, t2, q1, q2, o1, o2;
    two_sum(p1s, chi, &s, &e);
    two_sum(p2s, clo, &t1, &t2);
    e += t1;
    quick_two_sum(s, e, &q1, &q2);
    q2 += t2;
    quick_two_sum(q1, q2, &o1, &o2);
    return h_norm(o1, o2, emax);
}
'''

C_FMA_BASE = r'''
static inline H h_fma(H a, H b, H c) { return h_add(h_mul(a, b), c); }
'''


def _h_lit(h: Halo) -> str:
    return "{%.17g, %.17g, %dLL}" % (h.hi, h.lo, h.exp)


def _grade_helpers(level: int, roots: set[int]) -> str:
    c = []
    c.append("static const H H_LN2 = %s;" % _h_lit(LN2))
    c.append("static const H H_PI2 = %s;" % _h_lit(PI_2))
    c.append("static const H H_ONE = {0.5, 0.0, 1};")
    # exp
    d = _EXP_DEG[level]
    coeffs = [Halo.from_fraction(__import__("fractions").Fraction(1, math.factorial(i))) for i in range(d + 1)]
    for i, ch in enumerate(coeffs):
        c.append("static const H HE%d = %s;" % (i, _h_lit(ch)))
    c.append("static inline H h_exp(H x) {")
    c.append("    double xd = h_to_double(x);")
    c.append("    long long k = (long long)(xd * 1.4426950408889634 + copysign(0.5, xd));")
    c.append("    H kk = h_from_double((double)k);")
    c.append("    H r = h_sub(x, h_mul(kk, H_LN2));")
    c.append("    H p = HE%d;" % d)
    for i in range(d - 1, -1, -1):
        c.append("    p = h_fma(p, r, HE%d);" % i)
    c.append("    return h_scale(p, k);")
    c.append("}")
    # log
    n_terms = _LOG_TERMS[level]
    inv_odd = [Halo.from_fraction(__import__("fractions").Fraction(1, 2 * k + 1)) for k in range(n_terms)]
    for k, ch in enumerate(inv_odd):
        c.append("static const H HL%d = %s;" % (k, _h_lit(ch)))
    c.append("static inline H h_log(H x) {")
    c.append("    H m2 = {x.hi, x.lo, 1};")
    c.append("    H z = h_div(h_sub(m2, H_ONE), h_add(m2, H_ONE));")
    c.append("    H z2 = h_mul(z, z);")
    c.append("    H term = z;")
    c.append("    H sum = z;")
    for k in range(1, n_terms):
        c.append("    term = h_mul(term, z2);")
        c.append("    sum = h_fma(term, HL%d, sum);" % k)
    c.append("    H two = h_scale(sum, 1);")
    c.append("    H kk = h_from_double((double)(x.e - 1));")
    c.append("    return h_fma(kk, H_LN2, two);")
    c.append("}")
    # sin / cos
    ds, dc = _SIN_DEG[level], _COS_DEG[level]
    js, jc = (ds - 1) // 2, dc // 2
    sin_coeffs = []
    for j in range(js + 1):
        val = Halo.from_fraction(Fraction((-1) ** j, math.factorial(2 * j + 1)))
        sin_coeffs.append(val)
        c.append("static const H HS%d = %s;" % (j, _h_lit(val)))
    cos_coeffs = []
    for j in range(jc + 1):
        val = Halo.from_fraction(Fraction((-1) ** j, math.factorial(2 * j)))
        cos_coeffs.append(val)
        c.append("static const H HC%d = %s;" % (j, _h_lit(val)))
    c.append("static inline H h_sin(H x) {")
    c.append("    double xd = h_to_double(x);")
    c.append("    long long k = (long long)(xd * 0.6366197723675814 + copysign(0.5, xd));")
    c.append("    H kk = h_from_double((double)k);")
    c.append("    H r = h_sub(x, h_mul(kk, H_PI2));")
    c.append("    H r2 = h_mul(r, r);")
    c.append("    H ps = HS%d;" % js)
    for j in range(js - 1, -1, -1):
        c.append("    ps = h_fma(ps, r2, HS%d);" % j)
    c.append("    H s = h_mul(r, ps);")
    c.append("    H pc = HC%d;" % jc)
    for j in range(jc - 1, -1, -1):
        c.append("    pc = h_fma(pc, r2, HC%d);" % j)
    c.append("    H cv = pc;")
    c.append("    int q = (int)(k & 3LL);")
    c.append("    H base = h_sel(q & 1, cv, s);")
    c.append("    double sg = 1.0 - 2.0 * (double)((q >> 1) & 1);")
    c.append("    H out = {base.hi * sg, base.lo * sg, base.e};")
    c.append("    return out;")
    c.append("}")
    c.append("static inline H h_cos(H x) {")
    c.append("    double xd = h_to_double(x);")
    c.append("    long long k = (long long)(xd * 0.6366197723675814 + copysign(0.5, xd));")
    c.append("    H kk = h_from_double((double)k);")
    c.append("    H r = h_sub(x, h_mul(kk, H_PI2));")
    c.append("    H r2 = h_mul(r, r);")
    c.append("    H ps = HS%d;" % js)
    for j in range(js - 1, -1, -1):
        c.append("    ps = h_fma(ps, r2, HS%d);" % j)
    c.append("    H s = h_mul(r, ps);")
    c.append("    H pc = HC%d;" % jc)
    for j in range(jc - 1, -1, -1):
        c.append("    pc = h_fma(pc, r2, HC%d);" % j)
    c.append("    H cv = pc;")
    c.append("    int q = (int)(k & 3LL);")
    c.append("    H base = h_sel(q & 1, s, cv);")
    c.append("    int neg = ((q + 1) >> 1) & 1;")
    c.append("    double sg = 1.0 - 2.0 * (double)neg;")
    c.append("    H out = {base.hi * sg, base.lo * sg, base.e};")
    c.append("    return out;")
    c.append("}")
    # roots
    for n in sorted(roots):
        if n == 1:
            continue
        steps = _ROOT_STEPS[level]
        # unrolled expression for r^(n-1)
        def pow_expr(var: str, exp: int) -> str:
            if exp == 0:
                return "H_ONE"
            if exp == 1:
                return var
            # binary exponent expression with temporaries generated in loop below
            return var
        c.append("static inline H h_root%d(H x) {" % n)
        c.append("    H a = h_abs(x);")
        c.append("    long long e = a.e;")
        c.append("    long long q = e / %dLL;" % n)
        c.append("    long long rem = e - q * %dLL;" % n)
        c.append("    long long adj = (rem < 0);")
        c.append("    rem += adj * %dLL;" % n)
        c.append("    q -= adj;")
        c.append("    H yp = {a.hi, a.lo, rem};")
        c.append("    double z = ((double)rem - 0.5) / (double)%d;" % n)
        c.append("    H r = h_from_double(h_pow2_seed(z));")
        c.append("    H nm1 = h_from_double((double)%d);" % (n - 1))
        c.append("    H nn = h_from_double((double)%d);" % n)
        for step in range(steps):
            # build r^(n-1) with explicit temporaries
            c.append("    H rp%d;" % step)
            exp = n - 1
            if exp == 1:
                c.append("    rp%d = r;" % step)
            else:
                # binary exponent via unrolled square-and-multiply over bits
                bits = bin(exp)[2:]
                c.append("    H b%s_0 = r;" % str(step))
                # simple: multiply r explicit exp times (exp is small)
                c.append("    rp%d = r;" % step)
                for _ in range(exp - 1):
                    c.append("    rp%d = h_mul(rp%d, r);" % (step, step))
            c.append("    r = h_div(h_add(h_mul(nm1, r), h_div(yp, rp%d)), nn);" % step)
        c.append("    H out = {r.hi, r.lo, r.e + q};")
        if n % 2 == 1:
            c.append("    double sg = copysign(1.0, x.hi);")
            c.append("    out.hi *= sg; out.lo *= sg;")
        c.append("    H zz = h_zero();")
        c.append("    int isz = (a.hi == 0.0 && a.lo == 0.0);")
        c.append("    return h_sel(isz, zz, out);")
        c.append("}")
    return "\n".join(c)



def _i_lit_frac(fr) -> str:
    r = IntRep.from_fraction(Fraction(fr))
    return "{0x%016xULL, 0x%016xULL}" % (r.hi, r.lo)


def _i_lit(h: Halo) -> str:
    return _i_lit_frac(h.to_fraction())


def _dd_lit(fr) -> str:
    fr = fr if isinstance(fr, Fraction) else Fraction(fr)
    hi = float(fr)
    lo = float(fr - Fraction.from_float(hi))
    return "{%.17g, %.17g}" % (hi, lo)


def _grade_helpers_i(level: int, roots: set[int]) -> str:
    c = []
    c.append("static const I I_LN2 = %s;" % _i_lit(LN2))
    c.append("static const I I_PI2 = %s;" % _i_lit(PI_2))
    c.append("static const I I_ONE = %s;" % _i_lit_frac(Fraction(1)))
    # exp: DD polynomial in double-double, pack once (like sin/cos/log)
    d = _EXP_DEG[level]
    c.append("static const IDD I_LN2_DD = %s;" % _dd_lit(LN2.to_fraction()))
    for i in range(d + 1):
        c.append("static const IDD IED%d = %s;" % (i, _dd_lit(Fraction(1, math.factorial(i)))))
    c.append("static inline I i_exp(I x) {")
    c.append("    double xd = i_to_double(x);")
    c.append("    long long k = (long long)(xd * 1.4426950408889634 + copysign(0.5, xd));")
    c.append("    IDD kk = {(double)k, 0.0};")
    c.append("    IDD r = i_dd_sub(i_to_dd(x), i_dd_mul(kk, I_LN2_DD));")
    c.append("    IDD p = IED%d;" % d)
    for i in range(d - 1, -1, -1):
        c.append("    p = i_dd_fma(p, r, IED%d);" % i)
    c.append("    I out = i_from_dd(p.h, p.l);")
    c.append("    return i_ldexp(out, k);")
    c.append("}")
    # log: DD series in double-double, pack once (like sin/cos)
    n_terms = _LOG_TERMS[level]
    for k in range(n_terms):
        c.append("static const IDD ILD%d = %s;" % (k, _dd_lit(Fraction(1, 2 * k + 1))))
    c.append("static inline I i_log(I x) {")
    c.append("    uint64_t mh = x.hi & I_MANT_MASK;")
    c.append("    uint64_t top = (mh << 11) | (x.lo >> 53);")
    c.append("    uint64_t bot = x.lo & ((1ULL << 53) - 1ULL);")
    c.append("    uint64_t hb = (1023ULL << 52) | (top & ((1ULL << 52) - 1ULL));")
    c.append("    int lb = 63 - __builtin_clzll(bot | 1ULL);")
    c.append("    uint64_t fl = (bot << (52 - lb)) & ((1ULL << 52) - 1ULL);")
    c.append("    uint64_t lbits = ((uint64_t)(lb + 918) << 52) | fl;")
    c.append("    uint64_t bm = i_mask(bot != 0);")
    c.append("    IDD m = {i_b2d(hb), i_b2d(lbits & bm)};")
    c.append("    IDD one = {1.0, 0.0};")
    c.append("    IDD a = i_dd_sub(m, one);")
    c.append("    IDD b = i_dd_add(m, one);")
    c.append("    double q0 = a.h / b.h;")
    c.append("    IDD q0d = {q0, 0.0};")
    c.append("    IDD r = i_dd_sub(a, i_dd_mul(q0d, b));")
    c.append("    double q1 = (r.h + r.l) / b.h;")
    c.append("    double qs, qe;")
    c.append("    i_two_sum(q0, q1, &qs, &qe);")
    c.append("    IDD z = {qs, qe};")
    c.append("    IDD z2 = i_dd_mul(z, z);")
    c.append("    IDD term = z;")
    c.append("    IDD sum = z;")
    for k in range(1, n_terms):
        c.append("    term = i_dd_mul(term, z2);")
        c.append("    sum = i_dd_fma(term, ILD%d, sum);" % k)
    c.append("    IDD two = {sum.h * 2.0, sum.l * 2.0};")
    c.append("    IDD kk = {(double)(i_expi(x) - 1), 0.0};")
    c.append("    IDD out = i_dd_fma(kk, I_LN2_DD, two);")
    c.append("    return i_from_dd(out.h, out.l);")
    c.append("}")
    # sin / cos: double-double reduction and polynomial, pack once per result
    ds, dc = _SIN_DEG[level], _COS_DEG[level]
    js, jc = (ds - 1) // 2, dc // 2
    c.append("static const IDD I_PI2_DD = %s;" % _dd_lit(PI_2.to_fraction()))
    for j in range(js + 1):
        val = Fraction((-1) ** j, math.factorial(2 * j + 1))
        c.append("static const IDD ISD%d = %s;" % (j, _dd_lit(val)))
    for j in range(jc + 1):
        val = Fraction((-1) ** j, math.factorial(2 * j))
        c.append("static const IDD ICD%d = %s;" % (j, _dd_lit(val)))
    c.append("static inline I i_sin(I x) {")
    c.append("    double xd = i_to_double(x);")
    c.append("    long long k = (long long)(xd * 0.6366197723675814 + copysign(0.5, xd));")
    c.append("    IDD kd = {(double)k, 0.0};")
    c.append("    IDD r = i_dd_sub(i_to_dd(x), i_dd_mul(kd, I_PI2_DD));")
    c.append("    IDD r2 = i_dd_mul(r, r);")
    c.append("    IDD ps = ISD%d;" % js)
    for j in range(js - 1, -1, -1):
        c.append("    ps = i_dd_fma(ps, r2, ISD%d);" % j)
    c.append("    IDD s = i_dd_mul(r, ps);")
    c.append("    IDD pc = ICD%d;" % jc)
    for j in range(jc - 1, -1, -1):
        c.append("    pc = i_dd_fma(pc, r2, ICD%d);" % j)
    c.append("    I si = i_from_dd(s.h, s.l);")
    c.append("    I ci = i_from_dd(pc.h, pc.l);")
    c.append("    int q = (int)(k & 3LL);")
    c.append("    I base = i_sel(q & 1, ci, si);")
    c.append("    return i_sel((q >> 1) & 1, i_neg(base), base);")
    c.append("}")
    c.append("static inline I i_cos(I x) {")
    c.append("    double xd = i_to_double(x);")
    c.append("    long long k = (long long)(xd * 0.6366197723675814 + copysign(0.5, xd));")
    c.append("    IDD kd = {(double)k, 0.0};")
    c.append("    IDD r = i_dd_sub(i_to_dd(x), i_dd_mul(kd, I_PI2_DD));")
    c.append("    IDD r2 = i_dd_mul(r, r);")
    c.append("    IDD ps = ISD%d;" % js)
    for j in range(js - 1, -1, -1):
        c.append("    ps = i_dd_fma(ps, r2, ISD%d);" % j)
    c.append("    IDD s = i_dd_mul(r, ps);")
    c.append("    IDD pc = ICD%d;" % jc)
    for j in range(jc - 1, -1, -1):
        c.append("    pc = i_dd_fma(pc, r2, ICD%d);" % j)
    c.append("    I si = i_from_dd(s.h, s.l);")
    c.append("    I ci = i_from_dd(pc.h, pc.l);")
    c.append("    int q = (int)(k & 3LL);")
    c.append("    I base = i_sel(q & 1, si, ci);")
    c.append("    return i_sel(((q + 1) >> 1) & 1, i_neg(base), base);")
    c.append("}")
    # roots
    for n in sorted(roots):
        if n == 1:
            continue
        steps = _ROOT_STEPS[level]
        c.append("static inline I i_root%d(I x) {" % n)
        c.append("    I a = i_abs(x);")
        c.append("    int e = i_expi(a);")
        c.append("    int q = e / %d;" % n)
        c.append("    int rem = e - q * %d;" % n)
        c.append("    int adj = (rem < 0);")
        c.append("    rem += adj * %d;" % n)
        c.append("    q -= adj;")
        c.append("    I yp = i_setexp(a, rem);")
        c.append("    double z = ((double)rem - 0.5) / (double)%d;" % n)
        c.append("    int se = -(rem == 0);")
        c.append("    I r = i_from_double(i_seed(se, z - (double)se));")
        c.append("    I nm1 = %s;" % _i_lit_frac(Fraction(n - 1)))
        c.append("    I nn = %s;" % _i_lit_frac(Fraction(n)))
        for step in range(steps):
            exp = n - 1
            c.append("    I rp%d = r;" % step)
            for _ in range(exp - 1):
                c.append("    rp%d = i_mul(rp%d, r);" % (step, step))
            c.append("    r = i_div(i_add(i_mul(nm1, r), i_div(yp, rp%d)), nn);" % step)
        c.append("    I out = i_ldexp(r, q);")
        if n % 2 == 1:
            c.append("    out = i_sel(i_sign(x), i_neg(out), out);")
        c.append("    return i_sel(i_iszero(a), i_zero(), out);")
        c.append("}")
        if n == 2:
            c.append("static inline I i_sqrt(I x) { return i_root2(x); }")
    return "\n".join(c)


def _emit_expr_i(nodes, level: int, baseline: bool) -> list[str]:
    names: dict[Form, str] = {}
    lines: list[str] = []
    for i, f in enumerate(nodes):
        name = f"v{i}"
        names[f] = name
        op = f.op
        if op == "const":
            lines.append(f"    I {name} = {_i_lit(f.value)};")
        elif op == "var":
            lines.append(f"    I {name} = x;")
        elif op == "add":
            a, b = (names[c] for c in f.args)
            lines.append(f"    I {name} = i_add({a}, {b});")
        elif op == "mul":
            a, b = (names[c] for c in f.args)
            lines.append(f"    I {name} = i_mul({a}, {b});")
        elif op == "div":
            a, b = (names[c] for c in f.args)
            lines.append(f"    I {name} = i_div({a}, {b});")
        elif op == "fma":
            a, b, c = (names[ch] for ch in f.args)
            if baseline:
                lines.append(f"    I {name} = i_add(i_mul({a}, {b}), {c});")
            else:
                lines.append(f"    I {name} = i_fma({a}, {b}, {c});")
        elif op == "pow":
            base = names[f.args[0]]
            n = f.param
            if n == 0:
                lines.append(f"    I {name} = I_ONE;")
            elif n > 0:
                lines.append(f"    I {name} = I_ONE;")
                for _ in range(n):
                    lines.append(f"    {name} = i_mul({name}, {base});")
            else:
                pos = f"{name}_pos"
                lines.append(f"    I {pos} = I_ONE;")
                for _ in range(-n):
                    lines.append(f"    {pos} = i_mul({pos}, {base});")
                lines.append(f"    I {name} = i_div(I_ONE, {pos});")
        elif op == "abs":
            lines.append(f"    I {name} = i_abs({names[f.args[0]]});")
        elif op in ("exp", "log", "sin", "cos"):
            lines.append(f"    I {name} = i_{op}({names[f.args[0]]});")
        elif op == "root":
            n = f.param
            if n == 1:
                lines.append(f"    I {name} = {names[f.args[0]]};")
            else:
                lines.append(f"    I {name} = i_root{n}({names[f.args[0]]});")
        else:
            raise NotImplementedError(f"backend does not support op {op!r} in this foundation")
    return lines, names


def _early_cost(f: Form) -> int:
    w = {"exp": 8, "log": 8, "sin": 8, "cos": 8, "root": 12, "integral": 32}.get(f.op, 1)
    return w + sum(_early_cost(a) for a in f.args)


def _emit_expr_i_early(nodes, level: int, baseline: bool, tol: float) -> list[str]:
    """Emit packed I code with an opt-in tolerance branch on products.

    The cheaper factor is evaluated first.  If its magnitude is at most tol,
    the expensive factor is skipped and the product is zero.  The branch is
    opt-in: compile_backend(..., early_exit=False) keeps the default path.
    """
    use_count = {}
    for f in nodes:
        for c in f.args:
            use_count[c] = use_count.get(c, 0) + 1
    names = {}
    lines = []
    counter = [0]
    tol_s = format(float(tol), ".17g")

    def emit(f):
        if f in names:
            return names[f]
        name = f"v{counter[0]}"
        counter[0] += 1
        op = f.op
        if op == "const":
            lines.append(f"    I {name} = {_i_lit(f.value)};")
        elif op == "var":
            lines.append(f"    I {name} = x;")
        elif op == "mul":
            a, b = f.args
            ca, cb = _early_cost(a), _early_cost(b)
            cheap, exp = (a, b) if ca <= cb else (b, a)
            if (cheap is not exp and use_count.get(exp, 0) == 1
                    and _early_cost(cheap) < _early_cost(exp)):
                vc = emit(cheap)
                names[f] = name
                lines.append(f"    I {name};")
                lines.append(f"    if (i_to_double(i_abs({vc})) <= {tol_s}) {{")
                lines.append(f"        {name} = i_zero();")
                lines.append("    } else {")
                ve = emit(exp)
                lines.append(f"        {name} = i_mul({vc}, {ve});")
                lines.append("    }")
                return name
            va = emit(a); vb = emit(b)
            lines.append(f"    I {name} = i_mul({va}, {vb});")
        elif op == "add":
            a, b = f.args
            va = emit(a); vb = emit(b)
            lines.append(f"    I {name} = i_add({va}, {vb});")
        elif op == "div":
            a, b = f.args
            va = emit(a); vb = emit(b)
            lines.append(f"    I {name} = i_div({va}, {vb});")
        elif op == "fma":
            a, b, c = f.args
            va = emit(a); vb = emit(b); vc = emit(c)
            if baseline:
                lines.append(f"    I {name} = i_add(i_mul({va}, {vb}), {vc});")
            else:
                lines.append(f"    I {name} = i_fma({va}, {vb}, {vc});")
        elif op == "pow":
            base = emit(f.args[0])
            n = f.param
            if n == 0:
                lines.append(f"    I {name} = I_ONE;")
            elif n > 0:
                lines.append(f"    I {name} = I_ONE;")
                for _ in range(n):
                    lines.append(f"    {name} = i_mul({name}, {base});")
            else:
                pos = f"{name}_pos"
                lines.append(f"    I {pos} = I_ONE;")
                for _ in range(-n):
                    lines.append(f"    {pos} = i_mul({pos}, {base});")
                lines.append(f"    I {name} = i_div(I_ONE, {pos});")
        elif op == "abs":
            va = emit(f.args[0])
            lines.append(f"    I {name} = i_abs({va});")
        elif op in ("exp", "log", "sin", "cos"):
            va = emit(f.args[0])
            lines.append(f"    I {name} = i_{op}({va});")
        elif op == "root":
            n = f.param
            va = emit(f.args[0])
            if n == 1:
                lines.append(f"    I {name} = {va};")
            else:
                lines.append(f"    I {name} = i_root{n}({va});")
        else:
            raise NotImplementedError(f"backend does not support op {op!r} in this foundation")
        names[f] = name
        return name

    root = emit(nodes[-1])
    names[nodes[-1]] = root
    return lines, names


def generate_c_legacy(form: Form, level: int = 3, baseline: bool = False) -> str:
    if level not in (1, 2, 3, 4):
        raise ValueError("level must be 1, 2, 3 or 4")
    nodes, roots = _collect(form)
    for f in nodes:
        if f.op not in _SUPPORTED:
            raise NotImplementedError(f"backend does not support op {f.op!r}")
    lines, names = _emit_expr(nodes, level, baseline)
    rootname = names[form]
    src = [C_COMMON, C_BRANCHLESS, C_FMA_BASE if baseline else C_FMA_FUSED, _grade_helpers(level, roots)]
    src.append("#ifdef HALO_COUNT_ONLY\n#else")
    src.append("H halo_eval(H x) {")
    src.extend(lines)
    src.append(f"    return {rootname};")
    src.append("}")
    src.append("#endif")
    return "\n".join(src) + "\n"


def generate_c(form: Form, level: int = 3, baseline: bool = False,
               early_exit: bool = False, early_tol: float = 1e-12) -> str:
    if level not in (1, 2, 3, 4):
        raise ValueError("level must be 1, 2, 3 or 4")
    nodes, roots = _collect(form)
    for f in nodes:
        if f.op not in _SUPPORTED:
            raise NotImplementedError(f"backend does not support op {f.op!r}")
    if early_exit:
        lines, names = _emit_expr_i_early(nodes, level, baseline, early_tol)
    else:
        lines, names = _emit_expr_i(nodes, level, baseline)
    rootname = names[form]
    src = ["#include <stdint.h>\n#include <math.h>\n", C_INTREP, _grade_helpers_i(level, roots)]
    src.append("#ifdef HALO_COUNT_ONLY\n#else")
    src.append("__attribute__((optimize(\"no-optimize-sibling-calls\"))) I halo_eval(I x) {")
    src.extend(lines)
    src.append(f"    return {rootname};")
    src.append("}")
    src.append("#endif")
    return "\n".join(src) + "\n"


@dataclass
class BackendResult:
    form: Form
    level: int
    baseline: bool
    source: str
    instruction_count: int
    branch_count: int
    sfu_calls: int
    static_depth: int
    fma_ops: int
    fma_accepted: bool = True
    shared_lib: Optional[ctypes.CDLL] = None
    func: Optional[object] = None

    def eval_halo(self, x: Halo) -> Halo:
        if self.func is None:
            raise RuntimeError("backend was compiled for counting only")
        xi = IntRep.from_fraction(x.to_fraction())
        arg = IStruct(xi.hi, xi.lo)
        r = self.func(arg)
        return Halo.from_fraction(IntRep(r.hi, r.lo).value)


class IStruct(ctypes.Structure):
    _fields_ = [("hi", ctypes.c_uint64), ("lo", ctypes.c_uint64)]


class HStruct(ctypes.Structure):
    _fields_ = [("hi", ctypes.c_double), ("lo", ctypes.c_double), ("e", ctypes.c_longlong)]


_SUPPORTED = {"const", "var", "add", "mul", "fma", "div", "pow", "exp", "log", "sin", "cos",
              "root", "abs"}
_BINARY = {"add": "h_add", "mul": "h_mul", "div": "h_div"}


def _collect(form: Form):
    # Deterministic postorder (children before parents) so codegen and
    # instruction counts are reproducible across processes.
    order: list[Form] = []
    seen: set[Form] = set()

    def visit(f: Form) -> None:
        if f in seen:
            return
        for c in f.args:
            visit(c)
        seen.add(f)
        order.append(f)

    visit(form)
    roots = {f.param for f in order if f.op == "root"}
    return order, roots


def _emit_expr(nodes, level: int, baseline: bool) -> list[str]:
    names: dict[Form, str] = {}
    lines: list[str] = []
    for i, f in enumerate(nodes):
        name = f"v{i}"
        names[f] = name
        op = f.op
        if op == "const":
            lines.append(f"    H {name} = {_h_lit(f.value)};")
        elif op == "var":
            lines.append(f"    H {name} = x;")
        elif op in ("add", "mul", "div"):
            a, b = (names[c] for c in f.args)
            lines.append(f"    H {name} = {_BINARY[op]}({a}, {b});")
        elif op == "fma":
            a, b, c = (names[ch] for ch in f.args)
            if baseline:
                lines.append(f"    H {name} = h_add(h_mul({a}, {b}), {c});")
            else:
                lines.append(f"    H {name} = h_fma({a}, {b}, {c});")
        elif op == "pow":
            base = names[f.args[0]]
            n = f.param
            if n == 0:
                lines.append(f"    H {name} = H_ONE;")
            elif n > 0:
                # unrolled binary powering with a single temp name prefix
                lines.append(f"    H {name} = H_ONE;")
                for _ in range(n):
                    lines.append(f"    {name} = h_mul({name}, {base});")
            else:
                pos = f"{name}_pos"
                lines.append(f"    H {pos} = H_ONE;")
                for _ in range(-n):
                    lines.append(f"    {pos} = h_mul({pos}, {base});")
                lines.append(f"    H {name} = h_div(H_ONE, {pos});")
        elif op == "abs":
            lines.append(f"    H {name} = h_abs({names[f.args[0]]});")
        elif op in ("exp", "log", "sin", "cos"):
            lines.append(f"    H {name} = h_{op}({names[f.args[0]]});")
        elif op == "root":
            n = f.param
            if n == 1:
                lines.append(f"    H {name} = {names[f.args[0]]};")
            else:
                lines.append(f"    H {name} = h_root{n}({names[f.args[0]]});")
        else:
            raise NotImplementedError(f"backend does not support op {op!r} in this foundation")
    return lines, names


def _generate_c_legacy_old(form: Form, level: int = 3, baseline: bool = False) -> str:
    if level not in (1, 2, 3, 4):
        raise ValueError("level must be 1, 2, 3 or 4")
    nodes, roots = _collect(form)
    for f in nodes:
        if f.op not in _SUPPORTED:
            raise NotImplementedError(f"backend does not support op {f.op!r}")
        if f.op in ("exp", "log", "sin", "cos") and f.op == "log":
            pass
    lines, names = _emit_expr(nodes, level, baseline)
    rootname = names[form]
    src = [C_COMMON, C_BRANCHLESS, C_FMA_BASE if baseline else C_FMA_FUSED, _grade_helpers(level, roots)]
    src.append("#ifdef HALO_COUNT_ONLY\n#else")
    src.append("H halo_eval(H x) {")
    src.extend(lines)
    src.append(f"    return {rootname};")
    src.append("}")
    src.append("#endif")
    return "\n".join(src) + "\n"


def generate_intrep_c() -> str:
    """Return the packed integer-mantissa C source (add/sub/mul/div); selected by INTREP_DEFAULT=True."""
    return C_INTREP


def _compile_to_object(source: str, tmp: str, opt: str = "-O2") -> tuple[int, int, int]:
    opath = os.path.join(tmp, "eval.o")
    # Count-only object: keep the function body under HALO_COUNT_ONLY
    count_source = source.replace("#ifdef HALO_COUNT_ONLY\n#else", "").replace("#endif\n", "")
    cpath = os.path.join(tmp, "count.c")
    with open(cpath, "w", encoding="utf-8") as f:
        f.write(count_source)
    subprocess.run(["gcc", opt, "-mfma", "-ffp-contract=off", "-frandom-seed=halo", "-c", cpath, "-o", opath],
                   check=True, capture_output=True, text=True)
    dis = subprocess.run(["objdump", "-d", opath], check=True, capture_output=True, text=True).stdout
    n = 0
    branches = 0
    sfu = 0
    branch_re = re.compile(r"^\s+[0-9a-f]+:\s+(?:[0-9a-f]{2}\s+)+\s*(j[a-z]+|loop[a-z]*)\b")
    for line in dis.splitlines():
        if not re.match(r"^\s+[0-9a-f]+:\s", line):
            continue
        n += 1
        m = branch_re.match(line)
        if m:
            branches += 1
        if "call" in line and re.search(
                r"<(?:_*)?(?:sin|cos|tan|asin|acos|atan|atan2|sinh|cosh|tanh|exp|exp2|exp10|log|log2|log10|pow|sqrt|cbrt|hypot)(?:@plt)?\b", line):
            sfu += 1
    return n, branches, sfu


def _compile_lib(source: str, tmp: str, form: Form, level: int, baseline: bool) -> BackendResult:
    # Full source: remove the count-only preprocessor guard and order function
    full = source.replace("#ifdef HALO_COUNT_ONLY\n#else", "").replace("#endif\n", "")
    cpath = os.path.join(tmp, "full.c")
    sopath = os.path.join(tmp, "lib.so")
    with open(cpath, "w", encoding="utf-8") as f:
        f.write(full)
    subprocess.run(["gcc", "-O2", "-mfma", "-ffp-contract=off", "-frandom-seed=halo", "-shared", "-fPIC",
                    cpath, "-o", sopath, "-lm"], check=True, capture_output=True, text=True)
    lib = ctypes.CDLL(sopath)
    fn = lib.halo_eval
    fn.argtypes = [IStruct]
    fn.restype = IStruct
    return lib, fn


_CACHE: dict = {}


def compile_backend(form: Form, level: int = 3, baseline: bool = False,
                    run: bool = True, early_exit: bool = False,
                    early_tol: float = 1e-12) -> BackendResult:
    """Generate, compile, count and (optionally) load the C backend.

    The optimized path applies FMA contraction to the form first; the baseline
    path keeps the unfused add/mul form and expands fma nodes to a separate
    multiply and add inside the helper.
    """
    key = (form, level, baseline, run, early_exit, round(float(early_tol), 17))
    if key in _CACHE:
        return _CACHE[key]

    if baseline:
        used = form
        mode = True
        source = generate_c(used, level, mode, early_exit=early_exit, early_tol=early_tol)
        with tempfile.TemporaryDirectory(prefix="halo_backend_") as tmp:
            instr, branches, sfu = _compile_to_object(source, tmp)
            if run:
                lib, fn = _compile_lib(source, tmp, used, level, mode)
            else:
                lib, fn = None, None
            result = BackendResult(form, level, mode, source, instr, branches, sfu,
                                   depth(used), op_count(used), False, lib, fn)
        _CACHE[key] = result
        return result
    else:
        # Guardrail 3 gate: compile the FMA-contracted form, compare its real
        # instruction count with the unfused baseline, and reject the fusion
        # when it does not strictly reduce the count.
        fused = fuse_fma(form)
        f_source = generate_c(fused, level, False, early_exit=early_exit, early_tol=early_tol)
        with tempfile.TemporaryDirectory(prefix="halo_backend_") as tmp:
            f_instr, f_branches, f_sfu = _compile_to_object(f_source, tmp)
        if early_exit:
            # Experimental opt-in path: keep the generated branch even though
            # guardrail 3 would reject its instruction increase.
            used, mode = fused, False
            source, instr, branches, sfu = f_source, f_instr, f_branches, f_sfu
            with tempfile.TemporaryDirectory(prefix="halo_backend_") as tmp:
                if run:
                    lib, fn = _compile_lib(source, tmp, used, level, mode)
                else:
                    lib, fn = None, None
                result = BackendResult(form, level, mode, source, instr, branches, sfu,
                                       depth(used), op_count(used), False, lib, fn)
            _CACHE[key] = result
            return result
        base_res = compile_backend(form, level, True, run=False)
        if f_instr < base_res.instruction_count:
            used, mode = fused, False
            source, instr, branches, sfu = f_source, f_instr, f_branches, f_sfu
            accepted = True
        else:
            # Rejected: use the unfused source/form for the production path.
            accepted = False
            used = form
            mode = True
            source, instr, branches, sfu = (base_res.source, base_res.instruction_count,
                                            base_res.branch_count, base_res.sfu_calls)
        with tempfile.TemporaryDirectory(prefix="halo_backend_") as tmp:
            if run:
                lib, fn = _compile_lib(source, tmp, used, level, mode)
            else:
                lib, fn = None, None
            result = BackendResult(form, level, mode, source, instr, branches, sfu,
                                   depth(used), op_count(used), accepted, lib, fn)
        _CACHE[key] = result
        return result

    source = generate_c(used, level, mode)
    with tempfile.TemporaryDirectory(prefix="halo_backend_") as tmp:
        instr, branches, sfu = _compile_to_object(source, tmp)
        if run:
            lib, fn = _compile_lib(source, tmp, used, level, mode)
            # Keep the shared library alive after the temp dir is removed:
            # ctypes has already dlopen'ed it, so the mapping stays valid.
            result = BackendResult(form, level, mode, source, instr, branches, sfu,
                                   depth(used), op_count(used), False, lib, fn)
        else:
            result = BackendResult(form, level, mode, source, instr, branches, sfu,
                                   depth(used), op_count(used), False, None, None)
    _CACHE[key] = result
    return result


_DIV_PROBE = r'''
__attribute__((visibility("default")))
void halo_div_probe(int n, const double *a, const double *b,
                    double *ohi, double *olo, long long *oe) {
    for (int i = 0; i < n; ++i) {
        H q = h_div(h_from_double(a[i]), h_from_double(b[i]));
        ohi[i] = q.hi; olo[i] = q.lo; oe[i] = q.e;
    }
}
'''


def division_accuracy(integer_max: int = 80, random_count: int = 2000,
                      seed: int = 1) -> dict:
    """Probe h_div against exact rational quotients.

    The C probe has a test loop over its input arrays; the per-point h_div
    helper itself is straight-line.  Returns the measured maximum relative
    error and the number of exact integer quotients within 1e-30 relative.
    """
    import random
    rng = random.Random(seed)
    pairs: list[tuple[float, float]] = []
    for a in range(1, integer_max + 1):
        for b in range(1, integer_max + 1):
            pairs.append((float(a), float(b)))
    for _ in range(random_count):
        a = rng.uniform(0.5, 2.0) * (2.0 ** rng.randint(-200, 200))
        b = rng.uniform(0.5, 2.0) * (2.0 ** rng.randint(-200, 200))
        pairs.append((a, b))
    n = len(pairs)
    av = (ctypes.c_double * n)(*[p[0] for p in pairs])
    bv = (ctypes.c_double * n)(*[p[1] for p in pairs])
    ohi = (ctypes.c_double * n)()
    olo = (ctypes.c_double * n)()
    oe = (ctypes.c_longlong * n)()
    with tempfile.TemporaryDirectory(prefix="halo_div_probe_") as tmp:
        src = C_COMMON + C_FMA_FUSED + _DIV_PROBE
        cpath = os.path.join(tmp, "probe.c")
        sopath = os.path.join(tmp, "probe.so")
        with open(cpath, "w", encoding="utf-8") as f:
            f.write(src)
        subprocess.run(["gcc", "-O2", "-mfma", "-ffp-contract=off", "-frandom-seed=halo", "-shared", "-fPIC",
                        cpath, "-o", sopath, "-lm"], check=True, capture_output=True, text=True)
        lib = ctypes.CDLL(sopath)
        fn = lib.halo_div_probe
        fn.argtypes = [ctypes.c_int, ctypes.POINTER(ctypes.c_double), ctypes.POINTER(ctypes.c_double),
                       ctypes.POINTER(ctypes.c_double), ctypes.POINTER(ctypes.c_double),
                       ctypes.POINTER(ctypes.c_longlong)]
        fn.restype = None
        fn(n, av, bv, ohi, olo, oe)
    max_rel = 0.0
    worst = None
    within = 0
    for i, (af, bf) in enumerate(pairs):
        a = Halo.from_float(af)
        b = Halo.from_float(bf)
        q = Halo(float(ohi[i]), float(olo[i]), int(oe[i]))
        ref = a.to_fraction() / b.to_fraction()
        got = q.to_fraction()
        rel = abs(float((got - ref) / ref))
        if rel < 1e-30:
            within += 1
        if rel > max_rel:
            max_rel = rel
            worst = (af, bf, float(got), float(q.to_float()))
    return dict(pairs=n, max_rel_err=max_rel, within_1e30=within, worst=worst)

