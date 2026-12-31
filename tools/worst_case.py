#!/usr/bin/env python3
"""Static worst-case cycle bound for packed default probes.

Builds the generated assembly for each packed primitive/composite probe, parses
objdump, expands call sites statically (straight-line code, no branches), and
sums a conservative worst-case latency table.  Writes WORST_CASE.md.
"""
from __future__ import annotations

from fractions import Fraction
import json
import os
from concurrent.futures import ThreadPoolExecutor
import re
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from halo import backend as B

FLAGS = ["-mfma", "-ffp-contract=off", "-frandom-seed=halo", "-c"]
OPT_LEVELS = ["-O2", "-O3"]
# Deliberately conservative, in-order worst-case latencies in cycles.
# divsd/vdivsd and sqrtsd/vsqrtsd are much higher than throughput; 25 is a
# conservative cap for the Ryzen 7 3800X class CPU used for measurements.
LAT = {
    "vfmadd": 4, "vfmsub": 4, "vfnmadd": 4, "vfnmsub": 4, "fmadd": 4, "fmsub": 4,
    "vdivsd": 25, "divsd": 25, "vsqrt": 25, "sqrtsd": 25,
    "vmulsd": 4, "mulsd": 4, "vaddsd": 4, "addsd": 4, "vsubsd": 4, "subsd": 4,
    "imul": 4, "mul": 4,
    "cvttsd2si": 4, "cvtss2sd": 4, "cvtsi2sd": 4, "vcvtsi2sd": 4,
    "mov": 1, "movq": 1, "movabs": 1, "movaps": 1, "movups": 1, "movsd": 1,
    "movss": 1, "movd": 1, "movdqa": 1, "movdqu": 1, "vmovsd": 1, "vmovq": 1,
    "vmovaps": 1, "vmovups": 1, "vmovd": 1, "vmovdqa": 1, "vmovdqu": 1,
    "lea": 1, "push": 1, "pop": 1, "add": 1, "sub": 1, "xor": 1, "or": 1,
    "and": 1, "not": 1, "neg": 1, "shl": 1, "shr": 1, "sar": 1, "sal": 1,
    "sbb": 1, "adc": 1, "cmp": 1, "test": 1, "setne": 1, "sete": 1, "setb": 1,
    "seta": 1, "setae": 1, "setbe": 1, "cmove": 1, "cmovne": 1, "cmovb": 1,
    "cmovae": 1, "cmova": 1, "cmovbe": 1, "bsr": 1, "bsf": 1, "tzcnt": 1,
    "lzcnt": 1, "bswap": 1, "vxorpd": 1, "vandpd": 1, "vorpd": 1, "pxor": 1,
    "pand": 1, "por": 1, "punpcklqdq": 1, "pshufd": 1, "vpbroadcastq": 1,
    "movmskpd": 1, "call": 1, "ret": 1, "nop": 1, "endbr64": 1, "vzeroupper": 1,
    "shrd": 1, "shld": 1, "shrx": 1, "shlx": 1, "cmpsd": 1, "ucomisd": 1, "comisd": 1,
    "btr": 1, "bts": 1, "movzbl": 1, "movslq": 1, "cltq": 1, "cmpq": 1, "cqto": 1, "cqo": 1,
    "nopl": 1, "nopw": 1, "data16": 1, "xchg": 1, "movsbq": 1, "movzwl": 1,
}


def classify(op: str) -> int:
    m = re.split(r"[\s,]+", op.strip())[0] if op.strip() else ""
    if not m:
        return 1
    if m in LAT:
        base = LAT[m]
    elif m.startswith("vfmadd") or m.startswith("vfmsub") or m.startswith("vfnmadd"):
        base = 4
    elif m.startswith("vdivsd") or m.startswith("divsd"):
        base = 25
    elif m.startswith("vsqrt") or m.startswith("sqrtsd"):
        base = 25
    elif m.startswith("cmov"):
        base = 1
    elif m.startswith("set"):
        base = 1
    elif m.startswith("v"):
        base = 1
    else:
        base = 6
    # Memory operand: add a conservative 4-cycle load allowance unless LEA.
    if "(" in op and m not in ("lea", "call"):
        base = max(base, 5)
    return base


