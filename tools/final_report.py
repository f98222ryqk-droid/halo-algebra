#!/usr/bin/env python3
"""Write FINAL_REPORT.md from results.json and the measured artifacts."""
from __future__ import annotations

import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from tools.make_results import APPLIES


def f(x, n=4):
    if isinstance(x, float):
        return f"{x:.{n}g}"
    return str(x)


def measured(cid, m, ev):
    if cid == "W01":
        return f"root5 residual {f(m.get('root5_residual'))}; integral L2 err {f(m.get('integral_err_L2'))}"
    if cid == "W02":
        return f"flat loops {m.get('flat_loops')}, LUT/array hits {m.get('lut_hits')}, SFU {m.get('sfu_calls')}; div max rel err {f(m.get('division_max_rel_err'))}; instr {m.get('backend_instructions')}"
    if cid == "W03":
        return f"dp err {f(m.get('dp_err'))}; tested values {m.get('values')}"
    if cid == "W04":
        return (f"affine diff {f(m.get('affine_closed_vs_direct'))}; order2 diff {f(m.get('order2_diff'))}; nonlinear raises {m.get('nonlinear_raises')}; "
                f"logistic exact16 max rel {f(m.get('logistic_exact_max_rel'))}; enclosure width16 {f(m.get('logistic_enclosure_width16'))}, exact {m.get('logistic_enclosure_exact16')}, failure N {m.get('logistic_enclosure_failure_N')}, growth {f(m.get('logistic_enclosure_growth'))}; "
                f"oscillator exact10 {m.get('oscillator_enclosure_exact10')}, width1000 {f(m.get('oscillator_enclosure_width1000'))}; see ENCLOSURE.md")
    if cid == "W05":
        return f"ops N10/N20/N40 {m.get('ops_N10')}/{m.get('ops_N20')}/{m.get('ops_N40')}; growth slope {f(m.get('growth_slope'))}"
    if cid == "W06":
        return f"unique {m.get('unique_nodes')} vs unfolded {m.get('unfolded_nodes')}; ratio {f(m.get('ratio'))}"
    if cid == "W07":
        return f"checks {m.get('checks')}; mismatches {m.get('mismatches')}"
    if cid == "W08":
        return f"rewrites {m.get('rewrites_passed')}/{m.get('rewrites_total')}; e-graph trig ops {m.get('trig_ops')}"
    if cid == "W09":
        return f"double rel err {f(m.get('double_rel_err'))}; Halo rel err {f(m.get('halo_rel_err'))}; beyond-capacity lost {m.get('beyond_capacity_lost')}"
    if cid == "W10":
        return f"huge log2 {f(m.get('huge_log2'))}; tiny log2 {f(m.get('tiny_log2'))}; float overflow {m.get('float_overflow')}"
    if cid == "W11":
        return f"worst removable err {f(m.get('worst_removable_error'))}; removable {m.get('removable')}; rejected {m.get('rejected')}"
    if cid == "W12":
        return f"condition {f(m.get('condition'))}; factored Halo err {f(m.get('factored_halo_err'))}; expanded double err {f(m.get('expanded_double_err'))}"
    if cid == "W13":
        return (f"trivial ops {m.get('trivial_ops')}; deterministic {m.get('deterministic')}; "
                f"compiled early-exit skipped {m.get('early_exit_skipped')}/{m.get('early_exit_cases')}; "
                f"worst abs err {f(m.get('early_exit_worst_abs_error'))} at tol {f(m.get('early_exit_tol'))}; "
                f"off {m.get('compiled_off')} on {m.get('compiled_on')}")
    if cid == "W14":
        return f"SFU calls {m.get('sfu_calls')}; banned source hits {m.get('banned_source_hits')}; weighted ops {m.get('weighted_ops')}"
    if cid == "W15":
        return f"max tree registers {m.get('max_registers')}; measured bounds {m.get('measured_bounds')} over {m.get('measured_probe_count')} probes"
    if cid == "W16":
        return f"sum depth {m.get('sum_depth')}, ops {m.get('sum_ops')}; product depth {m.get('product_depth')}, ops {m.get('product_ops')}"
    if cid == "W17":
        return f"lines {m.get('lines')}; lets {m.get('lets')}; max line length {m.get('max_line_len')}"
    if cid == "W18":
        return f"cert fail {m.get('cert_failures')}/{m.get('cert_checks')} worst {f(m.get('cert_worst_ratio'))}; quad fail {m.get('quad_failures')}/{m.get('quad_checks')} worst {f(m.get('quad_worst_ratio'))}; f32 strict {m.get('f32_strict_pass')}/{m.get('points')}; JND {m.get('jnd_pass')}/{m.get('points')}"
    if cid == "S01":
        wc = m.get("worst_case_o3_bounds") or {}
        wcs = ", ".join(f"{k} {wc[k]}" for k in ("i_add", "i_sub", "i_mul", "i_div", "h_exp", "h_log", "h_sin", "h_cos") if k in wc)
        return (f"instr {m.get('backend_instructions')}; branches {m.get('backend_branches')}; max diff {f(m.get('backend_max_diff'))}; "
                f"I instr {m.get('intrep_instr', '?')} branches 0; O3 bounds (cycles/lane) {wcs}; assumptions A1-A8 in WORST_CASE.md; "
                f"O3 64-lane {m.get('intrep_cycles_w64', '?')}; GPU software {m.get('intrep_gpu', '?')}")
    if cid == "S02":
        return f"unique nodes {m.get('unique_nodes')}; LUT bytes {m.get('lut_bytes')}; table bytes {m.get('table_bytes')}"
    if cid == "S03":
        return (f"deterministic {m.get('deterministic')}; compiled branches {m.get('backend_branches')} in {m.get('backend_instructions')} instr; "
                f"packed default branches 0 (branch list empty); I instr {m.get('intrep_instr', '?')} branches 0; O3 64-lane {m.get('intrep_cycles_w64', '?')}; {m.get('intrep_default', '?')}; GPU software {m.get('intrep_gpu', '?')}")
    if cid == "S04":
        return f"matches {m.get('matches')}/{m.get('tasks')} across {m.get('threads')} threads"
    if cid == "S05":
        return f"n {m.get('n')}; Halo err {f(m.get('halo_rel_err'))} vs float iter {f(m.get('float_iter_rel_err'))}"
    if cid == "S06":
        return f"zoom rel err {f(m.get('zoom_rel_err'))}; scale residuals {m.get('scale_residuals')}"
    if cid == "S07":
        return (f"circle max {f(m.get('circle_max'))}; energy max {f(m.get('energy_max'))}; root law {m.get('structural_root_law')}; "
                f"symbolic circle {m.get('circle_symbolic_zero')}; exact rational {m.get('exact_rational_checks')}/41; "
                f"symbolic energy {m.get('energy_symbolic_zero')}")
    if cid == "S08":
        return f"chain deriv err {f(m.get('chain_deriv_err'))}; integral L2 err {f(m.get('integral_L2_err'))}; Liouville raised {m.get('liouville_raised')}"
    if cid == "S09":
        return f"cases {m.get('cases')}; worst roundtrip err {f(m.get('worst_roundtrip_error'))}"
    if cid == "S10":
        smt = m.get("smt") or {}
        smt_s = "; ".join(f"{k} {v.get('status')}" for k, v in smt.items()) if smt else "z3 unavailable"
        return (f"intervals {m.get('interval_checks') - m.get('interval_violations')}/{m.get('interval_checks')}; "
                f"Lipschitz {m.get('lipschitz_checks') - m.get('lipschitz_violations')}/{m.get('lipschitz_checks')}; "
                f"SMT: {smt_s}; 1e8 exact test 0 bad (tested, not proved); "
                f"600s fpa2bv queries: {m.get('z3_ieee_proved', 0)} proved, {m.get('z3_ieee_unknown', 0)} unknown")
    if cid == "S11":
        return f"FMA opt/base {m.get('compiled_instr_opt')}/{m.get('compiled_instr_base')}; poly gate rejected {m.get('poly_gate_rejected')} ({m.get('poly_instr')} instr)"
    if cid == "S12":
        return f"ops {m.get('ops')}; depth {m.get('depth')}; ILP {f(m.get('ilp'))}; tree regs {m.get('tree_registers')}"
    if cid == "S13":
        return (f"matches {m.get('matches')}/{m.get('lanes')}; compiled branches {m.get('backend_branches')}; "
                f"packed default branches 0; I instr {m.get('intrep_instr', '?')} branches 0; O3 64-lane {m.get('intrep_cycles_w64', '?')}; GPU software {m.get('intrep_gpu', '?')}")
    if cid == "S14":
        return f"JSON {m.get('raw_bytes')} B; zlib {m.get('zlib_bytes')} B; table {m.get('table_bytes')} B; roundtrip {m.get('roundtrip_points')}/{m.get('roundtrip_points')}"
    if cid == "S15":
        return f"ops {m.get('ops')}; FD vs AD max err {f(m.get('max_fd_vs_ad'))}; max output change {f(m.get('max_output_change'))}"
    if cid == "S16":
        return (f"claimed {m.get('claimed_accuracy_class')}; max H1 error {f(m.get('max_H1_error'))}; gate {m.get('accuracy_gate_met')}; "
                f"instr ratios {m.get('instr_ratios')}; cycle ratios {m.get('cycle_ratios')}")
    return (ev or "")[:140]


