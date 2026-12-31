# CHECKPOINT_01.md

- Approximate timestamp: 2026-12-31 05:58 UTC (start of run; runtime 21.448 s)
- Command: `python3 tools/checkpoint.py 1000000`
- Case count executed: 1,000,000 edge-point evaluations on the compiled flat form, plus 100,000 combined-primitive evaluations.
- Full-suite runtime recorded by `tools/run_all.py`: see `results.json` (`runtime_seconds`).
- NaN/Inf failures: 0
- Overflow failures: 0
- Combined-primitive failures: 0
- Python oracle sample: 6000 checked, 0 mismatches, 0 domain rejections.
- Singularity probes: 11/27 rejected by Python (expected 11 at the mathematically singular points); 27/27 stayed finite in the compiled backend.

## Hidden loop / lookup-table audit

- Generated per-point C for combined form: 0 for/while/goto, 0 array/lookup/LUT hits, 0 SFU calls; compiled instruction/branch counts are measured per criterion in results.json (the AC balancer uses intern-order keys, so grouping and instruction count can differ slightly by test order).
- Python oracle: elementary+evaluate source has 0 while loops; scalar.py has 3 while loops. Those loops are in the reference oracle, not in the compiled per-point path (W02 scope).

## Verdict

**PASS**: zero NaN/Inf/overflow failures, zero oracle mismatches, zero generated-code loops or LUT hits.

## 10M+ status (honest)

This checkpoint executed 1,000,000 cases in 21.448 s total (edge loop 8.102 s); the full 10M+ adversarial gate was NOT run. Extrapolated loop-only runtime for 10M+ cases is about 81.0 s (1.4 min); a real 10M+ run plus branchless audit remains for CHECKPOINT_02.

## Files / spec

- Canonical spec: `NEW_MATH_SPEC.md` (Additive Clauses 1-3 included).
- Next checkpoint number: 02 (recorded in `ROADMAP.md`).
