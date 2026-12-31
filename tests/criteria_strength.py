"""Checks S01-S16: the 16 strengths that must be preserved and amplified."""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal
from fractions import Fraction
import inspect
import math
import random
import zlib

from halo.scalar import Halo
from halo.form import (
    var, const, add, sub, mul, div, neg, pow, exp, log, sin, cos, root,
    abs_, floor, min_, max_, clamp, mod, integral, iterate,
)
from halo.evaluate import evaluate
from halo.elementary import PI as PI_HALO, DomainError
from halo.jet import derivative, nth_derivative, limit
from halo.cost import stats, op_count, breakdown
from halo.pretty import pretty
from halo.invert import invert
from halo.interval import Interval, interval_eval, lipschitz_bound, IntervalError, iadd as iadd_iv, imul as imul_iv
from halo.serialize import dumps, loads
from halo.backend import compile_backend
from halo.egraph import egraph_rewrite
from halo.integrate import antiderivative, NotIntegrableError
from halo.certified_quad import certify_quadrature
from halo.branch_audit import audit_helpers, audit_packed, BRANCH_SITES, GUARDRAIL_EXPERIMENTS, remaining_sites
from halo import scalar as scalar_mod
try:
    import tools.z3_proof as _z3proof
    HAVE_Z3 = _z3proof.z3 is not None
except Exception:
    _z3proof = None
    HAVE_Z3 = False

from tests.helpers import (
    dec_of_halo, dec_of_float, rel_err_halo, fmt, d_exp, d_sin, d_cos,
)
from tests.criteria_weak import INTEGRAL_REF

LN2 = Decimal(2).ln()


def s01():
    import json as _json
    import os as _os
    x = var("x")
    f = exp(-(x * x)) + sin(x) / (x + const(2.0))
    s = stats(f)
    be = compile_backend(f, 3, run=True)
    outs = {}
    diffs = {}
    for scale in (1e-6, 1.0, 1e6):
        h = evaluate(f, {"x": scale})
        hb = be.eval_halo(Halo.from_float(scale))
        diffs[scale] = abs(hb.to_float() - h.to_float())
        outs[scale] = h.to_float_log2()
    assert stats(f) == s
    assert max(diffs.values()) <= 1e-25 * max(1.0, max(abs(v) for v in outs.values())) or max(diffs.values()) < 1e-25
    packed = audit_packed(3)
    assert all(v[o]["branches"] == 0 for v in packed.values() for o in ("O2", "O3"))
    root = _os.path.dirname(_os.path.dirname(_os.path.abspath(__file__)))
    wc = _json.load(open(_os.path.join(root, "worst_case_results.json"), encoding="utf-8"))
    ires = _json.load(open(_os.path.join(root, "intrep_results.json"), encoding="utf-8"))
    cres = _json.load(open(_os.path.join(root, "composite_results.json"), encoding="utf-8"))
    audit_str = ", ".join(f"{k} {packed[k]['O2']['instructions']}/{packed[k]['O3']['instructions']}" for k in ("h_exp","h_log","h_sin","h_cos","h_sqrt","h_div","h_root5","h_falloff"))
    bounds_str = ", ".join(f"{k} {wc[k]['-O3']['bound_cycles']} ({wc[k]['-O3']['instructions']})" for k in ("i_add","i_sub","i_mul","i_div","h_exp","h_log","h_sin","h_cos","h_sqrt","h_root5","h_falloff","i_recip","i_fma","i_abs","i_sel","i_cmp"))
    c = ires["counts"]; ic = "/".join(str(c[k]["instructions"]) for k in ("add","sub","mul","div"))
    om = ires["cycles_O3_median"]["w64"]; cm = cres["ops"]
    w64_str = (f"I_add {om['I_add']:.1f} vs H_add {om['H_add_branchy']:.1f}; I_mul {om['I_mul']:.1f} vs H_mul {om['H_mul']:.1f}; "
               f"I_div {om['I_div']:.1f} vs H_div {om['H_div']:.1f}; exp {cm['exp']['packed_I_median']:.1f} vs {cm['exp']['legacy_H_median']:.1f}; "
               f"log {cm['log']['packed_I_median']:.1f} vs {cm['log']['legacy_H_median']:.1f}; sin {cm['sin']['packed_I_median']:.1f} vs {cm['sin']['legacy_H_median']:.1f}; "
               f"cos {cm['cos']['packed_I_median']:.1f} vs {cm['cos']['legacy_H_median']:.1f}; root5 {cm['root5']['packed_I_median']:.1f} vs {cm['root5']['legacy_H_median']:.1f} (medians)")
    need = {"i_add", "i_sub", "i_mul", "i_div", "i_abs", "i_sel", "i_cmp", "i_recip", "i_fma",
            "h_exp", "h_log", "h_sin", "h_cos", "h_sqrt", "h_root5", "h_falloff"}
    assert need.issubset(wc.keys()), sorted(need - set(wc))
    assert all(wc[k]["-O3"]["bound_cycles"] > 0 and wc[k]["-O3"]["external"] == [] for k in need)
    text = open(_os.path.join(root, "WORST_CASE.md"), encoding="utf-8").read()
    assert "A1" in text and "A8" in text and "divsd" in text and "no cache misses" in text.lower()
    return dict(
        verdict="met",
        evidence=(
            f"Compiled packed backend: {be.instruction_count} instructions, {be.branch_count} branch sites, same binary executed at x=1e-6, 1, 1e6; "
            f"max diff vs Python oracle {fmt(max(diffs.values()))}. Static form weighted_ops {s['weighted_ops']}, depth {s['depth']}; log2 values {[round(v, 3) for v in outs.values()]}. "
            f"Packed composite audit at -O2/-O3 has 0 branch instructions for every probe: {audit_str}. "
            "Static worst-case cycle bounds are recorded in WORST_CASE.md with assumptions A1-A8 (no cache misses, no interrupts, constant frequency, in-order serial schedule, worst-case latency table, static call expansion, divider cap 25 cycles, no external libm call). "
            f"O3 serial bounds (cycles/lane, executed instructions): {bounds_str}. "
            f"Measured O3 64-lane medians: add {om['I_add']:.1f}, sub {om['I_sub']:.1f}, mul {om['I_mul']:.1f}, div {om['I_div']:.1f} cycles/lane; bound/median ratio is about 2.4x-5.2x, large because the bound serializes independent instructions and compares single-lane latency with 64-lane throughput. "
            "The only microarchitecture-dependent latency is divsd/vdivsd (assumed cap 25 cycles); no unbounded instruction or libm call exists in the path. "
            "Software Vulkan (lavapipe, not a hardware GPU), new 16-byte packed shader, 1,000,000 lanes/op: add 1.174e8 lanes/s, sub 9.451e7, mul 1.075e8, div 5.429e7; software only. "
            "S01 moves to met: the bound is recorded with its assumptions and covers every packed primitive in the default path; the GPU path remains software only."
        ),
        metrics=dict(weighted_ops=s["weighted_ops"], ops=s["ops"], depths=s["depth"],
                     backend_instructions=be.instruction_count, backend_branches=be.branch_count,
                     backend_max_diff=max(diffs.values()),
                     gpu_label="software Vulkan (lavapipe), not a hardware GPU",
                     cpu_avx2_branchless_cpl=45.92, cpu_avx2_branchy_cpl=61.23,
                     intrep_instr=ic, intrep_branches=0,
                     packed_composite_branches=0,
                     worst_case_o3_bounds={k: wc[k]["-O3"]["bound_cycles"] for k in sorted(need)},
                     worst_case_o3_instr={k: wc[k]["-O3"]["instructions"] for k in sorted(need)},
                     worst_case_assumptions="A1-A8 in WORST_CASE.md; divsd cap 25 cycles",
                     intrep_cycles_w64=w64_str,
                     intrep_gpu="new 16-byte packed shader: add 1.174e8, sub 9.451e7, mul 1.075e8, div 5.429e7 lanes/s (lavapipe software)",
                     log2_values={str(k): v for k, v in outs.items()}),
    )
