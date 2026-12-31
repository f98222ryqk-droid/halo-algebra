"""Interval bounds and Lipschitz constants for Halo forms.

Intervals are conservative float64 enclosures with one-ulp outward rounding.
The derivative form is built by the form algebra itself, then enclosed by the
same interval evaluator.  A bound is a proof relative to the interval rules
and float64 rounding; tests also check it by random sampling.
"""
from __future__ import annotations

from dataclasses import dataclass
from fractions import Fraction
import math
from typing import Any, Mapping, Optional

from .form import Form, DEFAULT_ALGEBRA, ONE, ZERO
from .elementary import DomainError, h_root
from .rounding import directed_pair, classify_float


class IntervalError(DomainError):
    pass


def _widen(lo: float, hi: float) -> tuple[float, float]:
    if math.isfinite(lo):
        lo = math.nextafter(lo, -math.inf)
    if math.isfinite(hi):
        hi = math.nextafter(hi, math.inf)
    return lo, hi


@dataclass(frozen=True)
class Interval:
    lo: float
    hi: float
    lo_round: str = "exact"
    hi_round: str = "exact"
    lo_case: str = "normal"
    hi_case: str = "normal"
    rounding: str = "directed_exact"

    def __post_init__(self):
        if math.isnan(self.lo) or math.isnan(self.hi):
            raise IntervalError("NaN interval")
        if self.lo > self.hi:
            raise IntervalError(f"reversed interval [{self.lo}, {self.hi}]")

    @staticmethod
    def point(x: Any) -> "Interval":
        x = float(x)
        return Interval(x, x, "exact", "exact", classify_float(x), classify_float(x), "exact")

    def rounding_record(self) -> dict:
        return dict(lo_round=self.lo_round, hi_round=self.hi_round,
                    lo_case=self.lo_case, hi_case=self.hi_case,
                    rounding=self.rounding)

    def __contains__(self, x: float) -> bool:
        return self.lo <= x <= self.hi

    def __repr__(self):
        return f"[{self.lo:.17g}, {self.hi:.17g}]"


def _w(lo: float, hi: float) -> Interval:
    lo, hi = _widen(lo, hi)
    return Interval(lo, hi, "guarded_approx", "guarded_approx",
                    classify_float(lo), classify_float(hi), "guarded_approx")


def _directed(rlo: Fraction, rhi: Fraction) -> Interval:
    dlo, dhi = directed_pair(rlo, rhi)
    return Interval(dlo.value, dhi.value, dlo.direction, dhi.direction,
                    dlo.value_case, dhi.value_case, "directed_exact")


def _all_finite(*xs: float) -> bool:
    return all(math.isfinite(x) for x in xs)


def iadd(a: Interval, b: Interval) -> Interval:
    if _all_finite(a.lo, a.hi, b.lo, b.hi):
        return _directed(Fraction.from_float(a.lo) + Fraction.from_float(b.lo),
                         Fraction.from_float(a.hi) + Fraction.from_float(b.hi))
    return _w(a.lo + b.lo, a.hi + b.hi)


def isub(a: Interval, b: Interval) -> Interval:
    if _all_finite(a.lo, a.hi, b.lo, b.hi):
        return _directed(Fraction.from_float(a.lo) - Fraction.from_float(b.hi),
                         Fraction.from_float(a.hi) - Fraction.from_float(b.lo))
    return _w(a.lo - b.hi, a.hi - b.lo)


def imul(a: Interval, b: Interval) -> Interval:
    if _all_finite(a.lo, a.hi, b.lo, b.hi):
        vals = [Fraction.from_float(a.lo) * Fraction.from_float(b.lo),
                Fraction.from_float(a.lo) * Fraction.from_float(b.hi),
                Fraction.from_float(a.hi) * Fraction.from_float(b.lo),
                Fraction.from_float(a.hi) * Fraction.from_float(b.hi)]
        return _directed(min(vals), max(vals))
    vals = [a.lo * b.lo, a.lo * b.hi, a.hi * b.lo, a.hi * b.hi]
    if any(math.isnan(v) for v in vals):
        # 0 * inf: keep a conservative unbounded enclosure.
        return Interval(-math.inf, math.inf)
    return _w(min(vals), max(vals))


