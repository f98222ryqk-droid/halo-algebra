"""Peephole FMA contraction for Halo forms."""
from __future__ import annotations

from .form import Form, FormAlgebra, DEFAULT_ALGEBRA


def fuse_fma(form: Form, alg: FormAlgebra = DEFAULT_ALGEBRA) -> Form:
    """Replace add(mul(a,b),c) with explicit fma(a,b,c), bottom-up."""
    memo: dict[Form, Form] = {}

    def rec(f: Form) -> Form:
        if f in memo:
            return memo[f]
        if not f.args:
            return f
        args = tuple(rec(c) for c in f.args)
        if f.op == "add":
            a, b = args
            if a.op == "mul":
                out = alg._intern("fma", (a.args[0], a.args[1], b))
            elif b.op == "mul":
                out = alg._intern("fma", (b.args[0], b.args[1], a))
            else:
                out = alg._intern("add", args)
        else:
            out = alg._intern(f.op, args, value=f.value, param=f.param)
        memo[f] = out
        return out

    return rec(form)
