#!/usr/bin/env python3
"""Measure the integer-mantissa Halo type (halo/intrep.py + gpu C).

Reports instructions, branches and stack memory operations from objdump at
-O2 and -O3, exact-Fraction accuracy on the existing mixed test classes, and
CPU cycles per lane next to the old pair path.

Cycle modes:
  dep (the requested 0.5 case): one dependent chain, result feeds the next op
      (latency; reported per operation).
  w8, w64: 8 and 64 independent lanes in a batch.
Cycles use the minimum of 8 trials to reduce scheduler noise.
"""
from __future__ import annotations

import ctypes
from fractions import Fraction
import json
import os
import random
import re
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from halo import backend as B
from halo.intrep import C_INTREP

OPS = ["add", "sub", "mul", "div"]
BASE_FLAGS = ["-mfma", "-ffp-contract=off", "-frandom-seed=halo", "-fno-tree-vectorize"]


def count_op(op: str, opt: str = "-O2") -> dict:
    src = ("#include <stdint.h>\n#include <math.h>\n" + C_INTREP +
           f"\n__attribute__((no_stack_protector, optimize(\"no-optimize-sibling-calls\"))) I probe(I a, I b){{ return i_{op}(a,b); }}\n")
    with tempfile.TemporaryDirectory() as d:
        c = os.path.join(d, "p.c"); o = os.path.join(d, "p.o")
        open(c, "w").write(src)
        subprocess.run(["gcc", opt, *BASE_FLAGS, "-c", c, "-o", o],
                       check=True, capture_output=True, text=True)
        dis = subprocess.run(["objdump", "-d", o], check=True, capture_output=True, text=True).stdout
    lines = [l for l in dis.splitlines() if re.match(r"^\s+[0-9a-f]+:\s", l)]
    br = sum(1 for l in lines if re.search(r"\t(j[a-z]+|loop[a-z]*)\b", l))
    stack = sum(1 for l in lines
                if re.search(r"-?0x[0-9a-f]+\(%rsp\)", l) and re.search(r"\b(mov|vmov)\b", l))
    return {"instructions": len(lines), "branches": br, "stack_memory_ops": stack}