def idiv(a: Interval, b: Interval) -> Interval:
    if b.lo <= 0.0 <= b.hi:
        raise IntervalError("interval division by an interval containing zero")
    if _all_finite(a.lo, a.hi, b.lo, b.hi) and b.lo != 0.0 and b.hi != 0.0:
        vals = [Fraction.from_float(a.lo) / Fraction.from_float(b.lo),
                Fraction.from_float(a.lo) / Fraction.from_float(b.hi),
                Fraction.from_float(a.hi) / Fraction.from_float(b.lo),
                Fraction.from_float(a.hi) / Fraction.from_float(b.hi)]
        return _directed(min(vals), max(vals))
    vals = [a.lo / b.lo, a.lo / b.hi, a.hi / b.lo, a.hi / b.hi]
    return _w(min(vals), max(vals))


def ipow(a: Interval, n: int) -> Interval:
    if n == 0:
        return Interval(1.0, 1.0)
    if n < 0:
        return _ipow_neg(a, n)
    if n % 2 == 0:
        # Even powers are non-negative; use the absolute-value interval.
        maxabs = max(abs(a.lo), abs(a.hi))
        if a.lo <= 0.0 <= a.hi:
            base = Interval(0.0, maxabs)
        else:
            base = Interval(min(abs(a.lo), abs(a.hi)), maxabs)
        return _ipow_pos(base, n)
    return _ipow_pos(a, n)


def _ipow_pos(a: Interval, n: int) -> Interval:
    result = Interval(1.0, 1.0)
    base = a
    k = n
    while k:
        if k & 1:
            result = imul(result, base)
        k >>= 1
        if k:
            base = imul(base, base)
    return result


def _ipow_neg(a: Interval, n: int) -> Interval:
    return idiv(Interval(1.0, 1.0), _ipow_pos(a, -n))


def _float_root(x: float, n: int) -> float:
    if x == 0.0:
        return 0.0
    if x < 0:
        if n % 2 == 0:
            raise IntervalError("even root of a negative endpoint")
        return -((-x) ** (1.0 / n))
    return x ** (1.0 / n)


def iroot(a: Interval, n: int) -> Interval:
    if n == 1:
        return a
    if n % 2 == 0:
        if a.hi < 0.0:
            raise IntervalError("even root of a negative interval")
        lo = 0.0 if a.lo <= 0.0 else _float_root(a.lo, n)
        hi = _float_root(a.hi, n)
        return _w(lo, hi)
    return _w(_float_root(a.lo, n), _float_root(a.hi, n))


def _sin_interval(a: Interval) -> Interval:
    if a.hi - a.lo >= 2 * math.pi:
        return Interval(-1.0, 1.0)
    vals = [math.sin(a.lo), math.sin(a.hi)]
    # Maxima at pi/2 + 2*pi*k, minima at -pi/2 + 2*pi*k.
    k0 = math.ceil((a.lo - math.pi / 2) / (2 * math.pi))
    if a.lo <= math.pi / 2 + 2 * math.pi * k0 <= a.hi:
        vals.append(1.0)
    k1 = math.ceil((a.lo + math.pi / 2) / (2 * math.pi))
    if a.lo <= -math.pi / 2 + 2 * math.pi * k1 <= a.hi:
        vals.append(-1.0)
    return _w(min(vals), max(vals))


def _cos_interval(a: Interval) -> Interval:
    return _sin_interval(Interval(a.lo + math.pi / 2, a.hi + math.pi / 2))


def _exp_interval(a: Interval) -> Interval:
    def e(x):
        if x > 709.78:
            return math.inf
        if x < -745.2:
            return 0.0
        return math.exp(x)
    return _w(e(a.lo), e(a.hi))


def _log_interval(a: Interval) -> Interval:
    if a.lo <= 0.0:
        raise IntervalError("log interval with non-positive lower bound")
    return _w(math.log(a.lo), math.log(a.hi))


