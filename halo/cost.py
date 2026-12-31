"""Static cost model for Halo forms: ops, depth, registers, ILP, FMA fusion."""
from __future__ import annotations

from .form import Form

_LEAF = ("const", "var")
# Rough fixed FLOP weights for the weighted instruction estimate.  They count
# multiply/add-class operations in the fixed-schedule primitives, not SFU ops.
_WEIGHTS = {
    "add": 1, "sub": 1, "mul": 1, "fma": 1, "div": 1, "pow": 2,
    "abs": 1, "min": 1, "max": 1, "floor": 1, "mod": 2,
    "exp": 18, "log": 30, "sin": 22, "cos": 22, "root": 55,
    "integral": 48, "iterate": 1,
}


def reachable(form: Form) -> list[Form]:
    """Postorder list of unique nodes."""
    seen: set[Form] = set()
    order: list[Form] = []

    def visit(f: Form):
        if f in seen:
            return
        seen.add(f)
        for c in f.args:
            visit(c)
        order.append(f)

    visit(form)
    return order


def op_count(form: Form) -> int:
    return sum(1 for f in reachable(form) if f.op not in _LEAF)


def weighted_ops(form: Form, level: int = 3) -> int:
    total = 0
    for f in reachable(form):
        w = _WEIGHTS.get(f.op, 1)
        if f.op == "pow":
            n = abs(f.param)
            # Binary powering: floor(log2 n) squarings + popcount(n)-1 multiplies.
            w = max(1, (n.bit_length() - 1) + bin(n).count("1") - 1)
        elif f.op == "integral":
            w = 24 if level == 1 else (48 if level == 2 else 96)
        total += w
    return total


def depth(form: Form) -> int:
    memo: dict[Form, int] = {}

    def d(f: Form) -> int:
        if f in memo:
            return memo[f]
        if not f.args:
            ans = 0
        else:
            ans = 1 + max(d(c) for c in f.args)
        memo[f] = ans
        return ans

    return d(form)


def tree_registers(form: Form) -> int:
    """Ershov/Sethi-Ullman register number of the unfolded expression tree.

    Shared DAG nodes are treated as recomputed.  Keeping a shared node alive
    can need one extra register; this is an estimate, not a full pebble game.
    """
    if not form.args:
        return 1
    if len(form.args) == 1:
        return tree_registers(form.args[0])
    rs = sorted((tree_registers(c) for c in form.args), reverse=True)
    return max(rs[0], rs[1] + 1) if rs[0] == rs[1] else rs[0]


def fma_candidates(form: Form) -> int:
    """Explicit fma nodes plus add nodes with a mul child awaiting fusion."""
    explicit = sum(1 for f in reachable(form) if f.op == "fma")
    pending = sum(1 for f in reachable(form)
                  if f.op == "add" and any(c.op == "mul" for c in f.args))
    return explicit + pending


def ops_after_fma(form: Form) -> int:
    # Explicit fma nodes are already contracted; each pending mul+add saves one.
    pending = sum(1 for f in reachable(form)
                  if f.op == "add" and any(c.op == "mul" for c in f.args))
    return op_count(form) - pending


def ilp(form: Form) -> float:
    d = depth(form)
    return (op_count(form) / d) if d else float(op_count(form))


def breakdown(form: Form) -> dict[str, int]:
    out: dict[str, int] = {}
    for f in reachable(form):
        out[f.op] = out.get(f.op, 0) + 1
    return out


def stats(form: Form, level: int = 3) -> dict:
    ops = op_count(form)
    return {
        "unique_nodes": len(reachable(form)),
        "ops": ops,
        "weighted_ops": weighted_ops(form, level),
        "depth": depth(form),
        "tree_registers": tree_registers(form),
        "fma_candidates": fma_candidates(form),
        "ops_after_fma": ops_after_fma(form),
        "ilp": round(ilp(form), 3),
        "breakdown": breakdown(form),
    }
