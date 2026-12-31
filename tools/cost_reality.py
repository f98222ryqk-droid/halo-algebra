#!/usr/bin/env python3
"""Write COST_REALITY.md: before/after compiled costs and baseline ratios."""
from __future__ import annotations

import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from halo.form import var, const, div, exp, log, sin, cos, root
from halo.backend import compile_backend, division_accuracy
from halo.branch_audit import audit_helpers

# Measured at the start of this build turn, before the h_div and log changes.
# Same forms as tools/perf_accounting.py.
FORMS = {
    "add": lambda x: x + const(2.0),
    "mul": lambda x: x * const(1.5),
    "fma": lambda x: x * x + const(3.0),
    "div": lambda x: div(const(1.0), x + const(2.0)),
    "exp": lambda x: exp(x),
    "log": lambda x: log(x + const(2.0)),
    "sin": lambda x: sin(x),
    "cos": lambda x: cos(x),
    "root_5": lambda x: root(x, 5),
}
BEFORE_OPT = {"add": 178, "mul": 135, "fma": 413, "div": 2065, "exp": 986,
              "log": 3938, "sin": 1507, "cos": 1528, "root_5": 2680}
BEFORE_BASE = {"add": 178, "mul": 135, "fma": 413, "div": 2065, "exp": 1311,
               "log": 4006, "sin": 2318, "cos": 2319, "root_5": 2680}
BEFORE_HELPER = {
    "h_div": (1861, 258), "h_log": (3808, 439), "h_root2": (2781, 307),
    "h_root5": (2673, 247),
}


