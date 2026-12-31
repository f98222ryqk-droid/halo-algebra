#!/usr/bin/env python3
"""Measure composite forms: legacy branchy H helpers vs packed 16-byte I helpers.

Same 64-lane TSC harness as tools/intrep_bench.py; -O3, minimum of 5 timed trials.
Writes composite_results.json.
"""
from __future__ import annotations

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
from halo.form import var, const, exp, log, sin, cos, root
from halo.scalar import Halo

BASE_FLAGS = ["-mfma", "-ffp-contract=off", "-frandom-seed=halo", "-fno-tree-vectorize"]
LANES = 64
REPS = 120
TRIALS = 5

HARNESS = r'''
#include <stdint.h>
#include <stdio.h>
#include <x86intrin.h>
#define LANES 64
#define REPS 120
#define TRIALS 5
static TYPE in[LANES];
static volatile uint64_t sink;
static inline uint64_t tick_begin(void) { _mm_lfence(); return __rdtsc(); }
static inline uint64_t tick_end(void) { uint64_t t = __rdtsc(); _mm_lfence(); return t; }
__attribute__((noinline)) static uint64_t run_once(void) {
    uint64_t acc = 0;
    for (int r = 0; r < REPS; ++r) {
        for (int i = 0; i < LANES; ++i) {
            OUT o = halo_eval(in[i]);
            acc ^= OUTPUT;
        }
    }
    sink = acc;
    return acc;
}
int main(void) {
    for (int i = 0; i < LANES; ++i) in[i] = LITERAL;
    (void)run_once();
    double best = 1e300;
    for (int t = 0; t < TRIALS; ++t) {
        uint64_t t0 = tick_begin();
        (void)run_once();
        uint64_t t1 = tick_end();
        double per = (double)(t1 - t0) / ((double)LANES * (double)REPS);
        printf("RESULT %d %.6f\n", t, per);
        if (per < best) best = per;
    }
    printf("BEST %.6f\n", best);
    return 0;
}
'''


def compile_run(src: str, so_path: str, kind: str) -> dict:
    with tempfile.TemporaryDirectory(prefix="halo_comp_") as d:
        c = os.path.join(d, "b.c")
        exe = os.path.join(d, "b")
        open(c, "w").write(src)
        subprocess.run(["gcc", "-O3", *BASE_FLAGS, c, "-o", exe, "-lm"],
                       check=True, capture_output=True, text=True)
        out = subprocess.run([exe], check=True, capture_output=True, text=True).stdout
    trials = sorted(float(m.group(1)) for m in re.finditer(r"RESULT \d+ ([0-9.]+)", out))
    return {"best": trials[0], "median": trials[len(trials)//2]}


def main() -> int:
    x = var("x")
    forms = {
        "exp": exp(x),
        "log": log(x + const(2.0)),
        "sin": sin(x),
        "cos": cos(x),
        "sqrt": root(x * x + const(1.0), 2),
        "div": x / const(0.8),
        "falloff": sin(x) * exp(-x),
        "root5": root(x, 5),
    }
    xh = Halo.from_float(0.75)
    h_lit = "(H){%.17g, %.17g, %dLL}" % (xh.hi, xh.lo, xh.exp)
    i_lit = "(I)" + B._i_lit(xh)
    results = {"inputs_x": 0.75, "lanes": LANES, "reps": REPS, "trials": TRIALS, "ops": {}}
    for name, form in forms.items():
        row = {}
        for kind in ("legacy_H", "packed_I"):
            if kind == "legacy_H":
                src = B.generate_c_legacy(form, 3, False)
                src = src.replace("#ifdef HALO_COUNT_ONLY\n#else", "").replace("#endif\n", "")
                src = src.replace("H halo_eval(H x) {", "__attribute__((noinline)) H halo_eval(H x) {")
                harness = (HARNESS.replace("OUTPUT", "(uint64_t)(o.hi * 1000003.0 + o.lo * 1000003.0 + (double)o.e)")
                           .replace("TYPE", "H").replace("OUT", "H").replace("LITERAL", h_lit))
            else:
                src = B.generate_c(form, 3, False)
                src = src.replace("#ifdef HALO_COUNT_ONLY\n#else", "").replace("#endif\n", "")
                src = src.replace('__attribute__((optimize("no-optimize-sibling-calls"))) I halo_eval(I x) {',
                                  '__attribute__((noinline, optimize("no-optimize-sibling-calls"))) I halo_eval(I x) {')
                harness = (HARNESS.replace("OUTPUT", "o.hi ^ o.lo")
                           .replace("TYPE", "I").replace("OUT", "I").replace("LITERAL", i_lit))
            run = compile_run(src + harness, "", kind)
            row[kind] = run["best"]
            row[kind + "_median"] = run["median"]
        results["ops"][name] = row
        print(f"{name:8s} legacy {row['legacy_H']:9.2f}  packed {row['packed_I']:9.2f}  ratio {row['packed_I']/row['legacy_H']:.3f}")
    with open(os.path.join(ROOT, "composite_results.json"), "w", encoding="utf-8") as f:
        json.dump(results, f, indent=2)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
