"""Symbolic antiderivatives for a bounded, loop-free class of Halo forms.

Supported: constants/independent terms, sums, constant multiples, integer
powers of affine functions, exp/sin/cos of affine functions, and division by
x-dependent-independent denominators.  General integration is not decided;
unsupported forms raise NotIntegrableError (e.g. exp(-x^2)).
"""
from __future__ import annotations

from .form import Form, FormAlgebra, DEFAULT_ALGEBRA


class NotIntegrableError(ValueError):
    pass


def antiderivative(form: Form, x: Form, alg: FormAlgebra = DEFAULT_ALGEBRA) -> Form:
    if x.op != "var":
        raise ValueError("x must be a variable form")
    if not isinstance(form, Form):
        form = alg.as_form(form)

    def lin_parts(u: Form):
        """Return (slope, intercept) if u is affine in x."""
        if alg.independent(u, x):
            return alg.const(0), u
        parts = alg._affine_parts(u, x)
        if parts is None:
            return None
        a, b = parts
        if a == alg.const(0):
            return None
        return a, b

    def A(f: Form) -> Form:
        if f is x:
            return alg.div(alg.pow(x, 2), alg.const(2))
        if alg.independent(f, x):
            return alg.mul(f, x)
        op = f.op
        if op == "add":
            return alg.add(A(f.args[0]), A(f.args[1]))
        if op == "mul":
            a, b = f.args
            if alg.independent(a, x):
                return alg.mul(a, A(b))
            if alg.independent(b, x):
                return alg.mul(b, A(a))
            raise NotIntegrableError("product of two x-dependent factors")
        if op == "div":
            a, b = f.args
            if alg.independent(b, x):
                return alg.div(A(a), b)
            if alg.independent(a, x):
                # c / g(x): only handled when g is affine (log) below.
                parts = lin_parts(b)
                if parts is not None:
                    slope, _ = parts
                    return alg.div(alg.mul(a, alg.log(alg.abs(b))), slope)
            raise NotIntegrableError("unsupported quotient")
        if op == "pow":
            base = f.args[0]
            n = f.param
            parts = lin_parts(base)
            if parts is None:
                raise NotIntegrableError("power of a non-affine function")
            slope, _ = parts
            if n == -1:
                return alg.div(alg.log(alg.abs(base)), slope)
            new_n = n + 1
            return alg.div(alg.pow(base, new_n), alg.mul(alg.const(new_n), slope))
        if op == "exp":
            parts = lin_parts(f.args[0])
            if parts is None:
                raise NotIntegrableError("exp of a non-affine argument")
            return alg.div(f, parts[0])
        if op == "sin":
            parts = lin_parts(f.args[0])
            if parts is None:
                raise NotIntegrableError("sin of a non-affine argument")
            return alg.div(alg.neg(alg.cos(f.args[0])), parts[0])
        if op == "cos":
            parts = lin_parts(f.args[0])
            if parts is None:
                raise NotIntegrableError("cos of a non-affine argument")
            return alg.div(alg.sin(f.args[0]), parts[0])
        raise NotIntegrableError(f"no antiderivative rule for op {op!r}")

    return A(form)
