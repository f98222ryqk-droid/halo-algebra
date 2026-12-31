# ROADMAP.md — next pieces for a later session

## Checkpoint protocol

- Latest completed checkpoint: `CHECKPOINT_02.md` (2026-12-31 06:57 UTC; real 10,000,000 compiled edge cases; 80.540 s total, 68.873 s edge loop, 5.955 s oracle sample; 0 NaN/Inf, 0 overflow, 10,000 oracle checks with 0 mismatches and worst relative error 0.0; 0 generated-code loops/LUTs). `CHECKPOINT_01.md` is the earlier 1M run.
- **Next checkpoint number: 03** (`CHECKPOINT_03.md`). A later session must re-read `NEW_MATH_SPEC.md` first, rerun `python3 tools/checkpoint.py 10000000`, and record the real runtime and any new edge families.
- Additive Clauses 1-3 are in force: Maneuvers M1-M4, `equiv_JND`, and the three guardrails (anti-freeze, checkpoint gate, hard FMA simplicity budget).

Baseline: Halo Algebra v0.1 (2026-12-31). Run `python3 tools/run_all.py` to
regenerate `results.json` and `RESULTS.md`. Current state and exact gaps are in
`RESULTS.md` and `LIMITS.md`. Do not weaken a check to turn a verdict green;
change the implementation or record a partial.

## P0 — make the current claims stronger without changing the design

### 1. Certified graded remainder bounds (turns W18 into met; strengthens S10)

Today grade errors are measured against Decimal, not bounded. Add a function

```
error_bound(form, env, level) -> Interval   # certified absolute error
```

and/or `eval_with_error(form, env, level) -> (Halo, Interval)`. For each
primitive:

- exp: after range reduction, bound the Taylor tail on the reduced interval
  `|r| <= ln(2)/2`; use a rigorous factor `|r|**(d+1)/(d+1)! * exp(|r|)` plus
  interval coefficient rounding.
- sin/cos: bound the alternating Taylor remainder by the first omitted term
  (Leibniz rule) for `|r| <= pi/4`; include the error of the 106-bit `pi/2`
  constant in range reduction.
- log: alternating atanh series at `|z| < 1/3`; bound tail term.
- root: Newton error bound from residual and derivative interval, or fixed
  point contraction bound.
- quadrature: Gauss-Legendre error needs a derivative bound of order 2n
  (hard); a cheaper certified option is nested interval quadrature with
  branch-and-bound at a fixed cap. Keep "measured" until this is real.

Acceptance: W18 asserts `actual_error <= bound` at every grade; no
`eps * 1.08` tolerance. Add tests that a wrong bound is caught (inject a bad
grade-1 polynomial to make the check fail).

### 2. Compiled branchless backend (W02 met candidate, W14/S01/S03/S13/W15)

Write `halo/backend.py` that emits a small C (or Rust) program for one form and
a fixed grade. Requirements:

- scalar struct `{double hi, lo; int64_t exp;}` with normalized mantissa;
- fixed-width exponent and an explicit overflow/underflow flag (raise or
  saturate; no hidden wrap);
- correctly rounded DD division without `Fraction`: DD Newton reciprocal plus a
  residual correction/renormalization step, or a proven fixed-iteration scheme.
  Add a randomized exact-quotient test like the 1..80 integer quotient test.
- unroll polynomials/Newton steps; branchless select for quadrant, abs,
  min/max, sign and zero shortcuts (or document a value-independent schedule);
- compile with FMA and count real instructions / registers (e.g. `clang -O3
  -ffast-math` is **not** acceptable for strict claims; avoid unsafe FP
  transforms or measure separately). Save generated assembly counts.
- A test harness compares the compiled points with the Python evaluator and
  measures instruction count, register spills, and latency. W02 may move from
  partial to met only when "flat arithmetic" is true in the emitted circuit.

Acceptance: outputs match Python to expected Halo rounding, no `while` in
generated per-point code, instruction count independent of input magnitude, and
no SFU instructions in the disassembly. This is where S01/S03/S13 can become
met rather than partial.