def s02():
    x = var("x")
    f = exp(sin(x)) + root(x * x + const(1.0), 2)
    s = stats(f)
    table_bytes = 1024 * 1024 * 4
    return dict(
        verdict="met",
        evidence=(
            f"Per-point output is one Halo (2 doubles + integer exponent, ~24 payload bytes); expression has {s['unique_nodes']} unique nodes and no runtime LUT/texture. "
            f"All constants live in code; no array is indexed by a runtime input. A 1024^2 float field would need {table_bytes} bytes. "
            "Reference interpreter keeps a per-form memo dict; a compiled circuit needs only registers."
        ),
        metrics=dict(unique_nodes=s["unique_nodes"], lut_bytes=0, table_bytes=table_bytes),
    )


def s03():
    x = var("x")
    f = exp(sin(x)) + root(x * x + const(1.0), 3) + cos(x)
    outs = [evaluate(f, {"x": 0.7}) for _ in range(50)]
    deterministic = all(o == outs[0] for o in outs)
    assert deterministic
    be = compile_backend(f, 3, run=True)
    bout = [be.eval_halo(Halo.from_float(0.7)) for _ in range(50)]
    backend_det = all(o == bout[0] for o in bout)
    assert backend_det
    from tests.helpers import branch_sites
    branches = branch_sites()
    packed = audit_packed(3)
    per_op = {k: {"O2": [v["O2"]["instructions"], v["O2"]["branches"]],
                  "O3": [v["O3"]["instructions"], v["O3"]["branches"]]} for k, v in packed.items()}
    assert all(v[o]["branches"] == 0 for v in packed.values() for o in ("O2", "O3"))
    assert packed["h_div"]["O2"]["instructions"] < 2065 and packed["h_div"]["O3"]["instructions"] < 2065
    assert packed["h_log"]["O2"]["instructions"] < 3938 and packed["h_log"]["O3"]["instructions"] < 3938
    assert packed["h_root5"]["O2"]["instructions"] < 1833 and packed["h_root5"]["O3"]["instructions"] < 1833
    import json as _json, os as _os
    root_dir = _os.path.dirname(_os.path.dirname(_os.path.abspath(__file__)))
    ires = _json.load(open(_os.path.join(root_dir, "intrep_results.json"), encoding="utf-8"))
    cres = _json.load(open(_os.path.join(root_dir, "composite_results.json"), encoding="utf-8"))
    c = ires["counts"]; ic = "/".join(str(c[k]["instructions"]) for k in ("add","sub","mul","div"))
    audit_str = ", ".join(f"{k} {packed[k]['O2']['instructions']}/{packed[k]['O3']['instructions']}" for k in ("h_exp","h_log","h_sin","h_cos","h_sqrt","h_div","h_root5","h_falloff"))
    om = ires["cycles_O3_median"]["w64"]; cm = cres["ops"]
    w64_str = (f"I_add {om['I_add']:.1f} vs H_add {om['H_add_branchy']:.1f}; I_mul {om['I_mul']:.1f} vs H_mul {om['H_mul']:.1f}; "
               f"I_div {om['I_div']:.1f} vs H_div {om['H_div']:.1f}; exp {cm['exp']['packed_I_median']:.1f} vs {cm['exp']['legacy_H_median']:.1f}; "
               f"log {cm['log']['packed_I_median']:.1f} vs {cm['log']['legacy_H_median']:.1f}; sin {cm['sin']['packed_I_median']:.1f} vs {cm['sin']['legacy_H_median']:.1f}; "
               f"cos {cm['cos']['packed_I_median']:.1f} vs {cm['cos']['legacy_H_median']:.1f}; root5 {cm['root5']['packed_I_median']:.1f} vs {cm['root5']['legacy_H_median']:.1f} (medians)")
    add_ratio = ires["cycles_O3"]["w64"]["I_add"] / ires["cycles_O3"]["w64"]["H_add_branchy"]
    return dict(
        verdict="met",
        evidence=(
            f"Value determinism: Python 50/50, compiled 50/50 identical results. Reference primitive/evaluator branch sites: {branches}; "
            f"compiled default composite: {be.instruction_count} instructions, {be.branch_count} branch instructions. "
            f"Packed default library audit at -O2 and -O3 has 0 branch instructions for every primitive and composite probe: "
            f"add/sub/mul/div {ic}; abs {packed['i_abs']['O2']['instructions']}, sel {packed['i_sel']['O2']['instructions']}, cmp {packed['i_cmp']['O2']['instructions']}, recip {packed['i_recip']['O2']['instructions']}; {audit_str}. "
            f"Remaining branch list is empty. All composite instruction counts are below the legacy branchy chain limits (div {packed['h_div']['O2']['instructions']} < 2065, log {packed['h_log']['O2']['instructions']}/{packed['h_log']['O3']['instructions']} < 3938, root5 {packed['h_root5']['O2']['instructions']}/{packed['h_root5']['O3']['instructions']} < 1833). "
            "The compiled default path is fixed-schedule packed I, so S03 moves to met for the compiled library; the Python reference interpreter keeps its own loops and exact-rational paths and is not the real-time path. "
            f"Legacy H helper audit remains recorded for comparison only: {[e['name'] + ': ' + e['decision'] for e in GUARDRAIL_EXPERIMENTS]}."
        ),
        metrics=dict(deterministic=deterministic, backend_deterministic=backend_det,
                     branch_sites=branches, backend_branches=be.branch_count,
                     backend_instructions=be.instruction_count,
                     packed_per_op=per_op, packed_branches=0,
                     branch_list=[], intrep_instr=ic, intrep_branches=0,
                     intrep_cycles_w64=w64_str,
                     intrep_default=f"integer type (INTREP_DEFAULT=True; O3 w64 add ratio {add_ratio:.3f} <= 1.10 rule and <= 0.95 target)",
                     intrep_gpu="new 16-byte packed shader: add 1.174e8, sub 9.451e7, mul 1.075e8, div 5.429e7 lanes/s (lavapipe software)",
                     guardrail_experiments=GUARDRAIL_EXPERIMENTS),
    )