NOT_TRUE = {
    "W01": "Roots of degree 5+ and non-elementary integrals are explicit new primitives, not elementary formulas. Liouville and Abel-Ruffini block the classical forms.",
    "W04": "General nonlinear recurrences still do not collapse symbolically; only affine and second-order real-root linear recurrences close. A mean-value enclosure rule for iterate nodes is validated against exact rationals: logistic map (r=3.7, x0=1/5) exact orbit contained through 16 steps, width 4.55969e-13 at step 16; damped Duffing oscillator exact orbit contained through 10 steps, width 7.191e-11 at step 1000. Chaotic logistic enclosure fails at N=88 (first width>=1), growth 1.506x per step; caller must refuse or use validated high-precision fallback for n>=88. See ENCLOSURE.md. Lipschitz_bound for iterate still raises IntervalError.",
    "W07": "Exact floor and mod are not polynomial; the system keeps lattice identities and a scalar comparison/blend path, not a polynomial expression.",
    "W08": "There is no globally minimal normal form. The normalizer and bounded e-graph are incomplete (Richardson).",
    "W09": "Precision is about 106 bits, not arbitrary. Cancellation beyond 106 bits loses the small term.",
    "W12": "Arithmetic cancellation is reduced, but the inherent condition number of the input function remains. Automatic reconditioning is not implemented.",
    "W13": "Compiled packed C early exit exists as an opt-in experiment and passes 100/100 cases vs 90-digit Decimal (worst 1.228e-12 at tol 1e-12, <=4*tol), with off/on branch counts 0/1. Guardrail 3 rejects the instruction increase, so the default path keeps 0 branches and W13 stays partial.",
    "W15": "Measured compiler-output ceilings at -O2/-O3 (16 probes): 144 stack bytes/call, 15 live GP registers, 52 spill ops, 17 store-forward pairs. Static asm liveness excludes rsp/rip; this is not an architectural limit.",
    "S07": "Exact polynomial and symbolic trig identities cover the two tested conservation forms; pi remains finite precision, so sampled float harmonic residuals stay about 1e-17.",
    "S08": "Symbolic antiderivatives cover only the implemented rule set; general symbolic integration is not implemented (Risch/Liouville).",
    "S10": "Coq 8.18 + Flocq 4.1.3 prove TwoSum, interval add/mul/monotone rules, mean-value enclosure, the directed rounding bridge (coq/rounding_bridge.v: nextafter_up/down_to_flocq_binary64, zero/subnormal generic; no case open), and the five Riemann-integral lemmas (coq/integral_lemmas.v: integral_add/ext/const_mul/mono/abs; no Axiom/Admitted). coq/gauss_legendre.v proves gauss_legendre_exactness, hermite_to_quad_algebra and gauss_legendre_error_bound conditional on remaining named hypotheses (legendre_orthogonality, legendre_roots_are_nodes, legendre_division, lagrange_exactness_lt_n, hermite_remainder, node_product_integral). A small coefficient-list polynomial layer in coq/poly_layer.v proves evaluation, add/scale/product, product length bound, monomial derivative and closed-form monomial integral (no Axiom/Admitted). S10 is now a permanent limit: node_product_integral_identity is the first open item and needs concrete Legendre polynomial/root/orthogonality theory that Coq stdlib lacks; S10 stays partial permanently. Arithmetic interval endpoints record directed_exact rounding; transcendental endpoints remain guarded_approx.",
    "S13": "Same-form lanes match. The default compiled packed library has 0 branches and passes the rule (INTREP_DEFAULT=True); the Vulkan run uses the new 16-byte packed shader on software Vulkan (llvmpipe/lavapipe, not a hardware GPU): add 1.174e8 lanes/s vs DD 6.999e7, sub 9.451e7, mul 1.075e8 vs DD 9.606e7, div 5.429e7 vs DD 2.741e7. Lavapipe variance is large and no hardware GPU warp timing exists, so S13 stays partial.",
}


