"""Computed quadrature certificates for the fixed Gauss-Legendre rules.

The n-point Gauss-Legendre error on [a,b] for f in C^{2n} is bounded by

    (b-a)^{2n+1} * (n!)^4 / ((2n+1) * ((2n)!)^3) * max |f^{(2n)}|

This module computes that bound from an explicit derivative bound, adds a
rounding pad for Halo constants and arithmetic, evaluates the fixed rule
through the normal evaluator, and reports actual error versus bound.

Only integrands with a supplied C^{2n} derivative bound are certified.  Root,
abs, step and singular integrands have no automatic bound here and are named
as uncertified.  Certificates are computed checks, not proof-assistant output.
"""
from __future__ import annotations

from decimal import Decimal, getcontext
from fractions import Fraction
import math

from halo.scalar import Halo
from halo.form import var, const, div, exp, log, sin, cos, integral
from halo.evaluate import evaluate
from halo.quadrature import gauss_legendre
from halo.certified import certify_primitive

getcontext().prec = 90
PI_DEC = Decimal("3.14159265358979323846264338327950288419716939937510582097494459230781640628620899")


def _gl_n(level: int) -> int:
    return 4 if level == 1 else (8 if level == 2 else 16)


def gl_error_coeff(n: int) -> float:
    """(n!)^4 / ((2n+1) * ((2n)!)^3) as a float (times [a,b] length factor)."""
    num = math.factorial(n) ** 4
    den = (2 * n + 1) * (math.factorial(2 * n) ** 3)
    return float(Fraction(num, den))


def quadrature_bound(n: int, a: float, b: float, deriv_bound: float, ref_mag: float) -> float:
    """Return a padded absolute error bound for the n-point rule on [a,b]."""
    trunc = ((b - a) ** (2 * n + 1)) * gl_error_coeff(n) * deriv_bound
    # Pad for 106-bit node/weight constants, Halo arithmetic and range scaling.
    pad = (16 * n + 128) * (2.0 ** -100) * max(1.0, ref_mag) * abs(b - a)
    return float(trunc) + pad


def _exp_neg_x2_deriv_bound(order: int) -> float:
    """Exact polynomial coefficient bound for |d^order exp(-x^2)| on [0,1]."""
    coeffs = [1]  # P_0(x) = 1; f^{(k)} = P_k(x) exp(-x^2)
    for _ in range(order):
        new = [0] * (len(coeffs) + 1)
        for i, c in enumerate(coeffs):
            if i > 0:
                new[i - 1] += i * c
            new[i + 1] += -2 * c
        coeffs = new
    # |x| <= 1 and exp(-x^2) <= 1 on [0,1].
    return float(sum(abs(c) for c in coeffs))


def _dec_sin(x: Decimal) -> Decimal:
    term = x
    total = x
    k = 1
    while True:
        term = -term * x * x / Decimal((2 * k) * (2 * k + 1))
        total += term
        if abs(term) < Decimal("1e-85"):
            return total
        k += 1


def _dec_cos(x: Decimal) -> Decimal:
    term = Decimal(1)
    total = Decimal(1)
    k = 1
    while True:
        term = -term * x * x / Decimal((2 * k - 1) * (2 * k))
        total += term
        if abs(term) < Decimal("1e-85"):
            return total
        k += 1


def _eval_err_exp(t: Halo, level: int) -> float:
    _, rel, _ = certify_primitive("exp", t, level)
    return math.exp(t.to_float()) * (rel + 1e-30)


def _eval_err_exp2(t: Halo, level: int) -> float:
    z = Halo.from_float(2.0) * t
    _, rel, _ = certify_primitive("exp", z, level)
    return math.exp(z.to_float()) * (rel + 1e-30) + 1e-29


def _eval_err_exp_neg_x2(t: Halo, level: int) -> float:
    z = -(t * t)
    _, rel, _ = certify_primitive("exp", z, level)
    return math.exp(z.to_float()) * (rel + 1e-30) + 1e-29


