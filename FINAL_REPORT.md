# FINAL_REPORT.md

## Plain explanation

Halo Algebra is a mathematical expression system for real-time graphics, physics and game simulation. It stores each number as a pair of double-precision parts plus an integer exponent. That gives about 106 bits of mantissa and keeps very large and very small magnitudes finite. It also stores formulas as shared, immutable graphs instead of as long runs of floating-point operations.

The main idea is to keep a formula in a form that is easier to compute and easier to understand. A form can hold ordinary arithmetic, fixed-schedule elementary functions (exp, log, sin, cos, roots), and explicit integral or iteration nodes. A normalizer simplifies some repeated work, balances sums, and a bounded e-graph can apply a small set of algebraic rewrites. Every rewrite must pass a cost guardrail before it is kept.

There are two ways to evaluate a form. The Python reference evaluator is readable and is used to compare against 90-digit Decimal references. The compiled backend turns a fixed-grade form into flat C: straight-line arithmetic with fixed-degree polynomials, fixed Newton steps and fixed Gauss-Legendre quadrature rules. It has no opaque special-function calls, no runtime lookup table and no data-dependent loops in the generated per-point code. The packed 16-byte integer-mantissa type is now the default scalar arithmetic path by the written rule (INTREP_DEFAULT=True); compile_backend emits it for primitives and composite forms; the legacy branchy H pair helpers remain only for comparison.

The project measures itself against 18 claimed weaknesses and 16 claimed strengths. The tests check numeric errors, edge cases, compiled instruction counts, branch counts, bounded SMT proofs, a real 10,000,000-case gate and the grade-1 halo accuracy/cost gate. The suite reports 25 met, 9 partial and 0 not_met. The met results still have scope: for example, some bounds are computed certificates, some SMT proofs use bounded models, S16 claims only f32-class accuracy, and CPU timings are not hardware GPU timings.

This session also ran a real compute-kernel benchmark on software Vulkan (lavapipe, not a hardware GPU) over 1,000,000 lanes, a real AVX2 8-lane CPU divergence benchmark, eight bounded binary64 fpa2bv queries with a 600 s budget, and a 100,000,000-case exact-dyadic test. The queries timed out as unknown; the 1e8 test had 0 mismatches but is tested, not proved. S03 and S01 moved from partial to met: the default compiled library has 0 branch instructions for every packed primitive and composite probe at -O2 and -O3 with an empty remaining-branch list, and WORST_CASE.md records a static worst-case cycle bound with assumptions A1-A8 covering every packed primitive in the default path. W15, W13 and S07 moved from partial to met: W15 measured compiler-output register/spill ceilings are enforced in the suite, W13 moved back to partial after the compiled opt-in early exit was added (passes 100/100 C cases vs 90-digit Decimal, worst 1.228e-12 at tol 1e-12; off 0 branches vs on 1 branch; guardrail 3 rejects the instruction increase, so the default path keeps 0 branches), and S07 has exact polynomial/rational and symbolic trig conservation checks. S13 stays partial (software Vulkan only, no hardware GPU warp timing). S10 stays partial on named open Gauss-Legendre hypotheses and guarded transcendental endpoints; its directed rounding bridge is proved all cases.

What this system is not yet: a frontier-grade, cheaper replacement with a full formal proof. It has real working code, real cost reductions and real measured checks. The biggest blocker is the gap between the bounded models we can prove now and a full 53-bit IEEE proof for the default double-double path. A hardware GPU warp timing has still not been measured. Many criteria are therefore correctly marked partial rather than overclaimed.

## Final counts

- **met: 25**
- **partial: 9**
- **not_met: 0**
- Suite runtime in this run: **46.793 s**
- The brief calls for a 32-criterion table; this repository has 18 weaknesses + 16 strengths = 34 checks. All 34 are listed below.

## Integer-mantissa cost table

