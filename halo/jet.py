"""Local Taylor jets for Halo forms.

A jet of order m at a point a is the truncated series

    f(a + t) = c0 + c1 t + ... + cm t**m + O(t**(m+1)).

Jets give exact (to Halo precision) derivatives.  Series division first
removes common powers of t, so removable 0/0 singularities evaluate through
their analytic extension.  Non-smooth points (abs at 0, floor at an integer,
a genuine pole) raise DomainError.

This module handles analytic and meromorphic germs.  It does not handle
logarithmic germs such as x*log(x) at 0 or x**x at 0; those are listed in
LIMITS.md.
"""
from __future__ import annotations

from fractions import Fraction
import math
from typing import Any, Mapping, Optional

from .scalar import Halo, ZERO, ONE
from .form import Form
from .elementary import (
    DomainError, h_exp, h_log, h_sin_cos, h_root,
)
from .evaluate import evaluate


def _h(x: Any) -> Halo:
    if isinstance(x, Halo):
        return x
    if isinstance(x, Fraction):
        return Halo.from_fraction(x)
    return Halo.from_float(x)


class Jet:
    __slots__ = ("coeffs", "order")

    def __init__(self, coeffs, order: Optional[int] = None):
        if order is None:
            order = len(coeffs) - 1
        if order < 0:
            raise ValueError("negative jet order")
        c = list(coeffs[: order + 1])
        while len(c) < order + 1:
            c.append(ZERO)
        self.coeffs = tuple(c)
        self.order = order

    @staticmethod
    def constant(c: Any, order: int) -> "Jet":
        return Jet([_h(c)] + [ZERO] * order, order)

    @staticmethod
    def variable(v: Any, order: int) -> "Jet":
        coeffs = [_h(v)] + ([ONE] if order >= 1 else [])
        return Jet(coeffs, order)

    def __repr__(self):
        return f"Jet({self.coeffs!r}, order={self.order})"

    def __neg__(self):
        return Jet([-c for c in self.coeffs], self.order)

    def __add__(self, other: "Jet") -> "Jet":
        if not isinstance(other, Jet):
            other = Jet.constant(other, self.order)
        return Jet([a + b for a, b in zip(self.coeffs, other.coeffs)], self.order)

    def __sub__(self, other: "Jet") -> "Jet":
        if not isinstance(other, Jet):
            other = Jet.constant(other, self.order)
        return Jet([a - b for a, b in zip(self.coeffs, other.coeffs)], self.order)

    def __mul__(self, other: "Jet") -> "Jet":
        if not isinstance(other, Jet):
            other = Jet.constant(other, self.order)
        m = self.order
        out = [ZERO] * (m + 1)
        for i in range(m + 1):
            ai = self.coeffs[i]
            if ai.is_zero():
                continue
            for j in range(m + 1 - i):
                out[i + j] = out[i + j] + ai * other.coeffs[j]
        return Jet(out, m)

    def scale(self, c: Any) -> "Jet":
        c = _h(c)
        return Jet([c * x for x in self.coeffs], self.order)


def jet_div(a: Jet, b: Jet) -> Jet:
    order = a.order
    cb = b.coeffs
    ca = a.coeffs
    nb = next((i for i, x in enumerate(cb) if not x.is_zero()), None)
    na = next((i for i, x in enumerate(ca) if not x.is_zero()), None)
    if nb is None:
        raise DomainError("division by a zero series")
    if na is None:
        return Jet([ZERO] * (order + 1), order)
    if na < nb:
        raise DomainError("pole: numerator vanishes to lower order than denominator")
    shift = na - nb
    if shift > order:
        return Jet([ZERO] * (order + 1), order)
    maxk = order - shift
    # A = numerator / t**na, B = denominator / t**nb; both have nonzero c0.
    B0 = cb[nb]
    c = [ZERO] * (maxk + 1)
    for k in range(maxk + 1):
        acc = ca[na + k] if (na + k) <= order else ZERO
        for j in range(1, k + 1):
            bj = cb[nb + j] if (nb + j) <= order else ZERO
            if not bj.is_zero():
                acc = acc - bj * c[k - j]
        c[k] = acc / B0
    out = [ZERO] * (order + 1)
    for k in range(maxk + 1):
        out[shift + k] = c[k]
    return Jet(out, order)


def _v_off(u: Jet, u0: Halo) -> Jet:
    """u - u0 as a jet with zero constant term."""
    c = list(u.coeffs)
    c[0] = ZERO
    return Jet(c, u.order)


def _series_eval(coeffs: list[Halo], v: Jet) -> Jet:
    """sum coeffs[k] * v**k, where v has zero constant term."""
    order = v.order
    total = Jet([ZERO] * (order + 1), order)
    power = Jet([ONE] + [ZERO] * order, order)
    for k, ck in enumerate(coeffs):
        if k > order:
            break
        if not ck.is_zero():
            total = total + power.scale(ck)
        if k != len(coeffs) - 1:
            power = power * v
    return total