def accuracy(n_random: int = 3000) -> dict:
    rng = random.Random(12345)
    pairs = []
    # zero/subnormal masking
    special = [0.0, 5e-324, 1e-310, 1.0, -1.0, 1.2345678901234567, 1e300, -1e-300]
    for a in special:
        for b in special:
            pairs.append((a, b))
    for i in range(n_random):
        exp = rng.randint(-300, 300)
        a = rng.uniform(0.5, 2.0) * (2.0 ** exp)
        if rng.random() < 0.5:
            a = -a
        exp = rng.randint(-300, 300)
        b = rng.uniform(0.5, 2.0) * (2.0 ** exp)
        if rng.random() < 0.5:
            b = -b
        k = i % 10
        if k == 0: b = 0.0
        elif k == 1: a = 0.0
        elif k == 2:
            a = rng.uniform(0.5, 2.0) * 2.0 ** rng.randint(-1074, -1022)
            b = rng.uniform(0.5, 2.0) * 2.0 ** rng.randint(-1074, -1022)
        elif k == 3: b = a * (1.0 + 2.0 ** -52)
        elif k == 4: b = -a  # exact cancellation for add
        elif k == 5: b = a  # exact cancellation for sub
        pairs.append((a, b))
    n = len(pairs)
    av = (ctypes.c_double * n)(*[p[0] for p in pairs])
    bv = (ctypes.c_double * n)(*[p[1] for p in pairs])
    out = {}
    probe = r'''
void ip_probe(const double *a, const double *b, int n, int op,
              uint64_t *hi, uint64_t *lo, int32_t *e, uint32_t *neg) {
    for (int i = 0; i < n; ++i) {
        I x = i_from_double(a[i]), y = i_from_double(b[i]), r;
        if (op == 0) r = i_add(x, y);
        else if (op == 1) r = i_sub(x, y);
        else if (op == 2) r = i_mul(x, y);
        else r = i_div(x, y);
        hi[i] = r.hi; lo[i] = r.lo; e[i] = 0; neg[i] = 0;
    }
}
'''
    with tempfile.TemporaryDirectory() as d:
        c = os.path.join(d, "probe.c"); so = os.path.join(d, "probe.so")
        open(c, "w").write("#include <stdint.h>\n#include <math.h>\n" + C_INTREP + probe)
        subprocess.run(["gcc", "-O2", *BASE_FLAGS, "-shared", "-fPIC", c, "-o", so, "-lm"],
                       check=True, capture_output=True, text=True)
        lib = ctypes.CDLL(so)
        fn = lib.ip_probe
        fn.argtypes = [ctypes.POINTER(ctypes.c_double), ctypes.POINTER(ctypes.c_double),
                       ctypes.c_int, ctypes.c_int,
                       ctypes.POINTER(ctypes.c_uint64), ctypes.POINTER(ctypes.c_uint64),
                       ctypes.POINTER(ctypes.c_int32), ctypes.POINTER(ctypes.c_uint32)]
        hia = (ctypes.c_uint64 * n)(); loa = (ctypes.c_uint64 * n)()
        ea = (ctypes.c_int32 * n)(); na = (ctypes.c_uint32 * n)()
        for oi, op in enumerate(OPS):
            fn(av, bv, n, oi, hia, loa, ea, na)
            max_rel = 0.0
            bad = 0
            for i, (af, bf) in enumerate(pairs):
                fa = Fraction(*af.as_integer_ratio())
                fb = Fraction(*bf.as_integer_ratio())
                if op == "add": ref = fa + fb
                elif op == "sub": ref = fa - fb
                elif op == "mul": ref = fa * fb
                else: ref = Fraction(0) if bf == 0.0 else fa / fb
                raw_hi = int(hia[i]); raw_lo = int(loa[i])
                if (raw_hi | raw_lo) == 0:
                    got = Fraction(0)
                else:
                    sign = (raw_hi >> 62) & 1
                    e = ((raw_hi >> 42) & 0xfffff) - 524288
                    M = ((raw_hi & ((1 << 42) - 1)) << 64) | raw_lo
                    got = Fraction(M, 1 << 106) * (Fraction(2) ** e)
                    if sign:
                        got = -got
                if ref == 0:
                    rel = 0.0 if got == 0 else float(abs(got))
                else:
                    rel = float(abs((got - ref) / ref))
                if rel > 1e-30:
                    bad += 1
                if rel > max_rel:
                    max_rel = rel
            out[op] = {"pairs": n, "max_rel_err": max_rel, "bad_over_1e30": bad}
    return out