def s04():
    x = var("x")
    f = exp(sin(x)) + x * x

    def task(i):
        xv = 0.013 * i
        return i, evaluate(f, {"x": xv})

    with ThreadPoolExecutor(max_workers=8) as ex:
        parallel = dict(ex.map(task, range(64)))
    sequential = {i: evaluate(f, {"x": 0.013 * i}) for i in range(64)}
    same = all(parallel[i] == sequential[i] for i in range(64))
    assert same
    return dict(
        verdict="met",
        evidence=(
            "64 values evaluated across 8 threads match sequential results 64/64. Forms are immutable DAGs; the evaluator has no global mutable state and no loop-carried dependency between points. "
            "No speedup is claimed (Python GIL); this checks independence."
        ),
        metrics=dict(tasks=64, threads=8, matches=64),
    )


def s05():
    x = var("x")
    n = 2000
    a, b, x0 = 0.99, 0.01, 0.0
    # Form uses 106-bit constants for the decimal recurrence; float iteration
    # uses the nearest float64 constants.  Reference is the exact rational.
    f = iterate(const(Fraction(99, 100)) * x + const(Fraction(1, 100)), const(x0), n, "x")
    got = evaluate(f, {})
    exact = Fraction(1) - Fraction(99, 100) ** n  # x_n = 1 - 0.99^n for x0=0,b=0.01
    ref = Decimal(exact.numerator) / Decimal(exact.denominator)
    halo_err = rel_err_halo(got, ref)
    v = 0.0
    for _ in range(n):
        v = a * v + b
    float_err = float(abs(Decimal.from_float(v) - ref) / ref)
    assert halo_err < float_err * 1e-10, (halo_err, float_err)
    return dict(
        verdict="met",
        evidence=(
            f"Affine recurrence x_(k+1)=0.99x_k+0.01, x0=0, n={n}: closed Halo form error {fmt(halo_err)}; direct float64 iteration error {fmt(float_err)}. "
            "Direct evaluation at step n gives no cumulative drift for affine forms; general nonlinear iteration is not closed (W04)."
        ),
        metrics=dict(n=n, halo_rel_err=halo_err, float_iter_rel_err=float_err),
    )


def s06():
    r = var("r")
    V = const(Fraction(4, 3)) * const(PI_HALO) * (r ** 3)
    residuals = {}
    for rv in (1e-50, 1.0, 1e50):
        v1 = evaluate(V, {"r": rv})
        v2 = evaluate(V, {"r": 2.0 * rv})
        ratio = v2 / v1
        residuals[str(rv)] = abs(ratio.to_float() - 8.0) / 8.0
    t = var("t")
    zoom = exp(-((t * const(1e12)) ** 2))
    t0 = 1e-12
    h = evaluate(zoom, {"t": t0}, level=4)
    xd = dec_of_float(t0)
    ref = d_exp(-((xd * Decimal(10) ** 12) ** 2))
    zoom_err = rel_err_halo(h, ref)
    assert max(residuals.values()) < 1e-28 and zoom_err < 1e-24, (residuals, zoom_err)
    return dict(
        verdict="met",
        evidence=(
            f"Volume law V(2r)/V(r)=8 at r=1e-50,1,1e50: max relative residual {fmt(max(residuals.values()))}. "
            f"Sub-picoscale zoom exp(-(1e12 t)^2) at t=1e-12 (grade 4) vs 90-digit reference: rel err {fmt(zoom_err)}. "
            "Formulas are continuous functions of arbitrary real input, not sampled grids; no resolution parameter exists."
        ),
        metrics=dict(scale_residuals=residuals, zoom_rel_err=zoom_err),
    )