def _const_series(v: Jet, func) -> Jet:
    order = v.order
    vals = []
    for k in range(order + 1):
        vals.append(_h(func(k)))
    return _series_eval(vals, v)


def jet_exp(u: Jet) -> Jet:
    order = u.order
    u0 = u.coeffs[0]
    v = _v_off(u, u0)
    # exp(u0 + v) = exp(u0) * sum v**k / k!
    inv_fact = [ONE]
    f = 1
    for k in range(1, order + 1):
        f *= k
        inv_fact.append(Halo.from_fraction(Fraction(1, f)))
    return _series_eval(inv_fact, v).scale(h_exp(u0))


def jet_log(u: Jet) -> Jet:
    order = u.order
    u0 = u.coeffs[0]
    if u0.sign() <= 0:
        raise DomainError("log jet needs a positive constant term")
    v = _v_off(u, u0)
    z = Jet([c / u0 for c in v.coeffs], order)
    # log(u0) + sum_{k>=1} (-1)**(k+1) z**k / k
    coeffs = [ZERO]
    for k in range(1, order + 1):
        c = Halo.from_fraction(Fraction((-1) ** (k + 1), k))
        coeffs.append(c)
    out = _series_eval(coeffs, z)
    c = list(out.coeffs)
    c[0] = c[0] + h_log(u0)
    return Jet(c, order)


def jet_sin_cos(u: Jet) -> tuple[Jet, Jet]:
    order = u.order
    u0 = u.coeffs[0]
    s0, c0 = h_sin_cos(u0)
    v = _v_off(u, u0)
    # sin(v), cos(v)
    sin_coeffs = [ZERO] * (order + 1)
    cos_coeffs = [ZERO] * (order + 1)
    fact = 1
    for k in range(0, order + 1):
        if k > 0:
            fact *= k
        if k % 2 == 1:
            j = (k - 1) // 2
            sin_coeffs[k] = Halo.from_fraction(Fraction((-1) ** j, fact))
        else:
            j = k // 2
            cos_coeffs[k] = Halo.from_fraction(Fraction((-1) ** j, fact))
    sin_v = _series_eval(sin_coeffs, v)
    cos_v = _series_eval(cos_coeffs, v)
    s = cos_v.scale(s0) + sin_v.scale(c0)
    c = cos_v.scale(c0) - sin_v.scale(s0)
    return s, c


def jet_pow_int(u: Jet, n: int) -> Jet:
    order = u.order
    if n == 0:
        return Jet.constant(ONE, order)
    if n < 0:
        return jet_div(Jet.constant(ONE, order), jet_pow_int(u, -n))
    result = Jet([ONE] + [ZERO] * order, order)
    base = u
    k = n
    while k:
        if k & 1:
            result = result * base
        k >>= 1
        if k:
            base = base * base
    return result


def jet_root(u: Jet, n: int) -> Jet:
    order = u.order
    if n == 1:
        return u
    u0 = u.coeffs[0]
    if u0.is_zero():
        raise DomainError("root jet at a zero constant term is not analytic here")
    r0 = h_root(u0, n)
    v = _v_off(u, u0)
    z = Jet([c / u0 for c in v.coeffs], order)
    alpha = Fraction(1, n)
    coeffs: list[Halo] = []
    binom = Fraction(1)
    for k in range(order + 1):
        if k > 0:
            binom = binom * (alpha - (k - 1)) / k
        coeffs.append(Halo.from_fraction(binom))
    return _series_eval(coeffs, z).scale(r0)


def _jet_constant_from_value(f: Form, env: Mapping[str, Any], level: int, order: int) -> Jet:
    val = evaluate(f, env, level)
    return Jet.constant(val, order)


