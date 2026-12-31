"""Disassembly-derived branch audit for compiled DD primitive helpers.

Each probe compiles one helper (with its inlined common DD helpers) using the
same flags as the production backend: gcc -O2 -mfma -ffp-contract=off
-frandom-seed=halo.  Branch instructions are counted from objdump -d.
"""
from __future__ import annotations

from functools import lru_cache
import os
import tempfile

from halo import backend as B

# Static C `if` sites in the generated helper source and their meaning.
BRANCH_SITES = {
    "h_pow2i": "one remaining jg branch for k > 1023 exponent clamp (lane exponent); low clamp is cmov",
    "h_sc": "k < -1022 / k > 1023 shift clamps (depends on lane exponent gap)",
    "h_norm": "zero-result checks, cancellation promotion, frexp normalization path (lane value)",
    "h_from_double": "x == 0 shortcut (lane value)",
    "h_to_double": "zero / exponent > 1023 / exponent < -1022 clamps (lane value)",
    "h_add": "zero shortcuts, exponent ordering big/small, gap > 1022 drop (lane exponents)",
    "h_mul": "zero-operand shortcut (lane value)",
    "h_div": "zero-denominator shortcut (lane value); residual steps are fixed/unrolled",
    "h_fma": "zero shortcuts, exponent ordering, gap > 1022 cut (lane values/exponents)",
    "h_abs": "none (copysign only)",
    "h_sel": "none (integer/bit select)",
    "h_pow2_seed": "none (rounding converted to compare/subtract)",
    "h_pow2i_bl": "none (mask/select exponent clamp)",
    "h_sc_bl": "none (mask/select scale clamps)",
    "h_frexp_bl": "none (bit extraction, clz and mask/select)",
    "h_norm_bl": "none (mask/select normalization; no if)",
    "h_add_bl": "none (mask/select add; no if)",
    "h_sub_bl": "none (calls branchless add)",
}

HELPER_WRAPPERS = {
    "h_pow2i": ("double probe(int k) { return h_pow2i(k); }", False),
    "h_sc": ("double probe(double x, int k) { return h_sc(x, k); }", False),
    "h_norm": ("H probe(H x) { return h_norm(x.hi, x.lo, x.e); }", True),
    "h_from_double": ("H probe(double x) { return h_from_double(x); }", False),
    "h_to_double": ("double probe(H x) { return h_to_double(x); }", True),
    "h_add": ("H probe(H x) { H y = {0.75, 0.0, 1}; return h_add(x, y); }", True),
    "h_mul": ("H probe(H x) { H y = {0.75, 0.0, 1}; return h_mul(x, y); }", True),
    "h_fma": ("H probe(H x) { H b = {0.8, 0.0, 1}; H c = {0.3, 0.0, 1}; return h_fma(x, b, c); }", True),
    "h_div": ("H probe(H x) { H b = {0.8, 0.0, 1}; return h_div(x, b); }", True),
    "h_abs": ("H probe(H x) { return h_abs(x); }", True),
    "h_sel": ("H probe(H a, H b) { return h_sel(1, a, b); }", True),
    "h_pow2i_bl": ("double probe(int k) { return h_pow2i_bl(k); }", "bl"),
    "h_sc_bl": ("double probe(double x, int k) { return h_sc_bl(x, k); }", "bl"),
    "h_frexp_bl": ("double probe(double x) { HFP z = h_frexp_bl(x); return z.m + (double)z.p; }", "bl"),
    "h_norm_bl": ("H probe(H x) { return h_norm_bl(x.hi, x.lo, x.e); }", "bl"),
    "h_add_bl": ("H probe(H x) { H y = {0.75, 0.0, 1}; return h_add_bl(x, y); }", "bl"),
    "h_sub_bl": ("H probe(H x) { H y = {0.75, 0.0, 1}; return h_sub_bl(x, y); }", "bl"),
    "h_exp": ("H probe(H x) { return B_EXP(x); }", True),
    "h_log": ("H probe(H x) { return B_LOG(x); }", True),
    "h_sin": ("H probe(H x) { return B_SIN(x); }", True),
    "h_cos": ("H probe(H x) { return B_COS(x); }", True),
    "h_root2": ("H probe(H x) { return B_ROOT2(x); }", True),
    "h_root5": ("H probe(H x) { return B_ROOT5(x); }", True),
}


@lru_cache(maxsize=None)
def audit_helpers(level: int = 3):
    grade = B._grade_helpers(level, {2, 5})
    results = {}
    for name, (body, need_grade) in HELPER_WRAPPERS.items():
        body = (body.replace("B_EXP", "h_exp").replace("B_LOG", "h_log")
                .replace("B_SIN", "h_sin").replace("B_COS", "h_cos")
                .replace("B_ROOT2", "h_root2").replace("B_ROOT5", "h_root5"))
        if need_grade == "bl":
            source = B.C_COMMON + B.C_BRANCHLESS + "\n" + body + "\n"
        elif need_grade:
            source = B.C_COMMON + B.C_FMA_FUSED + grade + "\n" + body + "\n"
        else:
            source = B.C_COMMON + body + "\n"
        with tempfile.TemporaryDirectory(prefix="halo_branch_") as tmp:
            instr, branches, sfu = B._compile_to_object(source, tmp)
        results[name] = dict(instructions=instr, branches=branches, sfu=sfu)
    return results


