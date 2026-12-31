#!/usr/bin/env python3
"""Build and run a small CPU TSC benchmark for the DD helpers.

This is CPU timing on the current x86 machine, not GPU timing.  It compiles the
same generated helper source twice: with -mfma and with -mno-fma.
"""
from __future__ import annotations

import os
import re
import statistics
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from halo import backend as B
from halo.branch_audit import audit_helpers

HELPERS = [
    ("h_add", "h_add(x, y)"),
    ("h_add_bl", "h_add_bl(x, y)"),
    ("h_norm", "h_norm(x.hi, x.lo, x.e)"),
    ("h_norm_bl", "h_norm_bl(x.hi, x.lo, x.e)"),
    ("h_sub_bl", "h_sub_bl(x, y)"),
    ("h_mul", "h_mul(x, y)"),
    ("h_fma", "h_fma(x, y, z)"),
    ("h_div", "h_div(x, y)"),
    ("h_exp", "h_exp(x)"),
    ("h_log", "h_log(x)"),
    ("h_sin", "h_sin(x)"),
    ("h_cos", "h_cos(x)"),
    ("h_root2", "h_root2(x)"),
    ("h_root5", "h_root5(x)"),
]

C_BODY = r'''
#include <stdio.h>
#include <stdint.h>
#include <stdlib.h>
#include <math.h>
#if defined(__x86_64__) || defined(__i386__)
#include <x86intrin.h>
static inline uint64_t tick_begin(void) { _mm_lfence(); return __rdtsc(); }
static inline uint64_t tick_end(void) { uint64_t t = __rdtsc(); _mm_lfence(); return t; }
#define TIMER_NAME "rdtsc"
#else
#include <time.h>
static inline uint64_t tick_begin(void) {
    struct timespec ts; clock_gettime(CLOCK_MONOTONIC, &ts);
    return (uint64_t)ts.tv_sec * 1000000000ULL + (uint64_t)ts.tv_nsec;
}
static inline uint64_t tick_end(void) { return tick_begin(); }
#define TIMER_NAME "clock_gettime_ns"
#endif
#define LANES 64
#define REPS 300
#define TRIALS 5
static H A[LANES], Bv[LANES], Cv[LANES], UA[LANES], UBv[LANES], MA[LANES], MBv[LANES];
static volatile double sink;

__attribute__((noinline)) static void fill(void) {
    for (int i = 0; i < LANES; ++i) {
        A[i].hi = 0.75; A[i].lo = 1e-18; A[i].e = 1;
        Bv[i].hi = 0.5; Bv[i].lo = 0.0; Bv[i].e = 1;
        Cv[i].hi = 0.25; Cv[i].lo = 0.0; Cv[i].e = 1;
        UA[i] = A[i]; UBv[i] = Bv[i];
        int m = i & 7;
        if (m == 0) { MA[i] = (H){0.0, 0.0, 0}; MBv[i] = (H){0.75, 0.0, 1}; }
        else if (m == 1) { MA[i] = (H){0.75, 0.0, 1}; MBv[i] = (H){0.0, 0.0, 0}; }
        else if (m == 2) { MA[i] = (H){0.75, 0.0, 1}; MBv[i] = (H){0.375, 0.0, 0}; }
        else if (m == 3) { MA[i] = (H){0.75, 0.0, 1}; MBv[i] = (H){0.75, 0.0, 1000}; }
        else if (m == 4) { MA[i] = (H){-0.75, 0.0, 1}; MBv[i] = (H){0.75, 0.0, 1}; }
        else if (m == 5) { MA[i] = (H){0.75, 1e-18, 1}; MBv[i] = (H){-0.75, 0.0, 1}; }
        else if (m == 6) { MA[i] = (H){0.75, 0.0, -1000}; MBv[i] = (H){0.5, 0.0, 1000}; }
        else { MA[i] = (H){0.6, 0.0, 3}; MBv[i] = (H){0.55, 0.0, 2}; }
    }
}

#define BENCH(NAME, EXPR) \
__attribute__((noinline)) static double bench_##NAME(int mode) { \
    double acc = 0.0; \
    const H *pa = (mode == 2) ? MA : ((mode == 1) ? A : UA); \
    const H *pb = (mode == 2) ? MBv : ((mode == 1) ? Bv : UBv); \
    for (int r = 0; r < REPS; ++r) { \
        for (int i = 0; i < LANES; ++i) { \
            H x = pa[i], y = pb[i], z = Cv[i]; \
            H out = (EXPR); \
            acc += out.hi + out.lo + (double)out.e * 0.0; \
        } \
    } \
    sink = acc; \
    return acc; \
}

BENCH(add, h_add(x, y))
BENCH(add_bl, h_add_bl(x, y))
BENCH(norm, h_norm(x.hi, x.lo, x.e))
BENCH(norm_bl, h_norm_bl(x.hi, x.lo, x.e))
BENCH(sub_bl, h_sub_bl(x, y))
BENCH(mul, h_mul(x, y))
BENCH(fma, h_fma(x, y, z))
BENCH(div, h_div(x, y))
BENCH(exp, h_exp(x))
BENCH(log, h_log(x))
BENCH(sin, h_sin(x))
BENCH(cos, h_cos(x))
BENCH(root2, h_root2(x))
BENCH(root5, h_root5(x))

static void run_one(const char *name, double (*fn)(int), int mode) {
    for (int t = 0; t < TRIALS; ++t) {
        uint64_t t0 = tick_begin();
        double acc = fn(mode);
        uint64_t t1 = tick_end();
        double per = (double)(t1 - t0) / ((double)LANES * (double)REPS);
        printf("RESULT %s %d %.6f %.17g\n", name, t, per, acc);
    }
}

int main(void) {
    fill();
    /* Warm the core and caches before the timed trials. */
    for (int w = 0; w < 4; ++w) { (void)bench_add(1); (void)bench_exp(1); }
    printf("TIMER %s\n", TIMER_NAME);
    run_one("h_add_uniform", bench_add, 1);
    run_one("h_add_bl_uniform", bench_add_bl, 1);
    run_one("h_add_mixed", bench_add, 2);
    run_one("h_add_bl_mixed", bench_add_bl, 2);
    run_one("h_add", bench_add, 1);
    run_one("h_add_bl", bench_add_bl, 1);
    run_one("h_norm", bench_norm, 1);
    run_one("h_norm_bl", bench_norm_bl, 1);
    run_one("h_sub_bl", bench_sub_bl, 1);
    run_one("h_mul", bench_mul, 1);
    run_one("h_fma", bench_fma, 1);
    run_one("h_div", bench_div, 1);
    run_one("h_exp", bench_exp, 1);
    run_one("h_log", bench_log, 1);
    run_one("h_sin", bench_sin, 1);
    run_one("h_cos", bench_cos, 1);
    run_one("h_root2", bench_root2, 1);
    run_one("h_root5", bench_root5, 1);
    return 0;
}
'''


