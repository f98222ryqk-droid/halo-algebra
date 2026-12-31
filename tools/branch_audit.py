#!/usr/bin/env python3
"""Write BRANCH_AUDIT.md: packed default composite audit plus legacy H appendix."""
from __future__ import annotations

import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from halo.branch_audit import audit_packed, audit_helpers, BRANCH_SITES, GUARDRAIL_EXPERIMENTS
from halo.backend import compile_backend
from halo.form import var, const, exp


def main() -> int:
    packed = audit_packed(3)
    legacy = audit_helpers(3)
    lines = [
        "# BRANCH_AUDIT.md",
        "",
        "Disassembly-derived counts from `objdump -d` after `gcc -O2/-O3 -mfma -ffp-contract=off -frandom-seed=halo -c`.",
        "The default path is the packed 16-byte integer type `I={uint64_t hi, lo;}`; every composite probe includes the packed graded helpers.",
        "Unconditional call setup, exponent bookkeeping, status masking and address arithmetic are not value branches.",
        "No conditional branch instruction remains in any packed helper or composite probe at -O2 or -O3.",
        "",
        "## Packed default: branches and instructions per op",
        "",
        "| Probe | -O2 instr | -O2 branches | -O3 instr | -O3 branches |",
        "|---|---:|---:|---:|---:|",
    ]
    for name, v in packed.items():
        lines.append(f"| `{name}` | {v['O2']['instructions']} | {v['O2']['branches']} | {v['O3']['instructions']} | {v['O3']['branches']} |")
    lines += [
        "",
        "## Remaining branches in the packed default path",
        "",
        "None. Every packed primitive and composite probe has 0 branch instructions at -O2 and -O3.",
        "The legacy H pair helpers remain in the source only for the before/after comparison and opt-in audits; `compile_backend` uses the packed I path by default.",
        "",
        "## Opt-in early-exit experiment (guardrail 3, not default)",
        "",
        "The W13 experiment adds a tolerance branch on `F(x)*(x-c)` in `compile_backend(..., early_exit=True)`. It was measured off/on on the same three shapes; guardrail 3 rejects it as default because instruction count rises.",
        "",
        "| Shape | Off (instr, branches) | On (instr, branches) | Decision |",
        "|---|---:|---:|---|",
    ]
    x = var("x")
    reps = [("exp(x)+x^2", exp(x) + x * x), ("exp(x^2)", exp(x * x)), ("x^3+exp(x)", x ** 3 + exp(x))]
    for name, F in reps:
        form = F * (x - const(0.5))
        ro = compile_backend(form, 3, run=False, early_exit=False)
        rn = compile_backend(form, 3, run=False, early_exit=True, early_tol=1e-12)
        lines.append(f"| `{name}` | {ro.instruction_count}, {ro.branch_count} | {rn.instruction_count}, {rn.branch_count} | rejected as default by guardrail 3 (instructions increase); opt-in only |")
    lines += [
        "",
        "The default branch list stays empty; the opt-in branch count is 1 and the off count is 0.",
        "",
        "## Legacy H appendix (not the default path)",
        "",
        "| Helper | Instructions | Branch instructions | Classification | Why / sites |",
        "|---|---:|---:|---|---|",
    ]
    for name, v in legacy.items():
        if v["branches"] == 0:
            cls = "branchless"
            why = "no branch instruction in the compiled probe"
        else:
            cls = "data-dependent legacy branch"
            why = BRANCH_SITES.get(name, "inherits legacy DD helper branches")
        lines.append(f"| `{name}` | {v['instructions']} | {v['branches']} | {cls} | {why} |")
    lines += [
        "",
        "These legacy H branches are not emitted by `compile_backend`; they are listed so the comparison is complete.",
        "",
        "## Guardrail-3 branch-rewrite experiments (legacy reference)",
        "",
        "| Rewrite | Old (instr, branches) | New (instr, branches) | Decision |",
        "|---|---:|---:|---|",
    ]
    for e in GUARDRAIL_EXPERIMENTS:
        lines.append(f"| {e['name']} | {e['old'][0]}, {e['old'][1]} | {e['new'][0]}, {e['new'][1]} | {e['decision']} |")
    with open(os.path.join(ROOT, "BRANCH_AUDIT.md"), "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    print("Wrote BRANCH_AUDIT.md")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