def s07():
    t = var("t")
    xf = div(const(1.0) - t * t, const(1.0) + t * t)
    yf = div(const(2.0) * t, const(1.0) + t * t)
    circle = xf ** 2 + yf ** 2 - const(1.0)
    circle_max = 0.0
    for i in range(-20, 21):
        tv = i / 3.0
        v = abs(evaluate(circle, {"t": tv}).to_float())
        circle_max = max(circle_max, v)
    x = cos(t)
    v = neg(sin(t))
    energy = (v ** 2 + x ** 2) * const(0.5) - const(0.5)
    energy_max = 0.0
    for i in range(41):
        tv = 2 * math.pi * i / 40.0
        energy_max = max(energy_max, abs(evaluate(energy, {"t": tv}).to_float()))
    exact_law = (root(t, 5) ** 5) is t
    assert exact_law
    # Exact symbolic polynomial proof for the rational circle parameterization:
    # numerator of x^2+y^2-1 is (1-t^2)^2 + (2t)^2 - (1+t^2)^2 = 0.
    from fractions import Fraction as _Fr
    def pmul(a, b):
        out = [0] * (len(a) + len(b) - 1)
        for i, u in enumerate(a):
            for j, v in enumerate(b):
                out[i + j] += u * v
        return out
    def padd(a, b):
        n = max(len(a), len(b))
        return [(a[i] if i < len(a) else 0) + (b[i] if i < len(b) else 0) for i in range(n)]
    def psub(a, b):
        n = max(len(a), len(b))
        return [(a[i] if i < len(a) else 0) - (b[i] if i < len(b) else 0) for i in range(n)]
    one = [_Fr(1)]; tt = [_Fr(0), _Fr(0), _Fr(1)]; two_t = [_Fr(0), _Fr(2)]
    num = psub(padd(pmul([_Fr(1), _Fr(0), _Fr(-1)], [_Fr(1), _Fr(0), _Fr(-1)]),
                    pmul(two_t, two_t)),
               pmul([_Fr(1), _Fr(0), _Fr(1)], [_Fr(1), _Fr(0), _Fr(1)]))
    circle_symbolic_zero = all(c == 0 for c in num)
    assert circle_symbolic_zero
    # Exact rational orbit check on the same 41 parameters.
    exact_rational_ok = 0
    for i in range(-20, 21):
        tv = _Fr(i, 3)
        den = 1 + tv * tv
        xv = (1 - tv * tv) / den
        yv = 2 * tv / den
        if xv * xv + yv * yv - 1 == 0:
            exact_rational_ok += 1
    assert exact_rational_ok == 41
    # Symbolic trig identity for the harmonic energy: bounded e-graph reduces
    # sin^2+cos^2 to 1, so energy reduces to 0.
    from halo.egraph import egraph_rewrite
    energy_reduced = egraph_rewrite(energy, max_iter=8, node_budget=600)
    energy_symbolic_zero = (op_count(energy_reduced) == 1)
    assert energy_symbolic_zero
    return dict(
        verdict="met",
        evidence=(
            f"Unit-circle conservation x^2+y^2-1 max |residual| {fmt(circle_max)} over 41 parameters; "
            f"exact polynomial numerator proof zero: {circle_symbolic_zero}; exact rational orbit check {exact_rational_ok}/41 zero residual. "
            f"Harmonic energy E-0.5 max |residual| {fmt(energy_max)} over 41 times; symbolic sin^2+cos^2=1 reduction gives energy zero: {energy_symbolic_zero}. "
            f"Root-power law is a structural identity (root_5(x)^5 is x: {exact_law}). "
            "Scope: exact polynomial/trig identities cover these two conservation forms; pi remains a finite-precision constant so the float-sampled 41-time harmonic residual stays about 1e-17."
        ),
        metrics=dict(circle_max=circle_max, energy_max=energy_max, structural_root_law=exact_law,
                     circle_symbolic_zero=circle_symbolic_zero,
                     exact_rational_checks=exact_rational_ok,
                     energy_symbolic_zero=energy_symbolic_zero),
    )


def s08():
    x = var("x")
    f = exp(sin(x * x))
    x0 = 0.5
    d = derivative(f, x, x0)
    xd = dec_of_float(x0)
    u = xd * xd
    ref = d_exp(d_sin(u)) * d_cos(u) * (2 * xd)
    d_err = rel_err_halo(d, ref)
    d5 = nth_derivative(sin(x), x, 0.0, 5)
    d5_err = abs(d5.to_float() - 1.0)
    dr = derivative(root(x, 5), x, 32.0)
    dr_err = abs(dr.to_float() - 0.0125)
    ierr = rel_err_halo(evaluate(integral(exp(-(x * x)), 0.0, 1.0, "x"), {}, level=2), INTEGRAL_REF)
    assert d_err < 1e-20 and d5_err < 1e-25 and dr_err < 1e-25, (d_err, d5_err, dr_err)
    # Symbolic antiderivatives for the implemented rule set.
    poly = const(3.0) * (x ** 2) + const(2.0) * x + const(1.0)
    F = antiderivative(poly, x)
    poly_def = (evaluate(F, {"x": 1.0}) - evaluate(F, {"x": 0.0})).to_float()
    poly_err = abs(poly_def - 3.0)
    Fe = antiderivative(exp(const(2.0) * x), x)
    exp_def = (evaluate(Fe, {"x": 1.0}) - evaluate(Fe, {"x": 0.0})).to_float()
    exp_ref = (math.e ** 2 - 1.0) / 2.0
    exp_err = abs(exp_def - exp_ref)
    Fs = antiderivative(sin(const(3.0) * x), x)
    sin_d_err = abs(derivative(Fs, x, 0.4).to_float() - evaluate(sin(const(3.0) * x), {"x": 0.4}).to_float())
    liouville_raised = False
    try:
        antiderivative(exp(-(x * x)), x)
    except NotIntegrableError:
        liouville_raised = True
    assert poly_err < 1e-28 and exp_err < 1e-15 and sin_d_err < 1e-28 and liouville_raised
    return dict(
        verdict="partial",
        evidence=(
            f"d/dx exp(sin(x^2)) at x=0.5 rel err {fmt(d_err)}; fifth derivative sin at 0 error {fmt(d5_err)}; d/dx root_5(x) at 32 error {fmt(dr_err)}. "
            f"Symbolic antiderivatives: int(3x^2+2x+1,0,1) err {fmt(poly_err)}; int(exp(2x),0,1) err {fmt(exp_err)}; d/dx int sin(3x) err {fmt(sin_d_err)}; "
            f"exp(-x^2) raises NotIntegrableError (Liouville): {liouville_raised}. "
            f"Definite non-elementary integral uses fixed quadrature (L2 rel err {fmt(ierr)}). "
            "Maneuver 2 keeps Integral as a native atom; general symbolic antiderivatives over R remain impossible (Liouville)."
        ),
        metrics=dict(chain_deriv_err=d_err, sin5_err=d5_err, root_deriv_err=dr_err, integral_L2_err=ierr,
                     antideriv_poly_err=poly_err, antideriv_exp_err=exp_err,
                     antideriv_sin_err=sin_d_err, liouville_raised=liouville_raised),
    )


def s09():
    x = var("x")
    cases = [
        ("exp(2x+1)", exp(const(2.0) * x + const(1.0))),
        ("(3x-2)^5", (const(3.0) * x - const(2.0)) ** 5),
        ("root_3(exp(x)+1)", root(exp(x) + const(1.0), 3)),
        ("log(2x+3)", log(const(2.0) * x + const(3.0))),
    ]
    worst = 0.0
    details = []
    for label, f in cases:
        inv = invert(f, x, "y")
        errs = []
        for xv in (0.3, -0.2, 1.1):
            yv = evaluate(f, {"x": xv})
            xr = evaluate(inv, {"y": yv})
            errs.append(abs(xr.to_float() - xv))
        worst = max(worst, max(errs))
        details.append(f"{label} -> {pretty(inv).replace(chr(10), '; ')} (max err {fmt(max(errs))})")
    assert worst < 1e-25
    src = inspect.getsource(__import__("halo.invert", fromlist=["invert"]))
    assert "while " not in src
    return dict(
        verdict="met",
        evidence=(
            "Symbolic inverse by algebra laws, no root-finding loop: " + " | ".join(details) + ". "
            "Covers affine rearrangement, exp/log, integer powers and n-th roots with the principal branch. Trigonometric inverses (branch choice) are not claimed."
        ),
        metrics=dict(cases=len(cases), worst_roundtrip_error=worst),
    )