O2/O3 instruction and branch counts from the probe; cycles per lane = min of 16 TSC trials at -O2, -O3 and -O3 -march=native, each at 0.5 (dep), 8 and 64 independent lanes; GPU lanes/s = software Vulkan (lavapipe, not a hardware GPU), 1,000,000 lanes/op, from the new 16-byte packed shader (software Vulkan, lavapipe); error = max relative error on 3,064 exact-Fraction pairs (gate <= 1e-30). Default path = packed 16-byte integer type (INTREP_DEFAULT=True; rule passes).

| Op | Instr O2 (O3) | Branches | O2 dep/8/64 | O3 dep/8/64 | native dep/8/64 | GPU lanes/s (lavapipe) | Error | Default path |
|---|---:|---:|---:|---:|---:|---:|---:|---|
| add | 238 (238) | 0 | 56.21/54.83/55.25 | 56.67/53.84/55.84 | 56.29/54.83/55.44 | 1.174e+08 | 1.23e-32 | integer type (default) |
| sub | 244 (244) | 0 | 56.14/56.09/56.23 | 56.67/53.93/56.01 | 56.29/54.83/57.29 | 9.451e+07 | 1.23e-32 | integer type (default) |
| mul | 147 (147) | 0 | 33.9/33.13/33.2 | 33.9/31.14/33.6 | 33.21/30.44/32.3 | 1.075e+08 | 0 | integer type (default) |
| div | 242 (242) | 0 | 103.4/99.37/99.6 | 103.4/99.25/99.57 | 100.2/98.86/99.64 | 5.429e+07 | 2.23e-32 | integer type (default) |

## Composite cost table (packed default vs legacy H, 64 lanes, -O3)

Cycles per lane from the same 64-lane TSC harness (minimum of 5 trials; medians are in WORST_CASE.md). Branch counts and instruction counts are from the packed audit at -O2/-O3; all are 0 branches. Sin/cos use the DD internal path; log and exp now also use DD internals and pack once (log 1287/1280 -> 906/906 instructions), so every composite is below legacy H at 64 lanes. Positive ratio means packed is slower.

| Composite | Legacy H cycles/lane | Packed I cycles/lane | Packed/legacy | Packed branches | Packed instr O2/O3 | Legacy instruction limit |
|---|---:|---:|---:|---:|---:|---:|
| exp | 2e+03 | 7e+02 | 0.357 | 0 | 717/717 | - |
| log | 4e+03 | 7e+02 | 0.153 | 0 | 906/906 | 3938 |
| sin | 2e+03 | 8e+02 | 0.401 | 0 | 873/873 | - |
| cos | 2e+03 | 8e+02 | 0.35 | 0 | 883/883 | - |
| sqrt | 8e+03 | 3e+03 | 0.373 | 0 | 835/835 | - |
| div | 6e+01 | 3e+01 | 0.537 | 0 | 227/227 | 2065 |
| falloff | 4e+03 | 2e+03 | 0.392 | 0 | 1732/1733 | - |
| root5 | 1e+04 | 3e+03 | 0.212 | 0 | 1084/1136 | 1833 |

Rule used: integer type becomes default only if all four ops have 0 branches and <296 instructions, pass the 3,064-pair accuracy gate, and add and mul are each within 10% of the same-harness branchy pair path at -O3 with 64 lanes. All conditions pass: O3 w64 add 55.8 vs H_add 61.4 (ratio 0.909, target <=0.95; O2 55.2 vs 61.5 = 0.898), mul passes; INTREP_DEFAULT=True selects the packed 16-byte integer type, and compile_backend emits it for primitives and composite forms.

## Full criterion table