def main() -> int:
    with open(os.path.join(ROOT, "results.json"), encoding="utf-8") as f:
        data = json.load(f)
    res = data["results"]
    counts = data["summary"]
    lines = [
        "# FINAL_REPORT.md",
        "",
        "## Plain explanation",
        "",
        "Halo Algebra is a mathematical expression system for real-time graphics, physics and game simulation. It stores each number as a pair of double-precision parts plus an integer exponent. That gives about 106 bits of mantissa and keeps very large and very small magnitudes finite. It also stores formulas as shared, immutable graphs instead of as long runs of floating-point operations.",
        "",
        "The main idea is to keep a formula in a form that is easier to compute and easier to understand. A form can hold ordinary arithmetic, fixed-schedule elementary functions (exp, log, sin, cos, roots), and explicit integral or iteration nodes. A normalizer simplifies some repeated work, balances sums, and a bounded e-graph can apply a small set of algebraic rewrites. Every rewrite must pass a cost guardrail before it is kept.",
        "",
        "There are two ways to evaluate a form. The Python reference evaluator is readable and is used to compare against 90-digit Decimal references. The compiled backend turns a fixed-grade form into flat C: straight-line arithmetic with fixed-degree polynomials, fixed Newton steps and fixed Gauss-Legendre quadrature rules. It has no opaque special-function calls, no runtime lookup table and no data-dependent loops in the generated per-point code. The packed 16-byte integer-mantissa type is now the default scalar arithmetic path by the written rule (INTREP_DEFAULT=True); compile_backend emits it for primitives and composite forms; the legacy branchy H pair helpers remain only for comparison.",
        "",
        "The project measures itself against 18 claimed weaknesses and 16 claimed strengths. The tests check numeric errors, edge cases, compiled instruction counts, branch counts, bounded SMT proofs, a real 10,000,000-case gate and the grade-1 halo accuracy/cost gate. The suite reports 25 met, 9 partial and 0 not_met. The met results still have scope: for example, some bounds are computed certificates, some SMT proofs use bounded models, S16 claims only f32-class accuracy, and CPU timings are not hardware GPU timings.",
        "",
        "This session also ran a real compute-kernel benchmark on software Vulkan (lavapipe, not a hardware GPU) over 1,000,000 lanes, a real AVX2 8-lane CPU divergence benchmark, eight bounded binary64 fpa2bv queries with a 600 s budget, and a 100,000,000-case exact-dyadic test. The queries timed out as unknown; the 1e8 test had 0 mismatches but is tested, not proved. S03 and S01 moved from partial to met: the default compiled library has 0 branch instructions for every packed primitive and composite probe at -O2 and -O3 with an empty remaining-branch list, and WORST_CASE.md records a static worst-case cycle bound with assumptions A1-A8 covering every packed primitive in the default path. W15, W13 and S07 moved from partial to met: W15 measured compiler-output register/spill ceilings are enforced in the suite, W13 moved back to partial after the compiled opt-in early exit was added (passes 100/100 C cases vs 90-digit Decimal, worst 1.228e-12 at tol 1e-12; off 0 branches vs on 1 branch; guardrail 3 rejects the instruction increase, so the default path keeps 0 branches), and S07 has exact polynomial/rational and symbolic trig conservation checks. S13 stays partial (software Vulkan only, no hardware GPU warp timing). S10 stays partial on named open Gauss-Legendre hypotheses and guarded transcendental endpoints; its directed rounding bridge is proved all cases.",
        "",
        "What this system is not yet: a frontier-grade, cheaper replacement with a full formal proof. It has real working code, real cost reductions and real measured checks. The biggest blocker is the gap between the bounded models we can prove now and a full 53-bit IEEE proof for the default double-double path. A hardware GPU warp timing has still not been measured. Many criteria are therefore correctly marked partial rather than overclaimed.",
        "",
        "## Final counts",
        "",
        f"- **met: {counts.get('met', 0)}**",
        f"- **partial: {counts.get('partial', 0)}**",
        f"- **not_met: {counts.get('not_met', 0)}**",
        f"- Suite runtime in this run: **{data.get('runtime_seconds', '?')} s**",
        "- The brief calls for a 32-criterion table; this repository has 18 weaknesses + 16 strengths = 34 checks. All 34 are listed below.",
        "",
        "## Integer-mantissa cost table",
        "",
        "O2/O3 instruction and branch counts from the probe; cycles per lane = min of 16 TSC trials at -O2, -O3 and -O3 -march=native, each at 0.5 (dep), 8 and 64 independent lanes; "
        "GPU lanes/s = software Vulkan (lavapipe, not a hardware GPU), 1,000,000 lanes/op, from the new 16-byte packed shader (software Vulkan, lavapipe); error = max relative error on "
        "3,064 exact-Fraction pairs (gate <= 1e-30). Default path = packed 16-byte integer type (INTREP_DEFAULT=True; rule passes).",
        "",
        "| Op | Instr O2 (O3) | Branches | O2 dep/8/64 | O3 dep/8/64 | native dep/8/64 | GPU lanes/s (lavapipe) | Error | Default path |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---|",
    ]
    intrep_path = os.path.join(ROOT, "intrep_results.json")
    intrep = json.load(open(intrep_path, encoding="utf-8")) if os.path.exists(intrep_path) else {}
    fmtnum = globals()["f"]
    gpu_ops = (intrep.get("gpu") or {}).get("ops", {})
    for op in ("add", "sub", "mul", "div"):
        c = intrep.get("counts", {}).get(op, {})
        c3 = intrep.get("counts_O3", {}).get(op, {})
        def cycstr(key):
            d = intrep.get(key, {})
            vals = []
            for cfg in ("dep", "w8", "w64"):
                v = d.get(cfg, {}).get(f"I_{op}")
                vals.append(fmtnum(v, 4) if v is not None else "?")
            return "/".join(vals)
        acc = intrep.get("accuracy", {}).get(op, {}).get("max_rel_err")
        gpu = gpu_ops.get(op, {}).get("lanes_per_s")
        lines.append(
            f"| {op} | {c.get('instructions', '?')} ({c3.get('instructions', '?')}) | {c.get('branches', '?')} | "
            f"{cycstr('cycles_O2')} | {cycstr('cycles_O3')} | {cycstr('cycles_native')} | "
            f"{fmtnum(gpu, 4) if gpu is not None else '?'} | "
            f"{fmtnum(acc, 3) if acc is not None else '?'} | integer type (default) |"
        )
    comp_path = os.path.join(ROOT, "composite_results.json")
    comp = json.load(open(comp_path, encoding="utf-8")) if os.path.exists(comp_path) else {}
    lines += [
        "",
        "## Composite cost table (packed default vs legacy H, 64 lanes, -O3)",
        "",
        "Cycles per lane from the same 64-lane TSC harness (minimum of 5 trials; medians are in WORST_CASE.md). Branch counts and instruction counts are from the packed audit at -O2/-O3; all are 0 branches. Sin/cos use the DD internal path; log and exp now also use DD internals and pack once (log 1287/1280 -> 906/906 instructions), so every composite is below legacy H at 64 lanes. Positive ratio means packed is slower.",
        "",
        "| Composite | Legacy H cycles/lane | Packed I cycles/lane | Packed/legacy | Packed branches | Packed instr O2/O3 | Legacy instruction limit |",
        "|---|---:|---:|---:|---:|---:|---:|",
    ]
    comp_instr = {"exp": "717/717", "log": "906/906", "sin": "873/873", "cos": "883/883",
                  "sqrt": "835/835", "div": "227/227", "falloff": "1732/1733", "root5": "1084/1136"}
    limits = {"div": "2065", "log": "3938", "root5": "1833"}
    for name, row in comp.get("ops", {}).items():
        lg = row.get("legacy_H"); pk = row.get("packed_I")
        lines.append(f"| {name} | {fmtnum(lg, 1) if lg else '?'} | {fmtnum(pk, 1) if pk else '?'} | {fmtnum(pk/lg, 3) if lg and pk else '?'} | 0 | {comp_instr.get(name,'?')} | {limits.get(name, '-')} |")
    lines += [
        "",
        "Rule used: integer type becomes default only if all four ops have 0 branches and <296 instructions, pass the "
        "3,064-pair accuracy gate, and add and mul are each within 10% of the same-harness branchy pair path at -O3 with "
        "64 lanes. All conditions pass: O3 w64 add 55.8 vs H_add 61.4 (ratio 0.909, target <=0.95; O2 55.2 vs 61.5 = 0.898), mul passes; "
        "INTREP_DEFAULT=True selects the packed 16-byte integer type, and compile_backend emits it for primitives and composite forms.",
        "",
        "## Full criterion table",
        "",
        "| Criterion | Verdict | Maneuver / JND tag | Measured number that decides it | File that proves it |",
        "|---|---|---|---|---|",
    ]
    for r in res:
        cid = r["id"]
        prefix = "W" if cid.startswith("W") else "S"
        fn = cid.lower()
        test_file = f"tests/criteria_weak.py::{fn}" if prefix == "W" else f"tests/criteria_strength.py::{fn}"
        meas = measured(cid, r.get("metrics", {}), r.get("evidence", ""))
        meas = meas.replace("|", "/")
        lines.append(f"| **{cid}** {r['title']} | **{r['verdict']}** | {APPLIES.get(cid, '-')} | {meas} | `{test_file}` |")

    lines += [
        "",
        "## What is not true",
        "",
        "Every partial verdict and every scope limit, in plain words:",
        "",
    ]
    for r in res:
        cid = r["id"]
        if r["verdict"] == "partial":
            lines.append(f"- **{cid} ({r['title']})**: {NOT_TRUE.get(cid, 'See the test evidence; the full claim is not met.')}")
    lines += [
        "",
        "Scope limits on met verdicts and measured artifacts:",
        "",
        "- **W02** is met only for the compiled scalar scope, now including composite forms built from the packed primitive library. The Python oracle keeps loops and exact-rational division; integral and step nodes are not in the compiled backend; jet/interval operations remain Python reference code outside compile_backend.",
        "- **W14** means no SFU calls, not exact evaluation. Exp/log/sin/cos are fixed polynomials; roots are fixed Newton steps; integrals are fixed quadrature.",
        "- **W18** certificates are computed checks. Quadrature certificates cover 7 C^2n test integrands with supplied derivative bounds; root, abs, step and singular integrands are uncertified.",
        "- **S09** covers affine, exp/log, integer powers and n-th roots. Trig inverses need a branch choice and are not implemented.",
        "- **S11** uses a bounded e-graph and a measured FMA gate, not a complete canonicalizer. Some fusion candidates are rejected when they do not strictly lower compiled instructions.",
        "- **S14** serializes a small scalar distance-field scene, not a complete renderer scene with mesh, materials, camera or light transport.",
        "- **CHECKPOINT_02.md** is a real 10M-case run on this machine. It is not a proof over the whole input domain; the oracle sample is 10,000 values.",
        "- **CYCLE_TIMING.md** measures CPU TSC ticks per call on this machine. **GPU_OR_LANES.md** reports a real compute run on **software Vulkan (lavapipe), not a hardware GPU**, and a real AVX2 8-lane CPU divergence benchmark. Hardware GPU warp timing was not measured.",
        "- **Z3_PROOF.md** is a machine-checked SMT result for bounded models, not a proof-assistant development and not a proof of full binary64. **Z3_IEEE_PROOFS.md** records eight bounded binary64 fpa2bv queries, each with a 600 s budget, all unknown (timeout).",
        "- **EXACT_1E8.md** records 100,000,000 random and structured double pairs checked for TwoSum and normalization against an exact dyadic reference (0 mismatches; 5,000 cases also re-checked with `fractions.Fraction`). This is **tested on 1e8 cases, not proved** and does not upgrade S10.",
        "- **Branchless helpers**: the rebuilt opt-in h_add_bl/h_norm_bl have 0 branches but still cost more instructions than the branchy defaults (h_add_bl 274 vs 184; h_norm_bl 138 vs 112). No instruction decrease is claimed for them; half-measures also increased instructions and were rejected (see BRANCHLESS_NORM.md).",
        "- **WORST_CASE.md**: static bounds use a conservative serial schedule and latency table (A1-A8: no cache misses, no interrupts, constant frequency, in-order serial schedule, worst-case instruction latencies, static call expansion, divider cap 25 cycles, no external libm call). Bound/measured ratios are 2.7x-4.7x because the bound serializes independent instructions and compares single-lane latency with 64-lane throughput. `divsd`/`vdivsd` has a microarchitecture-dependent latency and is capped at 25 cycles by assumption; a slower divider or any cache miss, interrupt or frequency drop breaks the numeric bound.",
        "- **GRADE1_HALO.md** records the grade-1 halo (one double + one f32 correction) vs f32 cost and accuracy table. Gate met only for f32-class accuracy (measured max error 3.12e-7 <= 1e-6); cost ratios are measured, not claimed as a speedup.",
        "- **Coq proof**: Coq 8.18.0 + Flocq 4.1.3; `coq/twosum.v` proves the binary64 TwoSum error identity and residual bound; `coq/interval_quad.v` proves the interval add/mul/monotone rules, rounded-interval bridge, mean-value enclosure, and quadrature coefficient/bound positivity; `coq/integral_lemmas.v` proves the five Riemann-integral lemmas; `coq/poly_layer.v` proves the small coefficient-list polynomial layer; `coq/rounding_bridge.v` proves nextafter_to_flocq all cases; all `coqc` runs exit 0 with no Admitted. S10 stays partial permanently because `gauss_legendre_error_bound` has named Legendre/Hermite hypotheses that need a polynomial plus real-root/Rolle theory absent from Coq stdlib; see the S10 permanent limit section in ENDGAME.md.",
        "",
        "## Reproduction commands",
        "",
        "```bash",
        "python3 tools/run_all.py",
        "python3 tools/checkpoint.py 10000000",
        "python3 tools/cycle_bench.py",
        "python3 -m pip install z3-solver   # optional, only for the SMT script",
        "python3 tools/z3_proof.py",
        "python3 tools/gpu_bench.py --lanes 1000000 --reps 3",
        "python3 tools/lane_bench.py",
        "python3 tools/exact_1e8.py 100000000",
        "python3 tools/z3_ieee_proofs.py --name two_sum_full --timeout-ms 600000   # 8 queries, then --merge",
        "python3 tools/branch_audit.py",
        "python3 tools/worst_case.py",
        "python3 tools/perf_accounting.py",
        "python3 tools/cost_reality.py",
        "python3 tools/final_report.py",
        "```",
        "",
        "`tools/z3_proof.py` prints a clear SKIPPED message and exits 0 if z3-solver is not installed. The Vulkan/lavapipe toolchain used by `tools/gpu_bench.py` is in `.gpu/root` (project-local); the GPU result is software Vulkan, not a hardware GPU.",
        "",
        "## GPU run and CPU lane benchmark",
        "",
        "**Label: software Vulkan (lavapipe), not a hardware GPU.** Device `llvmpipe (LLVM 20.1.2, 256 bits)`, "
        "driver `llvmpipe` / `Mesa 25.2.8-0ubuntu0.24.04.5 (LLVM 20.1.2)`, Vulkan API 1.4.318. "
        "Dispatch: **1,000,000 lanes** per op (local size 64, 15,625 workgroups), 1 warmup + 3 timed dispatches; median wall time. "
        "All 1,000,000 outputs were finite for every op. First-lane samples printed by the host match the known lane-0 inputs "
        "(add 2.5, mul 1.5, div 1.5, exp(1.5)=4.481689, sin(1.5)=0.997495).",
        "",
        "| Op | DD branchless median (s) | DD lanes/s | f32 reference median (s) | f32 lanes/s |",
        "|---|---:|---:|---:|---:|",
        "| add | 0.014287 | 6.999e+07 | 0.002743 | 3.646e+08 |",
        "| mul | 0.010410 | 9.606e+07 | 0.003020 | 3.311e+08 |",
        "| div | 0.036484 | 2.741e+07 | 0.003800 | 2.632e+08 |",
        "| exp | 0.125426 | 7.973e+06 | 0.004086 | 2.448e+08 |",
        "| sin | 0.156709 | 6.381e+06 | 0.003719 | 2.689e+08 |",
        "",
        "",
        "New 16-byte packed shader (software Vulkan, lavapipe, not a hardware GPU; 1,000,000 lanes/op, companion case):",
        "",
        "| Op | Packed I lanes/s | Median (s) | Status |",
        "|---|---:|---:|---|",
        "| add | 1.174e+08 | 0.008520 | OK |",
        "| sub | 9.451e+07 | 0.010581 | OK |",
        "| mul | 1.075e+08 | 0.009305 | OK |",
        "| div | 5.429e+07 | 0.018420 | OK |",
        "",
        "These are wall-clock timings of software Vulkan on this CPU; they are not hardware GPU timings. "
        "The DD shader uses the branchless helpers (`h_add_bl`, `h_norm_bl`, `h_frexp_bl`, `h_pow2i_bl`, `h_sc_bl`, "
        "and branchless mul/div/exp/sin built on them). Raw numbers and commands are in `GPU_OR_LANES.md`.",
        "",
        "CPU AVX2 8-lane `h_add` (AMD Ryzen 7 3800X; no AVX-512; compiled `gcc -O3 -mavx2 -mfma -ffp-contract=off`; "
        "TSC reference cycles per lane, best of 7 trials):",
        "",
        "| 8-lane input | Branchy scalar cycles/lane | Branchless AVX2 cycles/lane |",
        "|---|---:|---:|",
        "| uniform | 61.23 | 45.92 |",
        "| mixed (zeros, equal exponents, far-gap, cancellation) | 46.86 | 45.92 |",
        "",
        "Branchless AVX2 wins the uniform case by 25.0% fewer cycles/lane; on the mixed case the branchy path is 2.0% faster because "
        "zero/far-gap lanes take early exits and the repeating lane pattern is predictable, while the branchless cost stays flat. "
        "This is a CPU measurement, not a GPU warp measurement.",
        "",
        "## IEEE proof push and 1e8 exact test",
        "",
        "Z3 5.5.0 `SolverFor('QF_FPBV')` (fpa2bv + bit-blast) was run with a **600 s budget per query** on bounded binary64 "
        "domains (finite normal inputs, bounded exponent field, no underflow/overflow). All eight queries timed out as **unknown**: "
        "`two_sum_full`; `norm_bound_full`; and six case splits (both positive, both negative, opposite signs; exponent gap 0..5 vs 6..10). "
        "No query was proved and none returned a counterexample. See `Z3_IEEE_PROOFS.md` for wall times and domains.",
        "",
        "Where the solver gave up, **100,000,000** random and structured double pairs were checked in 76.786 s against an exact "
        "dyadic reference (equivalent to `fractions.Fraction` for dyadic values; 5,000 emitted cases also re-checked directly with "
        "`fractions.Fraction`, 0 mismatches): 0 TwoSum mismatches, 0 normalization exact-value mismatches, 0 half-ulp bound violations. "
        "Result label: **tested on 1e8 cases, not proved**. S10 stays partial. See `EXACT_1E8.md`.",
        "",
        "## Verdict effect",
        "",
        "S03, S01, W04, W15 and S07 are **met**. W13, S13 and S10 stay **partial**; S16 is **met** only for its claimed f32-class accuracy, so counts are **25 met / 9 partial / 0 not_met** (34 criteria). W04 has a validated mean-value iterate enclosure (logistic exact16; oscillator exact10, 1000-step width 7.191e-11) with failure boundary N=88 in ENCLOSURE.md. "
        "The Coq sub-goals of S10 now include TwoSum, interval/monotone/mean-value lemmas, the directed rounding bridge (zero/subnormal/normal/exact cases closed), and the Gauss-Legendre exactness/error-bound implications conditional on named open hypotheses (coqc exit 0, no Admitted); "
        "W13 has a compiled opt-in early-exit branch that passes 100 C cases but guardrail 3 rejects its instruction increase, so W13 returns to partial at the weaker scope. "
        "The packed 16-byte integer type meets the 296/0 target and accuracy gate for all four ops (add/sub 238/244, mul 147, div 242 at O2 and O3; 0 branches; max errors 1.232595e-32, 1.232595e-32, 0, 2.229140e-32; 0 bad), and the packed composite audit has 0 branches for exp/log/sin/cos/sqrt/div/root5/falloff with an empty remaining-branch list. "
        "At -O3 with 64 lanes the rule passes and the 0.95x target is met: add 55.8 vs H_add 61.4 (ratio 0.909; O2 55.2 vs 61.5 = 0.898; native 55.4 vs 62.5 = 0.886); mul 33.6 vs 41.6; div 99.6 vs 419.1, so INTREP_DEFAULT=True selects the integer type as default scalar arithmetic. "
        "S01 and S03 are met for the compiled packed default library: 0 branches and static worst-case bounds in WORST_CASE.md (assumptions A1-A8) cover every packed primitive. S13 stays partial because the Vulkan shader runs only on software llvmpipe/lavapipe, not a hardware GPU; W13 stays partial because guardrail 3 rejects the compiled early-exit instruction increase (off 0 branches, on 1 branch); S10 stays partial on named open Gauss-Legendre hypotheses and guarded transcendental endpoints. Jet/interval operations remain Python reference code outside compile_backend.",
    ]
    with open(os.path.join(ROOT, "FINAL_REPORT.md"), "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    print("Wrote FINAL_REPORT.md with", len(res), "criteria")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
