#!/usr/bin/env python3
"""Run the integer-mantissa Halo shader on the software Vulkan (lavapipe) path."""
from __future__ import annotations

import json
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)
if os.path.join(ROOT, "tools") not in sys.path:
    sys.path.insert(0, os.path.join(ROOT, "tools"))

from gpu_bench import ensure_toolchain, run

OPS = ["add", "sub", "mul", "div"]


def main() -> int:
    local, glslang, inc, lib = ensure_toolchain()
    build = os.path.join(ROOT, ".gpu", "build")
    os.makedirs(build, exist_ok=True)
    env = os.environ.copy()
    env["LD_LIBRARY_PATH"] = lib + ":" + env.get("LD_LIBRARY_PATH", "")
    icd = os.path.join(ROOT, ".gpu", "root", "usr", "share", "vulkan", "icd.d", "lvp_icd.json")
    if os.path.exists(icd):
        env["VK_ICD_FILENAMES"] = icd
    env["XDG_RUNTIME_DIR"] = os.path.join(ROOT, ".gpu")
    os.makedirs(env["XDG_RUNTIME_DIR"], exist_ok=True)
    src = os.path.join(ROOT, "gpu", "halo_intrep.comp")
    spv = {}
    for op, name in enumerate(OPS):
        cpath = os.path.join(build, f"int_op{op}.comp")
        spath = os.path.join(build, f"int_op{op}.spv")
        with open(src, encoding="utf-8") as f:
            text = f.read()
        with open(cpath, "w", encoding="utf-8") as f:
            f.write(text.replace("#if HALO_OP", f"#define HALO_OP {op}\n#if HALO_OP"))
        run([glslang, "-V", cpath, "-o", spath], env=env)
        spv[name] = spath
    host_c = os.path.join(ROOT, "gpu", "halo_vk_bench.c")
    host_bin = os.path.join(build, "halo_vk_bench_int")
    run(["gcc", "-O2", "-I", inc, host_c, "-L", lib, "-lvulkan", "-lm", "-o", host_bin], env=env)
    lanes = 1000000
    reps = 3
    device = None
    ops = {}
    for op in OPS:
        out = run([host_bin, "int", str(OPS.index(op)), spv[op], str(lanes), str(reps)], env=env)
        print(f"--- int {op} ---\n{out.strip()}")
        d = {}
        for line in out.splitlines():
            p = line.split()
            if not p:
                continue
            if p[0] == "DEVICE":
                device = line[len("DEVICE "):]
            elif p[0] in ("MEDIAN", "LANES_PER_SEC", "FINITE", "SAMPLE", "STATUS"):
                d[p[0]] = " ".join(p[1:])
        ops[op] = {
            "lanes_per_s": float(d["LANES_PER_SEC"]),
            "median_s": float(d["MEDIAN"]),
            "status": d.get("STATUS"),
            "sample": d.get("SAMPLE"),
            "finite": d.get("FINITE"),
        }
    path = os.path.join(ROOT, "intrep_results.json")
    res = {}
    if os.path.exists(path):
        res = json.load(open(path, encoding="utf-8"))
    res["gpu"] = {
        "backend": "software Vulkan (lavapipe), not hardware GPU",
        "device": device,
        "lanes": lanes,
        "reps": reps,
        "ops": ops,
    }
    # pair-path reference on the same software Vulkan path from GPU_OR_LANES.md
    pair = {"add": 6.999e7, "mul": 9.606e7, "div": 2.741e7}
    for op, ref in pair.items():
        if op in ops:
            ops[op]["pair_dd_lanes_per_s"] = ref
            ops[op]["ratio_int_over_pair"] = ops[op]["lanes_per_s"] / ref
    json.dump(res, open(path, "w", encoding="utf-8"), indent=2)
    print(json.dumps(res["gpu"], indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
