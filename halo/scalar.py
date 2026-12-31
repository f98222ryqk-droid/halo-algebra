"""Scaled double-double numbers ("Halo numbers").

A Halo number is a pair of IEEE-754 doubles (hi, lo) and a Python integer
binary scale e.  The value is

    (hi + lo) * 2**e

with |hi| in [0.5, 1) unless the number is zero.  hi carries about 53 bits,
lo carries about the next 53 bits.  The integer exponent has no hardware
width limit, so the same value can be used after 2**100000 scaling without
overflow or subnormal flushing.  The mantissa is normalized before every
operation, so intermediate products never overflow.

This is a bounded-precision model: about 106 mantissa bits.  It is not an
exact real field.  The error of a single arithmetic step is near 2**-105
relative when no extreme exponent gap > 1000 bits is present.
"""
from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from fractions import Fraction
import math
from typing import Union

# Dekker splitter for exact two-product.  2**27 + 1.
_SPLITTER = 134217729.0


def two_sum(a: float, b: float) -> tuple[float, float]:
    """Return (s, e) with s + e == a + b exactly (assuming no overflow)."""
    s = a + b
    bb = s - a
    e = (a - (s - bb)) + (b - bb)
    return s, e


def quick_two_sum(a: float, b: float) -> tuple[float, float]:
    """Two-sum for |a| >= |b|."""
    s = a + b
    e = b - (s - a)
    return s, e


def two_prod(a: float, b: float) -> tuple[float, float]:
    """Return (p, e) with p + e == a*b exactly (assuming no overflow)."""
    p = a * b
    ca = _SPLITTER * a
    ahi = ca - (ca - a)
    alo = a - ahi
    cb = _SPLITTER * b
    bhi = cb - (cb - b)
    blo = b - bhi
    e = ((ahi * bhi - p) + ahi * blo + alo * bhi) + alo * blo
    return p, e


def _normalize(hi: float, lo: float, exp: int) -> "Halo":
    """Put a double-double into normalized Halo form."""
    if not (math.isfinite(hi) and math.isfinite(lo)):
        raise FloatingPointError("non-finite Halo component")
    s, e = two_sum(hi, lo)
    if s == 0.0:
        if e == 0.0:
            return ZERO
        # Exact cancellation of the two components: promote the residual.
        s, e = e, 0.0
    if not math.isfinite(s) or s == 0.0:
        raise FloatingPointError("Halo normalization failed")
    # frexp(s) -> (m, p), m in [0.5, 1) or (-1, -0.5].
    m, p = math.frexp(s)
    # e can be large; shifting by p keeps both in normalized range.
    lo2 = math.ldexp(e, -p)
    # A last TwoSum cleans up any overlap introduced by the shift.
    m2, e2 = two_sum(m, lo2)
    m3, p3 = math.frexp(m2) if m2 != 0.0 else (0.0, 0)
    if m2 == 0.0:
        # m + lo2 cancelled completely; the residual is e2.
        if e2 == 0.0:
            return ZERO
        return _normalize(e2, 0.0, exp + p)
    lo3 = math.ldexp(e2, -p3)
    return Halo(m3, lo3, exp + p + p3)


def _scale_to(pair: tuple[float, float], shift: int) -> tuple[float, float]:
    """Multiply a double-double by 2**shift, flushing far-below bits to zero."""
    if shift < -1100:
        return 0.0, 0.0
    try:
        return math.ldexp(pair[0], shift), math.ldexp(pair[1], shift)
    except OverflowError:
        # With normalized operands and shift <= 0 this should not happen.
        raise