def _eval_err_trig(t: Halo, level: int) -> float:
    _, bnd, _ = certify_primitive("sin", t, level)
    return bnd + 1e-29


def _eval_err_cos(t: Halo, level: int) -> float:
    _, bnd, _ = certify_primitive("cos", t, level)
    return bnd + 1e-29


def _eval_err_plain(t: Halo, level: int) -> float:
    return 1e-29


def standard_cases():
    x = var("x")
    one = Decimal(1)
    return [
        dict(name="exp(x)", form=exp(x),
             ref=one.exp() - one,
             deriv=lambda n: math.e, eval_err=_eval_err_exp),
        dict(name="exp(2x)", form=exp(const(2.0) * x),
             ref=(Decimal(2).exp() - one) / Decimal(2),
             deriv=lambda n: (2.0 ** (2 * n)) * (Decimal(2).exp() ** 2).__float__(),
             eval_err=_eval_err_exp2),
        dict(name="sin(x)", form=sin(x),
             ref=one - _dec_cos(one),
             deriv=lambda n: 1.0, eval_err=_eval_err_trig),
        dict(name="cos(x)", form=cos(x),
             ref=_dec_sin(one),
             deriv=lambda n: 1.0, eval_err=_eval_err_cos),
        dict(name="1/(1+x)", form=div(const(1.0), const(1.0) + x),
             ref=Decimal(2).ln(),
             deriv=lambda n: float(math.factorial(2 * n)), eval_err=_eval_err_plain),
        dict(name="x^4", form=x ** 4,
             ref=Decimal(1) / Decimal(5),
             deriv=lambda n: 0.0 if 2 * n > 4 else float(math.factorial(4)),
             eval_err=_eval_err_plain),
        dict(name="exp(-x^2)", form=exp(-(x * x)),
             ref=Decimal("0.746824132812427025399467436131853005354499686812606329027654498958605327561772831497848429"),
             deriv=lambda n: _exp_neg_x2_deriv_bound(2 * n),
             eval_err=_eval_err_exp_neg_x2),
    ]


def _quad_nodes(level: int, a: float, b: float):
    nodes, weights = gauss_legendre(level)
    half = (Halo.from_float(b) - Halo.from_float(a)) / Halo.from_float(2.0)
    mid = (Halo.from_float(a) + Halo.from_float(b)) / Halo.from_float(2.0)
    return [(mid + half * xi, wi) for xi, wi in zip(nodes, weights)]


def certify_quadrature():
    """Run all standard cases at levels 1-4 and return records + summary."""
    records = []
    for case in standard_cases():
        for level in (1, 2, 3, 4):
            n = _gl_n(level)
            ref = case["ref"]
            val = evaluate(integral(case["form"], 0.0, 1.0, "x"), {}, level=level)
            f = val.to_fraction()
            got = abs(Decimal(f.numerator) / Decimal(f.denominator) - ref)
            actual = float(got)
            M = float(case["deriv"](n))
            trunc = quadrature_bound(n, 0.0, 1.0, M, abs(float(ref)))
            # Quadrature rule truncation + weighted node-evaluation error bound.
            eval_err = 0.0
            for t, w in _quad_nodes(level, 0.0, 1.0):
                eval_err += abs(float(w.to_float())) * case["eval_err"](t, level)
            bound = trunc + 0.5 * eval_err
            ratio = actual / bound if bound > 0 else float("inf")
            records.append(dict(case=case["name"], level=level, n=n, actual=actual,
                                bound=bound, trunc=trunc, eval_err=0.5 * eval_err,
                                ratio=ratio, certified=actual <= bound))
    worst = max(r["ratio"] for r in records)
    return dict(records=records, total=len(records),
                passed=sum(1 for r in records if r["certified"]),
                worst_ratio=worst)
