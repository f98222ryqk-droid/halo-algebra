#!/usr/bin/env python3
"""Run the 1e8 exact-dyadic test for TwoSum and normalization.

The C reference uses exact signed big-integer arithmetic at a fixed binary
scale (equivalent to Python fractions.Fraction for dyadic values) so 1e8
cases are feasible.  A sample of emitted cases is re-checked with
fractions.Fraction by tools/exact_fraction_check.py.
"""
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
    n = int(sys.argv[1]) if len(sys.argv) > 1 else 100000000
    build = os.path.join(ROOT, ".gpu", "build")
    os.makedirs(build, exist_ok=True)
    with open(os.path.join(ROOT, "gpu", "exact_1e8_tail.c"), encoding="utf-8") as f:
        tail = f.read()
    src = B.C_COMMON + "\n" + B.C_BRANCHLESS + "\n" + tail
    cpath = os.path.join(build, "exact_1e8.c")
    exe = os.path.join(build, "exact_1e8")
    with open(cpath, "w", encoding="utf-8") as f:
        f.write(src)
    with open(os.path.join(ROOT, "gpu", "exact_1e8.c"), "w", encoding="utf-8") as f:
        f.write(src)
    cmd = ["gcc", "-O3", "-mavx2", "-mfma", "-ffp-contract=off", "-frandom-seed=halo",
           cpath, "-o", exe, "-lm"]
    p = subprocess.run(cmd, capture_output=True, text=True)
    if p.returncode != 0:
        print("compile failed:", p.stderr, file=sys.stderr)
        return 1
    sample = os.path.join(ROOT, ".gpu", "exact_sample.txt")
    out = subprocess.run([exe, str(n), sample], capture_output=True, text=True)
    print(out.stdout.strip())
    if out.returncode != 0:
        print(out.stderr, file=sys.stderr)
        return out.returncode
    res = {"N": n, "command": f"python3 tools/exact_1e8.py {n}"}
    for line in out.stdout.splitlines():
        parts = line.split()
        if parts[0] in ("SECONDS", "PAIRS_PER_SEC", "TWO_SUM_BAD", "NORM_BAD", "BOUND_BAD",
                        "NONFINITE", "NONREPRESENTABLE"):
            res[parts[0].lower()] = float(parts[1]) if parts[0] in ("SECONDS", "PAIRS_PER_SEC") else int(parts[1])
        elif parts[0] == "CAT":
            res.setdefault("cats", {})[parts[1]] = {
                "count": int(parts[3]), "two_bad": int(parts[5]),
                "norm_bad": int(parts[7]), "bound_bad": int(parts[9]),
            }
    # Re-check the emitted sample with Python fractions.Fraction.
    fc = subprocess.run([sys.executable, os.path.join(ROOT, "tools", "exact_fraction_check.py"), sample],
                        check=True, capture_output=True, text=True)
    print(fc.stdout.strip())
    for line in fc.stdout.splitlines():
        if line.startswith("FRACTION_CHECK"):
            parts = line.split()
            res["fraction_sample_checked"] = int(parts[1])
            res["fraction_sample_bad"] = int(parts[2])
    with open(os.path.join(ROOT, ".gpu", "exact_results.json"), "w", encoding="utf-8") as f:
        json.dump(res, f, indent=2)
    print("Wrote .gpu/exact_results.json")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