def _interval_eval(form: Form, var_name: str, box: Mapping[str, Interval],
                   level: int, memo: dict[Form, Interval]) -> Interval:
    if form in memo:
        return memo[form]
    op = form.op
    if op == "const":
        ans = Interval.point(form.value.to_float())
    elif op == "var":
        if form.param in box:
            ans = box[form.param]
        else:
            raise KeyError(f"no interval for variable {form.param!r}")
    elif op == "add":
        ans = iadd(_interval_eval(form.args[0], var_name, box, level, memo),
                   _interval_eval(form.args[1], var_name, box, level, memo))
    elif op == "mul":
        ans = imul(_interval_eval(form.args[0], var_name, box, level, memo),
                   _interval_eval(form.args[1], var_name, box, level, memo))
    elif op == "fma":
        ans = iadd(imul(_interval_eval(form.args[0], var_name, box, level, memo),
                        _interval_eval(form.args[1], var_name, box, level, memo)),
                   _interval_eval(form.args[2], var_name, box, level, memo))
    elif op == "div":
        ans = idiv(_interval_eval(form.args[0], var_name, box, level, memo),
                   _interval_eval(form.args[1], var_name, box, level, memo))
    elif op == "pow":
        ans = ipow(_interval_eval(form.args[0], var_name, box, level, memo), form.param)
    elif op == "exp":
        ans = _exp_interval(_interval_eval(form.args[0], var_name, box, level, memo))
    elif op == "log":
        ans = _log_interval(_interval_eval(form.args[0], var_name, box, level, memo))
    elif op == "sin":
        ans = _sin_interval(_interval_eval(form.args[0], var_name, box, level, memo))
    elif op == "cos":
        ans = _cos_interval(_interval_eval(form.args[0], var_name, box, level, memo))
    elif op == "root":
        ans = iroot(_interval_eval(form.args[0], var_name, box, level, memo), form.param)
    elif op == "abs":
        u = _interval_eval(form.args[0], var_name, box, level, memo)
        if u.lo <= 0.0 <= u.hi:
            ans = Interval(0.0, max(abs(u.lo), abs(u.hi)))
        else:
            ans = Interval(min(abs(u.lo), abs(u.hi)), max(abs(u.lo), abs(u.hi)))
    elif op == "min":
        a = _interval_eval(form.args[0], var_name, box, level, memo)
        b = _interval_eval(form.args[1], var_name, box, level, memo)
        ans = _w(min(a.lo, b.lo), min(a.hi, b.hi))
    elif op == "max":
        a = _interval_eval(form.args[0], var_name, box, level, memo)
        b = _interval_eval(form.args[1], var_name, box, level, memo)
        ans = _w(max(a.lo, b.lo), max(a.hi, b.hi))
    elif op == "floor":
        u = _interval_eval(form.args[0], var_name, box, level, memo)
        ans = Interval(float(math.floor(u.lo)), float(math.floor(u.hi)))
    elif op == "mod":
        a = _interval_eval(form.args[0], var_name, box, level, memo)
        b = _interval_eval(form.args[1], var_name, box, level, memo)
        if b.lo <= 0.0 <= b.hi:
            raise IntervalError("mod by interval containing zero")
        if b.lo > 0:
            ans = _w(0.0, b.hi)
        else:
            ans = _w(b.lo, 0.0)
    elif op == "integral":
        lo = _interval_eval(form.args[1], var_name, box, level, memo)
        hi = _interval_eval(form.args[2], var_name, box, level, memo)
        # Enclose the integrand on the hull of possible integration points.
        hull = Interval(min(lo.lo, hi.lo), max(lo.hi, hi.hi))
        child_box = dict(box)
        child_box[form.param] = hull
        f_iv = _interval_eval(form.args[0], form.param, child_box, level, {})
        width = isub(hi, lo)
        ans = imul(f_iv, width)
    elif op == "iterate":
        step, x0f = form.args
        vname, n = form.param
        x = _interval_eval(x0f, var_name, box, level, memo)
        v = DEFAULT_ALGEBRA.var(vname)
        df = differentiate(step, v)
        for _ in range(n):
            if not (math.isfinite(x.lo) and math.isfinite(x.hi)):
                x = Interval(-math.inf, math.inf)
                break
            m = 0.5 * x.lo + 0.5 * x.hi
            child = dict(box)
            child[vname] = Interval.point(m)
            fm = _interval_eval(step, vname, child, level, {})
            dbox = dict(box)
            dbox[vname] = x
            dI = _interval_eval(df, vname, dbox, level, {})
            delta = Interval(x.lo - m, x.hi - m)
            x = iadd(fm, imul(dI, delta))
        ans = x
    elif op == "iterate2":
        raise IntervalError("complex-root iterate2 has no interval rule")
    else:
        raise ValueError(f"unknown form op {op!r}")
    memo[form] = ans
    return ans


