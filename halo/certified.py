"""Certified graded remainder bounds for elementary Halo primitives.

This module returns a Halo value plus an absolute or relative error bound for
the true real function at the exact represented input value.  The bounds use:

* Taylor/Lagrange remainders with the actual reduced argument radius;
* explicit range-reduction error budgets for the 106-bit constants;
* conservative Halo rounding allowances;
* an exact rational bracket check for root_n (a posteriori interval certificate).

They are certificate-producing checks, not a proof-assistant formalization.
The float64 transcendental functions are not used here.  Primitive bounds
are in this module; quadrature rule bounds for C^{2n} integrands with supplied
derivative bounds are in `certified_quad.py` (see LIMITS.md).
"""
from __future__ import annotations

from fractions import Fraction
import math

from .scalar import Halo, ZERO
from .elementary import (
    LN2, PI_2, h_exp, h_log, h_sin, h_cos, h_root,
    _EXP_DEG, _SIN_DEG, _COS_DEG, _LOG_TERMS,
)

# Conservative relative error for a 106-bit stored constant.
CONST_REL = 2.0 ** -99
# Conservative relative rounding allowance for a chain of DD operations.
DD_REL = 2.0 ** -94
# Maximum |x| for which we still issue exp/sin range-reduction certificates.
RANGE_X_MAX = 1.0e13
ROOT_DELTA = {1: 2.0 ** -8, 2: 2.0 ** -20, 3: 2.0 ** -40, 4: 2.0 ** -55}


def _abs_or_inf(x: Halo) -> float:
    if x.is_zero():
        return 0.0
    if abs(x.exp) > 1023:
        return math.inf
    return abs(x.to_float())


def _k_and_r_exp(x: Halo) -> tuple[int, Halo, float]:
    """Repeat h_exp's range reduction and return k, r_hat, range-error bound."""
    k = int((x / LN2).round_nearest().to_fraction())
    r = x - Halo.from_int(k) * LN2
    xa = _abs_or_inf(x)
    if not math.isfinite(xa):
        return k, r, math.inf
    # |k| * constant error + DD rounding of product and subtraction.
    dr = (abs(k) * 0.7 * CONST_REL
          + (xa + abs(k) * 0.7 + 1.0) * DD_REL
          + 2.0 ** -100)
    return k, r, dr


def _k_and_r_trig(x: Halo) -> tuple[int, Halo, float]:
    k = int((x / PI_2).round_nearest().to_fraction())
    r = x - Halo.from_int(k) * PI_2
    xa = _abs_or_inf(x)
    if not math.isfinite(xa):
        return k, r, math.inf
    dr = (abs(k) * 1.6 * CONST_REL
          + (xa + abs(k) * 1.6 + 1.0) * DD_REL
          + 2.0 ** -100)
    return k, r, dr


def _exp_relative_bound(x: Halo, level: int) -> float:
    k, r, dr = _k_and_r_exp(x)
    if not math.isfinite(dr):
        return math.inf
    d = _EXP_DEG[level]
    r_hat = abs(r.to_float()) if abs(r.exp) < 100 else math.inf
    if not math.isfinite(r_hat):
        return math.inf
    R = r_hat + dr
    # Taylor-Lagrange tail for exp on |r| <= R.
    tail_abs_over_min_exp = (R ** (d + 1) / math.factorial(d + 1)) * math.exp(R)
    tail_rel = tail_abs_over_min_exp * math.exp(R)
    red_factor = math.expm1(dr) if dr < 1.0 else math.inf
    round_rel = (2 * (d + 1) + 10) * DD_REL
    return tail_rel + red_factor + round_rel


def _exp_cert(x: Halo, level: int) -> tuple[Halo, float, str]:
    val = h_exp(x, level)
    return val, _exp_relative_bound(x, level), "relative"


