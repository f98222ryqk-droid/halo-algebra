"""Reference prototype for tolerance-driven early exit (W13 experiment).

This is a Python check, not the fixed compiled path.  It evaluates a product
from its cheaper factor first; if that factor is zero or within an absolute
scale-relative tolerance, it returns zero and does not visit the expensive
factor.  The error is bounded by the tolerance, not exact.
"""
from __future__ import annotations

from typing import Any, Mapping

from .evaluate import evaluate
from .form import Form


def _cost(f: Form) -> int:
    return 1 + sum(_cost(a) for a in f.args)


def _exp_cost(f: Form) -> int:
    w = {"exp": 8, "log": 8, "sin": 8, "cos": 8, "root": 12, "integral": 32}.get(f.op, 1)
    return w + sum(_exp_cost(a) for a in f.args)


def evaluate_early(form: Form, env: Mapping[str, Any], level: int = 3,
                   tol: float = 1e-24) -> dict:
    """Evaluate with an early-exit product gate; also return visit stats."""
    scale = max([1.0] + [abs(float(v)) for v in env.values()])
    stat = {"visited": 0, "skipped_subtrees": 0, "skipped_weight": 0}

    def ev(f: Form):
        stat["visited"] += 1
        if f.op == "mul":
            a, b = f.args
            # Try the cheaper factor first; skip the expensive one if this
            # factor is zero or below the absolute scale-relative tolerance.
            if _exp_cost(a) > _exp_cost(b):
                a, b = b, a
            va = ev(a)
            if abs(va.to_float()) <= tol * scale:
                stat["skipped_subtrees"] += 1
                stat["skipped_weight"] += _exp_cost(b)
                from .scalar import ZERO
                return ZERO
            vb = ev(b)
            return va * vb
        if f.op == "add":
            return ev(f.args[0]) + ev(f.args[1])
        if f.op == "fma":
            return ev(f.args[0]) * ev(f.args[1]) + ev(f.args[2])
        if f.op == "div":
            num = ev(f.args[0]); den = ev(f.args[1])
            from .elementary import DomainError
            if den.is_zero():
                raise DomainError("division by zero (non-removable at this input)")
            return num / den
        if f.op == "pow":
            return ev(f.args[0]).pow_int(f.param)
        if f.op == "exp":
            from .elementary import h_exp
            return h_exp(ev(f.args[0]), level)
        if f.op == "log":
            from .elementary import h_log
            return h_log(ev(f.args[0]), level)
        if f.op == "sin":
            from .elementary import h_sin
            return h_sin(ev(f.args[0]), level)
        if f.op == "cos":
            from .elementary import h_cos
            return h_cos(ev(f.args[0]), level)
        if f.op == "root":
            from .elementary import h_root
            return h_root(ev(f.args[0]), f.param, level)
        if f.op == "abs":
            return abs(ev(f.args[0]))
        if f.op == "const":
            return f.value
        if f.op == "var":
            from .scalar import Halo
            return env[f.param] if isinstance(env[f.param], Halo) else Halo.from_float(env[f.param])
        # Fallback: evaluate the whole subtree normally.
        return evaluate(f, env, level)

    value = ev(form)
    stat["value"] = value
    return stat