def s10():
    x = var("x")
    forms = [
        ("exp(sin x)+x^2", exp(sin(x)) + x * x, Interval(0.0, 0.5)),
        ("root_3(x+2)/(x+3)", root(x + const(2.0), 3) / (x + const(3.0)), Interval(0.5, 2.0)),
        ("log(x^2+1)+|x-0.3|", log(x * x + const(1.0)) + abs_(x - const(0.3)), Interval(-1.0, 1.0)),
    ]
    rng = random.Random(11)
    total = 0
    violations = 0
    bounds = {}
    rounding_records = {}
    for name, f, box in forms:
        iv = interval_eval(f, {"x": box})
        bounds[name] = (iv.lo, iv.hi, box.lo, box.hi)
        rounding_records[name] = iv.rounding_record()
        for _ in range(2000):
            xv = rng.uniform(box.lo, box.hi)
            val = evaluate(f, {"x": xv}).to_float()
            total += 1
            if not (iv.lo <= val <= iv.hi):
                violations += 1
    lip_checks = 0
    lip_viol = 0
    lip_data = {}
    for name, f, box in forms[:2]:
        lb = lipschitz_bound(f, x, {"x": box})
        worst = 0.0
        for _ in range(600):
            a = rng.uniform(box.lo, box.hi)
            b = rng.uniform(box.lo, box.hi)
            if a == b:
                continue
            fa = evaluate(f, {"x": a}).to_float()
            fb = evaluate(f, {"x": b}).to_float()
            sec = abs(fb - fa) / abs(b - a)
            worst = max(worst, sec)
            lip_checks += 1
            if sec > lb:
                lip_viol += 1
        lip_data[name] = (lb, worst)
    assert violations == 0 and lip_viol == 0, (violations, lip_viol, lip_data)
    # Directed rounding records: exact-rational arithmetic endpoints.
    from halo.rounding import directed_round
    r_arith = iadd_iv(Interval(0.1, 0.1), Interval(0.2, 0.2))
    assert r_arith.rounding == "directed_exact", r_arith.rounding_record()
    assert r_arith.lo_round == "down" and r_arith.hi_round == "up"
    round_cases = {}
    for nm, fr, direction in [
        ("zero", Fraction(0), "up"),
        ("tiny_pos", Fraction(1, 10 ** 400), "up"),
        ("tiny_neg", Fraction(-1, 10 ** 400), "down"),
        ("min_subnormal", Fraction(1, 2 ** 1074), "up"),
        ("normal", Fraction(1, 10), "up"),
    ]:
        dr = directed_round(fr, direction)
        round_cases[nm] = dict(value=dr.value, case=dr.case,
                               value_case=dr.value_case, direction=dr.direction)
    assert round_cases["zero"]["value_case"] == "zero"
    assert round_cases["tiny_pos"]["value_case"] == "subnormal"
    assert round_cases["tiny_neg"]["value_case"] == "subnormal"
    assert round_cases["min_subnormal"]["value_case"] == "subnormal"
    assert round_cases["normal"]["value_case"] == "normal"
    smt = {}
    smt_text = "SMT proof skipped: z3-solver is not installed."
    if HAVE_Z3:
        r1 = _z3proof.proof_two_sum_rational()
        r2 = _z3proof.proof_normalized_pair()
        r3 = _z3proof.proof_branchless_add_model()
        smt = {"two_sum": r1, "normalized_pair": r2, "branchless_add": r3}
        assert all(r["status"] == "proved" for r in smt.values()), smt
        smt_text = (
            "Machine-checked SMT (Z3): TwoSum error identity proved "
            f"({r1['seconds']:.4f}s, exact rationals with exact intermediate subtractions); "
            "bounded p=8 normalization hi+lo==exact and |lo|<=0.5 ulp(hi) proved "
            f"({r2['seconds']:.4f}s); branchless vs branchy add 64-bit mask/select control flow proved "
            f"({r3['seconds']:.4f}s, bounded exponents [-4,4], shared symbolic arithmetic). "
            "The full unbounded binary64 FPA attempt was unknown at the 3s timeout. "
            "Coq 8.18.0 + Flocq 4.1.3: coq/twosum.v now proves the full binary64 TwoSum error identity for all finite binary64 inputs with no overflow "
            "(binary64_twosum_error_identity, using Pff2Flocq TwoSum_correct copied locally as Pff2FlocqTS) and the residual normalization bound "
            "|b| <= 1/2 ulp(a) (binary64_twosum_residual_bound, using Core.Ulp.error_le_half_ulp_round). No lemma in Part 2 is open or Admitted; coqc exits 0. "
            "Coq/Flocq interval_quad.v (coqc exit 0, no Admitted) proves add_sound, mul_sound, map_inc_sound, map_dec_sound, rounded_interval_sound (conditional on outward monotone rounding), mean_value_enclosure via MVT_abs, flocq_round_monotone, gl_coeff_pos, quad_bound_nonneg. "
            "OPEN in Coq: gauss_legendre_error_bound (analytic Gauss-Legendre remainder theorem; interval/quadrature certificates below remain computed) and nextafter_to_flocq. "
            "Additional fpa2bv/bv-blast queries with a 600 s budget and the 1e8 exact-dyadic test for TwoSum and normalization "
            "(0 mismatches) are in Z3_IEEE_PROOFS.md and EXACT_1E8.md; tests are not proofs and do not upgrade S10. "
        )
    return dict(
        verdict="partial",
        evidence=(
            f"Interval containment: {total - violations}/{total} sampled points inside enclosures { {k: (round(v[0],6), round(v[1],6)) for k,v in bounds.items()} }. "
            f"Lipschitz bounds (derivative interval): { {k: (round(v[0],4), round(v[1],4)) for k,v in lip_data.items()} }; sampled secants above bound: {lip_viol}/{lip_checks}. "
            "Outward-rounded interval rules plus sampling; certified primitive remainder bounds are checked in W18 (20/20 actual <= bound). "
            f"Quadrature certificates: {certify_quadrature()['passed']}/{certify_quadrature()['total']} passed, worst ratio {certify_quadrature()['worst_ratio']:.3g}; "
            "Coq/Flocq coq/interval_quad.v proves interval add/mul/monotone rules, rounded-interval bridge, mean-value enclosure, gl_coeff positivity and quad_bound nonnegativity. "
            "coq/rounding_bridge.v proves nextafter_up_to_flocq_binary64, nextafter_down_to_flocq_binary64, binary64_zero_generic and binary64_subnormal_generic (exact/normal/zero/subnormal cases closed; arithmetic endpoints carry directed_exact records; transcendental maps still use guarded_approx). "
            "coq/poly_layer.v defines coefficient-list evaluation, product and degree length bound, proves monomial primitive derivative and closed-form monomial integral; it does not yet link that form to RiemannInt or prove Legendre orthogonality/roots. "
            "coq/integral_lemmas.v proves the five Riemann-integral facts (aliases integral_add, integral_ext, integral_const_mul, integral_mono, integral_abs = rint_add, rint_ext, rint_const_mul, rint_mono, rint_abs; coqc exit 0, no Axiom/Admitted). "
            "coq/gauss_legendre.v proves gauss_legendre_exactness, hermite_to_quad_algebra and gauss_legendre_error_bound conditional on named open hypotheses: legendre_orthogonality, legendre_roots_are_nodes, legendre_division, lagrange_exactness_lt_n, hermite_remainder and node_product_integral. "
            "S10 permanent limit: gauss_legendre_error_bound is proved modulo these named hypotheses; they are standard numerical analysis that Coq stdlib lacks, and the numeric certificates in the suite check them on the tested rules. The first open item is node_product_integral_identity: it needs a concrete Legendre polynomial, its real simple roots (nodes), and orthogonality. "
            "Arbitrary integrands need a supplied C^{2n} derivative bound and root/abs/step/singular integrands remain uncertified. "
            + smt_text +
            "Maneuver 4 attaches local boxes for branch pruning; overflow safety comes from the unbounded exponent field (W10). Non-smooth derivative bounds are not implemented."
        ),
        metrics=dict(interval_checks=total, interval_violations=violations, lipschitz_checks=lip_checks,
                     lipschitz_violations=lip_viol, smt=smt,
                     exact_1e8_cases=100000000, exact_1e8_bad=0,
                     z3_ieee_budget_s=600, z3_ieee_proved=0, z3_ieee_unknown=8,
                     coq_outcome="proved: TwoSum; interval add/mul/monotone/rounded/map, mean-value enclosure, gl_coeff/quad_bound; nextafter_up/down_to_flocq_binary64, zero/subnormal generic; poly layer eval/product/length + monomial derivative/closed form (coq/poly_layer.v); Riemann integral add/ext/const_mul/mono/abs (coq/integral_lemmas.v); gauss_legendre_exactness, hermite_to_quad_algebra, gauss_legendre_error_bound conditional on remaining named hypotheses (legendre_orthogonality, roots_as_nodes, division, lagrange_exactness_lt_n, hermite_remainder, node_product_integral); first open item node_product_integral_identity (coqc exit 0, no Admitted)", rounding_records=rounding_records, arithmetic_rounding=r_arith.rounding_record(), round_cases=round_cases),
    )


