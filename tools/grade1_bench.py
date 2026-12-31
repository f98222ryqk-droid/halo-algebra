#!/usr/bin/env python3
"""Measure grade-1 halo (one double + one f32 correction) against plain f32."""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from halo import backend as B

OPS = ["add", "mul", "div", "exp", "sin"]


def compile_count(src: str, name: str):
    build = os.path.join(ROOT, ".gpu", "build")
    os.makedirs(build, exist_ok=True)
    cpath = os.path.join(build, f"g1_count_{name}.c")
    opath = os.path.join(build, f"g1_count_{name}.o")
    with open(cpath, "w", encoding="utf-8") as f:
        f.write(src)
    subprocess.run(["gcc", "-O2", "-mfma", "-ffp-contract=off", "-frandom-seed=halo",
                    "-fno-tree-vectorize", "-c", cpath, "-o", opath],
                   check=True, capture_output=True, text=True)
    dis = subprocess.run(["objdump", "-d", opath], check=True, capture_output=True, text=True).stdout
    n = br = 0
    for line in dis.splitlines():
        if not re.match(r"^\s+[0-9a-f]+:\s", line):
            continue
        n += 1
        if re.search(r"\t(j[a-z]+|loop[a-z]*)\b", line):
            br += 1
    return n, br


def main() -> int:
    build = os.path.join(ROOT, ".gpu", "build")
    os.makedirs(build, exist_ok=True)
    with open(os.path.join(ROOT, "gpu", "grade1_impl.inc.c"), encoding="utf-8") as f:
        impl = f.read()
    with open(os.path.join(ROOT, "gpu", "grade1_bench_tail.c"), encoding="utf-8") as f:
        tail = f.read()
    prefix = B.C_COMMON + "\n" + B.C_BRANCHLESS + "\n"
    instr = {}
    for op in OPS:
        for kind in ("H1", "F32"):
            if kind == "H1":
                if op in ("add", "mul", "div"):
                    body = f"H1 probe(H1 a, H1 b){{ return g1_{op}(a, b); }}"
                else:
                    body = f"H1 probe(H1 a, H1 b){{ (void)b; return g1_{op}(a); }}"
            else:
                if op in ("add", "mul", "div"):
                    body = f"float probe(float a, float b){{ return f32_{op}(a, b); }}"
                else:
                    body = f"float probe(float a, float b){{ (void)b; return f32_{op}(a); }}"
            src = prefix + impl + "\n" + body + "\n"
            n, br = compile_count(src, f"{kind}_{op}")
            instr.setdefault(op, {})[kind] = {"instructions": n, "branches": br}
    full = prefix + impl + "\n" + tail
    cpath = os.path.join(build, "grade1_bench.c")
    exe = os.path.join(build, "grade1_bench")
    with open(cpath, "w", encoding="utf-8") as f:
        f.write(full)
    with open(os.path.join(ROOT, "gpu", "grade1_bench.c"), "w", encoding="utf-8") as f:
        f.write(full)
    subprocess.run(["gcc", "-O2", "-mfma", "-ffp-contract=off", "-frandom-seed=halo",
                    "-fno-tree-vectorize", cpath, "-o", exe, "-lm"], check=True)
    out = subprocess.run([exe, "200000"], capture_output=True, text=True, check=True).stdout
    print(out.strip())
    res = {"commands": ["python3 tools/grade1_bench.py"],
           "compile_flags": "gcc -O2 -mfma -ffp-contract=off -fno-tree-vectorize",
           "accuracy_domain": "add/mul/div: positive a in [0.5,2], b magnitude in [0.5,2] (add same sign; mul/div random sign); exp/sin: x in [-8,8]",
           "accuracy_metric": "max |v-ref| / max(1,|ref|), reference from double math",
           "ops": {}}
    for op in OPS:
        res["ops"][op] = {"instructions": instr[op]}
    for line in out.splitlines():
        p = line.split()
        if p[0] == "ERR":
            op = p[1]
            res["ops"][op]["err"] = {"H1": float(p[3]), "F32": float(p[5])}
        elif p[0] == "CYCLE":
            op = p[1]
            res["ops"][op]["cycles_per_lane"] = {"H1": float(p[3]), "F32": float(p[5])}
    for op in OPS:
        o = res["ops"][op]
        o["instr_ratio_H1_over_F32"] = o["instructions"]["H1"]["instructions"] / o["instructions"]["F32"]["instructions"]
        o["cycle_ratio_H1_over_F32"] = o["cycles_per_lane"]["H1"] / o["cycles_per_lane"]["F32"]
        res.setdefault("ratios", {})[op] = {
            "instructions": o["instr_ratio_H1_over_F32"],
            "cycles": o["cycle_ratio_H1_over_F32"],
        }
    max_err = max(res["ops"][op]["err"]["H1"] for op in OPS)
    claim = 1e-6
    res["claimed_accuracy_class"] = "f32-class: mixed max relative error <= 1e-6 on stated domain"
    res["max_H1_error"] = max_err
    res["accuracy_gate_met"] = bool(max_err <= claim)
    print(f"max_H1_error {max_err:.6g} gate_met {res['accuracy_gate_met']}")
    with open(os.path.join(ROOT, "grade1_results.json"), "w", encoding="utf-8") as f:
        json.dump(res, f, indent=2)
    lines = [
        "# GRADE1_HALO.md",
        "",
        "Grade-1 halo: `H1 = { double hi; float lo; }` — one double high part plus one f32 correction term. It has no second double. ",
        "The grade-1 elementary polynomials use the grade-1 degree in `NEW_MATH_SPEC.md` (exp degree 6, sin degree 7, cos degree 8).",
        "",
        "Command: `python3 tools/grade1_bench.py`.",
        "",
        "Accuracy claim: **f32-class**, mixed max relative error `|v-ref|/max(1,|ref|) <= 1e-6` on the stated domain. ",
        f"Measured max H1 error: **{max_err:.3g}**. Gate met: **{res['accuracy_gate_met']}**.",
        "",
        "| Op | H1 instr | f32 instr | Instr ratio H1/f32 | H1 cycles/lane | f32 cycles/lane | Cycle ratio | H1 max error | f32 max error |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for op in OPS:
        o = res["ops"][op]
        lines.append(
            f"| {op} | {o['instructions']['H1']['instructions']} | {o['instructions']['F32']['instructions']} | "
            f"{o['instr_ratio_H1_over_F32']:.2f}x | {o['cycles_per_lane']['H1']:.2f} | {o['cycles_per_lane']['F32']:.2f} | "
            f"{o['cycle_ratio_H1_over_F32']:.2f}x | {o['err']['H1']:.3g} | {o['err']['F32']:.3g} |"
        )
    lines += [
        "",
        "CPU: AMD Ryzen 7 3800X; scalar loops, `-fno-tree-vectorize`, TSC reference cycles per lane, best of 5 trials.",
        "The f32 reference uses ordinary float arithmetic and libm `expf`/`sinf`.",
        "Note on instruction ratios for exp/sin: the f32 probe counts only the libm `call` (2 instructions); the libm work is hidden, while H1 inlines the grade-1 polynomial (51 and 56 instructions). Cycle ratios include the real libm call time.",
        "",
    ]
    with open(os.path.join(ROOT, "GRADE1_HALO.md"), "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    print("Wrote GRADE1_HALO.md and grade1_results.json")
    return 0 if res["accuracy_gate_met"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
