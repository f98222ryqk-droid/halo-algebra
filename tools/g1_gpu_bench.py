#!/usr/bin/env python3
"""Run grade-1 halo and plain f32 on the software Vulkan (lavapipe) path."""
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

from gpu_bench import ensure_toolchain, f32_shader_source, run

OPS = ["add", "mul", "div", "exp", "sin"]

G1_SHADER = r'''#version 450
#extension GL_ARB_gpu_shader_int64 : require
layout(local_size_x = 64) in;
struct G1 { double hi; float lo; float pad; };
layout(std430, binding=0) readonly buffer IA { G1 a[]; };
layout(std430, binding=1) readonly buffer IB { G1 b[]; };
layout(std430, binding=2) writeonly buffer OU { G1 o[]; };

void two_sum(double a, double b, out double s, out double e) {
    s = a + b;
    double bv = s - a;
    e = (a - (s - bv)) + (b - bv);
}
void two_prod(double a, double b, out double p, out double e) {
    p = a * b;
    e = fma(a, b, -p);
}
G1 g1_add(G1 a, G1 b) {
    double s, e;
    two_sum(a.hi, b.hi, s, e);
    e += double(a.lo) + double(b.lo);
    double s2 = s + e;
    double e2 = e - (s2 - s);
    G1 r; r.hi = s2; r.lo = float(e2); r.pad = 0.0; return r;
}
G1 g1_mul(G1 a, G1 b) {
    double p, pe;
    two_prod(a.hi, b.hi, p, pe);
    pe += a.hi * double(b.lo) + double(a.lo) * b.hi;
    double q = p + pe;
    double qe = pe - (q - p);
    G1 r; r.hi = q; r.lo = float(qe); r.pad = 0.0; return r;
}
G1 g1_div(G1 a, G1 b) {
    double q = a.hi / b.hi;
    double p, pe;
    two_prod(q, b.hi, p, pe);
    double rem = (a.hi - p) + (double(a.lo) - pe - q * double(b.lo));
    double c = rem / b.hi;
    double s = q + c;
    double e = c - (s - q);
    G1 r; r.hi = s; r.lo = float(e); r.pad = 0.0; return r;
}
G1 g1_exp(G1 a) {
    double x = a.hi + double(a.lo);
    double kd = x * 1.4426950408889634 + ((x >= 0.0) ? 0.5 : -0.5);
    int k = int(kd);
    double r = (x - double(k) * 0.6931471805599453) - double(k) * 2.3190468138462996e-17;
    double p = 1.0 / 720.0;
    p = p * r + 1.0 / 120.0;
    p = p * r + 1.0 / 24.0;
    p = p * r + 1.0 / 6.0;
    p = p * r + 0.5;
    p = p * r + 1.0;
    p = p * r + 1.0;
    uint64_t ub = uint64_t(1023 + k) << 52u;
    double f = uint64BitsToDouble(ub);
    G1 rr; rr.hi = p * f; rr.lo = 0.0; rr.pad = 0.0; return rr;
}
G1 g1_sin(G1 a) {
    double x = a.hi + double(a.lo);
    int k = int(floor(x * 0.6366197723675814 + 0.5));
    double r = (x - double(k) * 1.5707963267948966) - double(k) * 6.123233995736766e-17;
    double r2 = r * r;
    double sp = -1.9841269841269841e-4;
    sp = sp * r2 + 8.3333333333333332e-3;
    sp = sp * r2 + -0.16666666666666666;
    sp = sp * r2 + 1.0;
    double s = r * sp;
    double cp = 2.4801587301587302e-5;
    cp = cp * r2 + -1.3888888888888889e-3;
    cp = cp * r2 + 4.1666666666666664e-2;
    cp = cp * r2 + -0.5;
    cp = cp * r2 + 1.0;
    int q = k & 3;
    double base = ((q & 1) != 0) ? cp : s;
    double sg = ((q >> 1) & 1) != 0 ? -1.0 : 1.0;
    G1 rr; rr.hi = base * sg; rr.lo = 0.0; rr.pad = 0.0; return rr;
}
void main() {
    uint i = gl_GlobalInvocationID.x;
    G1 x = a[i];
    G1 y = b[i];
    G1 r;
#if HALO_OP == 0
    r = g1_add(x, y);
#elif HALO_OP == 1
    r = g1_mul(x, y);
#elif HALO_OP == 2
    r = g1_div(x, y);
#elif HALO_OP == 3
    r = g1_exp(x);
#else
    r = g1_sin(x);
#endif
    o[i] = r;
}
'''