| Criterion | Verdict | Maneuver / JND tag | Measured number that decides it | File that proves it |
|---|---|---|---|---|
| **W01** Non-existence in elementary functions | **partial** | M2 (root_n, Integral atoms); M1 quadrature surrogate; Liouville blocks elementary form | root5 residual 1.636e-32; integral L2 err 1.11e-14 | `tests/criteria_weak.py::w01` |
| **W02** No hidden loops or opaque special functions | **met** | M1 + M3 (flat compiled scalar path, no loops/LUT/SFU) | flat loops 0, LUT/array hits 0, SFU 0; div max rel err 5.916e-33; instr 3698 | `tests/criteria_weak.py::w02` |
| **W03** Perturbation resilience | **met** | M3 (total loop-free symbolic template) | dp err 0; tested values [0.7788007830714049, 0.7788007343963574, 0.7787521095435265, 0.7316156289466418] | `tests/criteria_weak.py::w03` |
| **W04** Coupled and nonlinear collapse | **met** | M2 (recurrence2 atom); M3 rejects nonlinear case | affine diff 0; order2 diff 0; nonlinear raises True; logistic exact16 max rel 7.059e-15; enclosure width16 1.696e-13, exact True, failure N 88, growth 1.506; oscillator exact10 True, width1000 7.191e-11; see ENCLOSURE.md | `tests/criteria_weak.py::w04` |
| **W05** No combinatorial explosion | **met** | M3 (hash-consed bounded grammar) | ops N10/N20/N40 28/58/118; growth slope 3 | `tests/criteria_weak.py::w05` |
| **W06** Automatic shared substructure | **met** | M3 (hash-consing) | unique 7 vs unfolded 13; ratio 1.857 | `tests/criteria_weak.py::w06` |
| **W07** Unified discrete and continuous math | **partial** | M2 (lattice atoms); M3 | checks 3523; mismatches 0 | `tests/criteria_weak.py::w07` |
| **W08** Canonical simplicity | **partial** | M3 (bounded normalizer + bounded e-graph) | rewrites 6/6; e-graph trig ops 5 | `tests/criteria_weak.py::w08` |
| **W09** Zero catastrophic cancellation | **partial** | M1/M4 (bounded precision); none can remove input conditioning | double rel err 1; Halo rel err 2.068e-16; beyond-capacity lost True | `tests/criteria_weak.py::w09` |
| **W10** Zero intermediate overflow/underflow | **met** | M1 (normalized mantissa + integer exponent) | huge log2 5.85e+05; tiny log2 -9966; float overflow True | `tests/criteria_weak.py::w10` |
| **W11** Zero singularities / division-by-zero traps | **met** | M2 (regularized jets) | worst removable err 0; removable 7; rejected 4 | `tests/criteria_weak.py::w11` |
| **W12** Well-conditioned evaluation | **partial** | M4 local tile; none can remove the mathematical condition number | condition 8008; factored Halo err 9.318e-33; expanded double err 1.554e+10 | `tests/criteria_weak.py::w12` |
| **W13** Adaptive early-exit / trivial shortcuts | **partial** | M3 trivial folds; equiv_JND pruning not yet wired | trivial ops {'exp(0)': 0, 'integral with lo=hi': 0, 'sin(x*0)': 0, 'x*0+1': 0}; deterministic True; compiled early-exit skipped 100/100; worst abs err 1.228e-12 at tol 1e-12; off [[1122, 0], [1118, 0], [1132, 0]] on [[1209, 1], [1202, 1], [1217, 1]] | `tests/criteria_weak.py::w13` |
| **W14** Zero expensive transcendentals | **met** | M1 + M2 (fixed FMA primitives) | SFU calls 0; banned source hits 0; weighted ops {'exp': 19, 'sin': 23, 'cos': 23, 'log': 33, 'root_5': 56, 'integral': 120} | `tests/criteria_weak.py::w14` |
| **W15** Low register pressure | **met** | M4 local form; static register estimate only | max tree registers 4; measured bounds {'max_stack_bytes': 144, 'max_live_regs': 15, 'max_spill_ops': 52, 'max_store_forward_pairs': 17} over 16 probes | `tests/criteria_weak.py::w15` |
| **W16** Shallow critical paths | **met** | M3 (balanced DAG) | sum depth 3, ops 7; product depth 4, ops 14 | `tests/criteria_weak.py::w16` |
| **W17** Human-readable / auditable structure | **met** | M3 (named readable forms) | lines 2; lets 1; max line length 35 | `tests/criteria_weak.py::w17` |
| **W18** Progressive / anytime refinement | **met** | M1 + M4 graded certificates; equiv_JND acceptance; quadrature certified for C^2n test integrands | cert fail 0/20 worst 0.9987; quad fail 0/28 worst 0.7307; f32 strict 19/20; JND 20/20 | `tests/criteria_weak.py::w18` |
| **S01** O(1) constant-time evaluation | **met** | M1 + M3 (compiled fixed instruction schedule) | instr 2237; branches 0; max diff 0; I instr 238/244/147/242 branches 0; O3 bounds (cycles/lane) i_add 249, i_sub 280, i_mul 102, i_div 308, h_exp 1962, h_log 3033, h_sin 2327, h_cos 2333; assumptions A1-A8 in WORST_CASE.md; O3 64-lane I_add 58.6 vs H_add 65.9; I_mul 33.6 vs H_mul 41.7; I_div 103.5 vs H_div 746.4; exp 750.4 vs 5308.2; log 713.5 vs 6045.9; sin 802.9 vs 2829.9; cos 788.0 vs 2460.3; root5 3586.4 vs 16254.6 (medians); GPU software new 16-byte packed shader: add 1.174e8, sub 9.451e7, mul 1.075e8, div 5.429e7 lanes/s (lavapipe software) | `tests/criteria_strength.py::s01` |
| **S02** Zero memory bandwidth / cache footprint | **met** | M1 + M4 (constants in code, no LUT) | unique nodes 8; LUT bytes 0; table bytes 4194304 | `tests/criteria_strength.py::s02` |
| **S03** Deterministic execution time | **met** | M1/M4 fixed schedule; branchless lockstep not yet verified | deterministic True; compiled branches 0 in 2654 instr; packed default branches 0 (branch list empty); I instr 238/244/147/242 branches 0; O3 64-lane I_add 58.6 vs H_add 65.9; I_mul 33.6 vs H_mul 41.7; I_div 103.5 vs H_div 746.4; exp 750.4 vs 5308.2; log 713.5 vs 6045.9; sin 802.9 vs 2829.9; cos 788.0 vs 2460.3; root5 3586.4 vs 16254.6 (medians); integer type (INTREP_DEFAULT=True; O3 w64 add ratio 0.909 <= 1.10 rule and <= 0.95 target); GPU software new 16-byte packed shader: add 1.174e8, sub 9.451e7, mul 1.075e8, div 5.429e7 lanes/s (lavapipe software) | `tests/criteria_strength.py::s03` |
| **S04** Embarrassing parallelism | **met** | M3 (immutable DAG, no shared state) | matches 64/64 across 8 threads | `tests/criteria_strength.py::s04` |
| **S05** Zero cumulative drift | **met** | M2 (recurrence2); M1 exact-arithmetic recurrence | n 2000; Halo err 2.048e-32 vs float iter 2.315e-16 | `tests/criteria_strength.py::s05` |
| **S06** Infinite resolution / scale invariance | **met** | M4 local tiles / zoom recentering; M1 | zoom rel err 1.964e-27; scale residuals {'1e-50': 0.0, '1.0': 0.0, '1e+50': 0.0} | `tests/criteria_strength.py::s06` |
| **S07** Exact boundaries, asymptotics, conservation | **met** | M2 root law + M1 finite constants | circle max 1.849e-32; energy max 3.125e-17; root law True; symbolic circle True; exact rational 41/41; symbolic energy True | `tests/criteria_strength.py::s07` |
| **S08** Exact analytical derivatives and integrals | **partial** | M2 (antiderivative + Integral atom); Liouville blocks general elementary form | chain deriv err 4.831e-22; integral L2 err 1.489e-14; Liouville raised True | `tests/criteria_strength.py::s08` |
| **S09** Exact algebraic invertibility | **met** | M2 (algebraic inverse laws) | cases 4; worst roundtrip err 0 | `tests/criteria_strength.py::s09` |
| **S10** Provable formal bounds | **partial** | M1 certified bounds + M4 interval boxes; quadrature computed certificates; not a proof assistant | intervals 6000/6000; Lipschitz 1200/1200; SMT: two_sum proved; normalized_pair proved; branchless_add proved; 1e8 exact test 0 bad (tested, not proved); 600s fpa2bv queries: 0 proved, 8 unknown | `tests/criteria_strength.py::s10` |
| **S11** Algebraic rewriting / e-graph compatibility | **met** | M3 bounded e-graph + guardrail-3 FMA gate | FMA opt/base 306/390; poly gate rejected True (448 instr) | `tests/criteria_strength.py::s11` |
| **S12** High instruction-level parallelism | **met** | M3 balanced DAG | ops 46; depth 6; ILP 7.667; tree regs 5 | `tests/criteria_strength.py::s12` |
| **S13** 1-to-1 SIMD/SIMT vectorization | **partial** | M1/M4 same-form lanes; branchless lockstep not yet verified | matches 64/64; compiled branches 0; packed default branches 0; I instr 238/244/147/242 branches 0; O3 64-lane I_add 58.6 vs H_add 65.9; I_mul 33.6 vs H_mul 41.7; I_div 103.5 vs H_div 746.4 (medians); GPU software new 16-byte packed shader: add 1.174e8, sub 9.451e7, mul 1.075e8, div 5.429e7 lanes/s (lavapipe software) | `tests/criteria_strength.py::s13` |
| **S14** Extreme Kolmogorov compression | **met** | M3 (hash-consed compact serialization) | JSON 539 B; zlib 194 B; table 4194304 B; roundtrip 5/5 | `tests/criteria_strength.py::s14` |
| **S15** Global parametric editability | **met** | M3 (symbolic parameter variables) | ops 8; FD vs AD max err 2.736e-11; max output change 2.046e-06 | `tests/criteria_strength.py::s15` |
| **S16** Grade-1 halo gate (f32-class accuracy) | **met** | M1 + M4 low-grade halo (one double + one f32 correction); f32-class accuracy gate | claimed f32-class: mixed max relative error <= 1e-6 on stated domain; max H1 error 3.116e-07; gate True; instr ratios {'add': 5.333333333333333, 'mul': 5.0, 'div': 6.0, 'exp': 25.5, 'sin': 28.0}; cycle ratios {'add': 11.65872156013001, 'mul': 5.45354004147329, 'div': 3.6326035596156876, 'exp': 2.4926189238981533, 'sin': 1.390652145156312} | `tests/criteria_strength.py::s16` |

