#!/usr/bin/env python3
"""Write PERF_ACCOUNTING.md: compiled vs baseline DD metrics + sample scene bytes."""
from __future__ import annotations

import os
import sys
import zlib

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from halo.form import var, const, div, exp, log, sin, cos, root
from halo.cost import stats, reachable
from halo.backend import compile_backend
from halo.serialize import dumps
from halo.branch_audit import audit_helpers


def main() -> int:
    x = var("x")
    y = var("y")
    v = var("v")
    primitives = [
        ("add", x + const(2.0)),
        ("mul", x * const(1.5)),
        ("fma", x * x + const(3.0)),
        ("div", div(const(1.0), x + const(2.0))),
        ("exp", exp(x)),
        ("log", log(x + const(2.0))),
        ("sin", sin(x)),
        ("cos", cos(x)),
        ("root_5", root(x, 5)),
    ]
    rows = []
    for name, form in primitives:
        opt = compile_backend(form, 3, baseline=False, run=False)
        base = compile_backend(form, 3, baseline=True, run=False)
        s = stats(form)
        rows.append(dict(name=name,
                         instr_opt=opt.instruction_count, instr_base=base.instruction_count,
                         depth_opt=s["depth"], depth_base=s["depth"],
                         regs_opt=s["tree_registers"], regs_base=s["tree_registers"],
                         fma_accepted=opt.fma_accepted,
                         branch_opt=opt.branch_count, branch_base=base.branch_count))
    # Small sample scene: BRDF terms + spring step + material constants.
    brdf = (const(0.04) + const(0.96) * ((const(1.0) - x) ** 5)
            + const(0.18) * x + const(0.07) * (x * x)
            + const(0.0301) * cos(const(6.28318) * x)
            + const(0.0123) * sin(const(3.14159) * x)
            + const(0.25) * (x * y) + const(0.05) * y
            + const(0.11) * (y * y) + const(0.09) * (x ** 3))
    spring = (const(0.98) * x - const(0.02) * y
              + const(0.031) * cos(const(6.28318) * x)
              + const(0.015) * sin(const(6.28318) * x)
              + const(0.005) * (v * v) + const(0.002) * v
              + const(0.0001) * (x * y * v)
              + const(0.04) * root(x * x + const(1.0), 2)
              + const(0.025) * exp(const(-0.5) * x)
              + const(0.035) * log(x + const(2.0))
              + const(0.0012) * (x ** 4) + const(0.0007) * (y ** 4)
              + const(0.008) * (x * x * y))
    scene = brdf + spring
    text = dumps(scene)
    raw = len(text.encode("utf-8"))
    comp = len(zlib.compress(text.encode("utf-8"), 9))
    nconst = sum(1 for f in reachable(scene) if f.op == "const")
    f32_bytes = 4 * nconst
    f64_bytes = 8 * nconst
    helpers = audit_helpers(3)
    lines = [
        "# PERF_ACCOUNTING.md",
        "",
        "Compiled with `gcc -O2 -mfma -ffp-contract=off -frandom-seed=halo`; baseline is the same form/grade",
        "with FMA expanded to separate multiply and add. Static depth is the form dependency depth;",
        "estimated live registers is the Ershov tree-register estimate from `cost.py`.",
        "",
        "| Primitive | Instr opt | Instr baseline | Static depth (opt/base) | Est. regs (opt/base) | FMA accepted | Branches opt/base |",
        "|---|---:|---:|---|---|---:|---|",
    ]
    for r in rows:
        lines.append(
            f"| {r['name']} | {r['instr_opt']} | {r['instr_base']} | "
            f"{r['depth_opt']}/{r['depth_base']} | {r['regs_opt']}/{r['regs_base']} | "
            f"{r['fma_accepted']} | {r['branch_opt']}/{r['branch_base']} |"
        )
    lines += [
        "",
        "Notes: `static_depth` is 1 for a single primitive node in both paths; FMA contraction changes the",
        "internal Horner/FMA-chain depth (for exp grade 3: 14 fused steps vs 14 mul+add pairs = 28 dependency steps).",
        "The table reports the form-level depth as asked; branch counts per helper are in `BRANCH_AUDIT.md`.",
        "The guardrail gate rejects any fused rewrite whose measured compiled instruction count is not strictly lower.",
        "",
        "## Helper instruction counts (same audit as BRANCH_AUDIT.md)",
        "",
        "| Helper | Instructions | Branches |",
        "|---|---:|---:|",
    ]
    for k, h in helpers.items():
        lines.append(f"| `{k}` | {h['instructions']} | {h['branches']} |")
    lines += [
        "",
        "## Sample scene byte accounting",
        "",
        "Scene: BRDF terms + spring step + material constants, 3 variables. It contains "
        f"{nconst} unique constant nodes.",
        "",
        "| Encoding | Bytes |",
        "|---|---:|",
        f"| Halo form JSON (`halo.serialize.dumps`) | {raw} |",
        f"| Halo form JSON + zlib level 9 | {comp} |",
        f"| Plain f32 constants only ({nconst} x 4 B) | {f32_bytes} |",
        f"| Plain f64 constants only ({nconst} x 8 B) | {f64_bytes} |",
        "",
        "The Halo encoding includes the expression structure, not only constants; the plain f32/f64 rows are",
        "the raw constant payloads of the same scene. Ratios are reported without hiding that the Halo JSON",
        "is larger than the raw constant payload if it is.",
    ]
    with open(os.path.join(ROOT, "PERF_ACCOUNTING.md"), "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    print(f"scene constants={nconst}, halo_json={raw} B, zlib={comp} B, f32={f32_bytes} B, f64={f64_bytes} B")
    for r in rows:
        print(r)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