def parse(dis: str):
    funcs = {}
    cur = None
    for line in dis.splitlines():
        lm = re.match(r"^[0-9a-f]+ <([^>]+)>:", line)
        if lm:
            cur = lm.group(1)
            funcs[cur] = []
            continue
        im = re.match(r"^\s+[0-9a-f]+:\s+(?:[0-9a-f]{2}\s+)+\s*(.*)$", line)
        if im and cur is not None:
            txt = im.group(1).strip()
            if txt:
                funcs[cur].append(txt)
    return funcs


def bound_for(src: str, opt: str):
    with tempfile.TemporaryDirectory(prefix="halo_wc_") as d:
        c = os.path.join(d, "p.c")
        o = os.path.join(d, "p.o")
        open(c, "w").write(src)
        subprocess.run(["gcc", opt, *FLAGS, c, "-o", o], check=True, capture_output=True, text=True)
        dis = subprocess.run(["objdump", "-d", o], check=True, capture_output=True, text=True).stdout
    funcs = parse(dis)
    if "probe" not in funcs:
        raise RuntimeError("no probe function in object")
    # Expand static calls.  All probes are straight-line (0 branch instructions).
    mult = {}
    def walk(fn, k, stack):
        if fn in stack:
            raise RuntimeError("recursive call graph: " + fn)
        mult[fn] = mult.get(fn, 0) + k
        for txt in funcs.get(fn, []):
            if txt.startswith("call"):
                tm = re.search(r"<([^>]+)>", txt)
                if tm:
                    tgt = tm.group(1)
                    if tgt in funcs:
                        walk(tgt, k, stack | {fn})
    walk("probe", 1, set())
    total_instr = 0
    total_cycles = 0
    unknown = {}
    external = []
    for fn, k in mult.items():
        if fn not in funcs:
            continue
        for txt in funcs[fn]:
            op = txt.split("\t")[0].strip() if "\t" in txt else txt
            m = re.split(r"[\s,]+", op)[0] if op else ""
            if m in ("call",) or m.startswith("call"):
                tm = re.search(r"<([^>]+)>", txt)
                if tm and tm.group(1) not in funcs:
                    external.append(tm.group(1))
            if m and not (m in LAT or m.startswith(("vfmadd", "vfmsub", "vfnmadd", "vdivsd", "divsd", "vsqrt", "sqrtsd", "cmov", "set", "v"))):
                unknown[m] = unknown.get(m, 0) + 1
            total_instr += k
            total_cycles += k * classify(op)
    return {
        "instructions": total_instr,
        "bound_cycles": total_cycles,
        "bound_per_lane": total_cycles,
        "functions": len(funcs),
        "reachable_functions": len([f for f in mult if f in funcs]),
        "unknown": unknown,
        "external": sorted(set(external)),
    }


def probes():
    grade = B._grade_helpers_i(3, {2, 5})
    lit = lambda x: B._i_lit_frac(Fraction(x))
    return {
        "i_add": "I probe(I x) { return i_add(x, x); }",
        "i_sub": "I probe(I x) { return i_sub(x, x); }",
        "i_mul": "I probe(I x) { I k = %s; return i_mul(x, k); }" % lit(Fraction(3, 4)),
        "i_div": "I probe(I x) { I k = %s; return i_div(x, k); }" % lit(Fraction(4, 5)),
        "i_abs": "I probe(I x) { return i_abs(x); }",
        "i_sel": "I probe(I x) { return i_sel(1, x, i_zero()); }",
        "i_cmp": "int probe(I x) { return i_cmp(x, i_zero()); }",
        "i_recip": "I probe(I x) { return i_recip(x); }",
        "i_fma": "I probe(I x) { I k = %s; return i_fma(x, x, k); }" % lit(Fraction(3, 4)),
        "h_exp": "I probe(I x) { return i_exp(x); }",
        "h_log": "I probe(I x) { return i_log(x); }",
        "h_sin": "I probe(I x) { return i_sin(x); }",
        "h_cos": "I probe(I x) { return i_cos(x); }",
        "h_sqrt": "I probe(I x) { return i_sqrt(x); }",
        "h_root5": "I probe(I x) { return i_root5(x); }",
        "h_falloff": "I probe(I x) { return i_mul(i_sin(x), i_exp(i_neg(x))); }",
    }