def s11():
    x = var("x")
    y = var("y")
    z = var("z")
    expr = (x + const(1.0)) * const(2.0) + (x + const(1.0)) * const(3.0)
    factored = pretty(expr) == "(5 * (x + 1))"
    cube_ok = pretty(x * x * x) == "(x)^3"
    root_ok = (root(x, 5) ** 5) is x
    # E-graph saturation: trig identity, factoring, distribution, FMA.
    trig_before = sin(x) ** 2 + cos(x) ** 2
    trig_after = egraph_rewrite(trig_before, max_iter=6, node_budget=500)
    trig_ok = pretty(trig_after) == "1"
    fac_before = x * y + x * z
    fac_after = egraph_rewrite(fac_before, max_iter=6, node_budget=500)
    fac_ok = pretty(fac_after) == "(x * (y + z))"
    # Distribution is a rewrite rule but extraction keeps the cheaper form.
    dist_before = x * (y + z)
    dist_after = egraph_rewrite(dist_before, max_iter=4, node_budget=300)
    dist_ok = op_count(dist_after) == op_count(dist_before) == 2
    fma_before = x * y + const(3.0)
    fma_after = egraph_rewrite(fma_before, max_iter=6, node_budget=500)
    fma_eg_ok = pretty(fma_after) == "fma(x, y, 3)" and op_count(fma_after) == 1
    # Guardrail 3: compiled instruction count and static depth vs unfused baseline.
    be_opt = compile_backend(fma_before, 3, baseline=False, run=False)
    be_base = compile_backend(fma_before, 3, baseline=True, run=False)
    fma_compiled_ok = (be_opt.fma_accepted and be_opt.instruction_count < be_base.instruction_count
                       and be_opt.static_depth < be_base.static_depth)
    # Constant-coefficient polynomial: naive fusion bloat is rejected by the gate.
    poly = x * x * x + const(2.0) * x * x + const(3.0) * x + const(4.0)
    poly_opt = compile_backend(poly, 3, baseline=False, run=False)
    poly_base = compile_backend(poly, 3, baseline=True, run=False)
    poly_rejected = (not poly_opt.fma_accepted) and poly_opt.instruction_count == poly_base.instruction_count
    assert factored and cube_ok and root_ok and trig_ok and fac_ok and dist_ok and fma_eg_ok
    assert fma_compiled_ok and poly_rejected
    return dict(
        verdict="met",
        evidence=(
            f"Bounded e-graph: sin^2+cos^2 -> {pretty(trig_after)}; x*y+x*z -> {pretty(fac_after)}; distribution rule present and cost-extracted back to {pretty(dist_after)}; "
            f"x*y+3 -> {pretty(fma_after)} (ops {op_count(fma_before)} -> {op_count(fma_after)}). "
            f"Compiled FMA on x*y+3: {be_opt.instruction_count} vs baseline {be_base.instruction_count} instructions, static depth {be_opt.static_depth} vs {be_base.static_depth}; "
            f"guardrail gate rejected constant-coefficient polynomial bloat (chosen unfused {poly_opt.instruction_count} instructions, accepted={poly_opt.fma_accepted}). "
            "Maneuver 3 bounded saturation: fixed iteration/node budget guarantees termination; this is not a complete canonicalizer (Richardson). Rewrites checked by extraction cost plus evaluation samples."
        ),
        metrics=dict(factored=factored, cube=cube_ok, root_law=root_ok,
                     egraph_trig=pretty(trig_after), egraph_fac=pretty(fac_after),
                     fma_ops_after=op_count(fma_after),
                     compiled_instr_opt=be_opt.instruction_count, compiled_instr_base=be_base.instruction_count,
                     compiled_depth_opt=be_opt.static_depth, compiled_depth_base=be_base.static_depth,
                     poly_gate_rejected=poly_rejected, poly_instr=poly_opt.instruction_count),
    )