## P1 — broaden closed-form coverage

### 3. E-graph rewrite layer (W08/S11)

Current hash-consed DAG is ready to be lifted into an e-graph. Implement:

- e-class nodes keyed by signature op/param; union-find;
- rules: AC, distributivity/factoring with cost guard, power and root laws,
  exp/log inverse, trig Pythagorean and angle-sum identities (semantic validity
  on real domains), FMA contraction;
- cost extraction using `cost.py` weights (ops, depth, tree registers, ILP);
- saturation budget (node limit, iteration limit), deterministic ordering.

Acceptance: `sin(x)^2 + cos(x)^2` reduces to `1` under a trig rule;
`(x+1)*(-1)+2*(x+1)` reduces to `x+1`; cost never increases unexpectedly;
rewrites checked by random evaluation. Update W08 evidence and verdict.

### 4. Nonlinear / coupled recurrence closure (W04)

Keep nonlinear `iterate` explicit; add closed laws for:

- 2D real linear systems `v_{k+1}=A v_k`: Cayley–Hamilton closed form using
  eigenvalues when discriminant is non-negative, or a rotation-scaling form;
  handle defective/Jordan case; build matrix/vector forms or a named `flow`
  node with a closed form.
- Möbius maps `(a x + b)/(c x + d)`: matrix power conjugation;
- Riccati maps linearizable to 2D linear;
- fixed points and asymptotic regimes symbolically where possible.

Never add a hidden loop for nonlinear cases. W04 can move to met only for a
clearly stated class; general chaos has no elementary closed form.

### 5. Geometry / graphics layer

Add vector forms or a `Vec3` of forms, dot/cross/norm, SDF primitives
(circle, box, capsule, torus), and transformation composition. Check
conservation of volumes and exact boundaries. This is the bridge to an actual
renderer or physics demo.

## P2 — refinement and verification

### 6. Adaptive early exit (W13)

Use certified intervals to select the lowest grade that meets a caller tolerance
at each expression (not per-input lane if lockstep is required). Keep the grade
choice deterministic and record the work skipped. Add a test that low grade is
chosen for trivial/bounded inputs and full grade for tight tolerance.

### 7. Non-smooth Lipschitz / interval derivatives (S10)

Add one-sided derivative intervals for abs/min/max, zero-a.e. handling for
floor/mod with jump detection, and Leibniz rules for integrals with variable
bounds. Add adversarial interval tests (dependency problem, near-zero
denominators).

### 8. Scene format and renderer integration (S14)

Move the compact JSON AST to a documented scene format with validation, stable
versioning, safe parsing, and optional zlib. Add a small reference renderer
(CPU) that evaluates an SDF and writes an image; measure bytes vs a texture
table on the same scene.

### 9. Formal verification

Pick Lean 4 (or Coq) and start with the smallest load-bearing layer:

- two_sum/two_prod identities over `Float`/`BitVec` or over exact dyadic
  rationals with a rounding model;
- normalized representation invariants;
- hash-consing/structural laws (meta-level, not deep);
- the root-power law and principal-branch case split;
- jet quotient valuation theorem.

Do not claim a criterion "proved" until the proof file is in the repo. Until
then, keep "tested".

## Design decisions to preserve

- Keep `root_n` and `Integral` explicit. Do not add `erf`/`Gamma` or other
  opaque functions without a fixed-schedule implementation and a law.
- Keep grade as an explicit parameter. A form alone does not promise a fixed
  error; `(form, grade)` does.
- Keep regularized quotient semantics: `x/x=1` is an extension at removable
  points, and direct evaluation still raises. Never silently return NaN/Inf.
- Keep exact-rational-rounded division until a tested correctly rounded DD
  division replaces it.
- Keep tests scoped: a PASS on a sample is not a proof on all reals.
- Regenerate `RESULTS.md` with `python3 tools/run_all.py`; never hand-edit
  measurement tables.