## What is not true

Every partial verdict and every scope limit, in plain words:

- **W01 (Non-existence in elementary functions)**: Roots of degree 5+ and non-elementary integrals are explicit new primitives, not elementary formulas. Liouville and Abel-Ruffini block the classical forms.
- **W07 (Unified discrete and continuous math)**: Exact floor and mod are not polynomial; the system keeps lattice identities and a scalar comparison/blend path, not a polynomial expression.
- **W08 (Canonical simplicity)**: There is no globally minimal normal form. The normalizer and bounded e-graph are incomplete (Richardson).
- **W09 (Zero catastrophic cancellation)**: Precision is about 106 bits, not arbitrary. Cancellation beyond 106 bits loses the small term.
- **W12 (Well-conditioned evaluation)**: Arithmetic cancellation is reduced, but the inherent condition number of the input function remains. Automatic reconditioning is not implemented.
- **W13 (Adaptive early-exit / trivial shortcuts)**: Compiled packed C early exit exists as an opt-in experiment and passes 100/100 cases vs 90-digit Decimal (worst 1.228e-12 at tol 1e-12, <=4*tol), with off/on branch counts 0/1. Guardrail 3 rejects the instruction increase, so the default path keeps 0 branches and W13 stays partial.
- **S08 (Exact analytical derivatives and integrals)**: Symbolic antiderivatives cover only the implemented rule set; general symbolic integration is not implemented (Risch/Liouville).
- **S10 (Provable formal bounds)**: Coq 8.18 + Flocq 4.1.3 prove TwoSum, interval add/mul/monotone rules, mean-value enclosure, the directed rounding bridge (coq/rounding_bridge.v: nextafter_up/down_to_flocq_binary64, zero/subnormal generic; no case open), and the five Riemann-integral lemmas (coq/integral_lemmas.v: integral_add/ext/const_mul/mono/abs; no Axiom/Admitted). coq/gauss_legendre.v proves gauss_legendre_exactness, hermite_to_quad_algebra and gauss_legendre_error_bound conditional on remaining named hypotheses (legendre_orthogonality, legendre_roots_are_nodes, legendre_division, lagrange_exactness_lt_n, hermite_remainder, node_product_integral). A small coefficient-list polynomial layer in coq/poly_layer.v proves evaluation, add/scale/product, product length bound, monomial derivative and closed-form monomial integral (no Axiom/Admitted). S10 is now a permanent limit: node_product_integral_identity is the first open item and needs concrete Legendre polynomial/root/orthogonality theory that Coq stdlib lacks; S10 stays partial permanently. Arithmetic interval endpoints record directed_exact rounding; transcendental endpoints remain guarded_approx.
- **S13 (1-to-1 SIMD/SIMT vectorization)**: Same-form lanes match. The default compiled packed library has 0 branches and passes the rule (INTREP_DEFAULT=True); the Vulkan run uses the new 16-byte packed shader on software Vulkan (llvmpipe/lavapipe, not a hardware GPU): add 1.174e8 lanes/s vs DD 6.999e7, sub 9.451e7, mul 1.075e8 vs DD 9.606e7, div 5.429e7 vs DD 2.741e7. Lavapipe variance is large and no hardware GPU warp timing exists, so S13 stays partial.

