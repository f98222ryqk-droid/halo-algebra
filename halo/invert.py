"""Symbolic inversion for the invertible core of Halo forms.

invert(f, x, 'y') returns a form g(y) with g(f(x)) = x, built by algebra
laws only: affine rearrangement, log/exp, integer powers and n-th roots.
No root-finding loop is used.  Trigonometric inverses are deliberately not
claimed here because they need a branch choice (see LIMITS.md).
"""
from __future__ import annotations

from typing import Any, Union

from .form import Form, FormAlgebra, DEFAULT_ALGEBRA


class NotInvertibleError(ValueError):
    pass


def invert(form: Form, var: Form, y: Union[str, Form] = "y",
           alg: FormAlgebra = DEFAULT_ALGEBRA) -> Form:
    if var.op != "var":
        raise ValueError("var must be a variable form")
    if not isinstance(form, Form):
        form = alg.as_form(form)
    target = alg.var(y) if isinstance(y, str) else y
    yname = target.param if target.op == "var" else None
    if yname is None:
        raise ValueError("target must be a variable name or variable form")

    def rec(f: Form, t: Form) -> Form:
        if f is var:
            return t
        if alg.independent(f, var):
            # A constant cannot be solved for a unique x.
            raise NotInvertibleError("form does not depend on the variable")
        parts = alg._affine_parts(f, var)
        if parts is not None:
            a, b = parts
            if a == alg.const(0):
                raise NotInvertibleError("zero slope")
            return alg.div(alg.sub(t, b), a)
        op = f.op
        if op == "add":
            # Peel a term that does not contain x.
            for a, b in ((f.args[0], f.args[1]), (f.args[1], f.args[0])):
                if alg.independent(a, var):
                    return rec(b, alg.sub(t, a))
            raise NotInvertibleError("sum of two x-dependent terms")
        if op == "mul":
            for a, b in ((f.args[0], f.args[1]), (f.args[1], f.args[0])):
                if alg.independent(a, var):
                    return rec(b, alg.div(t, a))
            raise NotInvertibleError("product of two x-dependent terms")
        if op == "div":
            a, b = f.args
            if alg.independent(b, var):
                return rec(a, alg.mul(t, b))
            if alg.independent(a, var):
                return rec(b, alg.div(a, t))
            raise NotInvertibleError("quotient of two x-dependent terms")
        if op == "exp":
            return rec(f.args[0], alg.log(t))
        if op == "log":
            return rec(f.args[0], alg.exp(t))
        if op == "pow" and f.param > 0:
            return rec(f.args[0], alg.root(t, f.param))
        if op == "root":
            return rec(f.args[0], alg.pow(t, f.param))
        raise NotInvertibleError(f"no symbolic inverse rule for {op!r}")

    return rec(form, target)