@dataclass(frozen=True, slots=True)
class Halo:
    hi: float
    lo: float
    exp: int

    # ---- construction -------------------------------------------------
    @staticmethod
    def from_float(x: Union[float, int]) -> "Halo":
        x = float(x)
        if not math.isfinite(x):
            raise ValueError("Halo cannot represent NaN or infinity")
        if x == 0.0:
            return ZERO
        m, e = math.frexp(x)
        return Halo(m, 0.0, e)

    @staticmethod
    def from_fraction(f: Fraction) -> "Halo":
        """Approximate a rational to about 106 bits, with unbounded exponent."""
        if not isinstance(f, Fraction):
            f = Fraction(f)
        if f == 0:
            return ZERO
        # For normal magnitudes, float() is fine; for extreme values scale by
        # a power of two first so float conversion cannot overflow.
        sign = -1 if f < 0 else 1
        a = abs(f)
        # Choose e such that 0.5 <= a / 2**e < 1.
        n, d = a.numerator, a.denominator
        e = n.bit_length() - d.bit_length() + 1
        # Correct e for the exact comparison a >= 2**e and a < 2**(e+1).
        def ge_pow2(k: int) -> bool:
            if k >= 0:
                return n >= (d << k)
            return (n << (-k)) >= d
        while not ge_pow2(e):
            e -= 1
        while ge_pow2(e + 1):
            e += 1
        # scaled = a / 2**e is in [0.5, 1).  Get its top 106 bits as a
        # Fraction, then split the top 53 bits into hi and the rest into lo.
        if e >= 0:
            scaled = Fraction(n, d << e)
        else:
            scaled = Fraction(n << (-e), d)
        # top 53 bits of the binary expansion, rounded to nearest by float().
        hi = float(scaled)  # exact top bits, in [0.5, 1)
        rem = scaled - Fraction.from_float(hi)
        lo = float(rem)
        result = _normalize(hi, lo, e)
        return -result if sign < 0 else result

    @staticmethod
    def from_int(n: int) -> "Halo":
        return Halo.from_fraction(Fraction(n))

    @staticmethod
    def from_decimal(text: str) -> "Halo":
        return Halo.from_fraction(Fraction(Decimal(text)))

    @staticmethod
    def from_parts(hi: float, lo: float = 0.0, exp: int = 0) -> "Halo":
        return _normalize(hi, lo, exp)

    # ---- inspection ---------------------------------------------------
    def is_zero(self) -> bool:
        return self.hi == 0.0 and self.lo == 0.0

    def sign(self) -> int:
        if self.is_zero():
            return 0
        return 1 if self.hi > 0.0 else -1

    def to_fraction(self) -> Fraction:
        """The exact rational value of the stored double-double pair."""
        if self.is_zero():
            return Fraction(0)
        m = Fraction.from_float(self.hi) + Fraction.from_float(self.lo)
        if self.exp >= 0:
            return m * (1 << self.exp)
        return m / (1 << (-self.exp))

    def to_float(self) -> float:
        """Nearest float; may return +/-inf when the exponent is huge."""
        try:
            return math.ldexp(self.hi + self.lo, self.exp)
        except OverflowError:
            return math.copysign(math.inf, self.hi)

    def to_float_log2(self) -> float:
        """log2 of |value| without overflow (for measurements)."""
        if self.is_zero():
            return -math.inf
        m = abs(self.hi + self.lo)
        return self.exp + math.log2(m)

    def __float__(self) -> float:
        return self.to_float()

    def __repr__(self) -> str:
        return f"Halo({self.hi!r}, {self.lo!r}, {self.exp})"

    # ---- arithmetic ---------------------------------------------------
    def __neg__(self) -> "Halo":
        if self.is_zero():
            return ZERO
        return Halo(-self.hi, -self.lo, self.exp)

    def __abs__(self) -> "Halo":
        if self.sign() < 0:
            return -self
        return self

    def __add__(self, other: "Halo") -> "Halo":
        if not isinstance(other, Halo):
            other = Halo.from_float(other)
        if self.is_zero():
            return other
        if other.is_zero():
            return self
        if self.exp >= other.exp:
            shift = other.exp - self.exp
            bhi, blo = _scale_to((other.hi, other.lo), shift)
            ahi, alo = self.hi, self.lo
            emax = self.exp
        else:
            shift = self.exp - other.exp
            ahi, alo = _scale_to((self.hi, self.lo), shift)
            bhi, blo = other.hi, other.lo
            emax = other.exp
        s1, s2 = two_sum(ahi, bhi)
        t1, t2 = two_sum(alo, blo)
        s2 += t1
        s1, s2 = quick_two_sum(s1, s2)
        s2 += t2
        s1, s2 = quick_two_sum(s1, s2)
        return _normalize(s1, s2, emax)

    def __sub__(self, other: "Halo") -> "Halo":
        return self + (-other)

    def __mul__(self, other: "Halo") -> "Halo":
        if not isinstance(other, Halo):
            other = Halo.from_float(other)
        if self.is_zero() or other.is_zero():
            return ZERO
        p1, p2 = two_prod(self.hi, other.hi)
        p2 += self.hi * other.lo + self.lo * other.hi
        p1, p2 = quick_two_sum(p1, p2)
        # self.lo * other.lo is below the 106-bit tail; drop it.
        return _normalize(p1, p2, self.exp + other.exp)

    def reciprocal(self) -> "Halo":
        if self.is_zero():
            raise ZeroDivisionError("Halo reciprocal of zero")
        # Correct rounding: exact rational reciprocal, rounded once to 106 bits.
        # A 3-step DD Newton iteration leaves up to one 106-bit ulp of error,
        # which is enough to mis-floor exact quotients such as 7/1 or 12/4.
        return Halo.from_fraction(Fraction(1, 1) / self.to_fraction())

    def __truediv__(self, other: "Halo") -> "Halo":
        if not isinstance(other, Halo):
            other = Halo.from_float(other)
        if other.is_zero():
            raise ZeroDivisionError("Halo division by zero")
        # Correctly rounded quotient (see reciprocal).
        return Halo.from_fraction(self.to_fraction() / other.to_fraction())

    def __pow__(self, n: int) -> "Halo":
        if not isinstance(n, int):
            raise TypeError("Halo integer power only")
        return self.pow_int(n)

    def pow_int(self, n: int) -> "Halo":
        if n == 0:
            return ONE
        if n < 0:
            return self.reciprocal().pow_int(-n)
        result = ONE
        base = self
        k = n
        while k:
            if k & 1:
                result = result * base
            k >>= 1
            if k:
                base = base * base
        return result

    # ---- order and discrete operations with bitwise branch-free selects
    def __lt__(self, other: "Halo") -> bool:
        if not isinstance(other, Halo):
            other = Halo.from_float(other)
        if self.sign() != other.sign():
            return self.sign() < other.sign()
        if self.sign() == 0:
            return False
        # Compare signed rational values directly (works for negatives too).
        return self.to_fraction() < other.to_fraction()

    def __le__(self, other: "Halo") -> bool:
        return self == other or self < other

    def __gt__(self, other: "Halo") -> bool:
        return other < self

    def __ge__(self, other: "Halo") -> bool:
        return other <= self

    def floor(self) -> "Halo":
        """Exact floor of the represented rational value."""
        f = self.to_fraction()
        return Halo.from_int(f.numerator // f.denominator)

    def ceil(self) -> "Halo":
        f = self.to_fraction()
        return Halo.from_int(-((-f.numerator) // f.denominator))

    def round_nearest(self) -> "Halo":
        """Nearest integer, ties toward +infinity (floor(x+1/2))."""
        return (self + HALF).floor()

    def mod(self, other: "Halo") -> "Halo":
        """Floor-modulo: self - other*floor(self/other)."""
        if other.is_zero():
            raise ZeroDivisionError("Halo modulo by zero")
        q = (self / other).floor()
        return self - other * q

    # Convenience for internal code.
    @staticmethod
    def min(a: "Halo", b: "Halo") -> "Halo":
        return a if a <= b else b

    @staticmethod
    def max(a: "Halo", b: "Halo") -> "Halo":
        return a if a >= b else b


ZERO = Halo(0.0, 0.0, 0)
ONE = Halo(0.5, 0.0, 1)
NEG_ONE = Halo(-0.5, 0.0, 1)
HALF = Halo(0.5, 0.0, 0)
TWO = Halo(0.5, 0.0, 2)
