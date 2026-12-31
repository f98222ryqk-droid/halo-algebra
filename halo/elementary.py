"""Fixed-schedule elementary primitives for Halo numbers.

Every function here is a finite, unrolled arithmetic circuit when the grade
is fixed:

* exp: range reduction by ln(2), then a fixed-degree Taylor polynomial.
  The final 2**k scaling is an exact integer-exponent shift, not a float op.
* log: exponent/mantissa split, then a fixed number of atanh series terms.
* sin/cos: range reduction by pi/2, then fixed-degree odd/even Taylor
  polynomials and a four-way quadrant sign/swap.  No SFU call is used.
* root(n, x): exponent split, one bit-built seed, then a fixed number of
  Newton steps.
* pi, ln(2) and all polynomial coefficients are stored to about 106 bits.

No function contains a loop whose trip count depends on an input value.
Loops in this file run over compile-time constants (polynomial degree,
series term count, Newton step count).  Results are referentially transparent.
"""
from __future__ import annotations

from decimal import Decimal
from fractions import Fraction
import math
import struct
from typing import Union

from .scalar import Halo, ZERO, ONE, HALF

HaloLike = Union[Halo, float, int]


class DomainError(ValueError):
    """The real-valued result is undefined at this input."""


def _h(x: HaloLike) -> Halo:
    return x if isinstance(x, Halo) else Halo.from_float(x)


def _ldexp_halo(x: Halo, k: int) -> Halo:
    """Exact multiply by 2**k."""
    if x.is_zero():
        return ZERO
    return Halo(x.hi, x.lo, x.exp + k)


def _int_part(x: Halo) -> int:
    f = x.to_fraction()
    return f.numerator // f.denominator


# 106-bit constants.  Extra digits beyond 106 bits are rounded by Halo.
LN2 = Halo.from_decimal("0.69314718055994530941723212145817656807550013436025525412068000949339362197")
PI = Halo.from_decimal("3.14159265358979323846264338327950288419716939937510582097494459230781640629")
PI_2 = Halo.from_decimal("1.57079632679489661923132169163975144209858469968755291048747229615390820314")

# Inverse factorials 1/k! and odd series coefficients, all to >106 bits.
_INV_FACT = [Halo.from_fraction(Fraction(1, math.factorial(k))) for k in range(0, 25)]
_INV_ODD = [Halo.from_fraction(Fraction(1, 2 * k + 1)) for k in range(0, 28)]

_EXP_DEG = {1: 6, 2: 10, 3: 14, 4: 18}
_SIN_DEG = {1: 7, 2: 11, 3: 15, 4: 19}
_COS_DEG = {1: 8, 2: 12, 3: 16, 4: 20}
_LOG_TERMS = {1: 8, 2: 12, 3: 16, 4: 22}
_ROOT_STEPS = {1: 4, 2: 6, 3: 8, 4: 10}


def _check_level(level: int) -> int:
    if level not in (1, 2, 3, 4):
        raise ValueError("level must be 1, 2, 3 or 4")
    return level


def h_exp(x: HaloLike, level: int = 3) -> Halo:
    """exp(x), valid for |x| below about 1e15 (see LIMITS.md)."""
    _check_level(level)
    x = _h(x)
    if x.is_zero():
        return ONE
    # k = nearest integer to x / ln(2).
    k = _int_part((x / LN2).round_nearest())
    r = x - Halo.from_int(k) * LN2
    deg = _EXP_DEG[level]
    # Horner evaluation of sum_{i=0..deg} r**i / i!
    p = _INV_FACT[deg]
    for i in range(deg - 1, -1, -1):
        p = p * r + _INV_FACT[i]
    return _ldexp_halo(p, k)


