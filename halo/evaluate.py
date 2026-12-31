"""Evaluator for Halo forms.  Returns Halo numbers; all primitives are
fixed-schedule arithmetic (see elementary.py and quadrature.py).
"""
from __future__ import annotations

from typing import Any, Mapping, Optional

from .scalar import Halo, ZERO, ONE
from .form import Form
from .elementary import (
    DomainError, h_exp, h_log, h_sin, h_cos, h_root,
)
from .quadrature import gauss_legendre

HaloLike = Any


class NoClosedFormError(DomainError):
    """A nonlinear iterate node was reached; no closed form was derived."""


def _halo(x: Any) -> Halo:
    if isinstance(x, Halo):
        return x
    return Halo.from_float(x)


def _gauss(f: Form, var_name: str, a: Halo, b: Halo, env: Mapping[str, Any],
           level: int, memo_stack: tuple) -> Halo:
    nodes, weights = gauss_legendre(level)
    half = (b - a) / 2
    mid = (a + b) / 2
    total = ZERO
    for xi, wi in zip(nodes, weights):
        t = mid + half * xi
        child_env = dict(env)
        child_env[var_name] = t
        val = _eval(f, child_env, level, {})
        total = total + wi * val
    return total * half


def _eval(form: Form, env: Mapping[str, Any], level: int,
          memo: dict[Form, Halo]) -> Halo:
    if form in memo:
        return memo[form]
    op = form.op
    if op == "const":
        ans = form.value
    elif op == "var":
        if form.param not in env:
            raise KeyError(f"no value for variable {form.param!r}")
        ans = _halo(env[form.param])
    elif op == "add":
        ans = _eval(form.args[0], env, level, memo) + _eval(form.args[1], env, level, memo)
    elif op == "mul":
        ans = _eval(form.args[0], env, level, memo) * _eval(form.args[1], env, level, memo)
    elif op == "fma":
        ans = (_eval(form.args[0], env, level, memo) * _eval(form.args[1], env, level, memo)
               + _eval(form.args[2], env, level, memo))
    elif op == "div":
        den = _eval(form.args[1], env, level, memo)
        if den.is_zero():
            raise DomainError("division by zero (non-removable at this input)")
        ans = _eval(form.args[0], env, level, memo) / den
    elif op == "pow":
        base = _eval(form.args[0], env, level, memo)
        n = form.param
        if n < 0 and base.is_zero():
            raise DomainError("negative power of zero")
        ans = base.pow_int(n)
    elif op == "exp":
        ans = h_exp(_eval(form.args[0], env, level, memo), level)
    elif op == "log":
        ans = h_log(_eval(form.args[0], env, level, memo), level)
    elif op == "sin":
        ans = h_sin(_eval(form.args[0], env, level, memo), level)
    elif op == "cos":
        ans = h_cos(_eval(form.args[0], env, level, memo), level)
    elif op == "root":
        ans = h_root(_eval(form.args[0], env, level, memo), form.param, level)
    elif op == "abs":
        ans = abs(_eval(form.args[0], env, level, memo))
    elif op == "min":
        a = _eval(form.args[0], env, level, memo)
        b = _eval(form.args[1], env, level, memo)
        ans = a if a <= b else b
    elif op == "max":
        a = _eval(form.args[0], env, level, memo)
        b = _eval(form.args[1], env, level, memo)
        ans = a if a >= b else b
    elif op == "floor":
        ans = _eval(form.args[0], env, level, memo).floor()
    elif op == "mod":
        a = _eval(form.args[0], env, level, memo)
        b = _eval(form.args[1], env, level, memo)
        if b.is_zero():
            raise DomainError("modulo by zero")
        ans = a.mod(b)
    elif op == "integral":
        lo = _eval(form.args[1], env, level, memo)
        hi = _eval(form.args[2], env, level, memo)
        ans = _gauss(form.args[0], form.param, lo, hi, env, level, ())
    elif op == "iterate":
        raise NoClosedFormError("nonlinear recurrence has no closed form in this algebra")
    elif op == "iterate2":
        raise NoClosedFormError("complex-root order-2 recurrence has no closed form in this real algebra")
    else:
        raise ValueError(f"unknown form op {op!r}")
    memo[form] = ans
    return ans


def evaluate(form: Form, env: Optional[Mapping[str, Any]] = None,
             level: int = 3) -> Halo:
    """Evaluate a form at a point.  env maps variable names to Halo/float/int."""
    if level not in (1, 2, 3, 4):
        raise ValueError("level must be 1, 2, 3 or 4")
    return _eval(form, env or {}, level, {})