C_BENCH_FILL = r'''
#include <stdio.h>
#include <stdint.h>
#include <math.h>
#if defined(__x86_64__) || defined(__i386__)
#include <x86intrin.h>
static inline uint64_t tick_begin(void) { _mm_lfence(); return __rdtsc(); }
static inline uint64_t tick_end(void) { uint64_t t = __rdtsc(); _mm_lfence(); return t; }
#else
#include <time.h>
static inline uint64_t tick_begin(void) { struct timespec ts; clock_gettime(CLOCK_MONOTONIC, &ts); return (uint64_t)ts.tv_sec * 1000000000ULL + (uint64_t)ts.tv_nsec; }
static inline uint64_t tick_end(void) { return tick_begin(); }
#endif
#define LANES 64
#define REPS 300
#define DREPS 512
#define TRIALS 8
static I IA[LANES], IB[LANES];
static H HA[LANES], HB[LANES];
static volatile double sink;
static void fill(void) {
    for (int i = 0; i < LANES; ++i) {
        double a = 0.75 + (double)(i % 1024u) * 1e-6;
        double b = 0.5 + (double)(i % 512u) * 1e-6;
        IA[i] = i_from_double(a); IB[i] = i_from_double(b);
        HA[i] = h_from_double(a); HB[i] = h_from_double(b);
    }
}
#define IACC(out) ((double)((out).hi >> 32) + (double)((out).lo >> 32))
#define HACC(out) ((out).hi + (out).lo + (double)(out).e * 0.0)
#define BENCH_I_W(NAME, W, OP) \
__attribute__((noinline,no_stack_protector)) static double bench_i_##NAME##_w##W(void) { \
    double acc = 0.0; \
    for (int r = 0; r < REPS; ++r) for (int i = 0; i < W; ++i) { \
        I x = IA[i], y = IB[i]; I out = i_##OP(x, y); acc += IACC(out); \
    } sink = acc; return acc; }
#define BENCH_H_W(NAME, W, OP) \
__attribute__((noinline,no_stack_protector)) static double bench_h_##NAME##_w##W(void) { \
    double acc = 0.0; \
    for (int r = 0; r < REPS; ++r) for (int i = 0; i < W; ++i) { \
        H x = HA[i], y = HB[i]; H out = h_##OP(x, y); acc += HACC(out); \
    } sink = acc; return acc; }
#define BENCH_I_D(NAME, OP) \
__attribute__((noinline,no_stack_protector)) static double bench_i_##NAME##_d(void) { \
    I x = IA[0], y = IB[0]; double acc = 0.0; \
    for (int r = 0; r < DREPS; ++r) { x = i_##OP(x, y); acc += IACC(x); } \
    sink = acc; return acc; }
#define BENCH_H_D(NAME, OP) \
__attribute__((noinline,no_stack_protector)) static double bench_h_##NAME##_d(void) { \
    H x = HA[0], y = HB[0]; double acc = 0.0; \
    for (int r = 0; r < DREPS; ++r) { x = h_##OP(x, y); acc += HACC(x); } \
    sink = acc; return acc; }
BENCH_I_W(add, 8, add) BENCH_I_W(add, 64, add)
BENCH_I_W(sub, 8, sub) BENCH_I_W(sub, 64, sub)
BENCH_I_W(mul, 8, mul) BENCH_I_W(mul, 64, mul)
BENCH_I_W(div, 8, div) BENCH_I_W(div, 64, div)
BENCH_H_W(add, 8, add) BENCH_H_W(add, 64, add)
BENCH_H_W(add_bl, 8, add_bl) BENCH_H_W(add_bl, 64, add_bl)
BENCH_H_W(mul, 8, mul) BENCH_H_W(mul, 64, mul)
BENCH_H_W(div, 8, div) BENCH_H_W(div, 64, div)
BENCH_I_D(add, add) BENCH_I_D(sub, sub) BENCH_I_D(mul, mul) BENCH_I_D(div, div)
BENCH_H_D(add, add) BENCH_H_D(add_bl, add_bl) BENCH_H_D(mul, mul) BENCH_H_D(div, div)
static void run_one(const char *cfg, const char *name, double (*fn)(void), double div) {
    for (int t = 0; t < TRIALS; ++t) {
        uint64_t t0 = tick_begin(); double acc = fn(); uint64_t t1 = tick_end();
        printf("CYCLE %s %s %d %.6f %.17g\n", cfg, name, t, (double)(t1 - t0) / div, acc);
    }
}
#define RUNW(TAG, W) \
    run_one("w" #W, "I_add", bench_i_add_w##W, (double)(W) * REPS); \
    run_one("w" #W, "I_sub", bench_i_sub_w##W, (double)(W) * REPS); \
    run_one("w" #W, "I_mul", bench_i_mul_w##W, (double)(W) * REPS); \
    run_one("w" #W, "I_div", bench_i_div_w##W, (double)(W) * REPS); \
    run_one("w" #W, "H_add_branchy", bench_h_add_w##W, (double)(W) * REPS); \
    run_one("w" #W, "H_add_bl", bench_h_add_bl_w##W, (double)(W) * REPS); \
    run_one("w" #W, "H_mul", bench_h_mul_w##W, (double)(W) * REPS); \
    run_one("w" #W, "H_div", bench_h_div_w##W, (double)(W) * REPS);
int main(void) {
    fill();
    for (int w = 0; w < 2; ++w) { (void)bench_i_add_w64(); (void)bench_h_add_w64(); }
    run_one("dep", "I_add", bench_i_add_d, (double)DREPS);
    run_one("dep", "I_sub", bench_i_sub_d, (double)DREPS);
    run_one("dep", "I_mul", bench_i_mul_d, (double)DREPS);
    run_one("dep", "I_div", bench_i_div_d, (double)DREPS);
    run_one("dep", "H_add_branchy", bench_h_add_d, (double)DREPS);
    run_one("dep", "H_add_bl", bench_h_add_bl_d, (double)DREPS);
    run_one("dep", "H_mul", bench_h_mul_d, (double)DREPS);
    run_one("dep", "H_div", bench_h_div_d, (double)DREPS);
    RUNW(x, 8)
    RUNW(x, 64)
    return 0;
}
'''


