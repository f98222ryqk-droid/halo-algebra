"""Halo form algebra: hash-consed expression DAGs with bounded canonical rewrites.

The signature is deliberately small and total:

    const, var
    add, mul, div, pow(int)
    exp, log, sin, cos, root(n)
    abs, min, max, floor, mod
    integral(f, lo, hi; var)       explicit non-elementary primitive
    iterate(step, x0; var, n)      closed form for affine steps, else explicit

Every node is interned (hash-consed), so equal sub-expressions are one object.
Simplification is a bounded rewrite system, not a complete decision procedure.
See AXIOMS.md for the laws and LIMITS.md for what is not decidable here.
"""
from __future__ import annotations

from fractions import Fraction
import math
from typing import Any, Optional, Union

from .scalar import Halo, ZERO, ONE, NEG_ONE, TWO
from .elementary import (
    DomainError, h_exp, h_log, h_sin, h_cos, h_root,
)

Number = Union[Halo, float, int, Fraction]


class Form:
    __slots__ = ("op", "args", "value", "param", "uid", "_sort_key")

    def __init__(self, op, args, value, param, uid):
        self.op = op
        self.args = args
        self.value = value
        self.param = param
        self.uid = uid
        self._sort_key = uid

    def __hash__(self):
        return self.uid

    def __eq__(self, other):
        return self is other

    def __repr__(self):
        return f"Form(#{self.uid} {self.op})"

    # Operator overloading uses the default algebra.
    def __add__(self, other):
        return _DEFAULT.add(self, other)

    def __radd__(self, other):
        return _DEFAULT.add(other, self)

    def __sub__(self, other):
        return _DEFAULT.sub(self, other)

    def __rsub__(self, other):
        return _DEFAULT.sub(other, self)

    def __mul__(self, other):
        return _DEFAULT.mul(self, other)

    def __rmul__(self, other):
        return _DEFAULT.mul(other, self)

    def __truediv__(self, other):
        return _DEFAULT.div(self, other)

    def __rtruediv__(self, other):
        return _DEFAULT.div(other, self)

    def __neg__(self):
        return _DEFAULT.neg(self)

    def __pow__(self, n):
        if not isinstance(n, int):
            raise TypeError("form powers must be integer")
        return _DEFAULT.pow(self, n)


def _as_halo(x: Number) -> Halo:
    if isinstance(x, Halo):
        return x
    if isinstance(x, Fraction):
        return Halo.from_fraction(x)
    return Halo.from_float(x)


