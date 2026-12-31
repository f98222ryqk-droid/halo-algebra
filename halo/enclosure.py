"""Mean-value enclosures for smooth iterates and the W04 evidence map.

A one-step mean-value interval uses f(m) + f'(X) (X - m) with m the midpoint
of the input box X.  For one dimension this is the mean-value form used by
halo.interval for an iterate node.  The vector form below is used for the
damped nonlinear oscillator in ENCLOSURE.md.
"""
from __future__ import annotations

import math
from typing import Callable, Sequence

from .interval import Interval, iadd, imul, isub, interval_eval, differentiate
from .form import DEFAULT_ALGEBRA, const, iterate, var


def _mid(x: Interval) -> float:
    return 0.5 * x.lo + 0.5 * x.hi


def mean_value_step_1d(f, df, x: Interval) -> Interval:
    """One mean-value interval step; f and df take and return Interval."""
    if not (math.isfinite(x.lo) and math.isfinite(x.hi)):
        return Interval(-math.inf, math.inf)
    m = _mid(x)
    fm = f(Interval.point(m))
    dI = df(x)
    delta = Interval(x.lo - m, x.hi - m)
    return iadd(fm, imul(dI, delta))


def logistic_step(x: Interval) -> Interval:
    r = Interval.point(3.7)
    one = Interval.point(1.0)
    return imul(imul(r, x), isub(one, x))


def logistic_deriv(x: Interval) -> Interval:
    # d/dx 3.7 x (1-x) = 3.7 (1 - 2x)
    r = Interval.point(3.7)
    two = Interval.point(2.0)
    return imul(r, isub(Interval.point(1.0), imul(two, x)))


def logistic_enclosure(n: int, x0: Interval | None = None) -> Interval:
    x = Interval.point(0.2) if x0 is None else x0
    for _ in range(n):
        x = mean_value_step_1d(logistic_step, logistic_deriv, x)
    return x


def oscillator_step(state: Sequence[Interval]) -> list[Interval]:
    """Damped Duffing oscillator, symplectic Euler with h=1/100, c=1/10, a=1/2."""
    x, v = state
    h = Interval.point(0.01)
    c = Interval.point(0.1)
    a = Interval.point(0.5)
    x3 = imul(imul(x, x), x)
    acc = isub(isub(imul(Interval.point(-1.0), x), imul(c, v)), imul(a, x3))
    nx = iadd(x, imul(h, v))
    nv = iadd(v, imul(h, acc))
    return [nx, nv]


def oscillator_jac(state: Sequence[Interval]) -> list[list[Interval]]:
    x, _v = state
    h = Interval.point(0.01)
    c = Interval.point(0.1)
    a = Interval.point(0.5)
    one = Interval.point(1.0)
    zero = Interval.point(0.0)
    # f1 = x + h v; f2 = v + h(-c v - x - a x^3)
    d2x = imul(Interval.point(-1.0), iadd(one, imul(imul(Interval.point(3.0), a), imul(x, x))))
    return [[one, h], [imul(h, d2x), isub(one, imul(h, c))]]


def mean_value_step_vec(f, jac, state: Sequence[Interval]) -> list[Interval]:
    if not all(math.isfinite(z.lo) and math.isfinite(z.hi) for z in state):
        return [Interval(-math.inf, math.inf) for _ in state]
    m = [_mid(z) for z in state]
    fm = f([Interval.point(q) for q in m])
    J = jac(state)
    delta = [Interval(z.lo - q, z.hi - q) for z, q in zip(state, m)]
    out = []
    for i in range(len(state)):
        acc = fm[i]
        for j in range(len(state)):
            acc = iadd(acc, imul(J[i][j], delta[j]))
        out.append(acc)
    return out


def oscillator_enclosure(n: int, x0: Interval | None = None,
                         v0: Interval | None = None) -> list[Interval]:
    state = [Interval.point(0.2) if x0 is None else x0,
             Interval.point(0.0) if v0 is None else v0]
    for _ in range(n):
        state = mean_value_step_vec(oscillator_step, oscillator_jac, state)
    return state


