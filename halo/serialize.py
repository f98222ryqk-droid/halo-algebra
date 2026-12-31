"""Compact JSON serialization for Halo forms.

The DAG is stored once (shared nodes are shared indices).  A whole parametric
scene survives a round trip through a short text, not a lookup table.
"""
from __future__ import annotations

import json
from typing import Any, Optional

from .scalar import Halo
from .form import Form, FormAlgebra, DEFAULT_ALGEBRA
from .cost import reachable


def _enc_param(p: Any) -> Any:
    if p is None or isinstance(p, (str, int, float)):
        return p
    if isinstance(p, tuple):
        return {"tuple": [_enc_param(x) for x in p]}
    raise TypeError(f"cannot serialize param {p!r}")


def _dec_param(p: Any) -> Any:
    if isinstance(p, dict) and "tuple" in p:
        return tuple(_dec_param(x) for x in p["tuple"])
    return p


def dumps(form: Form) -> str:
    order = reachable(form)
    index = {f: i for i, f in enumerate(order)}
    nodes = []
    for f in order:
        args = [index[c] for c in f.args]
        if f.op == "const":
            v = f.value
            value = [v.hi, v.lo, v.exp]
        else:
            value = None
        nodes.append([f.op, _enc_param(f.param), value, args])
    payload = {"format": "halo-form-1", "nodes": nodes, "root": index[form]}
    return json.dumps(payload, separators=(",", ":"), allow_nan=False)


def loads(text: str, alg: Optional[FormAlgebra] = None) -> Form:
    alg = alg or FormAlgebra()
    payload = json.loads(text)
    if payload.get("format") != "halo-form-1":
        raise ValueError("unknown halo form format")
    built: list[Form] = []
    for op, param, value, args in payload["nodes"]:
        if op == "const":
            v = Halo(float(value[0]), float(value[1]), int(value[2]))
            f = alg._intern("const", (), value=v)
        else:
            f = alg._intern(op, tuple(built[i] for i in args), param=_dec_param(param))
        built.append(f)
    return built[payload["root"]]