class FormAlgebra:
    def __init__(self):
        self._table: dict[Any, Form] = {}
        self._next_uid = 0

    # ---- interning -----------------------------------------------------
    def _intern(self, op, args=(), value: Optional[Halo] = None, param=None) -> Form:
        key = (op, args, value, param)
        found = self._table.get(key)
        if found is not None:
            return found
        f = Form(op, tuple(args), value, param, self._next_uid)
        self._next_uid += 1
        self._table[key] = f
        return f

    def _raw_add(self, a: Form, b: Form) -> Form:
        return self._intern("add", (a, b))

    def _raw_mul(self, a: Form, b: Form) -> Form:
        return self._intern("mul", (a, b))

    def _raw_div(self, a: Form, b: Form) -> Form:
        return self._intern("div", (a, b))

    # ---- leaves --------------------------------------------------------
    def const(self, x: Number) -> Form:
        return self._intern("const", (), value=_as_halo(x))

    def var(self, name: str) -> Form:
        if not isinstance(name, str) or not name:
            raise ValueError("variable name must be a non-empty string")
        return self._intern("var", (), param=name)

    def as_form(self, x: Any) -> Form:
        return x if isinstance(x, Form) else self.const(x)

    # ---- helpers -------------------------------------------------------
    @staticmethod
    def _split_coeff(term: Form) -> tuple[Halo, Form]:
        if term.op == "mul":
            a, b = term.args
            if a.op == "const":
                return a.value, b
            if b.op == "const":
                return b.value, a
        return ONE, term

    @staticmethod
    def _balanced(items: list[Form], raw) -> Form:
        if not items:
            raise ValueError("empty balanced list")
        while len(items) > 1:
            nxt = []
            for i in range(0, len(items) - 1, 2):
                nxt.append(raw(items[i], items[i + 1]))
            if len(items) % 2:
                nxt.append(items[-1])
            items = nxt
        return items[0]

    def _term(self, coeff: Halo, base: Form) -> Form:
        if coeff == ONE:
            return base
        return self._intern("mul", (self.const(coeff), base))

    def independent(self, form: Form, var: Form) -> bool:
        """True if form's syntax contains no occurrence of var."""
        return self._independent(form, var, {})

    def _independent(self, f: Form, var: Form, memo: dict[Form, bool]) -> bool:
        if f is var:
            return False
        if f in memo:
            return memo[f]
        ans = all(self._independent(c, var, memo) for c in f.args)
        memo[f] = ans
        return ans

    # ---- add / sub / neg ----------------------------------------------
    def add(self, a: Any, b: Any) -> Form:
        a = self.as_form(a)
        b = self.as_form(b)
        if a.op == "const" and b.op == "const":
            return self.const(a.value + b.value)
        if a.op == "const" and a.value.is_zero():
            return b
        if b.op == "const" and b.value.is_zero():
            return a

        csum = ZERO
        groups: dict[Form, list] = {}
        stack = [a, b]
        while stack:
            t = stack.pop()
            if t.op == "add":
                stack.extend(t.args)
            elif t.op == "const":
                csum = csum + t.value
            else:
                coeff, base = self._split_coeff(t)
                entry = groups.get(base)
                if entry is None:
                    groups[base] = [coeff, 1]
                else:
                    entry[0] = entry[0] + coeff
                    entry[1] += 1

        terms: list[Form] = []
        for base, (coeff, _) in groups.items():
            if coeff.is_zero():
                continue
            terms.append(self._term(coeff, base))
        if not csum.is_zero():
            terms.append(self.const(csum))
        if not terms:
            return self.const(ZERO)
        terms.sort(key=lambda f: f._sort_key)
        return self._balanced(terms, self._raw_add)

    def neg(self, a: Any) -> Form:
        a = self.as_form(a)
        if a.op == "const":
            return self.const(-a.value)
        return self.mul(self.const(NEG_ONE), a)

    def sub(self, a: Any, b: Any) -> Form:
        return self.add(self.as_form(a), self.neg(self.as_form(b)))

    # ---- mul / div / pow ----------------------------------------------
    def mul(self, a: Any, b: Any) -> Form:
        a = self.as_form(a)
        b = self.as_form(b)
        if a.op == "const" and b.op == "const":
            return self.const(a.value * b.value)
        if (a.op == "const" and a.value.is_zero()) or (b.op == "const" and b.value.is_zero()):
            return self.const(ZERO)
        if a.op == "const" and a.value == ONE:
            return b
        if b.op == "const" and b.value == ONE:
            return a

        coeff = ONE
        counts: dict[Form, int] = {}
        stack = [a, b]
        while stack:
            f = stack.pop()
            if f.op == "mul":
                stack.extend(f.args)
            elif f.op == "const":
                coeff = coeff * f.value
            elif f.op == "pow" and f.param > 0:
                base = f.args[0]
                counts[base] = counts.get(base, 0) + f.param
            else:
                counts[f] = counts.get(f, 0) + 1

        if coeff.is_zero():
            return self.const(ZERO)
        factors = [self._pow_pos(base, n) for base, n in counts.items()]
        if not factors:
            return self.const(coeff)
        factors.sort(key=lambda f: f._sort_key)
        prod = self._balanced(factors, self._raw_mul)
        if coeff == ONE:
            return prod
        return self._raw_mul(self.const(coeff), prod)

    def _pow_pos(self, base: Form, n: int) -> Form:
        """Positive integer power, with root cancellation and flattening."""
        if n == 0:
            return self.const(ONE)
        if n == 1:
            return base
        if base.op == "const":
            return self.const(base.value.pow_int(n))
        if base.op == "pow":
            return self.pow(base.args[0], base.param * n)
        if base.op == "root":
            k = base.param
            if k > 0 and n % k == 0:
                return self.pow(base.args[0], n // k)
        if base.op == "mul":
            x, y = base.args
            # (x*y)**n = x**n * y**n; helpful for root/const cancellation.
            return self.mul(self.pow(x, n), self.pow(y, n))
        return self._intern("pow", (base,), param=n)

    def pow(self, base: Any, n: int) -> Form:
        base = self.as_form(base)
        if not isinstance(n, int):
            raise TypeError("form powers must be integer")
        if n == 0:
            return self.const(ONE)
        if n < 0:
            if base.op == "const":
                if base.value.is_zero():
                    return self._intern("pow", (base,), param=n)
                return self.const(base.value.pow_int(n))
            return self._intern("pow", (base,), param=n)
        return self._pow_pos(base, n)

    @staticmethod
    def _exp_base(f: Form) -> Optional[tuple[Form, int]]:
        if f.op == "pow":
            return f.args[0], f.param
        if f.op == "root":
            return f.args[0], 0  # not a plain power
        if f.op in ("const", "var") or True:
            return f, 1
        return None

    def fma(self, a: Any, b: Any, c: Any) -> Form:
        """Explicit fused multiply-add node (a*b + c), one instruction."""
        return self._intern("fma", (self.as_form(a), self.as_form(b), self.as_form(c)))

    def div(self, a: Any, b: Any) -> Form:
        a = self.as_form(a)
        b = self.as_form(b)
        if a.op == "const" and b.op == "const" and not b.value.is_zero():
            return self.const(a.value / b.value)
        if a.op == "const" and b.op == "const":
            return self._intern("div", (a, b))  # keep 0/0 or c/0 for evaluation
        if a.op == "const" and a.value.is_zero():
            return self.const(ZERO)
        if b.op == "const" and b.value == ONE:
            return a
        if b.op == "const" and not b.value.is_zero():
            return self.mul(a, self.const(b.value.reciprocal()))
        if a is b:
            return self.const(ONE)  # regularized extension; see AXIOMS.md
        # Cancel powers of the same base: x**m / x**n = x**(m-n).
        ab = self._power_base(a)
        bb = self._power_base(b)
        if ab is not None and bb is not None and ab[0] is bb[0] and ab[1] >= bb[1] and ab[1] > 0:
            return self.pow(ab[0], ab[1] - bb[1])
        return self._intern("div", (a, b))

    @staticmethod
    def _power_base(f: Form) -> Optional[tuple[Form, int]]:
        if f.op == "pow":
            return f.args[0], f.param
        if f.op in ("root", "const"):
            return None
        return f, 1

    # ---- unary elementary forms ---------------------------------------
    def exp(self, a: Any) -> Form:
        a = self.as_form(a)
        if a.op == "const":
            if a.value.is_zero():
                return self.const(ONE)
            return self.const(h_exp(a.value))
        return self._intern("exp", (a,))

    def log(self, a: Any) -> Form:
        a = self.as_form(a)
        if a.op == "const" and a.value.sign() > 0:
            return self.const(h_log(a.value))
        if a == self.const(ONE):
            return self.const(ZERO)
        return self._intern("log", (a,))

    def sin(self, a: Any) -> Form:
        a = self.as_form(a)
        if a.op == "const":
            if a.value.is_zero():
                return self.const(ZERO)
            try:
                return self.const(h_sin(a.value))
            except DomainError:
                pass
        return self._intern("sin", (a,))

    def cos(self, a: Any) -> Form:
        a = self.as_form(a)
        if a.op == "const":
            if a.value.is_zero():
                return self.const(ONE)
            try:
                return self.const(h_cos(a.value))
            except DomainError:
                pass
        return self._intern("cos", (a,))

    def root(self, a: Any, n: int) -> Form:
        a = self.as_form(a)
        if not isinstance(n, int) or n < 1:
            raise ValueError("root degree must be a positive integer")
        if n == 1:
            return a
        if a.op == "const":
            try:
                return self.const(h_root(a.value, n))
            except DomainError:
                return self._intern("root", (a,), param=n)
        if a.op == "const" and a.value.is_zero():
            return self.const(ZERO)
        if a.op == "pow" and a.param == n:
            # root_n(x**n) = x for odd n, but |x| for even n (principal root).
            return a.args[0] if n % 2 == 1 else self.abs(a.args[0])
        return self._intern("root", (a,), param=n)

    # ---- branch-free lattice / discrete forms -------------------------
    def abs(self, a: Any) -> Form:
        a = self.as_form(a)
        if a.op == "const":
            return self.const(abs(a.value))
        if a.op == "abs":
            return a
        if a.op == "pow" and a.param % 2 == 0:
            return a  # even integer powers are non-negative
        return self._intern("abs", (a,))

    def floor(self, a: Any) -> Form:
        a = self.as_form(a)
        if a.op == "const":
            return self.const(a.value.floor())
        return self._intern("floor", (a,))

    def min(self, a: Any, b: Any) -> Form:
        a = self.as_form(a)
        b = self.as_form(b)
        if a is b:
            return a
        if a.op == "const" and b.op == "const":
            return self.const(a.value if a.value <= b.value else b.value)
        return self._intern("min", (a, b))

    def max(self, a: Any, b: Any) -> Form:
        a = self.as_form(a)
        b = self.as_form(b)
        if a is b:
            return a
        if a.op == "const" and b.op == "const":
            return self.const(a.value if a.value >= b.value else b.value)
        return self._intern("max", (a, b))

    def clamp(self, a: Any, lo: Any, hi: Any) -> Form:
        return self.min(self.max(a, lo), hi)

    def mod(self, a: Any, b: Any) -> Form:
        a = self.as_form(a)
        b = self.as_form(b)
        if b.op == "const" and not b.value.is_zero() and a.op == "const":
            return self.const(a.value.mod(b.value))
        return self._intern("mod", (a, b))

    # ---- explicit non-elementary primitive ----------------------------
    def integral(self, f: Any, lo: Any, hi: Any, var_name: str) -> Form:
        f = self.as_form(f)
        lo = self.as_form(lo)
        hi = self.as_form(hi)
        if lo.op == "const" and hi.op == "const" and lo.value == hi.value:
            return self.const(ZERO)
        if f.op == "const" and f.value.is_zero():
            return self.const(ZERO)
        return self._intern("integral", (f, lo, hi), param=var_name)

    # ---- recurrence collapse ------------------------------------------
    def _affine_parts(self, f: Form, var: Form) -> Optional[tuple[Form, Form]]:
        """Return (slope, intercept) as forms independent of var, or None."""
        if f is var:
            return self.const(ONE), self.const(ZERO)
        if self.independent(f, var):
            return self.const(ZERO), f
        op = f.op
        if op == "add":
            p = self._affine_parts(f.args[0], var)
            q = self._affine_parts(f.args[1], var)
            if p is None or q is None:
                return None
            return self.add(p[0], q[0]), self.add(p[1], q[1])
        if op == "mul":
            x, y = f.args
            if self.independent(x, var):
                p = self._affine_parts(y, var)
                if p is None:
                    return None
                return self.mul(x, p[0]), self.mul(x, p[1])
            if self.independent(y, var):
                p = self._affine_parts(x, var)
                if p is None:
                    return None
                return self.mul(p[0], y), self.mul(p[1], y)
            return None
        if op == "div":
            x, y = f.args
            if self.independent(y, var):
                p = self._affine_parts(x, var)
                if p is None:
                    return None
                return self.div(p[0], y), self.div(p[1], y)
            return None
        if op == "pow":
            base = f.args[0]
            n = f.param
            if n == 1:
                return self._affine_parts(base, var)
            if n == 0:
                return self.const(ZERO), self.const(ONE)
            return None
        return None

    def recurrence2(self, a: Any, b: Any, x0: Any, x1: Any, n: int,
                    var_name: str = "x") -> Form:
        """Closed form for x_(k+2) = a*x_(k+1) + b*x_k with constant a,b.

        Real distinct and repeated characteristic roots close symbolically.
        Negative discriminant (complex roots) needs a branch angle and stays
        an explicit iterate2 node that raises NoClosedFormError at evaluation.
        """
        a = self.as_form(a)
        b = self.as_form(b)
        x0 = self.as_form(x0)
        x1 = self.as_form(x1)
        if not isinstance(n, int) or n < 0:
            raise ValueError("recurrence index must be a non-negative integer")
        if n == 0:
            return x0
        if n == 1:
            return x1
        if a.op != "const" or b.op != "const":
            return self._intern("iterate2", (a, b, x0, x1), param=(var_name, n))
        D = a.value * a.value + Halo.from_int(4) * b.value
        if D.sign() > 0:
            rD = self.root(self.const(D), 2)
            r1 = self.div(self.add(a, rD), self.const(2))
            r2 = self.div(self.sub(a, rD), self.const(2))
            denom = self.sub(r1, r2)
            c1 = self.div(self.sub(x1, self.mul(r2, x0)), denom)
            c2 = self.div(self.sub(self.mul(r1, x0), x1), denom)
            return self.add(self.mul(c1, self.pow(r1, n)), self.mul(c2, self.pow(r2, n)))
        if D.is_zero():
            r = self.div(a, self.const(2))
            if r.op == "const" and r.value.is_zero():
                return self.const(ZERO)  # a=b=0, n >= 2
            c2 = self.div(self.sub(x1, self.mul(r, x0)), r)
            return self.mul(self.add(x0, self.mul(self.const(n), c2)), self.pow(r, n))
        return self._intern("iterate2", (a, b, x0, x1), param=(var_name, n))

    def iterate(self, step: Any, x0: Any, n: int, var_name: str = "x") -> Form:
        """x_n for x_{k+1} = step(x_k).  Affine steps close exactly here."""
        step = self.as_form(step)
        x0 = self.as_form(x0)
        if not isinstance(n, int) or n < 0:
            raise ValueError("iteration count must be a non-negative integer")
        if n == 0:
            return x0
        v = self.var(var_name)
        parts = self._affine_parts(step, v)
        if parts is None:
            return self._intern("iterate", (step, x0), param=(var_name, n))
        a, b = parts
        if a == self.const(ONE):
            return self.add(x0, self.mul(self.const(n), b))
        if b == self.const(ZERO):
            return self.mul(self.pow(a, n), x0)
        apow = self.pow(a, n)
        # x_n = a**n x0 + b (a**n - 1)/(a - 1)
        return self.add(
            self.mul(apow, x0),
            self.div(self.mul(b, self.sub(apow, self.const(ONE))), self.sub(a, self.const(ONE))),
        )


# Default algebra and module-level constructors.
_DEFAULT = FormAlgebra()
DEFAULT_ALGEBRA = _DEFAULT


def const(x: Number) -> Form:
    return _DEFAULT.const(x)


def var(name: str) -> Form:
    return _DEFAULT.var(name)


def add(a, b) -> Form:
    return _DEFAULT.add(a, b)


def sub(a, b) -> Form:
    return _DEFAULT.sub(a, b)


def mul(a, b) -> Form:
    return _DEFAULT.mul(a, b)


def div(a, b) -> Form:
    return _DEFAULT.div(a, b)


def fma(a, b, c) -> Form:
    return _DEFAULT.fma(a, b, c)


def neg(a) -> Form:
    return _DEFAULT.neg(a)


def pow(a, n: int) -> Form:
    return _DEFAULT.pow(a, n)


def exp(a) -> Form:
    return _DEFAULT.exp(a)


def log(a) -> Form:
    return _DEFAULT.log(a)


def sin(a) -> Form:
    return _DEFAULT.sin(a)


def cos(a) -> Form:
    return _DEFAULT.cos(a)


def root(a, n: int) -> Form:
    return _DEFAULT.root(a, n)


def abs_(a) -> Form:
    return _DEFAULT.abs(a)


def floor(a) -> Form:
    return _DEFAULT.floor(a)


def min_(a, b) -> Form:
    return _DEFAULT.min(a, b)


def max_(a, b) -> Form:
    return _DEFAULT.max(a, b)


def clamp(a, lo, hi) -> Form:
    return _DEFAULT.clamp(a, lo, hi)


def mod(a, b) -> Form:
    return _DEFAULT.mod(a, b)


def integral(f, lo, hi, var_name: str) -> Form:
    return _DEFAULT.integral(f, lo, hi, var_name)


def iterate(step, x0, n: int, var_name: str = "x") -> Form:
    return _DEFAULT.iterate(step, x0, n, var_name)


def recurrence2(a, b, x0, x1, n: int, var_name: str = "x") -> Form:
    return _DEFAULT.recurrence2(a, b, x0, x1, n, var_name)