def _log_abs_bound(x: Halo, level: int) -> float:
    if x.sign() <= 0:
        return math.inf
    n_terms = _LOG_TERMS[level]
    # m2 = 2*(x.hi+x.lo), z = (m2-1)/(m2+1); reproduce the stored z.
    m2 = Halo(x.hi, x.lo, 1)
    z = (m2 - Halo.from_float(1.0)) / (m2 + Halo.from_float(1.0))
    z_abs = abs(z.to_float()) if abs(z.exp) < 100 else 1.0
    # z computation and Halo division rounding, plus safety.
    dz = DD_REL
    zB = min(1.0 / 3.0 + 1e-12, z_abs + dz)
    if zB >= 1.0:
        return math.inf
    # Series is 2 * sum_{k=0}^{N-1} z^(2k+1)/(2k+1); tail bounded by integral/geometric.
    tail = 2.0 * (zB ** (2 * n_terms + 1)) / ((2 * n_terms + 1) * (1.0 - zB * zB))
    # Error from z error through 2/(1-z^2) and the exponent*ln2 term.
    z_err = 2.0 * dz / (1.0 - zB * zB)
    E = abs(x.exp - 1)
    ln2_err = max(1, E) * 0.7 * CONST_REL
    round_abs = (2 * n_terms + 16) * DD_REL * (E * 0.7 + 1.0)
    return tail + z_err + ln2_err + round_abs


def _log_cert(x: Halo, level: int) -> tuple[Halo, float, str]:
    val = h_log(x, level)
    return val, _log_abs_bound(x, level), "absolute"


def _sin_cos_abs_bound(x: Halo, level: int, is_sin: bool) -> float:
    k, r, dr = _k_and_r_trig(x)
    if not math.isfinite(dr):
        return math.inf
    r_abs = abs(r.to_float()) if abs(r.exp) < 100 else math.inf
    if not math.isfinite(r_abs):
        return math.inf
    R = r_abs + dr
    if R > 2.0:
        return math.inf
    d = _SIN_DEG[level] if is_sin else _COS_DEG[level]
    tail = R ** (d + 1) / math.factorial(d + 1)
    # Effect of the range-reduction error on the function value.
    red_effect = dr
    # Polynomial rounding, bounded by (ops * DD_REL) * sum |terms| <= exp(R).
    round_abs = (2 * (d + 1) + 12) * DD_REL * math.exp(R)
    return tail + red_effect + round_abs


def _sin_cert(x: Halo, level: int) -> tuple[Halo, float, str]:
    return h_sin(x, level), _sin_cos_abs_bound(x, level, True), "absolute"


def _cos_cert(x: Halo, level: int) -> tuple[Halo, float, str]:
    return h_cos(x, level), _sin_cos_abs_bound(x, level, False), "absolute"


def _root_cert(x: Halo, n: int, level: int) -> tuple[Halo, float, str]:
    val = h_root(x, n, level)
    if x.is_zero() or n == 1:
        return val, 0.0, "absolute"
    delta = ROOT_DELTA[level]
    r = abs(val).to_fraction()
    if r == 0:
        return val, math.inf, "absolute"
    a = abs(x.to_fraction())
    lo = r * (1 - Fraction(delta))
    hi = r * (1 + Fraction(delta))
    if lo <= 0:
        return val, math.inf, "absolute"
    # Exact rational bracket check; monotone t -> t^n on positive reals.
    if lo ** n <= a <= hi ** n:
        bound = abs(val.to_float()) * delta
        return val, bound, "absolute"
    # Fixed fallback factors, written out flat (no loop).
    for label, d2 in (("16", delta * 16.0), ("256", delta * 256.0), ("4096", delta * 4096.0)):
        lo2 = r * (1 - Fraction(d2))
        hi2 = r * (1 + Fraction(d2))
        if lo2 > 0 and lo2 ** n <= a <= hi2 ** n:
            return val, abs(val.to_float()) * d2, "absolute"
    return val, math.inf, "absolute"


def certify_primitive(name: str, x: Halo, level: int = 3, n: int = 2):
    """Return (Halo value, error bound, bound kind) for a primitive at x.

    kind is "relative" for exp and "absolute" for log/sin/cos/root.  An
    infinite bound means the certificate could not be issued.
    """
    if level not in (1, 2, 3, 4):
        raise ValueError("level must be 1, 2, 3 or 4")
    if name == "exp":
        return _exp_cert(x, level)
    if name == "log":
        return _log_cert(x, level)
    if name == "sin":
        return _sin_cert(x, level)
    if name == "cos":
        return _cos_cert(x, level)
    if name == "root":
        return _root_cert(x, n, level)
    raise ValueError(f"no certificate rule for {name!r}")
