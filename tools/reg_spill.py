#!/usr/bin/env python3
"""Measure register and stack footprint of packed probes from compiler output.

Uses gcc disassembly (-O2/-O3) and -fstack-usage.  Reports:
  - stack_bytes: compiler stack-usage bytes per function
  - spill stores/loads: moves to/from [rsp...] in the function body
  - store_forward_pairs: stack store followed by a same-offset stack load
    within 12 instructions
  - max_live_regs: backward liveness on GP registers (rsp/rip excluded)
  - regs_used: distinct GP registers referenced
Writes reg_spill_results.json and REG_SPILL.md.
"""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from fractions import Fraction
import json
import os
import re
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)
from halo import backend as B

FLAGS = ["-mfma", "-ffp-contract=off", "-frandom-seed=halo", "-fno-tree-vectorize", "-fstack-usage", "-c"]
REG64 = ["rax","rbx","rcx","rdx","rsi","rdi","rbp","r8","r9","r10","r11","r12","r13","r14","r15"]
ALIAS = {}
for r in REG64:
    ALIAS[r] = r
for full, p32 in [("rax","eax"),("rbx","ebx"),("rcx","ecx"),("rdx","edx"),("rsi","esi"),("rdi","edi"),("rbp","ebp")]:
    ALIAS[p32] = full
for i in range(8, 16):
    ALIAS[f"r{i}d"] = f"r{i}"
    ALIAS[f"r{i}w"] = f"r{i}"
    ALIAS[f"r{i}b"] = f"r{i}"
for full in ["rax","rbx","rcx","rdx","rsi","rdi","rbp"]:
    ALIAS[full[0]+"l"] = full
    ALIAS[full[0]+"h"] = full
CALLER_SAVED = {"rax","rcx","rdx","rsi","rdi","r8","r9","r10","r11"}
ARG_REGS = {"rdi","rsi","rdx","rcx","r8","r9"}
RET_REGS = {"rax","rdx"}

def regs_in(text: str):
    out = set()
    for w in re.findall(r"\b[a-z][a-z0-9]*\b", text):
        if w in ALIAS:
            out.add(ALIAS[w])
    return out

def parse_funcs(dis: str):
    funcs = {}
    cur = None
    for line in dis.splitlines():
        lm = re.match(r"^[0-9a-f]+ <([^>]+)>:", line)
        if lm:
            cur = lm.group(1); funcs[cur] = []; continue
        im = re.match(r"^\s+[0-9a-f]+:\s+(?:[0-9a-f]{2}\s+)+\s*(.*)$", line)
        if im and cur is not None:
            txt = im.group(1).strip()
            if txt: funcs[cur].append(txt)
    return funcs

def parse_stack_su(text: str):
    out = {}
    for line in text.splitlines():
        parts = line.split("\t")
        if len(parts) >= 2 and ":" in parts[0]:
            fn = parts[0].rsplit(":", 1)[1]
            try: out[fn] = int(parts[1])
            except ValueError: pass
    return out