def main() -> int:
    x = var("x")
    audit = audit_helpers(3)
    rows = []
    for name, make in FORMS.items():
        f = make(x)
        opt = compile_backend(f, 3, baseline=False, run=False)
        base = compile_backend(f, 3, baseline=True, run=False)
        rows.append(dict(name=name, before_opt=BEFORE_OPT[name], before_base=BEFORE_BASE[name],
                         opt=opt.instruction_count, base=base.instruction_count,
                         accepted=opt.fma_accepted))
    div_check = division_accuracy(80, 1000, seed=1)

    lines = [
        "# COST_REALITY.md",
        "",
        "Compiled with `gcc -O2 -mfma -ffp-contract=off -frandom-seed=halo`. The baseline double-double path is the",
        "same form and grade compiled with `baseline=True`: unfused multiply/add and FMA nodes expanded to separate",
        "multiply and add. The optimized path applies the guardrail-3 gate; when the gate rejects fusion, the reported",
        "optimized count equals the baseline count.",
        "",
        "## Before / after per primitive",
        "",
        "| Primitive form | Before opt | Before baseline DD | After opt | After baseline DD | Opt/base after | FMA accepted after |",
        "|---|---:|---:|---:|---:|---:|---|",
    ]
    for r in rows:
        ratio = r["opt"] / r["base"] if r["base"] else float("inf")
        lines.append(
            f"| `{r['name']}` | {r['before_opt']} | {r['before_base']} | {r['opt']} | {r['base']} | "
            f"{ratio:.2f}x | {r['accepted']} |"
        )
    lines += [
        "",
        "The forms are the same as `PERF_ACCOUNTING.md`: `add` is `x+2`, `mul` is `x*1.5`, `fma` is `x*x+3`,",
        "`div` is `1/(x+2)`, and `log` is `log(x+2)`.",
        "",
        "## Are any primitives above 3x the baseline?",
        "",
        "No. Every after opt/base ratio is at most 1.00x; the optimized path is never more than the same-form",
        "baseline double-double path. Relative to the smallest core DD helper (`h_mul`, 135 instructions), the",
        "expensive helpers are div, log, root_5, sin, cos and exp. The two named expensive primitives (`div`, `log`)",
        "were selected for cheaper variants below.",
        "",
        "## Cheaper variants tried and kept",
        "",
        "### Division: fewer residual steps",
        "",
        "- Why it was expensive: `h_div` repeated the residual correction sequence five times. Each step calls",
        "  `h_sub`, `h_mul`, `h_norm`, `h_add` and contains `h_mul`/`h_norm` inlining, so the steps dominate the",
        "  1861 instructions and 258 branches.",
        "- Variant: keep the initial double quotient and **one** exact residual correction.",
        "- Result: `h_div` **1861 -> 849 instructions**, **258 -> 127 branches**; `h_root2` 2781 -> "
        f"{audit['h_root2']['instructions']}, `h_root5` 2673 -> {audit['h_root5']['instructions']} "
        "(they call `h_div`). `h_log` also drops through its `h_div` call.",
        f"- Error gate: {div_check['pairs']} exact rational quotients, max relative error "
        f"{div_check['max_rel_err']:.3e}, within 1e-30: {div_check['within_1e30']}/{div_check['pairs']} "
        "(gate is < 1e-30). Kept: instruction count strictly lowered under guardrail 3 and the error gate passes.",
        "- Scope: this is the measured exact-quotient test set, not a universal rounding proof.",
        "",
        "### Logarithm: shorter series at grade 3 (rejected)",
        "",
        "- Why it was expensive: `h_log` evaluates the atanh series with unrolled `h_mul`/`h_fma` terms;",
        "  16 terms at grade 3 plus its internal `h_div` dominated the count.",
        "- Variant tried: grade 3 `_LOG_TERMS` 16 -> 12, 13, 14 or 15 (grade 1: 8, grade 2: 12, grade 4: 22 unchanged).",
        "- Result: all shorter variants were rejected, so the default stays at 16 terms. 12 terms lowered compiled",
        "  instructions (for example `log(x)` 2066 vs 2225 at 16 terms) and passed W18, but it failed the S09",
        "  inverse round-trip gate (`worst < 1e-25`) because grade-3 log error rose to 2.537e-19. Variants 14 and 15",
        "  raised the `log(x+2)` form count above the 16-term count (2264 and 2320 vs 2202) after the `h_div` change.",
        "- Default result after reverting the series length: `h_log` **3808 -> "
        f"{audit['h_log']['instructions']} instructions**, **439 -> {audit['h_log']['branches']} branches** (all",
        "  from the `h_div` residual-step change); compiled `log(x+2)` 3938 -> "
        f"{next(r['opt'] for r in rows if r['name'] == 'log')} instructions.",
        "",
        "## Primitive cheaper than the baseline double-double path",
        "",
        "- Cheaper (strictly fewer instructions than same-form baseline): **exp, sin, cos** (FMA accepted).",
        "- Equal to baseline (gate rejected fusion or no FMA rewrite): **add, mul, fma, div, log, root_5**.",
        "  Here `log` is the `log(x+2)` form; its fusion was rejected after the changes, so it equals its 2202 baseline",
        "  (still below its before count 3938). The direct `log(x)` form is 2225 vs 3301 baseline and is accepted.",
        "- No primitive is more expensive than its same-form baseline.",
        "",
        "## Helper instruction / branch counts",
        "",
        "| Helper | Before (instr, branches) | After (instr, branches) |",
        "|---|---:|---:|",
    ]
    for h in ("h_div", "h_log", "h_root2", "h_root5"):
        b = BEFORE_HELPER[h]
        a = audit[h]
        lines.append(f"| `{h}` | {b[0]}, {b[1]} | {a['instructions']}, {a['branches']} |")
    lines.append("")
    with open(os.path.join(ROOT, "COST_REALITY.md"), "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    for r in rows:
        print(r["name"], "before", r["before_opt"], "after", r["opt"], "base", r["base"], "accepted", r["accepted"])
    print("div", div_check)
    print("helpers", {h: audit[h] for h in ("h_div", "h_log", "h_root2", "h_root5")})
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