def main() -> int:
    local, glslang, inc, lib = ensure_toolchain()
    gpu_src = os.path.join(ROOT, "gpu")
    build = os.path.join(ROOT, ".gpu", "build")
    os.makedirs(build, exist_ok=True)
    with open(os.path.join(gpu_src, "halo_g1.comp"), "w", encoding="utf-8") as f:
        f.write(G1_SHADER)
    with open(os.path.join(gpu_src, "halo_f32.comp"), "w", encoding="utf-8") as f:
        f.write(f32_shader_source())
    env = os.environ.copy()
    env["LD_LIBRARY_PATH"] = lib + ":" + env.get("LD_LIBRARY_PATH", "")
    icd = os.path.join(ROOT, ".gpu", "root", "usr", "share", "vulkan", "icd.d", "lvp_icd.json")
    if os.path.exists(icd):
        env["VK_ICD_FILENAMES"] = icd
    env["XDG_RUNTIME_DIR"] = os.path.join(ROOT, ".gpu")
    os.makedirs(env["XDG_RUNTIME_DIR"], exist_ok=True)
    spv = {}
    for mode, src in (("g1", G1_SHADER), ("f32", f32_shader_source())):
        for op in range(5):
            cpath = os.path.join(build, f"{mode}_op{op}.comp")
            spath = os.path.join(build, f"{mode}_op{op}.spv")
            with open(cpath, "w", encoding="utf-8") as f:
                f.write(src.replace("#if HALO_OP", f"#define HALO_OP {op}\n#if HALO_OP"))
            run([glslang, "-V", cpath, "-o", spath], env=env)
            spv[(mode, op)] = spath
    host_c = os.path.join(gpu_src, "halo_vk_bench.c")
    host_bin = os.path.join(build, "halo_vk_bench")
    run(["gcc", "-O2", "-I", inc, host_c, "-L", lib, "-lvulkan", "-lm", "-o", host_bin], env=env)
    lanes = 1000000
    reps = 3
    parsed = {"g1": {}, "f32": {}}
    device = None
    for mode in ("g1", "f32"):
        for op, name in enumerate(OPS):
            cmd = [host_bin, mode, str(op), spv[(mode, op)], str(lanes), str(reps)]
            out = run(cmd, env=env)
            print(f"--- {mode} {name} ---")
            print(out.strip())
            d = {}
            for line in out.splitlines():
                p = line.split()
                if not p:
                    continue
                if p[0] == "DEVICE":
                    device = line[len("DEVICE "):]
                elif p[0] in ("MEDIAN", "LANES_PER_SEC", "FINITE", "SAMPLE", "STATUS"):
                    d[p[0]] = " ".join(p[1:])
            parsed[mode][name] = d
    res = {}
    jpath = os.path.join(ROOT, "grade1_results.json")
    if os.path.exists(jpath):
        with open(jpath, encoding="utf-8") as f:
            res = json.load(f)
    res["gpu"] = {"backend": "software Vulkan (lavapipe), not hardware GPU",
                  "device": device, "lanes": lanes, "reps": reps, "ops": {}}
    for op in OPS:
        g = parsed["g1"][op]
        f = parsed["f32"][op]
        gl = float(g["LANES_PER_SEC"])
        fl = float(f["LANES_PER_SEC"])
        res["gpu"]["ops"][op] = {
            "g1_lanes_per_s": gl,
            "f32_lanes_per_s": fl,
            "ratio_f32_over_g1": fl / gl,
            "g1_status": g.get("STATUS"),
            "f32_status": f.get("STATUS"),
            "g1_sample": g.get("SAMPLE"),
            "f32_sample": f.get("SAMPLE"),
        }
        res.setdefault("ratios", {}).setdefault(op, {})["gpu_lanes_per_s_f32_over_H1"] = fl / gl
    with open(jpath, "w", encoding="utf-8") as f:
        json.dump(res, f, indent=2)
    mdpath = os.path.join(ROOT, "GRADE1_HALO.md")
    with open(mdpath, encoding="utf-8") as f:
        md = f.read()
    md += "\n## GPU lanes per second (software Vulkan / lavapipe, not hardware GPU)\n\n"
    md += f"Device: {device}. Lanes: {lanes}, reps: {reps}. Command: `python3 tools/g1_gpu_bench.py`.\n\n"
    md += "| Op | H1 lanes/s | f32 lanes/s | f32/H1 speed ratio | H1 status | f32 status |\n"
    md += "|---|---:|---:|---:|---|---|\n"
    for op in OPS:
        o = res["gpu"]["ops"][op]
        md += f"| {op} | {o['g1_lanes_per_s']:.4g} | {o['f32_lanes_per_s']:.4g} | {o['ratio_f32_over_g1']:.2f}x | {o['g1_status']} | {o['f32_status']} |\n"
    md += "\n"
    with open(mdpath, "w", encoding="utf-8") as f:
        f.write(md)
    print("Updated grade1_results.json and GRADE1_HALO.md with GPU lanes/s")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
