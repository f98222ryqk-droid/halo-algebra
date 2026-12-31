#!/usr/bin/env python3
"""Measure and test the bit-level branchless normalization and add."""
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


def count_probe(source: str):
    build = os.path.join(ROOT, ".gpu", "build")
    os.makedirs(build, exist_ok=True)
    cpath = os.path.join(build, "norm_count.c")
    opath = os.path.join(build, "norm_count.o")
    with open(cpath, "w", encoding="utf-8") as f:
        f.write(source)
    subprocess.run(["gcc", "-O2", "-mfma", "-ffp-contract=off", "-frandom-seed=halo",
                    "-c", cpath, "-o", opath], check=True, capture_output=True, text=True)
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
    n = int(sys.argv[1]) if len(sys.argv) > 1 else 10000000
    probes = {
        "h_norm (branchy baseline)": (B.C_COMMON + B.C_FMA_FUSED, "H probe(H x){return h_norm(x.hi,x.lo,x.e);}"),
        "h_add (branchy baseline)": (B.C_COMMON + B.C_FMA_FUSED, "H probe(H x){H y={0.75,0.0,1};return h_add(x,y);}"),
        "h_sc_bl (new bit-level scale)": (B.C_COMMON + B.C_BRANCHLESS, "double probe(double x,int k){return h_sc_bl(x,k);}"),
        "h_frexp_bl (new lean bit frexp)": (B.C_COMMON + B.C_BRANCHLESS, "H probe(H x){HFP f=h_frexp_bl(x.hi);return (H){f.m,0,f.p};}"),
        "h_norm_bl (new branchless norm)": (B.C_COMMON + B.C_BRANCHLESS, "H probe(H x){return h_norm_bl(x.hi,x.lo,x.e);}"),
        "h_add_bl (new branchless add)": (B.C_COMMON + B.C_BRANCHLESS, "H probe(H x){H y={0.75,0.0,1};return h_add_bl(x,y);}"),
    }
    counts = {}
    for name, (prefix, body) in probes.items():
        ins, br = count_probe(prefix + "\n" + body + "\n")
        counts[name] = {"instructions": ins, "branches": br}
        print(f"{name}: {ins} instructions, {br} branches")

    tail_path = os.path.join(ROOT, "gpu", "branchless_norm_test_tail.c")
    with open(tail_path, encoding="utf-8") as f:
        tail = f.read()
    src = B.C_COMMON + "\n" + B.C_BRANCHLESS + "\n" + tail
    build = os.path.join(ROOT, ".gpu", "build")
    os.makedirs(build, exist_ok=True)
    cpath = os.path.join(build, "branchless_norm_test.c")
    exe = os.path.join(build, "branchless_norm_test")
    with open(cpath, "w", encoding="utf-8") as f:
        f.write(src)
    subprocess.run(["gcc", "-O2", "-mfma", "-ffp-contract=off", "-frandom-seed=halo",
                    cpath, "-o", exe, "-lm"], check=True)
    out = subprocess.run([exe, str(n)], capture_output=True, text=True)
    print(out.stdout.strip())
    if out.returncode != 0:
        print(out.stderr, file=sys.stderr)
        return out.returncode
    res = {"N": n, "counts": counts, "command": f"python3 tools/branchless_norm.py {n}"}
    for line in out.stdout.splitlines():
        p = line.split()
        if p[0] == "NORM_BAD":
            res["norm_bad"] = int(p[1])
        elif p[0] == "ADD_BAD":
            res["add_bad"] = int(p[1])
    with open(os.path.join(ROOT, ".gpu", "branchless_norm_results.json"), "w", encoding="utf-8") as f:
        json.dump(res, f, indent=2)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