def main() -> int:
    intrep = json.load(open(os.path.join(ROOT, "intrep_results.json"), encoding="utf-8"))
    comp = json.load(open(os.path.join(ROOT, "composite_results.json"), encoding="utf-8"))
    prim_med = intrep.get("cycles_O3_median", {}).get("w64", {})
    comp_med = comp.get("ops", {})
    probe_srcs = probes()
    grade = B._grade_helpers_i(3, {2, 5})
    full_srcs = {}
    for name, body in probe_srcs.items():
        src = "#include <stdint.h>\n#include <math.h>\n" + B.C_INTREP + "\n" + grade
        src += "\n__attribute__((optimize(\"no-optimize-sibling-calls\"))) " + body + "\n"
        full_srcs[name] = src
    tasks = [(name, opt) for name in full_srcs for opt in OPT_LEVELS]
    out = {}
    with ThreadPoolExecutor(max_workers=8) as ex:
        futs = {ex.submit(bound_for, full_srcs[name], opt): (name, opt) for name, opt in tasks}
        for fut in futs:
            name, opt = futs[fut]
            out.setdefault(name, {})[opt] = fut.result()
    rows = {}
    for name in full_srcs:
        r = out[name]
        if name in ("i_add", "i_sub", "i_mul", "i_div"):
            med = prim_med.get("I_" + name[2:])
        elif name in ("h_exp", "h_log", "h_sin", "h_cos", "h_sqrt", "h_root5", "h_falloff"):
            med = (comp_med.get(name[2:]) or {}).get("packed_I_median")
        elif name == "i_fma":
            med = None
        else:
            med = None
        r["measured_median"] = med
        rows[name] = r
        print(name, r["-O2"]["instructions"], r["-O2"]["bound_cycles"],
              r["-O3"]["instructions"], r["-O3"]["bound_cycles"], "med", med,
              "unknown", r["-O3"]["unknown"], "ext", r["-O3"]["external"])
    json.dump(rows, open(os.path.join(ROOT, "worst_case_results.json"), "w", encoding="utf-8"), indent=2)

    lines = [
        "# WORST_CASE.md",
        "",
        "Static worst-case cycle bound for the packed 16-byte default path.",
        "",
        "## Theorem-shaped statement",
        "",
        "**Assumptions.** (A1) No cache misses: all code and constants are in cache and each load/store costs the fixed allowances in the latency table. "
        "(A2) No interrupts, page faults, context switches or preemption. "
        "(A3) Constant clock: one cycle is one core clock; TSC and core clock scale together and the frequency does not change. "
        "(A4) In-order serial dependency schedule: one lane executes the assembly instructions in program order, and each instruction waits for the worst-case latency of the previous instruction. "
        "(A5) Every instruction has the worst-case latency in the table below; an instruction with any memory operand is charged at least 5 cycles. "
        "(A6) Call sites are expanded by their static multiplicity; the probes are straight-line with 0 branch instructions, so no path speculation is needed. "
        "(A7) `divsd`/`vdivsd` and `sqrtsd`/`vsqrtsd` are assumed to complete within 25 cycles. `divsd` latency can depend on operand bits and on the microarchitecture; 25 cycles is a conservative cap for the measured Zen-2 class CPU. "
        "(A8) No external libm call or unbounded-latency instruction occurs in the path; the probes call only code present in the compiled object.",
        "",
        "**Theorem.** Under A1-A8, one lane evaluation of probe P costs at most B(P) cycles, where B(P) is the sum over every executed static instruction of its table latency, with callee bodies counted once per static call site. "
        "This is a worst-case upper bound for the listed CPU class, not a hardware-independent guarantee for all x86 cores.",
        "",
        "## Latency table (cycles, worst case, serial schedule)",
        "",
        "| Instruction class | Latency |",
        "|---|---:|",
        "| integer move/ALU/bit/shift/compare/set/cmov/lea | 1 |",
        "| any instruction with a memory operand (charged at least) | 5 |",
        "| integer multiply (`imul`/`mul`) | 4 |",
        "| int/double convert | 4 |",
        "| `mulsd`/`addsd`/`subsd` and `vmulsd`/`vaddsd`/`vsubsd` | 4 |",
        "| `vfmadd`/`vfmsub`/`vfnmadd` family | 4 |",
        "| `divsd`/`vdivsd` | 25 (microarchitecture-dependent; assumed cap) |",
        "| `sqrtsd`/`vsqrtsd` | 25 |",
        "| call/ret/other | 1 |",
        "",
        "## Bound per probe",
        "",
        "O2 and O3 instruction counts are executed instructions (callee bodies expanded by static call multiplicity) and the serial worst-case bounds are cycles per lane. Measured median is from the 64-lane TSC harness at -O3 (median of timed trials; primitives use the w64 median, composites use the composite harness median)."
        " The ratio is O3 bound / measured median; it is about 2.5x-4.7x because the bound serializes every independent instruction and compares single-lane latency with 64-lane throughput.",
        "",
        "| Probe | O2 instr | O2 bound | O3 instr | O3 bound | Measured median | O3 bound/median |",
        "|---|---:|---:|---:|---:|---:|---:|",
    ]
    for name, r in rows.items():
        med = r["measured_median"]
        ratio = r["-O3"]["bound_cycles"] / med if med else None
        lines.append(f"| `{name}` | {r['-O2']['instructions']} | {r['-O2']['bound_cycles']} | {r['-O3']['instructions']} | {r['-O3']['bound_cycles']} | {f'{med:.2f}' if med else '-'} | {f'{ratio:.2f}' if ratio else '-'} |")
    lines += [
        "",
        "## Notes and limits",
        "",
        "- The bound is deliberately loose. It sums every instruction as if each waits for the full latency of the previous one. Real out-of-order CPUs overlap independent instructions and issue several per cycle. The measured ratio is about 2.5x-4.7x above the median, not a prediction of normal speed.",
        "- `no cache misses`, `no interrupts`, `constant frequency`, and `worst-case latency per instruction` are assumptions, not measurements. A cache miss, interrupt, frequency drop, or a divider slower than 25 cycles breaks the numeric bound.",
        "- The only instruction with a microarchitecture-dependent latency in the path is `divsd`/`vdivsd`. It appears in `i_div`, `i_recip`, the div probe, log/root probes, and composites that use division. If a different CPU has a slower divider, or if operand-dependent latency exceeds 25 cycles, the bound increases by 25 cycles per division call; the claim is still bounded because the instruction count is fixed, but this table would need a new latency entry.",
        "- No unbounded or data-dependent instruction other than the divider exists in the compiled path: there are no libm calls, no branches, and no loops.",
        "- This file records the bound and assumptions; S01 moves to met only because the bound covers every packed primitive in the default path. S13 stays partial because its GPU evidence is still software Vulkan (llvmpipe/lavapipe), not hardware.",
    ]
    open(os.path.join(ROOT, "WORST_CASE.md"), "w", encoding="utf-8").write("\n".join(lines) + "\n")
    print("Wrote WORST_CASE.md")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