def _jet_eval(form: Form, point_name: str, point: Halo, order: int,
              env: Mapping[str, Any], level: int,
              memo: dict[Form, Jet]) -> Jet:
    if form in memo:
        return memo[form]
    op = form.op
    if op == "const":
        ans = Jet.constant(form.value, order)
    elif op == "var":
        if form.param == point_name:
            ans = Jet.variable(point, order)
        elif form.param in env:
            ans = Jet.constant(_h(env[form.param]), order)
        else:
            raise KeyError(f"no value for variable {form.param!r}")
    elif op == "add":
        ans = (_jet_eval(form.args[0], point_name, point, order, env, level, memo)
               + _jet_eval(form.args[1], point_name, point, order, env, level, memo))
    elif op == "mul":
        ans = (_jet_eval(form.args[0], point_name, point, order, env, level, memo)
               * _jet_eval(form.args[1], point_name, point, order, env, level, memo))
    elif op == "fma":
        ans = (_jet_eval(form.args[0], point_name, point, order, env, level, memo)
               * _jet_eval(form.args[1], point_name, point, order, env, level, memo)
               + _jet_eval(form.args[2], point_name, point, order, env, level, memo))
    elif op == "div":
        ans = jet_div(_jet_eval(form.args[0], point_name, point, order, env, level, memo),
                      _jet_eval(form.args[1], point_name, point, order, env, level, memo))
    elif op == "pow":
        ans = jet_pow_int(_jet_eval(form.args[0], point_name, point, order, env, level, memo),
                          form.param)
    elif op == "exp":
        ans = jet_exp(_jet_eval(form.args[0], point_name, point, order, env, level, memo))
    elif op == "log":
        ans = jet_log(_jet_eval(form.args[0], point_name, point, order, env, level, memo))
    elif op == "sin":
        ans = jet_sin_cos(_jet_eval(form.args[0], point_name, point, order, env, level, memo))[0]
    elif op == "cos":
        ans = jet_sin_cos(_jet_eval(form.args[0], point_name, point, order, env, level, memo))[1]
    elif op == "root":
        ans = jet_root(_jet_eval(form.args[0], point_name, point, order, env, level, memo),
                       form.param)
    elif op == "abs":
        u = _jet_eval(form.args[0], point_name, point, order, env, level, memo)
        s = u.coeffs[0].sign()
        if s > 0:
            ans = u
        elif s < 0:
            ans = -u
        elif all(c.is_zero() for c in u.coeffs):
            ans = u
        else:
            raise DomainError("abs is not analytic at a zero crossing")
    elif op in ("min", "max"):
        a = _jet_eval(form.args[0], point_name, point, order, env, level, memo)
        b = _jet_eval(form.args[1], point_name, point, order, env, level, memo)
        c0a, c0b = a.coeffs[0], b.coeffs[0]
        if c0a == c0b:
            if a.coeffs == b.coeffs:
                ans = a
            else:
                raise DomainError(f"{op} is not analytic where its arguments tie")
        else:
            pick_a = (c0a < c0b) if op == "min" else (c0a > c0b)
            ans = a if pick_a else b
    elif op == "floor":
        u = _jet_eval(form.args[0], point_name, point, order, env, level, memo)
        f = u.coeffs[0].floor()
        if u.coeffs[0] == f:
            raise DomainError("floor is not continuous at an integer")
        ans = Jet.constant(f, order)
    elif op == "mod":
        a = _jet_eval(form.args[0], point_name, point, order, env, level, memo)
        b = _jet_eval(form.args[1], point_name, point, order, env, level, memo)
        q = jet_div(a, b)
        f = q.coeffs[0].floor()
        if q.coeffs[0] == f:
            raise DomainError("mod is not continuous at a multiple of its divisor")
        ans = a - b.scale(f)
    elif op == "integral":
        ans = _jet_constant_from_value(form, {**dict(env), point_name: point}, level, order)
    elif op == "iterate":
        raise DomainError("nonlinear iterate has no jet in this algebra")
    elif op == "iterate2":
        raise DomainError("complex-root iterate2 has no jet in this algebra")
    else:
        raise ValueError(f"unknown form op {op!r}")
    memo[form] = ans
    return ans


def jet_eval(form: Form, var: Any, point: Any, order: int = 6,
             env: Optional[Mapping[str, Any]] = None, level: int = 3) -> Jet:
    """Taylor jet of form with respect to var at point."""
    if isinstance(var, Form):
        if var.op != "var":
            raise ValueError("var must be a variable form or a name")
        name = var.param
    else:
        name = str(var)
    return _jet_eval(form, name, _h(point), order, env or {}, level, {})


def limit(form: Form, var: Any, point: Any, order: int = 8,
          env: Optional[Mapping[str, Any]] = None, level: int = 3) -> Halo:
    """Limit value at a removable singularity via the analytic jet."""
    return jet_eval(form, var, point, order, env, level).coeffs[0]


def derivative(form: Form, var: Any, point: Any, env: Optional[Mapping[str, Any]] = None,
               level: int = 3) -> Halo:
    """First derivative at a point."""
    return jet_eval(form, var, point, 1, env, level).coeffs[1]


def nth_derivative(form: Form, var: Any, point: Any, n: int,
                   env: Optional[Mapping[str, Any]] = None, level: int = 3) -> Halo:
    """n-th derivative at a point."""
    if n < 0:
        raise ValueError("derivative order must be non-negative")
    # jet_eval returns Taylor coefficient c_n = f^(n)/n!.
    return jet_eval(form, var, point, n, env, level).coeffs[n] * Halo.from_int(math.factorial(n))