Scope limits on met verdicts and measured artifacts:

- **W02** is met only for the compiled scalar scope, now including composite forms built from the packed primitive library. The Python oracle keeps loops and exact-rational division; integral and step nodes are not in the compiled backend; jet/interval operations remain Python reference code outside compile_backend.
- **W14** means no SFU calls, not exact evaluation. Exp/log/sin/cos are fixed polynomials; roots are fixed Newton steps; integrals are fixed quadrature.
- **W18** certificates are computed checks. Quadrature certificates cover 7 C^2n test integrands with supplied derivative bounds; root, abs, step and singular integrands are uncertified.
- **S09** covers affine, exp/log, integer powers and n-th roots. Trig inverses need a branch choice and are not implemented.
- **S11** uses a bounded e-graph and a measured FMA gate, not a complete canonicalizer. Some fusion candidates are rejected when they do not strictly lower compiled instructions.
- **S14** serializes a small scalar distance-field scene, not a complete renderer scene with mesh, materials, camera or light transport.
- **CHECKPOINT_02.md** is a real 10M-case run on this machine. It is not a proof over the whole input domain; the oracle sample is 10,000 values.
- **CYCLE_TIMING.md** measures CPU TSC ticks per call on this machine. **GPU_OR_LANES.md** reports a real compute run on **software Vulkan (lavapipe), not a hardware GPU**, and a real AVX2 8-lane CPU divergence benchmark. Hardware GPU warp timing was not measured.
- **Z3_PROOF.md** is a machine-checked SMT result for bounded models, not a proof-assistant development and not a proof of full binary64. **Z3_IEEE_PROOFS.md** records eight bounded binary64 fpa2bv queries, each with a 600 s budget, all unknown (timeout).
- **EXACT_1E8.md** records 100,000,000 random and structured double pairs checked for TwoSum and normalization against an exact dyadic reference (0 mismatches; 5,000 cases also re-checked with `fractions.Fraction`). This is **tested on 1e8 cases, not proved** and does not upgrade S10.
- **Branchless helpers**: the rebuilt opt-in h_add_bl/h_norm_bl have 0 branches but still cost more instructions than the branchy defaults (h_add_bl 274 vs 184; h_norm_bl 138 vs 112). No instruction decrease is claimed for them; half-measures also increased instructions and were rejected (see BRANCHLESS_NORM.md).
- **WORST_CASE.md**: static bounds use a conservative serial schedule and latency table (A1-A8: no cache misses, no interrupts, constant frequency, in-order serial schedule, worst-case instruction latencies, static call expansion, divider cap 25 cycles, no external libm call). Bound/measured ratios are 2.7x-4.7x because the bound serializes independent instructions and compares single-lane latency with 64-lane throughput. `divsd`/`vdivsd` has a microarchitecture-dependent latency and is capped at 25 cycles by assumption; a slower divider or any cache miss, interrupt or frequency drop breaks the numeric bound.
- **GRADE1_HALO.md** records the grade-1 halo (one double + one f32 correction) vs f32 cost and accuracy table. Gate met only for f32-class accuracy (measured max error 3.12e-7 <= 1e-6); cost ratios are measured, not claimed as a speedup.
- **Coq proof**: Coq 8.18.0 + Flocq 4.1.3; `coq/twosum.v` proves the binary64 TwoSum error identity and residual bound; `coq/interval_quad.v` proves the interval add/mul/monotone rules, rounded-interval bridge, mean-value enclosure, and quadrature coefficient/bound positivity; `coq/integral_lemmas.v` proves the five Riemann-integral lemmas; `coq/poly_layer.v` proves the small coefficient-list polynomial layer; `coq/rounding_bridge.v` proves nextafter_to_flocq all cases; all `coqc` runs exit 0 with no Admitted. S10 stays partial permanently because `gauss_legendre_error_bound` has named Legendre/Hermite hypotheses that need a polynomial plus real-root/Rolle theory absent from Coq stdlib; see the S10 permanent limit section in ENDGAME.md.

