"""Human-readable printer with shared-subexpression let bindings."""
from __future__ import annotations

from .form import Form


def _num(v) -> str:
    try:
        f = v.to_float()
    except Exception:
        f = float("nan")
    if f == f and abs(f) != float("inf"):
        return f"{f:.17g}"
    # Huge or tiny: print a normalized scientific form.
    return f"({v.hi:.17g}+{v.lo:.3g}*eps)*2^{v.exp}"


def pretty(form: Form) -> str:
    # Count uses in the unfolded tree; nodes used more than once become lets.
    uses: dict[Form, int] = {}

    def count(f: Form):
        uses[f] = uses.get(f, 0) + 1
        if uses[f] > 1:
            return
        for c in f.args:
            count(c)

    count(form)

    names: dict[Form, str] = {}
    lines: list[str] = []
    counter = [0]

    def expr(f: Form) -> str:
        if f in names:
            return names[f]
        op = f.op
        if op == "const":
            return _num(f.value)
        if op == "var":
            return f.param
        if op == "add":
            return f"({expr(f.args[0])} + {expr(f.args[1])})"
        if op == "mul":
            return f"({expr(f.args[0])} * {expr(f.args[1])})"
        if op == "fma":
            return f"fma({expr(f.args[0])}, {expr(f.args[1])}, {expr(f.args[2])})"
        if op == "div":
            return f"({expr(f.args[0])} / {expr(f.args[1])})"
        if op == "pow":
            return f"({expr(f.args[0])})^{f.param}"
        if op == "root":
            return f"root_{f.param}({expr(f.args[0])})"
        if op == "integral":
            return f"int_{f.param}[{expr(f.args[1])}, {expr(f.args[2])}]({expr(f.args[0])})"
        if op == "iterate":
            vname, n = f.param
            return f"iterate_{vname}^{n}({expr(f.args[0])}; {expr(f.args[1])})"
        if op == "iterate2":
            vname, n = f.param
            return (f"iterate2_{vname}^{n}(a={expr(f.args[0])}, b={expr(f.args[1])}; "
                    f"x0={expr(f.args[2])}, x1={expr(f.args[3])})")
        if op == "mod":
            return f"mod({expr(f.args[0])}, {expr(f.args[1])})"
        if op in ("min", "max"):
            return f"{op}({expr(f.args[0])}, {expr(f.args[1])})"
        if op == "abs":
            return f"abs({expr(f.args[0])})"
        if op == "floor":
            return f"floor({expr(f.args[0])})"
        return f"{op}({', '.join(expr(c) for c in f.args)})"

    def emit(f: Form):
        if f in names or f in ("",):
            return
        for c in f.args:
            emit(c)
        if uses.get(f, 0) > 1 and f.op not in ("const", "var"):
            counter[0] += 1
            name = f"t{counter[0]}"
            body = expr(f)  # compute before binding the node's own name
            names[f] = name
            lines.append(f"let {name} = {body}")
        elif f.op not in ("const", "var"):
            names[f] = expr(f)

    # Emit shared nodes first, then the final expression.
    emit(form)
    result = expr(form)
    if not lines:
        return result
    return "\n".join(lines + [f"result = {result}"])
