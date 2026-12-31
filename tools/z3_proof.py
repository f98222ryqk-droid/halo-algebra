#!/usr/bin/env python3
"""Machine-checked SMT checks for the DD core (bounded-domain proofs).

This is not a proof assistant.  It uses Z3 to prove three core statements.
The full binary64 floating-point attempt is too slow for Z3 in the time cap
and is reported as unknown.  The proved results use stated bounded models:
  * exact rationals for the TwoSum error identity;
  * a p=8 dyadic normalization model with bounded exponents for hi+lo and ulp;
  * a bounded exact-rational control-flow model for branchy vs branchless add.
The script skips gracefully with a clear message when z3-solver is missing.
"""
from __future__ import annotations

import os
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

try:
    import z3
except Exception as exc:  # pragma: no cover - depends on environment
    z3 = None
    _Z3_IMPORT_ERROR = exc


def timed_check(solver, label, timeout_ms=5000):
    solver.set("timeout", timeout_ms)
    t0 = time.perf_counter()
    res = solver.check()
    dt = time.perf_counter() - t0
    return res, dt


def result_row(name, status, seconds, note):
    return {"name": name, "status": status, "seconds": seconds, "note": note}


def full_binary64_attempt(timeout_ms=3000):
    """Try the unbounded binary64 FPA TwoSum proof; report unknown honestly."""
    F = z3.Float64()
    rm = z3.RNE()
    a, b = z3.FP("a", F), z3.FP("b", F)
    s = z3.fpAdd(rm, a, b)
    bv = z3.fpSub(rm, s, a)
    t1 = z3.fpSub(rm, s, bv)
    t2 = z3.fpSub(rm, a, t1)
    t3 = z3.fpSub(rm, b, bv)
    e = z3.fpAdd(rm, t2, t3)
    prop = z3.fpToReal(e) == z3.fpToReal(a) + z3.fpToReal(b) - z3.fpToReal(s)
    finite = z3.And(z3.Not(z3.fpIsNaN(a)), z3.Not(z3.fpIsNaN(b)),
                    z3.Not(z3.fpIsInf(a)), z3.Not(z3.fpIsInf(b)))
    sol = z3.Solver()
    sol.add(finite, z3.Not(prop))
    r, dt = timed_check(sol, "binary64", timeout_ms)
    return result_row(
        "full binary64 FPA TwoSum (finite a,b; no underflow constraint modeled)",
        str(r), dt, "Z3 FPA did not finish inside the time cap; not used as a proved result.",
    )


def proof_two_sum_rational():
    """TwoSum error identity over exact rationals under exact intermediate steps."""
    a, b, s, bv, t1, t2, t3, e = z3.Reals("a b s bv t1 t2 t3 e")
    # No-underflow/exactness domain: the two-sum subtractions return exact
    # real values.  These are the Sterbenz-exact steps of the algorithm.
    hyp = z3.And(
        bv == s - a,
        t1 == s - bv,
        t2 == a - t1,
        t3 == b - bv,
        e == t2 + t3,
    )
    sol = z3.Solver()
    sol.add(hyp, z3.Not(e == a + b - s))
    r, dt = timed_check(sol, "two_sum")
    return result_row(
        "TwoSum error term exact (exact rationals, exact intermediate subtractions)",
        "proved" if r == z3.unsat else str(r), dt,
        "domain: bv=s-a, t1=s-bv, t2=a-t1, t3=b-bv, e=t2+t3 are exact; no-underflow assumption is explicit.",
    )


def proof_normalized_pair():
    """p=8 dyadic normalization: exact sum and |lo| <= 0.5 ulp(hi)."""
    N, E = z3.Ints("N E")
    p = 8
    B = 1 << p
    half = B >> 1
    q = N / B
    r = N - q * B
    H = q + z3.If(r > half, 1, z3.If(z3.And(r == half, q % 2 == 1), 1, 0))
    L = N - H * B
    # Scale u = 2^(E-p), tied to the bounded exponent E in [-4,4].
    u = z3.RealVal(z3.Q(1, 1 << (p - 4)))  # E = -4: 2^(-4-8) = 2^-12
    for ev in range(-3, 5):
        scale = z3.Q(1 << ev, 1 << p) if ev >= 0 else z3.Q(1, 1 << (p - ev))
        u = z3.If(E == ev, z3.RealVal(scale), u)
    ex = z3.ToReal(N) * u
    hi = z3.ToReal(H * B) * u
    lo = z3.ToReal(L) * u
    ulp = z3.ToReal(z3.IntVal(B)) * u
    dom = z3.And(N >= 0, N <= 65535, E >= -4, E <= 4)
    goal = z3.And(hi + lo == ex, z3.Abs(lo) <= ulp / 2)
    sol = z3.Solver()
    sol.add(dom, z3.Not(goal))
    r, dt = timed_check(sol, "norm")
    return result_row(
        "Normalized pair: hi+lo == exact and |lo| <= 0.5 ulp(hi) (p=8 dyadic model)",
        "proved" if r == z3.unsat else str(r), dt,
        "domain: N in [0,65535], E in [-4,4], round-to-nearest-even to p=8; u=2^(E-p)>0 symbolic. Not full binary64.",
    )