## Reproduction commands

```bash
python3 tools/run_all.py
python3 tools/checkpoint.py 10000000
python3 tools/cycle_bench.py
python3 -m pip install z3-solver   # optional, only for the SMT script
python3 tools/z3_proof.py
python3 tools/gpu_bench.py --lanes 1000000 --reps 3
python3 tools/lane_bench.py
python3 tools/exact_1e8.py 100000000
python3 tools/z3_ieee_proofs.py --name two_sum_full --timeout-ms 600000   # 8 queries, then --merge
python3 tools/branch_audit.py
python3 tools/worst_case.py
python3 tools/perf_accounting.py
python3 tools/cost_reality.py
python3 tools/final_report.py
```

`tools/z3_proof.py` prints a clear SKIPPED message and exits 0 if z3-solver is not installed. The Vulkan/lavapipe toolchain used by `tools/gpu_bench.py` is in `.gpu/root` (project-local); the GPU result is software Vulkan, not a hardware GPU.

## GPU run and CPU lane benchmark

**Label: software Vulkan (lavapipe), not a hardware GPU.** Device `llvmpipe (LLVM 20.1.2, 256 bits)`, driver `llvmpipe` / `Mesa 25.2.8-0ubuntu0.24.04.5 (LLVM 20.1.2)`, Vulkan API 1.4.318. Dispatch: **1,000,000 lanes** per op (local size 64, 15,625 workgroups), 1 warmup + 3 timed dispatches; median wall time. All 1,000,000 outputs were finite for every op. First-lane samples printed by the host match the known lane-0 inputs (add 2.5, mul 1.5, div 1.5, exp(1.5)=4.481689, sin(1.5)=0.997495).