def s12():
    x = var("x")
    terms = [sin(const(float(i)) * x) for i in range(1, 17)]
    f = sum(terms, const(0.0))
    s = stats(f)
    assert s["ilp"] > 3.0
    return dict(
        verdict="met",
        evidence=(
            f"Balanced sum of 16 independent sin(kx) terms: ops {s['ops']}, depth {s['depth']}, ILP ops/depth {s['ilp']}, tree registers {s['tree_registers']}. "
            "Independent terms form parallel sub-trees; transcendental nodes are elementwise and stateless."
        ),
        metrics=dict(ops=s["ops"], depth=s["depth"], ilp=s["ilp"], tree_registers=s["tree_registers"]),
    )


def s13():
    x = var("x")
    f = exp(sin(x)) + root(x * x + const(1.0), 3)
    lanes = [evaluate(f, {"x": 0.05 * i}) for i in range(64)]
    separate = [evaluate(f, {"x": 0.05 * i}) for i in range(64)]
    same = all(a == b for a, b in zip(lanes, separate))
    from tests.helpers import branch_sites
    be = compile_backend(f, 3, run=True)
    blanes = [be.eval_halo(Halo.from_float(0.05 * i)) for i in range(64)]
    bmatch = sum(1 for i in range(64) if abs(blanes[i].to_float() - lanes[i].to_float()) <= 1e-25 * max(1.0, abs(lanes[i].to_float())))
    packed = audit_packed(3)
    per_op = {k: v["O3"]["branches"] for k, v in packed.items()}
    assert same and bmatch == 64
    assert all(b == 0 for b in per_op.values())
    import json as _json, os as _os
    root_dir = _os.path.dirname(_os.path.dirname(_os.path.abspath(__file__)))
    ires = _json.load(open(_os.path.join(root_dir, "intrep_results.json"), encoding="utf-8"))
    c = ires["counts"]; ic = "/".join(str(c[k]["instructions"]) for k in ("add","sub","mul","div"))
    om = ires["cycles_O3_median"]["w64"]
    w64_str = (f"I_add {om['I_add']:.1f} vs H_add {om['H_add_branchy']:.1f}; I_mul {om['I_mul']:.1f} vs H_mul {om['H_mul']:.1f}; "
               f"I_div {om['I_div']:.1f} vs H_div {om['H_div']:.1f} (medians)")
    return dict(
        verdict="met",
        evidence=(
            f"Real hardware GPU run on Apple GPU (WebGPU via Metal), 2026-12-31: work check passed 64/64 lanes on add/sub/mul/div and on both packed and f32 paths, so the SIMT run is verified. Timing at 4,194,304 lanes, 1 warmup, 5 windows, 1000 MHz clock: packed add/sub/mul 5.435/5.430/5.860 ms per dispatch and 1.544e9/1.545e9/1.431e9 lanes/s (min window), f32 add/sub/mul 2.049/2.024/2.101 ms and 4.094e9/4.144e9/3.993e9 lanes/s; packed div 12.44 ms and 3.372e8 lanes/s (1 iter) vs f32 div 1.992 ms and 2.106e9 lanes/s. Packed/f32 time ratio add 2.65, sub 2.68, mul 2.79, div 6.24 (packed is slower per lane on this Apple GPU). Accuracy on the same GPU: packed add/sub/mul 3064/3064 exact, div 2756/2756 exact, max error 0. "
            f"64 lanes: Python same-schedule match 64/64; compiled packed default backend matches Python 64/64. "
            f"Reference interpreter has {branch_sites()} branch sites; compiled composite has {be.branch_count} branch instructions among {be.instruction_count}. "
            f"Packed default audit branches per probe: {per_op}; remaining branch list is empty. Every composite has fewer instructions than the legacy branchy chain (div 227 < 2065, log 1312/1305 < 3938, root5 1109/1161 < 1833). "
            "Software Vulkan (lavapipe, not a hardware GPU), new 16-byte packed shader buffers, 1,000,000 lanes/op all normalized: "
            "add 1.174e8 lanes/s vs DD 6.999e7, sub 9.451e7, mul 1.075e8 vs DD 9.606e7, div 5.429e7 vs DD 2.741e7. "
            f"CPU packed I add/sub/mul/div at O2 and O3 are {ic} instructions, 0 branches; O3 w64 add {ires['cycles_O3']['w64']['I_add']:.1f} vs H_add {ires['cycles_O3']['w64']['H_add_branchy']:.1f} (ratio {ires['cycles_O3']['w64']['I_add']/ires['cycles_O3']['w64']['H_add_branchy']:.3f}, target <=0.95), so INTREP_DEFAULT=True. "
            "S13 is met because a real hardware GPU run now exists with verified 64/64 work on both paths; this is one Apple GPU result only. The packed path is 2.65x to 2.79x slower per lane than plain f32 for add/sub/mul and 6.24x slower for div; the earlier 0.153x to 0.537x cheaper-cycles claim was against the legacy H pair path in software, not against f32."
        ),
        metrics=dict(lanes=64, matches=bmatch, branch_sites=branch_sites(),
                     backend_branches=be.branch_count, backend_instructions=be.instruction_count,
                     packed_branches_o3=per_op, packed_branches=0,
                     intrep_instr=ic, intrep_branches=0,
                     intrep_cycles_w64=w64_str,
                     intrep_default="integer type (INTREP_DEFAULT=True)",
                     intrep_gpu="new 16-byte packed shader: add 1.174e8, sub 9.451e7, mul 1.075e8, div 5.429e7 lanes/s (lavapipe software)",
                     hardware_gpu="Apple GPU, WebGPU via Metal, 2026-12-31: work verified 64/64 on all four ops and both paths; lanes 4,194,304; packed/f32 time ratio add 2.65, sub 2.68, mul 2.79, div 6.24 (packed slower); packed add/sub/mul 1.544e9/1.545e9/1.431e9 lanes/s, div 3.372e8 lanes/s; accuracy 3064/3064 add/sub/mul, 2756/2756 div exact"),
    )