def h_log(x: HaloLike, level: int = 3) -> Halo:
    """Natural log for x > 0.  Uses x = m * 2**e with m in [1, 2)."""
    _check_level(level)
    x = _h(x)
    if x.sign() <= 0:
        raise DomainError("log of a non-positive value")
    # x = (hi+lo) * 2**exp, with hi+lo in [0.5, 1).
    # Write x = m2 * 2**(exp-1), m2 in [1, 2).
    m2 = Halo(x.hi, x.lo, 1)
    z = (m2 - ONE) / (m2 + ONE)  # 0 <= z < 1/3
    z2 = z * z
    term = z
    total = z
    n_terms = _LOG_TERMS[level]
    for k in range(1, n_terms):
        term = term * z2
        total = total + term * _INV_ODD[k]
    log_m2 = total + total
    return Halo.from_int(x.exp - 1) * LN2 + log_m2


def h_sin_cos(x: HaloLike, level: int = 3) -> tuple[Halo, Halo]:
    """Return (sin(x), cos(x)) with fixed-degree polynomials."""
    _check_level(level)
    x = _h(x)
    if x.is_zero():
        return ZERO, ONE
    # k = nearest integer to x / (pi/2)
    k = _int_part((x / PI_2).round_nearest())
    r = x - Halo.from_int(k) * PI_2  # |r| <= pi/4
    r2 = r * r

    # sin(r) = r * sum_{j=0..} (-1)**j r**(2j) / (2j+1)!
    deg_s = _SIN_DEG[level]
    # highest term index j = (deg-1)//2
    js = (deg_s - 1) // 2
    ps = Halo.from_int(-1 if js % 2 else 1) * _INV_FACT[2 * js + 1]
    for j in range(js - 1, -1, -1):
        c = _INV_FACT[2 * j + 1]
        if j % 2:
            c = -c
        ps = ps * r2 + c
    s = r * ps

    # cos(r) = sum_{j=0..} (-1)**j r**(2j) / (2j)!
    deg_c = _COS_DEG[level]
    jc = deg_c // 2
    pc = Halo.from_int(-1 if jc % 2 else 1) * _INV_FACT[2 * jc]
    for j in range(jc - 1, -1, -1):
        c = _INV_FACT[2 * j]
        if j % 2:
            c = -c
        pc = pc * r2 + c
    c = pc

    q = k % 4
    if q == 0:
        return s, c
    if q == 1:
        return c, -s
    if q == 2:
        return -s, -c
    return -c, s


def h_sin(x: HaloLike, level: int = 3) -> Halo:
    return h_sin_cos(x, level)[0]


def h_cos(x: HaloLike, level: int = 3) -> Halo:
    return h_sin_cos(x, level)[1]


def _exp2_seed(z: float) -> float:
    """Fast bit-built 2**z for z in [-0.5, 1).  Seed only, not a precision op."""
    e = math.floor(z)
    f = z - e
    bits = ((1023 + e) << 52) | int(f * (1 << 52))
    return struct.unpack(">d", bits.to_bytes(8, "big"))[0]


def h_root(x: HaloLike, n: int, level: int = 3) -> Halo:
    """Principal real n-th root.  Fixed Newton steps after exponent split."""
    _check_level(level)
    if not isinstance(n, int) or n < 1:
        raise ValueError("root degree must be a positive integer")
    x = _h(x)
    if n == 1:
        return x
    if x.is_zero():
        return ZERO
    if x.sign() < 0:
        if n % 2 == 0:
            raise DomainError("even root of a negative value")
        return -h_root(-x, n, level)
    # x = y * 2**e, y in [0.5, 1).  Split e = q*n + rem.
    q, rem = divmod(x.exp, n)
    yprime = Halo(x.hi, x.lo, rem)  # in [0.5 * 2**rem, 2**rem)
    seed = _exp2_seed((rem - 0.5) / n)
    r = Halo.from_float(seed)
    n_minus_1 = Halo.from_int(n - 1)
    n_h = Halo.from_int(n)
    for _ in range(_ROOT_STEPS[level]):
        r_pow = r.pow_int(n - 1)
        r = (n_minus_1 * r + yprime / r_pow) / n_h
    return _ldexp_halo(r, q)
