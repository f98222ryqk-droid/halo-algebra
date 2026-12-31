"""Bounded e-graph saturation for Halo forms (Maneuver 3).

The e-graph is a finite-budget rewrite engine over the form signature.  It
supports factoring, distribution, FMA contraction, and the Pythagorean trig
identity.  Saturation stops at a fixed iteration/node budget, so it always
terminates.  Extraction uses a small operation-count cost and returns a Form.

This is a bounded compatible engine, not a decision procedure for all nested
transcendentals (Richardson).  See NEW_MATH_SPEC.md (M3).
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Optional

from .scalar import Halo
from .form import Form, FormAlgebra, DEFAULT_ALGEBRA


@dataclass(frozen=True)
class ENode:
    op: str
    children: tuple[int, ...] = ()
    param: Any = None
    value: Optional[Halo] = None


class EGraph:
    def __init__(self, alg: FormAlgebra = DEFAULT_ALGEBRA):
        self.alg = alg
        self.parent: dict[int, int] = {}
        self.classes: dict[int, set[ENode]] = {}
        self.next_id = 0
        self.nodes = 0

    def find(self, i: int) -> int:
        while self.parent[i] != i:
            self.parent[i] = self.parent[self.parent[i]]
            i = self.parent[i]
        return i

    def _add_enode(self, node: ENode) -> int:
        # Canonicalize child ids first.
        canon = ENode(node.op, tuple(self.find(c) for c in node.children), node.param, node.value)
        for root, nodes in self.classes.items():
            if canon in nodes:
                return self.find(root)
        i = self.next_id
        self.next_id += 1
        self.nodes += 1
        self.parent[i] = i
        self.classes[i] = {canon}
        return i

    def add_form(self, form: Form) -> int:
        if form in getattr(self, "_form_memo", {}):
            return self.find(self._form_memo[form])
        if not hasattr(self, "_form_memo"):
            self._form_memo = {}
        children = tuple(self.add_form(c) for c in form.args)
        node = ENode(form.op, children, form.param, form.value)
        cid = self._add_enode(node)
        self._form_memo[form] = cid
        return self.find(cid)

    def union(self, a: int, b: int) -> bool:
        ra, rb = self.find(a), self.find(b)
        if ra == rb:
            return False
        if len(self.classes[ra]) < len(self.classes[rb]):
            ra, rb = rb, ra
        self.parent[rb] = ra
        self.classes[ra] |= self.classes[rb]
        del self.classes[rb]
        return True

    # ---- helpers for canonical child lookups --------------------------
    def _class_nodes(self, cid: int):
        return self.classes[self.find(cid)]

    def _muls(self, cid: int):
        for n in self._class_nodes(cid):
            if n.op == "mul" and len(n.children) == 2:
                yield n

    def _const_one_class(self) -> int:
        return self._add_enode(ENode("const", (), None, Halo.from_float(1.0)))

    def _trig_squares(self, cid: int) -> dict[str, set[int]]:
        out: dict[str, set[int]] = {"sin": set(), "cos": set()}
        for n in self._class_nodes(cid):
            if n.op == "pow" and n.param == 2 and len(n.children) == 1:
                base = n.children[0]
                for m in self._class_nodes(base):
                    if m.op in ("sin", "cos") and len(m.children) == 1:
                        out[m.op].add(self.find(m.children[0]))
        return out

    # ---- saturation ----------------------------------------------------
    def saturate(self, root: Form, max_iter: int = 8, node_budget: int = 2000) -> int:
        root_id = self.add_form(root)
        for _ in range(max_iter):
            if self.nodes > node_budget:
                break
            proposals: list[tuple[int, int]] = []
            pending_nodes: list[tuple[int, ENode]] = []  # (owner class, node to add then union)
            for cid in list(self.classes.keys()):
                if cid not in self.classes:
                    continue
                cid = self.find(cid)
                for n in list(self.classes[cid]):
                    # FMA contraction
                    if n.op == "add" and len(n.children) == 2:
                        c0, c1 = n.children
                        c0, c1 = self.find(c0), self.find(c1)
                        for m in list(self._muls(c0)):
                            fma = ENode("fma", (m.children[0], m.children[1], c1), None, None)
                            pending_nodes.append((cid, fma))
                            break
                        else:
                            for m in list(self._muls(c1)):
                                fma = ENode("fma", (m.children[0], m.children[1], c0), None, None)
                                pending_nodes.append((cid, fma))
                                break
                        # Pythagorean: sin(x)^2 + cos(x)^2 = 1
                        t0, t1 = self._trig_squares(c0), self._trig_squares(c1)
                        pairs = [("sin", "cos"), ("cos", "sin")]
                        for first, second in pairs:
                            if t0[first] & t1[second]:
                                proposals.append((cid, self._const_one_class()))
                                break
                        # Factoring: mul(a,b) + mul(a,c) = a*(b+c)
                        for m1 in list(self._muls(c0)):
                            for m2 in list(self._muls(c1)):
                                a1, b1 = m1.children
                                a2, b2 = m2.children
                                pairs_f = [(a1, b1, a2, b2), (a1, b1, b2, a2),
                                           (b1, a1, a2, b2), (b1, a1, b2, a2)]
                                for fa, x1, fa2, x2 in pairs_f:
                                    if self.find(fa) == self.find(fa2):
                                        pending_nodes.append((cid, ENode("fac", (fa, x1, x2), None, None)))
                                        break
                                else:
                                    continue
                                break
                    # Distribution: a*(b+c) = a*b + a*c
                    if n.op == "mul" and len(n.children) == 2:
                        a_id, plus_id = n.children
                        a_id, plus_id = self.find(a_id), self.find(plus_id)
                        for m in list(self._class_nodes(plus_id)):
                            if m.op == "add" and len(m.children) == 2:
                                b_id, c_id = m.children
                                m1 = ENode("mul", (a_id, b_id), None, None)
                                m2 = ENode("mul", (a_id, c_id), None, None)
                                # add node is built after adding m1,m2: encode as nested pending
                                pending_nodes.append((cid, ENode("dist", (a_id, b_id, c_id), None, None)))
                                break
                # avoid runaway
                if self.nodes + len(pending_nodes) > node_budget:
                    break
            if not proposals and not pending_nodes:
                break
            changed = False
            for a, b in proposals:
                if self.union(a, b):
                    changed = True
            for owner, node in pending_nodes:
                if self.nodes > node_budget:
                    break
                if node.op == "dist":
                    a_id, b_id, c_id = node.children
                    m1 = self._add_enode(ENode("mul", (a_id, b_id), None, None))
                    m2 = self._add_enode(ENode("mul", (a_id, c_id), None, None))
                    add_id = self._add_enode(ENode("add", (m1, m2), None, None))
                    if self.union(owner, add_id):
                        changed = True
                elif node.op == "fac":
                    fa, x1, x2 = node.children
                    add_id = self._add_enode(ENode("add", (x1, x2), None, None))
                    mul_id = self._add_enode(ENode("mul", (fa, add_id), None, None))
                    if self.union(owner, mul_id):
                        changed = True
                else:
                    new_id = self._add_enode(node)
                    if self.union(owner, new_id):
                        changed = True
            if not changed:
                break
        return self.find(root_id)

    # ---- extraction ----------------------------------------------------
    def extract(self, cid: int) -> Form:
        memo: dict[int, tuple[int, Form]] = {}
        visiting: set[int] = set()

        def cost_of(f: Form) -> int:
            if not f.args:
                return 1
            return 1 + sum(cost_of(c) for c in f.args)

        def best(c: int) -> tuple[int, Form]:
            c = self.find(c)
            if c in memo:
                return memo[c]
            if c in visiting:
                return (10 ** 9, None)  # type: ignore[return-value]
            visiting.add(c)
            winner: Optional[tuple[int, Form]] = None
            for n in sorted(self.classes[c], key=lambda x: (x.op, str(x.param), x.children)):
                if n.op == "const":
                    f = self.alg._intern("const", (), value=n.value)
                    cand = (1, f)
                elif n.op == "var":
                    f = self.alg._intern("var", (), param=n.param)
                    cand = (1, f)
                else:
                    child_res = [best(ch) for ch in n.children]
                    if any(f is None for _, f in child_res):
                        continue
                    kids = tuple(f for _, f in child_res)
                    cc = 1 + sum(co for co, _ in child_res)
                    f = self.alg._intern(n.op, kids, value=n.value, param=n.param)
                    cand = (cc, f)
                if winner is None or (cand[0], repr(cand[1])) < (winner[0], repr(winner[1])):
                    winner = cand
            visiting.remove(c)
            if winner is None:
                # cycle-only class: fall back to first node (should be rare)
                for n in self.classes[c]:
                    if n.op == "var":
                        winner = (1, self.alg._intern("var", (), param=n.param))
                        break
            memo[c] = winner if winner is not None else (10 ** 9, None)  # type: ignore[assignment]
            return memo[c]

        result = best(cid)[1]
        if result is None:
            raise ValueError("e-graph extraction failed (cycle)")
        return result


def egraph_rewrite(form: Form, max_iter: int = 8, node_budget: int = 2000,
                   alg: FormAlgebra = DEFAULT_ALGEBRA) -> Form:
    eg = EGraph(alg)
    root = eg.saturate(form, max_iter=max_iter, node_budget=node_budget)
    return eg.extract(root)
