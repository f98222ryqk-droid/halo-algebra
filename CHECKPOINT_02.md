# CHECKPOINT_02.md

- Approximate timestamp: 2026-12-31 06:57 UTC (start of run)
- Reproduce: `python3 tools/checkpoint.py 10000000`
- Total compiled edge cases actually executed: 10,000,000
- Wall time: 80.54 s total (edge loop 68.873 s, oracle sample 5.955 s)
- NaN / Inf failures: 0
- Overflow failures (abs exponent > 2^62): 0
- Huge/tiny magnitude checks (|x| > 1e300 or 0 < |x| < 1e-300): 1,650,891
- Oracle sample: 10000 checked, 0 mismatches, 0 domain rejections
- Worst relative error: 0.000000e+00 (absolute 0.000000e+00) at None

## Input distribution (exact executed counts)

| Family | Cases |
|---|---:|
| zeros_signed | 833,334 |
| subnormals | 833,334 |
| near_pi_multiples | 833,334 |
| exp_overflow_underflow_edges | 833,334 |
| log_near_one | 833,333 |
| log_near_zero | 833,333 |
| root_zero_and_near_zero | 833,333 |
| exact_dyadic_dd_residuals | 833,333 |
| huge_tiny_exponents | 833,333 |
| huge_tiny_log | 833,333 |
| flat_random_scaled | 833,333 |
| flat_near_singularity | 833,333 |

Families cover: zeros and signed zeros; subnormals and smallest normal doubles; near-pi/2 multiples; exp overflow/underflow edges; log near 1 and near 0; root of 0 and just above/below 0; exact dyadic values (DD residual zeros); huge/tiny exponents; flat random scaled values; near-singularity rational inputs.

## Loop / lookup-table audit

- Generated per-point C for flat form: 0 for/while/goto, 0 array/lookup/LUT hits, 0 SFU calls.
- Python oracle: elementary+evaluate source has 0 while loops; scalar.py has 3 while loops.

## Verdict

**PASS**: at least 10,000,000 real compiled cases, zero NaN/Inf/overflow, zero oracle mismatches, zero generated-code loops/LUTs.

## Spec / next gate

- Canonical spec: `NEW_MATH_SPEC.md` (Additive Clauses 1-3 included).
- Next checkpoint number: 03 (recorded in `ROADMAP.md`).