def interval_width(z: Interval) -> float:
    if not (math.isfinite(z.lo) and math.isfinite(z.hi)):
        return math.inf
    return z.hi - z.lo


# ---- W04 helpers: rational checks, checkpoints and failure boundary ----

from fractions import Fraction


def rational_interval(q: Fraction) -> Interval:
    """One-ulp outward float interval around an exact rational."""
    f = float(q)
    lo = hi = f
    if Fraction.from_float(f) < q:
        hi = math.nextafter(f, math.inf)
    elif Fraction.from_float(f) > q:
        lo = math.nextafter(f, -math.inf)
    return Interval(lo, hi)


def contains_rational(z: Interval, q: Fraction) -> bool:
    return Fraction.from_float(z.lo) <= q <= Fraction.from_float(z.hi)


def logistic_checkpoints(checkpoints=(1, 2, 4, 8, 16)) -> dict[int, Interval]:
    x = Interval.point(0.2)
    out = {}
    for k in range(1, max(checkpoints) + 1):
        x = mean_value_step_1d(logistic_step, logistic_deriv, x)
        if k in checkpoints:
            out[k] = x
    return out


def logistic_exact_check(n: int = 16) -> dict:
    """Propagate the exact rational logistic orbit from 1/5 and check it."""
    q = Fraction(1, 5)
    r = Fraction(37, 10)
    x = rational_interval(q)
    widths = {}
    all_ok = True
    for k in range(1, n + 1):
        q = r * q * (1 - q)
        x = mean_value_step_1d(logistic_step, logistic_deriv, x)
        ok = contains_rational(x, q)
        all_ok = all_ok and ok
        widths[k] = (interval_width(x), ok)
    return {"n": n, "all_contained": all_ok, "widths": widths,
            "last_value": q}


def logistic_failure(start_exact: bool = False) -> dict:
    """First step where width >= 1 (enclosure no longer local) or nonfinite."""
    x = rational_interval(Fraction(1, 5)) if start_exact else Interval.point(0.2)
    widths = []
    for k in range(1, 1001):
        x = mean_value_step_1d(logistic_step, logistic_deriv, x)
        w = interval_width(x)
        widths.append(w)
        if (not math.isfinite(w)) or w >= 1.0:
            return {"N": k, "width": w, "widths": widths}
    return {"N": None, "width": widths[-1], "widths": widths}


def geometric_growth(widths: Sequence[float]) -> float:
    vals = [w for w in widths if w > 0.0 and math.isfinite(w)]
    if len(vals) < 2:
        return math.inf if len(vals) == 1 else 1.0
    return math.exp(sum(math.log(vals[i] / vals[i - 1])
                        for i in range(1, len(vals))) / (len(vals) - 1))


def oscillator_exact_check(n: int = 10) -> dict:
    h, c, a = Fraction(1, 100), Fraction(1, 10), Fraction(1, 2)
    qx, qv = Fraction(1, 5), Fraction(0)
    sx = rational_interval(qx)
    sv = Interval.point(0.0)
    all_ok = True
    for _ in range(n):
        qx, qv = qx + h * qv, qv + h * (-qx - c * qv - a * qx ** 3)
        sx, sv = mean_value_step_vec(oscillator_step, oscillator_jac, [sx, sv])
        all_ok = all_ok and contains_rational(sx, qx) and contains_rational(sv, qv)
    return {"n": n, "all_contained": all_ok}


def oscillator_checkpoints(checkpoints=(1, 10, 100, 500, 1000)) -> dict[int, list[Interval]]:
    sx = rational_interval(Fraction(1, 5))
    sv = Interval.point(0.0)
    out = {}
    for k in range(1, max(checkpoints) + 1):
        sx, sv = mean_value_step_vec(oscillator_step, oscillator_jac, [sx, sv])
        if k in checkpoints:
            out[k] = [sx, sv]
    return out