GUARDRAIL_EXPERIMENTS = [
    dict(name="h_pow2i branchless mask/select", old=(13, 1), new=(37, 0),
         decision="rejected as default: 0 branches but 37 > 13 instructions (guardrail 3); shipped opt-in as h_pow2i_bl"),
    dict(name="h_sc branchless bit-level scale", old=(14, 2), new=(26, 0),
         decision="rejected as default: 0 branches but 26 > 14 instructions; shipped opt-in as h_sc_bl"),
    dict(name="h_norm branchless normalization", old=(112, 18), new=(138, 0),
         decision="rejected as default: 0 branches but 138 > 112 instructions; best 0-branch norm; shipped opt-in as h_norm_bl"),
    dict(name="h_add branchless add", old=(184, 25), new=(274, 0),
         decision="rejected as default: 0 branches but 274 > 184 instructions; shipped opt-in as h_add_bl"),
    dict(name="h_sub branchless sub", old=(159, 25), new=(289, 0),
         decision="rejected as default: 0 branches but 289 > 159 instructions; shipped opt-in as h_sub_bl"),
    dict(name="h_norm half-measure: h_sc -> h_sc_bl", old=(112, 18), new=(145, 14),
         decision="rejected by guardrail 3: branches 18 -> 14 but instructions 112 -> 145"),
    dict(name="h_norm half-measure: frexp -> lean bit frexp", old=(112, 18), new=(174, 17),
         decision="rejected by guardrail 3: branches 18 -> 17 but instructions 112 -> 174"),
    dict(name="h_add half-measure: h_norm -> h_norm_bl only", old=(184, 25), new=(209, 6),
         decision="rejected by guardrail 3: branches 25 -> 6 but instructions 184 -> 209"),
    dict(name="h_add half-measure: h_sc_bl + h_norm_bl", old=(184, 25), new=(209, 6),
         decision="rejected by guardrail 3: branches 25 -> 6 but instructions 184 -> 209"),
    dict(name="h_pow2i ternary clamp", old=(15, 2), new=(13, 1),
         decision="accepted: 13 < 15 instructions and 1 < 2 branches; remaining jg is data-dependent"),
]


def remaining_sites():
    """Return C `if` sites found in the generated common helper templates."""
    lines = []
    for src_name, src in (("common", B.C_COMMON), ("fma", B.C_FMA_FUSED)):
        for line in src.splitlines():
            s = line.strip()
            if s.startswith("if (") or s.startswith("if("):
                lines.append(s)
    return lines

@lru_cache(maxsize=None)
def audit_packed(level: int = 3):
    """Disassembly audit of the packed 16-byte I graded library and composites at O2/O3."""
    from fractions import Fraction
    grade = B._grade_helpers_i(level, {2, 5})
    lit = lambda x: B._i_lit_frac(Fraction(x))
    probes = {
        "i_add": ("I probe(I x) { return i_add(x, x); }", True),
        "i_mul": ("I probe(I x) { I k = %s; return i_mul(x, k); }" % lit(Fraction(3, 4)), True),
        "i_div": ("I probe(I x) { I k = %s; return i_div(x, k); }" % lit(Fraction(4, 5)), True),
        "i_abs": ("I probe(I x) { return i_abs(x); }", True),
        "i_sel": ("I probe(I x) { return i_sel(1, x, i_zero()); }", True),
        "i_cmp": ("int probe(I x) { return i_cmp(x, i_zero()); }", True),
        "i_recip": ("I probe(I x) { return i_recip(x); }", True),
        "h_exp": ("I probe(I x) { return i_exp(x); }", True),
        "h_log": ("I probe(I x) { return i_log(x); }", True),
        "h_sin": ("I probe(I x) { return i_sin(x); }", True),
        "h_cos": ("I probe(I x) { return i_cos(x); }", True),
        "h_sqrt": ("I probe(I x) { return i_sqrt(x); }", True),
        "h_div": ("I probe(I x) { I k = %s; return i_div(x, k); }" % lit(Fraction(4, 5)), True),
        "h_root5": ("I probe(I x) { return i_root5(x); }", True),
        "h_falloff": ("I probe(I x) { return i_mul(i_sin(x), i_exp(i_neg(x))); }", True),
    }
    results = {}
    for name, (body, need_grade) in probes.items():
        src = "#include <stdint.h>\n#include <math.h>\n" + B.C_INTREP
        if need_grade:
            src += "\n" + grade
        src += "\n__attribute__((optimize(\"no-optimize-sibling-calls\"))) " + body + "\n"
        row = {}
        for tag, opt in (("O2", "-O2"), ("O3", "-O3")):
            with tempfile.TemporaryDirectory(prefix="halo_packed_") as tmp:
                instr, branches, sfu = B._compile_to_object(src, tmp, opt=opt)
            row[tag] = dict(instructions=instr, branches=branches, sfu=sfu)
        results[name] = row
    return results