| Op | DD branchless median (s) | DD lanes/s | f32 reference median (s) | f32 lanes/s |
|---|---:|---:|---:|---:|
| add | 0.014287 | 6.999e+07 | 0.002743 | 3.646e+08 |
| mul | 0.010410 | 9.606e+07 | 0.003020 | 3.311e+08 |
| div | 0.036484 | 2.741e+07 | 0.003800 | 2.632e+08 |
| exp | 0.125426 | 7.973e+06 | 0.004086 | 2.448e+08 |
| sin | 0.156709 | 6.381e+06 | 0.003719 | 2.689e+08 |


New 16-byte packed shader (software Vulkan, lavapipe, not a hardware GPU; 1,000,000 lanes/op, companion case):

| Op | Packed I lanes/s | Median (s) | Status |
|---|---:|---:|---|
| add | 1.174e+08 | 0.008520 | OK |
| sub | 9.451e+07 | 0.010581 | OK |
| mul | 1.075e+08 | 0.009305 | OK |
| div | 5.429e+07 | 0.018420 | OK |

These are wall-clock timings of software Vulkan on this CPU; they are not hardware GPU timings. The DD shader uses the branchless helpers (`h_add_bl`, `h_norm_bl`, `h_frexp_bl`, `h_pow2i_bl`, `h_sc_bl`, and branchless mul/div/exp/sin built on them). Raw numbers and commands are in `GPU_OR_LANES.md`.

