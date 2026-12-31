#!/usr/bin/env python3
"""Z3 fpa2bv / bit-blast queries for bounded binary64 IEEE TwoSum and normalization.

Every query has a 600 s wall-time budget by default.  Results are written as
JSON under .gpu/z3_ieee/ and merged into Z3_IEEE_PROOFS.md.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

try:
    import z3
except Exception as exc:  # pragma: no cover
    z3 = None
    _IMPORT_ERROR = exc

RESULT_DIR = os.path.join(ROOT, ".gpu", "z3_ieee")


def expbits(x):
    return z3.Extract(62, 52, z3.fpToIEEEBV(x))


def signbit(x):
    return z3.Extract(63, 63, z3.fpToIEEEBV(x))


def half_ulp_real(exp_s, ks):
    val = z3.RealVal(z3.Q(1, 1 << (1076 - ks[-1])))
    for k in reversed(ks[:-1]):
        val = z3.If(exp_s == z3.BitVecVal(k, 11),
                    z3.RealVal(z3.Q(1, 1 << (1076 - k))), val)
    return val


def build_query(name):
    """Return (description, domain, property) for one named query."""
    F = z3.Float64()
    rm = z3.RNE()
    a, b = z3.FP("a", F), z3.FP("b", F)
    s = z3.fpAdd(rm, a, b)
    bv = z3.fpSub(rm, s, a)
    t1 = z3.fpSub(rm, s, bv)
    t2 = z3.fpSub(rm, a, t1)
    t3 = z3.fpSub(rm, b, bv)
    e = z3.fpAdd(rm, t2, t3)
    exact = (z3.fpToReal(e) == z3.fpToReal(a) + z3.fpToReal(b) - z3.fpToReal(s))
    ea, eb = expbits(a), expbits(b)
    sa, sb = signbit(a), signbit(b)

    if name == "two_sum_full":
        dom = z3.And(z3.UGE(ea, 1022), z3.ULE(ea, 1026),
                     z3.UGE(eb, 1022), z3.ULE(eb, 1026))
        prop = exact
        desc = "TwoSum exactness; binary64 finite normal a,b; exponent field [1022,1026] (|a|,|b| in [0.5,32)); all signs and gaps"
        return desc, dom, prop

    if name == "norm_bound_full":
        ks = list(range(1022, 1028))
        es = expbits(s)
        dom = z3.And(z3.UGE(ea, 1022), z3.ULE(ea, 1026),
                     z3.UGE(eb, 1022), z3.ULE(eb, 1026),
                     z3.UGE(es, 1022), z3.ULE(es, 1027))
        bound = z3.Abs(z3.fpToReal(e)) <= half_ulp_real(es, ks)
        prop = z3.And(exact, bound)
        desc = "TwoSum exactness AND |e| <= 0.5 ulp(s); exponents a,b in [1022,1026], s in [1022,1027]; all signs and gaps"
        return desc, dom, prop

    # Case splits: sign class of a,b and exponent gap range.
    if name.startswith("two_sum_case_"):
        # two_sum_case_{same_pos|same_neg|opp}_{gap_le5|gap_ge6}
        rest = name[len("two_sum_case_"):]
        if rest.startswith("same_pos_"):
            sign_class, gap_class = "same_pos", rest[len("same_pos_"):]
        elif rest.startswith("same_neg_"):
            sign_class, gap_class = "same_neg", rest[len("same_neg_"):]
        elif rest.startswith("opp_"):
            sign_class, gap_class = "opp", rest[len("opp_"):]
        else:
            raise ValueError(name)
        ea2, eb2 = ea, eb
        gap = z3.If(z3.UGE(ea2, eb2), ea2 - eb2, eb2 - ea2)
        if sign_class == "same_pos":
            sign_cond = z3.And(sa == 0, sb == 0)
            sign_desc = "both positive"
        elif sign_class == "same_neg":
            sign_cond = z3.And(sa == 1, sb == 1)
            sign_desc = "both negative"
        elif sign_class == "opp":
            sign_cond = (sa != sb)
            sign_desc = "opposite signs"
        else:
            raise ValueError(name)
        if gap_class == "gap_le5":
            gap_cond = z3.ULE(gap, z3.BitVecVal(5, 11))
            gap_desc = "exponent-field gap 0..5"
        elif gap_class == "gap_ge6":
            gap_cond = z3.UGE(gap, z3.BitVecVal(6, 11))
            gap_desc = "exponent-field gap 6..10"
        else:
            raise ValueError(name)
        es = expbits(s)
        ks = list(range(1022, 1034))
        dom = z3.And(z3.UGE(ea, 1022), z3.ULE(ea, 1032),
                     z3.UGE(eb, 1022), z3.ULE(eb, 1032),
                     sign_cond, gap_cond,
                     z3.UGE(es, 1022), z3.ULE(es, 1033))
        bound = z3.Abs(z3.fpToReal(e)) <= half_ulp_real(es, ks)
        prop = z3.And(exact, bound)
        desc = (f"Case split {sign_desc}, {gap_desc}: TwoSum exactness AND |e| <= 0.5 ulp(s); "
                "a,b exponent field [1022,1032] (|a|,|b| in [0.5,1024)), s field [1022,1033]")
        return desc, dom, prop

    raise ValueError(f"unknown query {name}")


QUERY_NAMES = [
    "two_sum_full",
    "norm_bound_full",
    "two_sum_case_same_pos_gap_le5",
    "two_sum_case_same_pos_gap_ge6",
    "two_sum_case_same_neg_gap_le5",
    "two_sum_case_same_neg_gap_ge6",
    "two_sum_case_opp_gap_le5",
    "two_sum_case_opp_gap_ge6",
]


def run_query(name, timeout_ms):
    if z3 is None:
        result = {"name": name, "status": "skipped", "seconds": 0.0,
                  "timeout_ms": timeout_ms, "note": f"z3 missing: {_IMPORT_ERROR}"}
    else:
        desc, dom, prop = build_query(name)
        sol = z3.SolverFor("QF_FPBV")
        sol.set("timeout", timeout_ms)
        sol.add(dom, z3.Not(prop))
        t0 = time.perf_counter()
        r = sol.check()
        dt = time.perf_counter() - t0
        if r == z3.unsat:
            status = "proved"
            reason = ""
        elif r == z3.sat:
            status = "counterexample"
            reason = ""
        else:
            status = "unknown"
            reason = sol.reason_unknown()
        result = {"name": name, "description": desc, "status": status,
                  "seconds": dt, "timeout_ms": timeout_ms,
                  "timeout_s": timeout_ms / 1000.0,
                  "reason_unknown": reason,
                  "engine": "Z3 QF_FPBV solver (fpa2bv + bit-blast)",
                  "model": "binary64 IEEE, RNE, normal inputs, bounded exponents"}
    os.makedirs(RESULT_DIR, exist_ok=True)
    path = os.path.join(RESULT_DIR, name + ".json")
    with open(path, "w", encoding="utf-8") as f:
        json.dump(result, f, indent=2)
    print(f"{name}: {result['status']} ({result['seconds']:.3f}s)")
    return 0


def merge():
    rows = []
    for name in QUERY_NAMES:
        path = os.path.join(RESULT_DIR, name + ".json")
        if os.path.exists(path):
            with open(path, encoding="utf-8") as f:
                rows.append(json.load(f))
        else:
            rows.append({"name": name, "status": "not run", "seconds": 0.0,
                         "description": "(pending)", "timeout_ms": 600000,
                         "reason_unknown": "", "engine": "Z3 QF_FPBV solver"})
    lines = [
        "# Z3_IEEE_PROOFS.md",
        "",
        "Bounded binary64 IEEE queries with `fpa2bv` / bit-blast, run with Z3 "
        f"{z3.get_version_string() if z3 is not None else 'missing'}. "
        "Engine: `SolverFor('QF_FPBV')` (Z3's floating-point-to-bitvector and bit-blast path). "
        "Every query has a 600 s wall-time budget.",
        "",
        "| Query | Result | Wall time (s) | Budget (s) | Stated domain and property |",
        "|---|---|---:|---:|---|",
    ]
    for r in rows:
        status = r.get("status", "unknown")
        secs = r.get("seconds", 0.0)
        budget = r.get("timeout_ms", 600000) / 1000.0
        desc = r.get("description", "")
        extra = ""
        if status == "unknown" and r.get("reason_unknown"):
            extra = f" (reason: {r['reason_unknown']})"
        lines.append(f"| `{r['name']}` | {status}{extra} | {secs:.3f} | {budget:.0f} | {desc} |")
    lines += [
        "",
        "## Honest reading",
        "",
        "- A `proved` row means Z3 returned `unsat` for the negation on the stated bounded domain.",
        "- An `unknown` row means the solver gave up at the stated budget (usually `timeout`); it is not a proof and not a counterexample.",
        "- A `counterexample` row would mean Z3 returned `sat`; that would refute the statement on the stated domain.",
        "- These queries use binary64 IEEE arithmetic with normal inputs in a bounded exponent range; they do not prove the default double-double path for all finite binary64 inputs unless a row is `proved` on a domain that covers it.",
        "- Empirical results on 1e8 pairs are in `EXACT_1E8.md`; tests are not proofs and do not upgrade any partial verdict.",
        "",
    ]
    with open(os.path.join(ROOT, "Z3_IEEE_PROOFS.md"), "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    with open(os.path.join(ROOT, "z3_ieee_results.json"), "w", encoding="utf-8") as f:
        json.dump(rows, f, indent=2)
    print("Wrote Z3_IEEE_PROOFS.md and z3_ieee_results.json")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--name", choices=QUERY_NAMES)
    ap.add_argument("--timeout-ms", type=int, default=600000)
    ap.add_argument("--merge", action="store_true")
    args = ap.parse_args()
    if args.name:
        return run_query(args.name, args.timeout_ms)
    if args.merge:
        if z3 is None:
            print("z3-solver is not installed", file=sys.stderr)
            return 1
        merge()
        return 0
    # Default: merge only if results exist, otherwise print usage.
    print("Use --name <query> --timeout-ms 600000, then --merge.", file=sys.stderr)
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