def analyze_func(instrs):
    stack_ops = 0; spill_stores = 0; spill_loads = 0
    stores = []  # (index, offset)
    forward = 0; seen_store = {}
    max_live = 0
    live = set()
    used_regs = set()
    # instructions are in address order
    for idx, txt in enumerate(instrs):
        mnem = txt.split()[0] if txt.split() else ""
        ops = txt[len(mnem):].strip()
        parts = [p.strip() for p in ops.split(",")] if ops else []
        # normalize memory stack references
        offs = []
        for p in parts:
            for mm in re.finditer(r"\[(?:rsp|rbp)(?:\s*([+-])\s*(0x[0-9a-f]+|[0-9]+))?\]", p):
                sign = -1 if mm.group(1) == "-" else 1
                val = int(mm.group(2), 0) if mm.group(2) else 0
                offs.append(sign*val)
        is_mem = any("[" in p for p in parts)
        if is_mem and any("rsp" in p or "rbp" in p for p in parts) and not mnem.startswith("lea"):
            stack_ops += 1
            # determine store: intel dest is first operand
            if parts and "[" in parts[0]:
                spill_stores += 1
                for o in offs:
                    stores.append((idx, o))
                    seen_store[o] = idx
            elif len(parts) >= 2 and "[" in parts[1]:
                spill_loads += 1
                for o in offs:
                    if o in seen_store and idx - seen_store[o] <= 12:
                        forward += 1
        # liveness uses/defs
        uses = set(); defs = set()
        base_m = mnem.rstrip("bwlq") if mnem[-1:] in "bwlq" else mnem
        # operands registers
        for i, p in enumerate(parts):
            rr = regs_in(p)
            if i == 0 and "[" not in p and rr and mnem not in ("cmp","test","push","call","jmp","ret") and not mnem.startswith("j"):
                defs |= rr
                # read-modify-write ALU ops also use dest; xor r,r is a zero idiom
                if mnem in ("add","sub","and","or","xor","shl","shr","sar","adc","sbb") and not ("xor" in mnem and len(rr)==1):
                    pass
                # treat ALU as use+def conservatively
                if mnem in ("add","sub","and","or","xor","shl","shr","sar","adc","sbb"):
                    uses |= rr
            else:
                uses |= rr
        if mnem.startswith("call"):
            uses |= ARG_REGS
            defs |= CALLER_SAVED
        elif mnem.startswith("ret"):
            uses |= RET_REGS
        elif mnem.startswith("push"):
            uses |= regs_in(ops) | {"rsp"}
        elif mnem.startswith("pop"):
            defs |= regs_in(ops) | {"rsp"}
        # exclude rsp from pressure count
        live -= {"rsp"}
        uses -= {"rsp"} - {"rsp"}
        defs -= {"rsp"}
        # live_out is current live before instruction; live_in after
        max_live = max(max_live, len(live), len(live | uses))
        live = (live - defs) | uses
        used_regs |= uses | defs
    # account return registers
    max_live = max(max_live, len(live | RET_REGS))
    return {"stack_mem_ops": stack_ops, "spill_stores": spill_stores,
            "spill_loads": spill_loads, "store_forward_pairs": forward,
            "max_live_regs": max_live, "regs_used": len(used_regs)}

def probes():
    lit = lambda x: B._i_lit_frac(Fraction(x))
    return {
        "i_add": "I probe(I x, I y) { return i_add(x, y); }",
        "i_sub": "I probe(I x, I y) { return i_sub(x, y); }",
        "i_mul": "I probe(I x, I y) { return i_mul(x, y); }",
        "i_div": "I probe(I x, I y) { return i_div(x, y); }",
        "i_recip": "I probe(I x) { return i_recip(x); }",
        "i_fma": "I probe(I x, I y) { I k = %s; return i_fma(x, y, k); }" % lit(Fraction(3,4)),
        "i_abs": "I probe(I x) { return i_abs(x); }",
        "i_sel": "I probe(I x) { return i_sel(1, x, i_zero()); }",
        "i_cmp": "int probe(I x) { return i_cmp(x, i_zero()); }",
        "h_exp": "I probe(I x) { return i_exp(x); }",
        "h_log": "I probe(I x) { return i_log(x); }",
        "h_sin": "I probe(I x) { return i_sin(x); }",
        "h_cos": "I probe(I x) { return i_cos(x); }",
        "h_sqrt": "I probe(I x) { return i_sqrt(x); }",
        "h_root5": "I probe(I x) { return i_root5(x); }",
        "h_falloff": "I probe(I x) { return i_mul(i_sin(x), i_exp(i_neg(x))); }",
    }

def analyze(name_body, opt):
    name, body = name_body
    src = ("#include <stdint.h>\n#include <math.h>\n" + B.C_INTREP + "\n" +
           B._grade_helpers_i(3, {2, 5}) +
           "\n__attribute__((noinline, no_stack_protector, optimize(\"no-optimize-sibling-calls\"))) " + body + "\n")
    with tempfile.TemporaryDirectory(prefix="halo_rs_") as d:
        c = os.path.join(d, "p.c"); o = os.path.join(d, "p.o")
        open(c, "w").write(src)
        subprocess.run(["gcc", opt, *FLAGS, c, "-o", o], check=True, capture_output=True, text=True)
        su = parse_stack_su(open(os.path.join(d, "p.su")).read()) if os.path.exists(os.path.join(d, "p.su")) else {}
        dis = subprocess.run(["objdump", "-d", "-M", "intel", o], check=True, capture_output=True, text=True).stdout
    funcs = parse_funcs(dis)
    probe_fn = funcs.get("probe", [])
    pa = analyze_func(probe_fn)
    callee = {}
    for fn, bodyi in funcs.items():
        if fn == "probe": continue
        if any((fn + ">") in t for t in []):
            pass
    # include only functions directly called by probe (one level, plus non-inline core ops)
    called = set()
    for t in probe_fn:
        m = re.search(r"call\s+[0-9a-fx]+\s+<([^>]+)>", t)
        if m: called.add(m.group(1))
    for fn in sorted(called):
        if fn in funcs:
            callee[fn] = {"stack_bytes": su.get(fn, 0), **analyze_func(funcs[fn])}
    # stack bytes per call: wrapper plus max callee stack (callee-saved + frame)
    max_stack = max([su.get("probe", 0)] + [v["stack_bytes"] for v in callee.values()])
    return {"probe": {"stack_bytes": su.get("probe", 0), **pa},
            "callees": callee, "max_stack_bytes": max_stack,
            "total_spill_stores": pa["spill_stores"] + sum(v["spill_stores"] for v in callee.values()),
            "total_spill_loads": pa["spill_loads"] + sum(v["spill_loads"] for v in callee.values()),
            "total_store_forward_pairs": pa["store_forward_pairs"] + sum(v["store_forward_pairs"] for v in callee.values()),
            "max_live_regs": max([pa["max_live_regs"]] + [v["max_live_regs"] for v in callee.values()]),
            "regs_used": max([pa["regs_used"]] + [v["regs_used"] for v in callee.values()])}