CPU AVX2 8-lane `h_add` (AMD Ryzen 7 3800X; no AVX-512; compiled `gcc -O3 -mavx2 -mfma -ffp-contract=off`; TSC reference cycles per lane, best of 7 trials):

| 8-lane input | Branchy scalar cycles/lane | Branchless AVX2 cycles/lane |
|---|---:|---:|
| uniform | 61.23 | 45.92 |
| mixed (zeros, equal exponents, far-gap, cancellation) | 46.86 | 45.92 |

Branchless AVX2 wins the uniform case by 25.0% fewer cycles/lane; on the mixed case the branchy path is 2.0% faster because zero/far-gap lanes take early exits and the repeating lane pattern is predictable, while the branchless cost stays flat. This is a CPU measurement, not a GPU warp measurement.

## IEEE proof push and 1e8 exact test

Z3 5.5.0 `SolverFor('QF_FPBV')` (fpa2bv + bit-blast) was run with a **600 s budget per query** on bounded binary64 domains (finite normal inputs, bounded exponent field, no underflow/overflow). All eight queries timed out as **unknown**: `two_sum_full`; `norm_bound_full`; and six case splits (both positive, both negative, opposite signs; exponent gap 0..5 vs 6..10). No query was proved and none returned a counterexample. See `Z3_IEEE_PROOFS.md` for wall times and domains.

Where the solver gave up, **100,000,000** random and structured double pairs were checked in 76.786 s against an exact dyadic reference (equivalent to `fractions.Fraction` for dyadic values; 5,000 emitted cases also re-checked directly with `fractions.Fraction`, 0 mismatches): 0 TwoSum mismatches, 0 normalization exact-value mismatches, 0 half-ulp bound violations. Result label: **tested on 1e8 cases, not proved**. S10 stays partial. See `EXACT_1E8.md`.

## Verdict effect

S03, S01, W04, W15 and S07 are **met**. W13, S13 and S10 stay **partial**; S16 is **met** only for its claimed f32-class accuracy, so counts are **25 met / 9 partial / 0 not_met** (34 criteria). W04 has a validated mean-value iterate enclosure (logistic exact16; oscillator exact10, 1000-step width 7.191e-11) with failure boundary N=88 in ENCLOSURE.md. The Coq sub-goals of S10 now include TwoSum, interval/monotone/mean-value lemmas, the directed rounding bridge (zero/subnormal/normal/exact cases closed), and the Gauss-Legendre exactness/error-bound implications conditional on named open hypotheses (coqc exit 0, no Admitted); W13 has a compiled opt-in early-exit branch that passes 100 C cases but guardrail 3 rejects its instruction increase, so W13 returns to partial at the weaker scope. The packed 16-byte integer type meets the 296/0 target and accuracy gate for all four ops (add/sub 238/244, mul 147, div 242 at O2 and O3; 0 branches; max errors 1.232595e-32, 1.232595e-32, 0, 2.229140e-32; 0 bad), and the packed composite audit has 0 branches for exp/log/sin/cos/sqrt/div/root5/falloff with an empty remaining-branch list. At -O3 with 64 lanes the rule passes and the 0.95x target is met: add 55.8 vs H_add 61.4 (ratio 0.909; O2 55.2 vs 61.5 = 0.898; native 55.4 vs 62.5 = 0.886); mul 33.6 vs 41.6; div 99.6 vs 419.1, so INTREP_DEFAULT=True selects the integer type as default scalar arithmetic. S01 and S03 are met for the compiled packed default library: 0 branches and static worst-case bounds in WORST_CASE.md (assumptions A1-A8) cover every packed primitive. S13 stays partial because the Vulkan shader runs only on software llvmpipe/lavapipe, not a hardware GPU; W13 stays partial because guardrail 3 rejects the compiled early-exit instruction increase (off 0 branches, on 1 branch); S10 stays partial on named open Gauss-Legendre hypotheses and guarded transcendental endpoints. Jet/interval operations remain Python reference code outside compile_backend.
