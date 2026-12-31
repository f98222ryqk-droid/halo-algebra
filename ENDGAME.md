# Endgame table

Every partial criterion after the log and exp DD-internal fix. Group (a) is
blocked by a missing measurement or proof that can still be made in software.
Group (b) is blocked by hardware or by something outside this repository
(mathematical impossibility or a fixed number-format limit).

| ID | Criterion | One fact that blocks it | Group | Smallest experiment that can settle it (group a only) | Cost |
|---|---|---|---|---|---:|
| W01 | Non-existence in elementary functions | `exp(-x^2)` has no elementary antiderivative by Liouville; it must stay an explicit primitive. | b: mathematical limit | - | - |
| W07 | Unified discrete and continuous math | Exact `floor`/`mod` are discontinuous step functions and cannot be a finite polynomial/rational rule; the scalar layer uses masks/blends. | b: mathematical limit | - | - |
| W08 | Canonical simplicity | Normalizer plus bounded e-graph is not a global canonical-form decision procedure (Richardson); global canonical form is impossible in general. | b: mathematical limit | - | - |
| W09 | Zero catastrophic cancellation | Fixed 106-bit mantissa loses terms below its precision, e.g. `(1e40 + 1) - 1e40 == 0`; arbitrary dynamic range needs a wider/new representation. | b: fixed representation limit outside this repo's claim | - | - |
| W12 | Well-conditioned evaluation | Input-conditioning amplification is inherent; expanded `(x-1)^8` is ill-conditioned even with exact arithmetic. Factored form already removes arithmetic error. | b: mathematical limit | - | - |
| S08 | Exact analytical derivatives and integrals | General symbolic antiderivatives over R are impossible (Liouville); non-elementary definite integrals stay fixed quadrature. | b: mathematical limit | - | - |
| W13 | Adaptive early-exit / trivial shortcuts | Compiled opt-in early exit works on 100/100 C cases vs 90-digit Decimal (worst 1.228e-12 at tol 1e-12, <=4*tol), but branches/instructions rise from off `(1122,0)/(1118,0)/(1132,0)` to on `(1209,1)/(1202,1)/(1217,1)`. Guardrail 3 rejects the instruction increase, so the default path keeps 0 branches and W13 stays partial at the weaker scope. | a: software experiment | Find an early-exit codegen that lowers instructions below the current default; otherwise accept the weaker scope. | 60 min |
| S10 | Provable formal bounds | **Permanent limit:** interval, mean-value, rounding-bridge, five Riemann-integral lemmas (`coq/integral_lemmas.v`) and a small coefficient-list polynomial layer (`coq/poly_layer.v`) are proved with no Axiom/Admitted. `gauss_legendre_error_bound` stays proved modulo the named hypotheses; Coq stdlib lacks Legendre polynomial theory, real-root/Rolle machinery and Hermite remainder. Transcendental interval endpoints still use guarded approximation. | a: permanent limit (do not restart) | Do not start again this season; see "S10 permanent limit" below. | - |
| S13 | 1-to-1 SIMD/SIMT vectorization | All lane measurements use software Vulkan (lavapipe); no hardware GPU warp/wave lockstep timing exists. | b: hardware | - | - |

Summary: **1 actionable partial in group (a)** (W13), **1 permanent-limit
partial** (S10), and **7 partials in group (b)** (W01, W07, W08, W09, W12,
S08, S13). Total partials: 9.

Closed and still met: S01, S03, W04, W15, S07. W15 keeps its measured
compiler-output ceilings (144 stack bytes/call, 15 live GP registers, 52 spill
ops, 17 store-forward pairs over 16 probes at -O2/-O3), enforced in
`tests/criteria_weak.py::w15`. S07 keeps exact polynomial/rational and symbolic
trig conservation checks.

Latest piece changes:
- W13: compiled packed C opt-in early exit added in `halo/backend.py`; 100/100
  C cases skipped the expensive subtree, worst absolute error 1.228e-12 at
  tol 1e-12 (<=4*tol) against 90-digit Decimal; off/on counts
  `(1122,0)/(1118,0)/(1132,0)` -> `(1209,1)/(1202,1)/(1217,1)`. Guardrail 3
  rejects the instruction increase, so the default path stays at 0 branches
  and W13 returns to partial with that reason.
- S10: `coq/integral_lemmas.v` proves the five Riemann-integral facts
  `integral_add`, `integral_ext`, `integral_const_mul`, `integral_mono`,
  `integral_abs` with no Axiom/Admitted. First open item is
  `node_product_integral_identity`; it is blocked by the missing concrete
  Legendre polynomial/root/orthogonality theory (no polynomial or Legendre
  library in Coq stdlib). `coq/rounding_bridge.v` proves the directed-rounding bridge
  (`nextafter_up_to_flocq_binary64`, `nextafter_down_to_flocq_binary64`,
  zero/subnormal generic cases; no case open). `coq/gauss_legendre.v` proves
  the exactness chain and error-bound implication conditional on named open
  hypotheses. `halo/rounding.py` + `halo/interval.py` compute arithmetic
  endpoints as exact-rational directed rounds and record the direction/case;
  transcendental endpoints remain guarded approximation.

S10 permanent limit

The error bound is proved modulo the named hypotheses. Those hypotheses are
standard numerical analysis that Coq lacks. The numeric certificates in the
suite check them on the tested rules. S10 stays partial permanently; the next
session does not start it again.

Exact open hypotheses and what proving each requires:
- `node_product_integral_identity`: explicit Legendre polynomial, its real
  simple roots as nodes, orthogonality, and polynomial integration; requires a
  polynomial library plus real-root/Rolle theory.
- `legendre_orthogonality`: Rodrigues formula, polynomial derivative, and
  integration by parts; requires iterated polynomial derivatives and the
  monomial integral linked to `RiemannInt`.
- `legendre_roots_are_nodes`: simple real roots in the interval and matching
  the computed coefficients within the recorded bound; requires intermediate
  value theorem, Rolle, root separation, and formalized float comparison.
- `legendre_division`: polynomial long division with degree and nonzero leading
  coefficient of `P_n`; requires coefficient-list division and degree proofs.
- `lagrange_exactness_lt_n`: distinct nodes, Lagrange basis interpolation, and
  integral linearity; requires polynomial interpolation algebra.
- `hermite_remainder`: `C^{2n}` Hermite interpolation remainder with derivative
  bound; requires iterated derivatives and repeated-role (generalized Rolle)
  theory.

Polynomial layer state: `coq/poly_layer.v` proves evaluation, polynomial add,
scale, product, product length/degree bound, monomial primitive derivative,
and the closed-form monomial integral. It does not yet link the integral form
to `RiemannInt` or prove Legendre orthogonality/roots. `coqc` exits 0 with no
Axiom and no Admitted.

First actionable group (a) experiment: **W13 instruction-lowering early exit**.
W13 needs an early-exit codegen that lowers instruction count before guardrail
3 can accept it as default. S10 is closed as a permanent limit.