def main():
    ps = list(probes().items())
    results = {}
    def one(task):
        name, body = task
        return name, {opt: analyze(task, opt) for opt in ("-O2", "-O3")}
    with ThreadPoolExecutor(max_workers=8) as ex:
        for name, res in ex.map(one, ps):
            results[name] = res
            print(name, "max_live", res["-O2"]["max_live_regs"], res["-O3"]["max_live_regs"],
                  "stack", res["-O2"]["max_stack_bytes"], res["-O3"]["max_stack_bytes"],
                  "spills", res["-O2"]["total_spill_stores"] + res["-O2"]["total_spill_loads"],
                  res["-O3"]["total_spill_stores"] + res["-O3"]["total_spill_loads"])
    out = {"method": "gcc disassembly + -fstack-usage; GP liveness excludes rsp/rip",
           "bounds": {"max_stack_bytes": 0, "max_live_regs": 0, "max_spill_ops": 0, "max_store_forward_pairs": 0},
           "probes": results}
    # propose tight measured ceilings
    b = out["bounds"]
    b["max_stack_bytes"] = max(v[o]["max_stack_bytes"] for v in results.values() for o in ("-O2","-O3"))
    b["max_live_regs"] = max(v[o]["max_live_regs"] for v in results.values() for o in ("-O2","-O3"))
    b["max_spill_ops"] = max(v[o]["total_spill_stores"] + v[o]["total_spill_loads"] for v in results.values() for o in ("-O2","-O3"))
    b["max_store_forward_pairs"] = max(v[o]["total_store_forward_pairs"] for v in results.values() for o in ("-O2","-O3"))
    json.dump(out, open(os.path.join(ROOT, "reg_spill_results.json"), "w", encoding="utf-8"), indent=2)
    rows = []
    for name, r in results.items():
        for opt in ("-O2","-O3"):
            v = r[opt]
            rows.append(f"| `{name}` | {opt} | {v['probe']['stack_bytes']} | {v['max_stack_bytes']} | {v['total_spill_stores']} | {v['total_spill_loads']} | {v['total_store_forward_pairs']} | {v['max_live_regs']} | {v['regs_used']} |")
    lines = ["# Register and spill measurement (W15)\n\n",
             "Measured from `gcc` disassembly and `-fstack-usage` at `-O2` and `-O3` (probe wrapper plus one-level callees).\n",
             "GP liveness excludes `rsp` and `rip`. Stack bytes are per call from the compiler's `.su` file.\n",
             "Store-forward pairs count a stack store followed by a same-offset stack load within 12 instructions.\n\n",
             "| Probe | Opt | Probe stack bytes | Max stack bytes | Spill stores | Spill loads | Store-forward pairs | Max live regs | Regs used |\n",
             "|---|---|---:|---:|---:|---:|---:|---:|---:|\n"] + [r+"\n" for r in rows] + [
             f"\n**Enforceable bound:** no packed probe exceeds **{b['max_stack_bytes']} stack bytes per call**, **{b['max_live_regs']} live GP registers**, "
             f"**{b['max_spill_ops']} spill load/store ops**, or **{b['max_store_forward_pairs']} store-forwarding pairs** at `-O2` or `-O3`. "
             "These are measured ceilings, not architectural limits.\n"]
    open(os.path.join(ROOT, "REG_SPILL.md"), "w", encoding="utf-8").write("".join(lines))
    print("bounds", b)

if __name__ == "__main__":
    main()