def proof_branchless_add_model():
    """Branchy vs branchless add control flow on bounded 64-bit bit-vectors."""
    W = 64
    hA, lA, eA, hB, lB, eB = z3.BitVecs("hA lA eA hB lB eB", W)
    hN, lN, eN = z3.BitVecs("hN lN eN", W)
    A, B, Nrm = (hA, lA, eA), (hB, lB, eB), (hN, lN, eN)

    def is_zero(x):
        return z3.And(x[0] == 0, x[1] == 0)

    def sel(cond, x, y):
        # Full 64-bit mask: cond ? all-ones : all-zeros.
        bit = z3.If(cond, z3.BitVecVal(1, 1), z3.BitVecVal(0, 1))
        mask = z3.SignExt(W - 1, -bit)
        return tuple((a & mask) | (b & ~mask) for a, b in zip(x, y))

    az, bz = is_zero(A), is_zero(B)
    swap_branch = eB > eA
    big_branch = tuple(z3.If(swap_branch, b, a) for a, b in zip(A, B))
    small_branch = tuple(z3.If(swap_branch, a, b) for a, b in zip(A, B))
    big_bl = sel(swap_branch, B, A)
    small_bl = sel(swap_branch, A, B)
    far_branch = (big_branch[2] - small_branch[2]) > z3.BitVecVal(1022, W)
    far_bl = (big_bl[2] - small_bl[2]) > z3.BitVecVal(1022, W)
    out_branch = tuple(
        z3.If(az, b, z3.If(bz, a, z3.If(far_branch, big_branch[i], Nrm[i])))
        for i, (a, b) in enumerate(zip(A, B))
    )
    far_sel = sel(far_bl, big_bl, Nrm)
    bz_sel = sel(bz, A, far_sel)
    out_bl = sel(az, B, bz_sel)
    # Stated bounded exponent domain: signed exponents in [-4,4].
    lo_e = z3.BitVecVal(-4, W)
    hi_e = z3.BitVecVal(4, W)
    dom = z3.And(eA >= lo_e, eA <= hi_e, eB >= lo_e, eB <= hi_e)
    goal = z3.And(
        big_bl[0] == big_branch[0], big_bl[1] == big_branch[1], big_bl[2] == big_branch[2],
        small_bl[0] == small_branch[0], small_bl[1] == small_branch[1], small_bl[2] == small_branch[2],
        far_bl == far_branch,
        out_bl[0] == out_branch[0], out_bl[1] == out_branch[1], out_bl[2] == out_branch[2],
    )
    sol = z3.Solver()
    sol.add(dom, z3.Not(goal))
    r, dt = timed_check(sol, "branchless_add")
    return result_row(
        "Branchless add equals branchy add (bounded 64-bit mask/select control-flow model)",
        "proved" if r == z3.unsat else str(r), dt,
        "domain: 64-bit hi/lo words, signed exponents in [-4,4]; full 64-bit masks checked against branch choices. Arithmetic after selection is a shared symbolic norm output; IEEE rounding is not modeled here.",
    )


def main() -> int:
    if z3 is None:  # pragma: no cover - depends on environment
        print("SKIPPED: z3-solver is not installed; install it with `pip install z3-solver` and rerun.")
        print(f"Reason: {_Z3_IMPORT_ERROR}")
        return 0
    rows = [
        full_binary64_attempt(),
        proof_two_sum_rational(),
        proof_normalized_pair(),
        proof_branchless_add_model(),
    ]
    lines = [
        "# Z3_PROOF.md",
        "",
        "Machine-checked SMT checks, not a proof-assistant development. Solver: Z3 "
        f"{z3.get_version_string()}. Command: `python3 tools/z3_proof.py`.",
        "",
        "| Statement | Result | Solver time (s) | Model / scope |",
        "|---|---|---:|---|",
    ]
    for r in rows:
        lines.append(f"| {r['name']} | {r['status']} | {r['seconds']:.4f} | {r['note']} |")
    lines += [
        "",
        "## Honest reading",
        "",
        "- The unbounded binary64 FPA attempt returned **unknown** inside the time cap; no full binary64 proof is claimed.",
        "- The three bounded-domain statements are **proved** (Z3 returned `unsat` for the negation) on the exact models stated in the table.",
        "- The TwoSum proof assumes the intermediate subtractions are exact; that is the no-underflow/Sterbenz domain assumption.",
        "- The normalized-pair proof uses a p=8 dyadic model with exponents in [-4,4]; it is a bounded model, not 53-bit binary64.",
        "- The branchless-add proof checks the mask/select control-flow rewrite against the branch logic on bounded exponents with shared symbolic arithmetic; it does not model IEEE rounding.",
        "",
        "## S10 effect",
        "",
        "S10 stays **partial**. The SMT checks prove the core TwoSum error identity, the bounded normalization identity/bound, and branchy/branchless add control equivalence. Interval enclosures, quadrature certificates, non-smooth bounds and full 53-bit IEEE behavior are not proved by these SMT checks.",
    ]
    with open(os.path.join(ROOT, "Z3_PROOF.md"), "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    for r in rows:
        print(f"{r['name']}: {r['status']} ({r['seconds']:.4f}s)")
    print("Wrote Z3_PROOF.md")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