def compile_binary(source: str, fma: bool, tmp: str) -> str:
    tag = "fma" if fma else "nofma"
    cpath = os.path.join(tmp, f"bench_{tag}.c")
    xpath = os.path.join(tmp, f"bench_{tag}")
    with open(cpath, "w", encoding="utf-8") as f:
        f.write(source)
    flags = ["gcc", "-O2", "-mfma" if fma else "-mno-fma",
             "-ffp-contract=off", "-frandom-seed=halo", cpath, "-o", xpath, "-lm"]
    subprocess.run(flags, check=True, capture_output=True, text=True)
    return xpath


def run_binary(xpath: str):
    out = subprocess.run([xpath], check=True, capture_output=True, text=True).stdout
    vals = {}
    timer = "unknown"
    for line in out.splitlines():
        if line.startswith("TIMER "):
            timer = line.split()[1]
        elif line.startswith("RESULT "):
            _, name, trial, per, _ = line.split()
            vals.setdefault(name, []).append(float(per))
    return timer, vals


def read_cpu():
    try:
        with open("/proc/cpuinfo", encoding="utf-8") as f:
            for line in f:
                if line.startswith("model name"):
                    return line.split(":", 1)[1].strip()
    except OSError:
        pass
    return "unknown CPU"


def main() -> int:
    grade = B._grade_helpers(3, {2, 5})
    source = B.C_COMMON + B.C_BRANCHLESS + B.C_FMA_FUSED + grade + "\n" + C_BODY
    with tempfile.TemporaryDirectory(prefix="halo_cycle_") as tmp:
        x_f = compile_binary(source, True, tmp)
        x_n = compile_binary(source, False, tmp)
        # Alternate the two binaries across three passes to reduce clock drift.
        fma, nofma = {}, {}
        timer_f = timer_n = "unknown"
        for _ in range(3):
            tf, vf = run_binary(x_f)
            tn, vn = run_binary(x_n)
            timer_f, timer_n = tf, tn
            for k, v in vf.items():
                fma.setdefault(k, []).extend(v)
            for k, v in vn.items():
                nofma.setdefault(k, []).extend(v)
    timer = timer_f if timer_f == timer_n else f"{timer_f}/{timer_n}"
    audit = audit_helpers(3)

    def med(vals, name):
        return statistics.median(vals[name])

    def row(name):
        f = med(fma, name)
        n = med(nofma, name)
        return f, n

    lines = [
        "# CYCLE_TIMING.md",
        "",
        "## Scope",
        "",
        f"CPU: {read_cpu()}.",
        f"Timer: `{timer}` (TSC ticks on x86; 1 tick is one nominal CPU cycle on this machine).",
        "These are **CPU cycles on this machine**. **GPU timing was not measured.**",
        "Each binary runs 3 passes; each pass has 5 timed trials. Each trial calls one helper on a fixed 64-lane vector 300 times. The reported number is the median of all 15 trial values, with the FMA and no-FMA binaries alternating between passes.",
        "The source is compiled once with `-mfma` and once with `-mno-fma`; both use `-O2 -ffp-contract=off -frandom-seed=halo`.",
        "Without `-mfma`, the portable `fma()` call in TwoProd goes through libm, so the no-FMA column measures that slower path.",
        "The loop accumulates output into a volatile sink to stop dead-code removal; a small loop/accumulator overhead is included in every call.",
        "",
        "Reproduce: `python3 tools/cycle_bench.py`",
        "",
        "## Per-helper cycles per call",
        "",
        "| Helper | FMA enabled (cycles/call) | FMA disabled (cycles/call) | No-FMA / FMA |",
        "|---|---:|---:|---:|",
    ]
    for name, _ in HELPERS:
        f, n = row(name)
        ratio = n / f if f else float("inf")
        lines.append(f"| `{name}` | {f:.2f} | {n:.2f} | {ratio:.2f}x |")

    lines += [
        "",
        "## Branchy add vs branchless add on uniform and mixed lanes",
        "",
        "Uniform lanes: every lane uses `(0.75, 1e-18, 1)` and `(0.5, 0, 1)`, so all lanes take the same branch path.",
        "Mixed lanes: 8 repeating lane cases with zero operands, exponent swaps, exponent gaps > 1022, and cancellation.",
        "",
        "| Case | FMA enabled (cycles/call) | FMA disabled (cycles/call) |",
        "|---|---:|---:|",
    ]
    for label in ("h_add_uniform", "h_add_bl_uniform", "h_add_mixed", "h_add_bl_mixed"):
        f, n = row(label)
        lines.append(f"| `{label}` | {f:.2f} | {n:.2f} |")
    for mode, title in (("uniform", "Uniform"), ("mixed", "Mixed")):
        f_b = med(fma, f"h_add_{mode}")
        f_nb = med(fma, f"h_add_bl_{mode}")
        n_b = med(nofma, f"h_add_{mode}")
        n_nb = med(nofma, f"h_add_bl_{mode}")
        lines.append("")
        lines.append(f"{title} FMA: branchy {f_b:.2f} vs branchless {f_nb:.2f} cycles/call.")
        lines.append(f"{title} no-FMA: branchy {n_b:.2f} vs branchless {n_nb:.2f} cycles/call.")

    lines += [
        "",
        "## Branchless instruction trade-off (guardrail 3)",
        "",
        "| Helper | Instructions | Branches | Warp view |",
        "|---|---:|---:|---|",
        f"| `h_norm` (default) | {audit['h_norm']['instructions']} | {audit['h_norm']['branches']} | lanes can take different branch paths; mixed lanes serialize on a GPU |",
        f"| `h_norm_bl` | {audit['h_norm_bl']['instructions']} | {audit['h_norm_bl']['branches']} | all lanes execute the same mask/select instruction stream |",
        f"| `h_add` (default) | {audit['h_add']['instructions']} | {audit['h_add']['branches']} | lanes can take different zero/swap/far paths; mixed lanes serialize |",
        f"| `h_add_bl` | {audit['h_add_bl']['instructions']} | {audit['h_add_bl']['branches']} | all lanes execute the same mask/select instruction stream |",
        f"| `h_sub_bl` | {audit['h_sub_bl']['instructions']} | {audit['h_sub_bl']['branches']} | all lanes execute the same mask/select instruction stream |",
        f"| `h_pow2i_bl` | {audit['h_pow2i_bl']['instructions']} | {audit['h_pow2i_bl']['branches']} | uniform mask/select stream |",
        f"| `h_sc_bl` | {audit['h_sc_bl']['instructions']} | {audit['h_sc_bl']['branches']} | uniform mask/select stream |",
        f"| `h_frexp_bl` | {audit['h_frexp_bl']['instructions']} | {audit['h_frexp_bl']['branches']} | uniform bit-extraction stream |",
        "",
        "The branchless path has **more instructions** than the branchy path, so guardrail 3 keeps the branchy helpers as the default.",
        "`h_add_bl` and `h_norm_bl` are shipped as opt-in variants; no instruction decrease is claimed.",
        "The remaining default-helper branches that cannot be removed with a strict instruction decrease: `h_pow2i` keeps one exponent-clamp branch (branchless rewrite needs 37 instructions for `h_pow2i_bl` vs 13 for `h_pow2i`).",
        "",
    ]
    with open(os.path.join(ROOT, "CYCLE_TIMING.md"), "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")

    # Also print the key values so the terminal output is easy to check.
    for label in ("h_add_uniform", "h_add_bl_uniform", "h_add_mixed", "h_add_bl_mixed"):
        print(label, "FMA", round(med(fma, label), 2), "noFMA", round(med(nofma, label), 2))
    print("Wrote CYCLE_TIMING.md; timer =", timer)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
