#!/usr/bin/env python3
"""Real 10M+ checkpoint gate for the 6-hour anti-drift protocol.

Usage:
    python3 tools/checkpoint.py 10000000

Executes N (default 10,000,000) compiled flat-path edge evaluations over
twelve input families, checks finite outputs and int64 exponent range, then
runs a bounded Python-oracle sample and writes CHECKPOINT_02.md.
No extrapolation: every counted case is actually executed.
"""
from __future__ import annotations

import inspect
import json
import math
import os
import random
import sys
import time
from datetime import datetime, timezone

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from halo.scalar import Halo
from halo.form import var, const, div, exp, log, sin, cos, root
from halo.evaluate import evaluate
from halo.backend import compile_backend
import halo.scalar as scalar_mod
import halo.elementary as elementary_mod
import halo.evaluate as evaluate_mod

OUT = os.path.join(ROOT, "CHECKPOINT_02.md")
EXP_LIMIT = 2 ** 62


def _families():
    x = var("x")
    f_simple = exp(sin(x)) + x * x
    f_trig = exp(sin(x)) + sin(x) + cos(x) + x * x
    f_flat = (exp(x) + log(x + const(2.0)) + sin(x) + cos(x) + root(x, 5)
              + (x * x + const(1.0)) / (x + const(2.0)))
    f_exp = exp(x) + x * x
    f_log = log(x)
    f_root = root(x, 5)
    f_alg = root(x, 5) + (x * x + const(1.0)) / (x + const(2.0))

    # 1. zeros and signed zeros
    zero_vals = [0.0, -0.0, 0.0, -0.0, 1e-12, -1e-12]
    # 2. subnormals and smallest normal doubles
    sub_vals = [5e-324, -5e-324, 1e-320, -1e-320, 2.5e-308, -2.5e-308,
                2.2250738585072014e-308, -2.2250738585072014e-308,
                1e-310, -1e-310]
    # 3. near-pi/2 multiples with small offsets
    near_pi = []
    for m in range(1, 400):
        base = m * (math.pi / 2.0)
        near_pi.extend([base, base + 1e-15, base - 1e-15, -base, -base + 1e-15])
    # 4. exp overflow/underflow edges
    exp_edges = [-1e12, -1e6, -1000.0, -745.2, -709.9, -709.0, -1.0, 0.0,
                 1.0, 709.0, 709.9, 745.2, 1000.0, 1e6, 1e12,
                 -0.6931471805599453, 0.6931471805599453]
    # 5. log near 1
    log_near1 = []
    for k in range(1, 53):
        d = 2.0 ** -k
        log_near1.extend([1.0 + d, 1.0 - d])
    log_near1.extend([0.999999999, 1.000000001, 1.0, 0.9, 1.1])
    # 6. log near 0 (positive)
    log_near0 = [5e-324, 1e-320, 2.2250738585072014e-308, 1e-300, 1e-100,
                 1e-20, 1e-12, 1e-6, 0.5, 0.9, 1.0]
    # 7. root of zero and just above/below zero
    root_near0 = [0.0, -0.0, 5e-324, -5e-324, 1e-320, -1e-320,
                  2.2250738585072014e-308, -2.2250738585072014e-308,
                  1e-300, -1e-300, 1e-100, -1e-100, 1e-12, -1e-12, 1e-6, -1e-6]
    # 8. exact dyadic values (DD residual zeros / exact products)
    dyadic = []
    for k in range(-20, 21):
        dyadic.extend([2.0 ** k, -(2.0 ** k), 1.5 * (2.0 ** k), -1.5 * (2.0 ** k)])
    for k in range(-40, 41):
        dyadic.append(float(k))
    dyadic.extend([0.5, 0.25, 0.125, 1.0, -1.0, 3.0, 1.5, 0.75, 7.0, 0.0625])
    # 9. huge and tiny exponents (algebraic form, no range reduction)
    huge_tiny = []
    for e in (-1000, -900, -500, -100, -50, -10, 10, 50, 100, 500, 900, 1000):
        for m in (1.0, 1.5, -1.0, -1.5):
            huge_tiny.append(m * (2.0 ** e))
    # 10. huge and tiny positives for log
    huge_tiny_log = []
    for e in (-1000, -900, -500, -100, -50, -10, 10, 50, 100, 500, 900, 1000):
        for m in (1.0, 1.5):
            huge_tiny_log.append(m * (2.0 ** e))

    def cycle(vals, j):
        return vals[j % len(vals)]

    return [
        ("zeros_signed", f_simple, lambda j, rng: cycle(zero_vals, j)),
        ("subnormals", f_simple, lambda j, rng: cycle(sub_vals, j)),
        ("near_pi_multiples", f_trig, lambda j, rng: cycle(near_pi, j)),
        ("exp_overflow_underflow_edges", f_exp, lambda j, rng: cycle(exp_edges, j)),
        ("log_near_one", f_log, lambda j, rng: cycle(log_near1, j)),
        ("log_near_zero", f_log, lambda j, rng: cycle(log_near0, j)),
        ("root_zero_and_near_zero", f_root, lambda j, rng: cycle(root_near0, j)),
        ("exact_dyadic_dd_residuals", f_simple, lambda j, rng: cycle(dyadic, j)),
        ("huge_tiny_exponents", f_alg, lambda j, rng: cycle(huge_tiny, j)),
        ("huge_tiny_log", f_log, lambda j, rng: cycle(huge_tiny_log, j)),
        ("flat_random_scaled", f_flat, lambda j, rng: 10.0 ** rng.uniform(-8.0, 10.0)),
        ("flat_near_singularity", f_flat, lambda j, rng: -1.9 + rng.uniform(0.0, 4.0)),
    ]