def cycles() -> dict:
    src = (B.C_COMMON + "\n" + B.C_BRANCHLESS + "\n" + C_INTREP + "\n" + C_BENCH_FILL)
    out_all = {}
    with tempfile.TemporaryDirectory() as d:
        c = os.path.join(d, "bench.c")
        open(c, "w").write(src)
        for opt, flags in (("-O2", ["-O2", *BASE_FLAGS]), ("-O3", ["-O3", *BASE_FLAGS]),
                           ("native", ["-O3", "-march=native", *BASE_FLAGS])):
            exe = os.path.join(d, "bench" + opt)
            subprocess.run(["gcc", *flags, c, "-o", exe, "-lm"],
                           check=True, capture_output=True, text=True)
            vals: dict[tuple[str, str], list[float]] = {}
            for _ in range(2):
                out = subprocess.run([exe], check=True, capture_output=True, text=True).stdout
                for line in out.splitlines():
                    p = line.split()
                    if p and p[0] == "CYCLE":
                        vals.setdefault((p[1], p[2]), []).append(float(p[4]))
            # minimum of 8 trials from the last run is already per trial; min over both runs
            res: dict[str, dict[str, float]] = {}
            med: dict[str, dict[str, float]] = {}
            for (cfg, name), v in vals.items():
                res.setdefault(cfg, {})[name] = min(v)
                sv = sorted(v)
                med.setdefault(cfg, {})[name] = sv[len(sv)//2]
            out_all[opt] = res
            out_all.setdefault("median_" + opt, {})
            out_all["median_" + opt] = med
    return out_all


def main() -> int:
    counts = {op: count_op(op, "-O2") for op in OPS}
    counts_o3 = {op: count_op(op, "-O3") for op in OPS}
    acc = accuracy()
    cyc = cycles()
    res = {
        "commands": ["python3 tools/intrep_bench.py"],
        "compile_flags": "gcc -O2/-O3 " + " ".join(BASE_FLAGS) + " (probe has no_stack_protector)",
        "representation": "I = {uint64 hi, lo}; packed 16 bytes: tag bit63, sign bit62, 20-bit biased exponent bits61..42, 42-bit mantissa top bits41..0 plus lo; value=(-1)^sign*(M/2^106)*2^e, M top bit 105",
        "target": {"instructions": 296, "branches": 0, "source": "branchy h_norm 112 + h_add 184"},
        "counts": counts,
        "counts_O3": counts_o3,
        "accuracy": acc,
        "cycles_note": "dep = dependent single chain (requested 0.5-lane case, cycles/op latency); w8/w64 = 8/64 independent lanes; minimum of 16 timed trials (2 runs x 8); native = -O3 -march=native.",
        "cycles_O2": cyc["-O2"],
        "cycles_O3": cyc["-O3"],
        "cycles_native": cyc["native"],
        "cycles_O2_median": cyc.get("median_-O2", {}),
        "cycles_O3_median": cyc.get("median_-O3", {}),
        "cycles_native_median": cyc.get("median_native", {}),
    }
    old_path = os.path.join(ROOT, "intrep_results.json")
    if os.path.exists(old_path):
        try:
            prev = json.load(open(old_path, encoding="utf-8"))
            if "gpu" in prev:
                res["gpu"] = prev["gpu"]
        except Exception:
            pass
    with open(old_path, "w", encoding="utf-8") as f:
        json.dump(res, f, indent=2)
    print(json.dumps(res, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