def interval_eval(form: Form, box: Mapping[str, Interval], level: int = 3) -> Interval:
    """Enclose form over a variable box."""
    if level not in (1, 2, 3, 4):
        raise ValueError("level must be 1, 2, 3 or 4")
    return _interval_eval(form, "", dict(box), level, {})


def differentiate(form: Form, var: Form) -> Form:
    """Symbolic derivative form for smooth primitives.

    Raises IntervalError for non-smooth primitives (abs, min, max, floor,
    mod) and for forms the bounded rule set does not differentiate.
    """
    alg = DEFAULT_ALGEBRA
    memo: dict[Form, Form] = {}

    def d(f: Form) -> Form:
        if f in memo:
            return memo[f]
        op = f.op
        if op == "const":
            ans = alg.const(ZERO)
        elif op == "var":
            ans = alg.const(ONE if f is var else ZERO)
        elif op == "add":
            ans = alg.add(d(f.args[0]), d(f.args[1]))
        elif op == "mul":
            a, b = f.args
            ans = alg.add(alg.mul(d(a), b), alg.mul(a, d(b)))
        elif op == "fma":
            a, b, c = f.args
            ans = alg.add(alg.add(alg.mul(d(a), b), alg.mul(a, d(b))), d(c))
        elif op == "div":
            a, b = f.args
            # d(a/b) = (a' b - a b') / b**2
            ans = alg.div(alg.sub(alg.mul(d(a), b), alg.mul(a, d(b))), alg.pow(b, 2))
        elif op == "pow":
            a = f.args[0]
            n = f.param
            if n == 0:
                ans = alg.const(ZERO)
            else:
                ans = alg.mul(alg.mul(alg.const(n), alg.pow(a, n - 1)), d(a))
        elif op == "exp":
            a = f.args[0]
            ans = alg.mul(f, d(a))
        elif op == "log":
            a = f.args[0]
            ans = alg.div(d(a), a)
        elif op == "sin":
            a = f.args[0]
            ans = alg.mul(alg.cos(a), d(a))
        elif op == "cos":
            a = f.args[0]
            ans = alg.mul(-alg.sin(a), d(a))
        elif op == "root":
            a = f.args[0]
            n = f.param
            # d(root_n(a)) = a' / (n * root_n(a)**(n-1))
            ans = alg.div(d(a), alg.mul(alg.const(n), alg.pow(f, n - 1)))
        elif op == "abs":
            raise IntervalError("abs is not smooth; use a one-sided interval")
        elif op in ("min", "max", "floor", "mod"):
            raise IntervalError(f"{op} is not smooth; use a one-sided interval")
        elif op == "integral":
            # Constant in the outer variable if the whole integral syntax does
            # not contain it.  The general Leibniz rule is not implemented.
            if alg.independent(f, var):
                ans = alg.const(ZERO)
            else:
                raise IntervalError("Leibniz derivative of integral not implemented")
        else:
            raise IntervalError(f"no derivative rule for {op}")
        memo[f] = ans
        return ans

    return d(form)


def lipschitz_bound(form: Form, var: Form, box: Mapping[str, Interval],
                    level: int = 3) -> float:
    """Upper bound on |df/dvar| over box via interval evaluation."""
    df = differentiate(form, var)
    iv = interval_eval(df, box, level)
    return max(abs(iv.lo), abs(iv.hi))
