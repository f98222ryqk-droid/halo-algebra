"""Shared test helpers.  Reference values use Decimal at 90 digits."""
from __future__ import annotations

from decimal import Decimal, ROUND_FLOOR, getcontext
import inspect
import math

from halo.scalar import Halo
from halo.form import Form
import halo.elementary as elementary
import halo.evaluate as evaluate_mod

getcontext().prec = 90

PI_DEC = Decimal(
    "3.14159265358979323846264338327950288419716939937510582097494459230781640628620899"
)


def dec_of_halo(h: Halo) -> Decimal:
    f = h.to_fraction()
    return Decimal(f.numerator) / Decimal(f.denominator)


def dec_of_float(x: float) -> Decimal:
    return Decimal.from_float(float(x))


def rel_err_halo(h: Halo, ref: Decimal) -> float:
    val = dec_of_halo(h)
    if ref == 0:
        return float(abs(val))
    return float(abs(val - ref) / abs(ref))


def rel_err_decimal(val: Decimal, ref: Decimal) -> float:
    if ref == 0:
        return float(abs(val))
    return float(abs(val - ref) / abs(ref))


def fmt(x: float) -> str:
    if x == 0:
        return "0"
    return f"{x:.3e}"


def d_exp(x: Decimal) -> Decimal:
    return x.exp()


def d_log(x: Decimal) -> Decimal:
    return x.ln()


def _reduce_2pi(x: Decimal) -> Decimal:
    k = (x / (2 * PI_DEC)).to_integral_value(rounding=ROUND_FLOOR)
    return x - k * 2 * PI_DEC


def d_sin(x: Decimal) -> Decimal:
    r = _reduce_2pi(x)
    term = r
    total = r
    k = 1
    while True:
        term = -term * r * r / Decimal((2 * k) * (2 * k + 1))
        total += term
        if abs(term) < Decimal("1e-85"):
            break
        k += 1
    return total


def d_cos(x: Decimal) -> Decimal:
    r = _reduce_2pi(x)
    term = Decimal(1)
    total = Decimal(1)
    k = 1
    while True:
        term = -term * r * r / Decimal((2 * k - 1) * (2 * k))
        total += term
        if abs(term) < Decimal("1e-85"):
            break
        k += 1
    return total


def d_root(x: Decimal, n: int) -> Decimal:
    """Positive n-th root via exp(ln(x)/n)."""
    return (x.ln() / Decimal(n)).exp()


def tree_nodes(form: Form) -> int:
    """Size of the unfolded expression tree (counts shared nodes each time)."""
    return 1 + sum(tree_nodes(c) for c in form.args)


def branch_sites() -> int:
    """Rough count of value-dependent `if` sites in the primitive/eval layers."""
    total = 0
    for mod in (elementary, evaluate_mod):
        src = inspect.getsource(mod)
        total += sum(1 for line in src.splitlines()
                     if line.lstrip().startswith("if ") or " if " in line and "else" in line)
    return total


def close(a: float, b: float, rel: float = 1e-25, abs_tol: float = 1e-300) -> bool:
    return abs(a - b) <= max(abs_tol, rel * max(abs(a), abs(b)))
