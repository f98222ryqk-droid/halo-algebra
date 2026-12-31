"""Axiom of perceptual equivalence (equiv_JND), Additive Clause 2.

JND is a tolerance relation used only for acceptance/pruning.  It is not
transitive and is never used as the algebraic equality of forms.
"""
from __future__ import annotations

from dataclasses import dataclass
import math
import struct
from typing import Any

HALF_ULP_F32_REL = 2.0 ** -24  # about 5.960464477539063e-08


@dataclass(frozen=True)
class JNDParams:
    L: float = 0.5       # luminance, 0..1 nominal
    C: float = 0.0       # masking contrast, >= 0
    w: float = 1.0       # spatial frequency, cycles/degree
    e: float = 0.0       # eccentricity, degrees


def jnd(L: float, C: float = 0.0, w: float = 1.0, e: float = 0.0) -> float:
    """Concrete Weber-style threshold in output units (see NEW_MATH_SPEC.md)."""
    L = max(float(L), 0.0)
    C = max(float(C), 0.0)
    w = max(float(w), 0.0)
    e = max(float(e), 0.0)
    return (0.01 * (L + 0.1) * (1.0 + 0.5 * C)
            * (1.0 + (w / 8.0) ** 2) * (1.0 + (e / 40.0) ** 2))


def equiv_jnd(a: float, b: float, L: float = 0.5, C: float = 0.0,
              w: float = 1.0, e: float = 0.0) -> bool:
    """Strict perceptual equivalence at one output sample."""
    return abs(float(a) - float(b)) < jnd(L, C, w, e)


def equiv_jnd_series(a_values, b_values, L: float = 0.5, C: float = 0.0,
                     w: float = 1.0, e: float = 0.0) -> bool:
    """All samples must satisfy the strict threshold for the same conditions."""
    T = jnd(L, C, w, e)
    return all(abs(float(a) - float(b)) < T for a, b in zip(a_values, b_values))


def nontransitivity_demo(L: float = 0.5, C: float = 0.0, w: float = 1.0,
                         e: float = 0.0) -> tuple[bool, bool, bool]:
    """Return (a~b, b~c, a~c) for 0, 0.9T, 1.8T.  Last entry must be False."""
    T = jnd(L, C, w, e)
    return (equiv_jnd(0.0, 0.9 * T, L, C, w, e),
            equiv_jnd(0.9 * T, 1.8 * T, L, C, w, e),
            equiv_jnd(0.0, 1.8 * T, L, C, w, e))


def _f32_bits(x: float) -> int:
    return struct.unpack("<I", struct.pack("<f", float(x)))[0]


def f32_ulp(x: float) -> float:
    """ULP of the float32 value nearest to x (subnormal-aware)."""
    ax = abs(float(x))
    try:
        bits = _f32_bits(ax)
    except OverflowError:
        return math.inf
    if bits == 0:
        # smallest positive subnormal float32
        return 2.0 ** -149
    # Step to the next larger float32 value.
    nxt = struct.unpack("<f", struct.pack("<I", bits + 1))[0]
    return float(nxt - abs(struct.unpack("<f", struct.pack("<I", bits))[0]))


def hardware_f32_ok(actual: float, reference: float) -> bool:
    """Strict M1 acceptance: |actual-reference| <= 0.5 ULP of float32 reference."""
    return abs(float(actual) - float(reference)) <= 0.5 * f32_ulp(reference)


def jnd_accept(actual: float, reference: float, L: float | None = None) -> bool:
    """Perceptual acceptance; luminance defaults to clamped |reference|."""
    if L is None:
        L = min(1.0, max(0.0, abs(float(reference))))
    return equiv_jnd(actual, reference, L=L, C=0.0, w=1.0, e=0.0)