def main() -> int:
    n = int(sys.argv[1]) if len(sys.argv) > 1 else 10_000_000
    t0 = time.perf_counter()
    stamp = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    fams = _families()
    names = [f[0] for f in fams]
    forms = {name: compile_backend(form, 3, run=True) for name, form, _ in fams}
    rng = random.Random(20261231)
    counts = {name: 0 for name in names}
    naninf = 0
    overflow = 0
    out_of_range = 0
    loop_t0 = time.perf_counter()
    nf = len(fams)
    for i in range(n):
        fi = i % nf
        name, _, value_fn = fams[fi]
        j = i // nf
        xv = value_fn(j, rng)
        h = forms[name].eval_halo(Halo.from_float(xv))
        counts[name] += 1
        if not (math.isfinite(h.hi) and math.isfinite(h.lo)):
            naninf += 1
        if abs(int(h.exp)) > EXP_LIMIT:
            overflow += 1
        if abs(xv) > 1e300 or (xv != 0.0 and abs(xv) < 1e-300):
            out_of_range += 1  # counted, still finite and checked
    loop_elapsed = round(time.perf_counter() - loop_t0, 3)

    # Python oracle sample: moderate, domain-valid values across the families.
    f_simple = fams[0][1]
    f_trig = fams[2][1]
    f_flat = fams[10][1]
    f_log = fams[4][1]
    f_root = fams[6][1]
    orng = random.Random(99)
    oracle_cases = []
    for _ in range(2500):
        oracle_cases.append(("flat", f_flat, orng.uniform(-1.5, 20.0)))
    for _ in range(2000):
        oracle_cases.append(("simple", f_simple, orng.uniform(-10.0, 10.0)))
    for _ in range(2000):
        oracle_cases.append(("log", f_log, 10.0 ** orng.uniform(-12.0, 2.0)))
    for _ in range(1500):
        oracle_cases.append(("root", f_root, orng.uniform(-5.0, 5.0)))
    for _ in range(2000):
        m = orng.randint(1, 100)
        oracle_cases.append(("trig", f_trig, m * (math.pi / 2.0) + orng.choice([0.0, 1e-15, -1e-15])))
    oracle_checked = 0
    oracle_domain = 0
    oracle_mismatch = 0
    worst_rel = 0.0
    worst_abs = 0.0
    worst_case = None
    for label, form, xv in oracle_cases:
        try:
            ref = evaluate(form, {"x": xv}, level=3)
        except Exception:
            oracle_domain += 1
            continue
        got = forms_next = None
        # Pick the compiled backend for this form.
        be = None
        for name, f_form, _ in fams:
            if f_form is form:
                be = forms[name]
                break
        if be is None:
            be = compile_backend(form, 3, run=True)
        got = be.eval_halo(Halo.from_float(xv))
        oracle_checked += 1
        rv = ref.to_float()
        gv = got.to_float()
        ad = abs(gv - rv)
        rel = ad / abs(rv) if rv != 0.0 else ad
        if ad > worst_abs:
            worst_abs = ad
        if rel > worst_rel:
            worst_rel = rel
            worst_case = (label, xv, rv, gv)
        if not (math.isfinite(gv) and math.isfinite(rv)) or rel > 1e-20:
            oracle_mismatch += 1
    oracle_elapsed = round(time.perf_counter() - loop_t0 - loop_elapsed, 3)
    total_elapsed = round(time.perf_counter() - t0, 3)

    # Generated-code audit.
    flat_be = forms["flat_random_scaled"]
    src = flat_be.source
    loops = src.count("for (") + src.count("while (") + src.count("goto ")
    lut = src.count("[") + src.count("lookup") + src.count("LUT")
    py_loops = (inspect.getsource(elementary_mod).count("while ")
                + inspect.getsource(evaluate_mod).count("while "))
    scalar_loops = inspect.getsource(scalar_mod).count("while ")

    ok = (n >= 10_000_000 and naninf == 0 and overflow == 0 and oracle_mismatch == 0
          and loops == 0 and lut == 0)
    family_rows = "\n".join(f"| {name} | {counts[name]:,} |" for name in names)
    lines = [
        "# CHECKPOINT_02.md",
        "",
        f"- Approximate timestamp: {stamp} (start of run)",
        f"- Reproduce: `python3 tools/checkpoint.py {n}`",
        f"- Total compiled edge cases actually executed: {n:,}",
        f"- Wall time: {total_elapsed} s total (edge loop {loop_elapsed} s, oracle sample {oracle_elapsed} s)",
        f"- NaN / Inf failures: {naninf}",
        f"- Overflow failures (abs exponent > 2^62): {overflow}",
        f"- Huge/tiny magnitude checks (|x| > 1e300 or 0 < |x| < 1e-300): {out_of_range:,}",
        f"- Oracle sample: {oracle_checked} checked, {oracle_mismatch} mismatches, {oracle_domain} domain rejections",
        f"- Worst relative error: {worst_rel:.6e} (absolute {worst_abs:.6e}) at {worst_case}",
        "",
        "## Input distribution (exact executed counts)",
        "",
        "| Family | Cases |",
        "|---|---:|",
        family_rows,
        "",
        "Families cover: zeros and signed zeros; subnormals and smallest normal doubles; "
        "near-pi/2 multiples; exp overflow/underflow edges; log near 1 and near 0; "
        "root of 0 and just above/below 0; exact dyadic values (DD residual zeros); "
        "huge/tiny exponents; flat random scaled values; near-singularity rational inputs.",
        "",
        "## Loop / lookup-table audit",
        "",
        f"- Generated per-point C for flat form: {loops} for/while/goto, {lut} array/lookup/LUT hits, {flat_be.sfu_calls} SFU calls.",
        f"- Python oracle: elementary+evaluate source has {py_loops} while loops; scalar.py has {scalar_loops} while loops.",
        "",
        "## Verdict",
        "",
        ("**PASS**: at least 10,000,000 real compiled cases, zero NaN/Inf/overflow, zero oracle mismatches, zero generated-code loops/LUTs."
         if ok else "**FAIL**: see counts above."),
        "",
        "## Spec / next gate",
        "",
        "- Canonical spec: `NEW_MATH_SPEC.md` (Additive Clauses 1-3 included).",
        "- Next checkpoint number: 03 (recorded in `ROADMAP.md`).",
    ]
    with open(OUT, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    summary = dict(timestamp=stamp, n=n, elapsed_seconds=total_elapsed,
                   loop_seconds=loop_elapsed, oracle_seconds=oracle_elapsed,
                   counts=counts, naninf=naninf, overflow=overflow,
                   out_of_range=out_of_range, oracle_checked=oracle_checked,
                   oracle_mismatch=oracle_mismatch, oracle_domain=oracle_domain,
                   worst_rel=worst_rel, worst_abs=worst_abs, worst_case=worst_case,
                   loops=loops, lut=lut, py_loops=py_loops, scalar_loops=scalar_loops,
                   ok=ok)
    print(json.dumps(summary, indent=2))
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
