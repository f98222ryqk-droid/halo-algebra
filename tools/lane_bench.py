#!/usr/bin/env python3
"""Build/run the AVX2 8-lane branchy-vs-branchless h_add benchmark."""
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


def main() -> int:
    build = os.path.join(ROOT, ".gpu", "build")
    os.makedirs(build, exist_ok=True)
    inc = os.path.join(ROOT, "gpu", "lane_bench_avx2.inc.c")
    with open(inc, encoding="utf-8") as f:
        tail = f.read()
    src = B.C_COMMON + "\n" + B.C_BRANCHLESS + "\n" + tail
    cpath = os.path.join(build, "lane_bench.c")
    exe = os.path.join(build, "lane_bench")
    with open(cpath, "w", encoding="utf-8") as f:
        f.write(src)
    # Note: the full source is also kept as a generated artifact under gpu/.
    with open(os.path.join(ROOT, "gpu", "lane_bench.c"), "w", encoding="utf-8") as f:
        f.write(src)
    cmd = ["gcc", "-O3", "-mavx2", "-mfma", "-ffp-contract=off", "-frandom-seed=halo",
           cpath, "-o", exe, "-lm"]
    p = subprocess.run(cmd, capture_output=True, text=True)
    if p.returncode != 0:
        print("compile failed:", p.stderr, file=sys.stderr)
        return 1
    out = subprocess.run([exe], check=True, capture_output=True, text=True).stdout
    print(out.strip())
    res = {}
    for line in out.splitlines():
        m = re.match(r"MODE (\w+) BRANCHY_CPL ([0-9.]+) BL_AVX2_CPL ([0-9.]+) MISMATCH (\d+)", line)
        if m:
            res[m.group(1)] = {"branchy": float(m.group(2)), "bl": float(m.group(3)),
                               "mismatch": int(m.group(4))}
    with open(os.path.join(ROOT, ".gpu", "lane_results.json"), "w", encoding="utf-8") as f:
        json.dump({"results": res,
                   "command": "python3 tools/lane_bench.py",
                   "compile": "gcc -O3 -mavx2 -mfma -ffp-contract=off -frandom-seed=halo"},\
                  f, indent=2)
    print("Wrote .gpu/lane_results.json")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
