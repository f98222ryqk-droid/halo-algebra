"""Directed binary64 rounding records for interval endpoints.

The arithmetic interval rules use the exact rational value of the endpoint
operation (for example Fraction(a.lo) + Fraction(b.lo)), then round it
outward to binary64.  The result records the direction and floating case, so
a certificate can show whether an endpoint was exact, rounded up/down, zero,
subnormal, normal or infinity.  Coq/Flocq theorem nextafter_up_to_flocq_binary64
and nextafter_down_to_flocq_binary64 in coq/rounding_bridge.v state the
bridge from this rule to Flocq directed rounding for generic binary64 values.
"""
from __future__ import annotations

from dataclasses import dataclass
from fractions import Fraction
import math
import sys

MAX_FINITE = sys.float_info.max
MIN_NORMAL = sys.float_info.min


def classify_float(x: float) -> str:
    if x == 0.0:
        return "zero"
    if math.isinf(x):
        return "infinity"
    if abs(x) < MIN_NORMAL:
        return "subnormal"
    return "normal"


@dataclass(frozen=True)
class DirectedResult:
    value: float
    direction: str          # "down" or "up"
    case: str               # exact | nearest_below | nearest_above | nextafter | zero | subnormal | normal | infinity
    nearest: float
    source: str = "exact_real"

    @property
    def value_case(self) -> str:
        return classify_float(self.value)


def _float_of_fraction(r: Fraction) -> tuple[float, str]:
    try:
        y = float(r)
    except OverflowError:
        if r > 0:
            return math.inf, "overflow"
        return -math.inf, "overflow"
    if math.isinf(y):
        return y, "overflow"
    return y, "finite"


def directed_round(r: Fraction, direction: str) -> DirectedResult:
    """Round exact real r outward to binary64 in `direction` (down or up)."""
    if direction not in ("down", "up"):
        raise ValueError("direction must be 'down' or 'up'")
    y, status = _float_of_fraction(r)
    if status == "overflow":
        if y > 0:
            return DirectedResult(y, direction, "infinity", y, "exact_real")
        if y < 0:
            return DirectedResult(y, direction, "infinity", y, "exact_real")
        y = 0.0
    if math.isinf(y):
        return DirectedResult(y, direction, "infinity", y, "exact_real")
    yf = Fraction.from_float(y)
    if yf == r:
        case = classify_float(y)
        if case == "zero":
            case = "zero"
        return DirectedResult(y, direction, case if case in ("zero", "subnormal", "normal") else "normal",
                              y, "exact_real")
    if direction == "down":
        if yf < r:
            return DirectedResult(y, direction, "nearest_below", y, "exact_real")
        z = math.nextafter(y, -math.inf)
        return DirectedResult(z, direction, "nextafter", y, "exact_real")
    # up
    if yf > r:
        return DirectedResult(y, direction, "nearest_above", y, "exact_real")
    z = math.nextafter(y, math.inf)
    return DirectedResult(z, direction, "nextafter", y, "exact_real")


def directed_pair(rlo: Fraction, rhi: Fraction) -> tuple[DirectedResult, DirectedResult]:
    return directed_round(rlo, "down"), directed_round(rhi, "up")