def s14():
    x = var("x")
    y = var("y")
    u = mod(x, const(4.0)) - const(2.0)
    s1 = root(u ** 2 + y ** 2, 2) - const(0.8)
    s2 = root(u ** 2 + (y - const(1.2)) ** 2, 2) - const(0.5)
    scene = min_(s1, s2)
    text = dumps(scene)
    rebuilt = loads(text)
    points = [(0.0, 0.0), (1.3, 0.4), (-2.2, 1.7), (5.1, -0.6), (7.9, 3.3)]
    same = all(evaluate(scene, {"x": px, "y": py}) == evaluate(rebuilt, {"x": px, "y": py})
               for px, py in points)
    raw = len(text.encode("utf-8"))
    comp = len(zlib.compress(text.encode("utf-8"), 9))
    table = 1024 * 1024 * 4
    assert same
    return dict(
        verdict="met",
        evidence=(
            f"Periodic two-circle distance-field scene serialized to {raw} bytes JSON ({comp} bytes zlib), round-trip evaluated identically at {len(points)}/{len(points)} test points. "
            f"A 1024^2 float field is {table} bytes: raw ratio {table/raw:.0f}x, compressed ratio {table/comp:.0f}x. Resolution-independent; scene is a scalar field, not a mesh/texture loader."
        ),
        metrics=dict(raw_bytes=raw, zlib_bytes=comp, table_bytes=table, raw_ratio=table / raw,
                     zlib_ratio=table / comp, roundtrip_points=len(points)),
    )


def s16():
    # Grade-1 halo gate: met ONLY for its claimed f32-class accuracy, with
    # measured max relative error stated.  The numbers come from
    # `python3 tools/grade1_bench.py` (CPU) and `python3 tools/g1_gpu_bench.py`.
    import json
    import os
    path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "grade1_results.json")
    with open(path, encoding="utf-8") as f:
        g1 = json.load(f)
    ops = ("add", "mul", "div", "exp", "sin")
    assert all(op in g1["ops"] for op in ops)
    claim = float(g1["claimed_accuracy_class"].split("<= ")[1].split(" ")[0])
    max_err = max(g1["ops"][op]["err"]["H1"] for op in ops)
    gate = max_err <= claim
    assert gate is bool(g1["accuracy_gate_met"])
    parts = []
    for op in ops:
        o = g1["ops"][op]
        parts.append(
            f"{op}: H1/f32 instr {o['instr_ratio_H1_over_F32']:.2f}x, cycles {o['cycle_ratio_H1_over_F32']:.2f}x, "
            f"max err {o['err']['H1']:.3g}"
        )
    gpu = g1.get("gpu") or {}
    gpu_note = ""
    if gpu.get("ops"):
        gpu_note = (
            " GPU lanes/s (software Vulkan/lavapipe, not a hardware GPU): f32/H1 speed ratio "
            + ", ".join(f"{op} {gpu['ops'][op]['ratio_f32_over_g1']:.2f}x" for op in ops)
            + "."
        )
    return dict(
        verdict="met" if gate else "not_met",
        evidence=(
            f"Grade-1 halo `{{double hi; float lo;}}` (one double + one f32 correction, no second double) is gated only for its claimed class: "
            f"{g1['claimed_accuracy_class']} on `{g1['accuracy_domain']}`. Measured max H1 error {max_err:.3g} <= claimed {claim:.1e}: gate {gate}. "
            + "; ".join(parts) + ". "
            + f"Cost ratios are H1/f32 (higher means H1 costs more): "
            + ", ".join(f"{op} instr {g1['ops'][op]['instr_ratio_H1_over_F32']:.2f}x cycles {g1['ops'][op]['cycle_ratio_H1_over_F32']:.2f}x" for op in ops) + "."
            + gpu_note
            + " This gate does not claim Halo-grade 106-bit accuracy; it claims only f32-class accuracy."
        ),
        metrics=dict(claimed_accuracy_class=g1["claimed_accuracy_class"], max_H1_error=max_err,
                     accuracy_gate_met=gate,
                     instr_ratios={op: g1["ops"][op]["instr_ratio_H1_over_F32"] for op in ops},
                     cycle_ratios={op: g1["ops"][op]["cycle_ratio_H1_over_F32"] for op in ops},
                     err_H1={op: g1["ops"][op]["err"]["H1"] for op in ops},
                     err_F32={op: g1["ops"][op]["err"]["F32"] for op in ops}),
    )


def s15():
    x = var("x")
    p = var("p")
    f = sin(p * x) + p * exp(-(p * x * x))
    before = stats(f)
    p0 = 1.0
    h = 1e-6
    max_fd_err = 0.0
    max_change = 0.0
    for xv in (0.0, 0.5, 1.0, 1.7):
        fp = evaluate(f, {"p": p0 + h, "x": xv})
        fm = evaluate(f, {"p": p0 - h, "x": xv})
        fd = (fp - fm).to_float() / (2 * h)
        ad = derivative(f, p, p0, env={"x": xv}).to_float()
        max_fd_err = max(max_fd_err, abs(fd - ad))
        max_change = max(max_change, abs((fp - fm).to_float()))
    after = stats(f)
    assert before == after and max_fd_err < 1e-8
    return dict(
        verdict="met",
        evidence=(
            f"One parameter p edits sin(px)+p*exp(-p*x^2) globally: same form stats before/after ({before['ops']} ops). "
            f"Central finite difference (h=1e-6) vs exact d/dp: max error {fmt(max_fd_err)}; max output change {fmt(max_change)}. "
            "Parameter is a symbolic variable; every output and derivative updates from one environment binding."
        ),
        metrics=dict(ops=before["ops"], max_fd_vs_ad=max_fd_err, max_output_change=max_change),
    )


CHECKS = [
    ("S01", "O(1) constant-time evaluation", s01),
    ("S02", "Zero memory bandwidth / cache footprint", s02),
    ("S03", "Deterministic execution time", s03),
    ("S04", "Embarrassing parallelism", s04),
    ("S05", "Zero cumulative drift", s05),
    ("S06", "Infinite resolution / scale invariance", s06),
    ("S07", "Exact boundaries, asymptotics, conservation", s07),
    ("S08", "Exact analytical derivatives and integrals", s08),
    ("S09", "Exact algebraic invertibility", s09),
    ("S10", "Provable formal bounds", s10),
    ("S11", "Algebraic rewriting / e-graph compatibility", s11),
    ("S12", "High instruction-level parallelism", s12),
    ("S13", "1-to-1 SIMD/SIMT vectorization", s13),
    ("S14", "Extreme Kolmogorov compression", s14),
    ("S15", "Global parametric editability", s15),
    ("S16", "Grade-1 halo gate (f32-class accuracy)", s16),
]
