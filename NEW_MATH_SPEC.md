# NEW_MATH_SPEC.md — Halo Algebra v1.0 (canonical)

Status: reference specification for this repository. Date: 2026-12-31.
This is the single source of truth for the sprint. It includes the original
axioms plus additive clauses 1-3 (maneuver/allocation rules, equiv_JND, and the
three guardrails). AXIOMS.md is now a pointer to this file. The tests and
measurements are in `RESULTS.md`; the literal impossibilities are in
`LIMITS.md`. This is not a machine-checked formalization.

## 0. Purpose and honest position

Halo Algebra is a two-sorted system for real-time formulas:

- **Sort H (Halo numbers):** scaled double-double numbers with a wide integer
  exponent. They carry about 106 mantissa bits and do not overflow or underflow
  in intermediate arithmetic.
- **Sort F (Halo forms):** hash-consed expression DAGs over a small signature
  of algebraic, elementary, lattice, and explicit non-elementary constructors.
  Forms are interpreted as regularized functions/germs and are evaluated at a
  fixed grade `g in {1,2,3,4}` by fixed-schedule arithmetic.

The design does not pretend that Liouville's theorem or Abel–Ruffini is false.
It adds new named primitives (`root_n`, `integral`) with explicit laws, and it
separates core arithmetic from graded polynomial evaluation of transcendentals.
That is the strongest honest version of "closed form without the classical
dead ends" in this repository. The literal gaps are stated in `LIMITS.md`.

## 1. Design choices and reasons

| Pressure | Choice | Reason |
|---|---|---|
| Degree ≥5 roots and non-elementary integrals | First-class `root_n` and `integral` constructors with laws, not fake radicals or fake elementary antiderivatives | Abel–Ruffini and Liouville block the classical forms; new operations are allowed by the mission and must be explicit |
| No hidden loops/LUTs | Elementary primitives are fixed-degree polynomials/Newton steps over grade; quadrature has fixed node counts | Every primitive compiles to a known finite FMA/ALU schedule; no opaque library call |
| Cancellation and overflow | 106-bit double-double mantissa + normalized integer exponent | Keeps precision near 32 decimal digits and moves magnitude into an exponent that cannot overflow |
| Overflow of intermediate products | Normalize operands before multiply: mantissas stay in `[0.5,1)` | A product of normalized mantissas cannot overflow; exponent is added separately |
| Cancellation in subtract-near-equal | Double-double TwoSum/TwoProd components | Retains about 53 extra bits beyond float64 |
| Removable singularities | Regularized quotient law and Taylor-jet division | `sin(x)/x` is a germ with value 1 at 0; the quotient is defined by its analytic extension |
| Expression swell | Hash-consed DAG + bounded AC/canonical rewrites + integer powers | Shared nodes are one object; repeated factors collapse to powers; distribution is not automatic |
| Discrete and continuous | Lattice/rounding operations as first-class forms with algebraic identities | `min/max/abs/clamp/floor/mod` stay in one term language; exactness at integer boundaries is tested |
| Latency and registers | ACL sums/products are rebuilt balanced; static depth/register/ILP model | Parallel sub-trees shorten the critical path; cost is visible before code generation |
| Progressive refinement | Grade selects polynomial degrees, Newton step counts, quadrature order | A lower grade is a valid lower-resolution evaluator with a measured error |
| Non-polynomial step functions | Exact floor/mod by rational/order comparisons, branch-free select target | Discontinuous functions cannot be finite polynomial identities; the system keeps them as explicit ops and laws |

## 2. Sort H: Halo numbers

### 2.1 Representation

A Halo number is a triple

```
h = (m_hi, m_lo, e),     m_hi, m_lo are IEEE-754 binary64, e is an integer.
value(h) = (m_hi + m_lo) * 2**e
```

Normal form for `h != 0`:

- `m_hi` is in `[0.5, 1)` or `(-1, -0.5]` (from `frexp`).
- `m_lo` is the rounding tail, `|m_lo| <= 0.5 * ulp(m_hi)` after normalization.
- the zero is `(0, 0, 0)` and is the only representation of zero.

`H1` **Normalization.** Every nonzero Halo is stored in normalized form; the
normalization map is deterministic and idempotent.

`H2` **Exact content.** The stored pair denotes the exact dyadic rational
`ν(h) = (m_hi + m_lo) * 2**e`. `Halo.to_fraction()` returns that rational
exactly. This is the semantic anchor for tests.

`H3` **Rounded closure.** For finite Halo `a,b`:

- `a+b`, `a-b`, `a*b` are computed by double-double TwoSum/TwoProd steps and
  normalized. For operands whose exponents differ by at most ~1000 bits the
  relative error is on the order of `2**-104`; it is not claimed to be correctly
  rounded in every final bit.
- `a/b` (`b != 0`) is computed as the exact rational quotient `ν(a)/ν(b)` and
  rounded once to a normalized Halo (about 106 bits). Exact quotients such as
  `7/1`, `12/4`, `6/3` are therefore exact. This fixed a real `floor` trap found
  in testing. The reference implementation uses `Fraction` for that rounding;
  a compiled backend would need a correctly rounded DD division, which is a
  different latency claim.
- Dividing by zero raises `ZeroDivisionError` in the scalar layer (forms turn
  this into `DomainError` after jet regularization fails).

`H4` **Wide exponent.** The exponent is an integer with no hardware-width
limit in the reference implementation. Intermediate products never overflow
because mantissas are normalized and exponents are added. Underflow to zero
only occurs for the exact zero (or when a shift below about `2**-1100` is
dropped as negligible). A finite-word backend must choose an exponent width;
the reference uses Python integers.

`H5` **Exact order and discrete operations.** On represented values, `<`,
`<=`, `floor`, `ceil`, `mod` are defined from the exact rational `ν(h)`:
`floor(h) = floor(ν(h))`, `mod(a,b) = a - b*floor(a/b)` for `b != 0`.
`abs`, `min`, `max` are defined by this order. This makes lattice identities
exact at represented points, including negative numbers and integer boundaries.

`H6` **Precision cap.** After about 106 bits of cancellation, information is
gone. The implementation drops components below the double-double tail and
does not widen automatically. This is a finite-precision algebra, not the field
`R`. `W09` measures both the success within capacity and the deliberate failure
beyond it.

Reason for H1–H6: closed-form evaluation needs better cancellation and no
overflow, but a fixed-size machine cannot be exact on all reals. Halo numbers
spend 128 mantissa bits plus an exponent so ordinary graphics/physics ranges
are safe, while stating the cap instead of hiding it.

## 3. Sort F: Halo forms

### 3.1 Grammar

Let `c` range over Halo constants, `n` over integers, and `x` over variables.

```
e ::= c | x | e1 + e2 | e1 * e2 | e1 - e2 | e1 / e2 | e**n
    | exp(e) | log(e) | sin(e) | cos(e) | root_n(e)
    | abs(e) | min(e1,e2) | max(e1,e2) | floor(e) | mod(e1,e2)
    | Integral_x(e; a, b)          (explicit definite integral)
    | Iterate_x(step, x0; n)       (explicit recurrence value)
```

`Integral` and `Iterate` carry a variable name and integer parameters as
`param` metadata. They are first-class nodes, not comments.

### 3.2 Structural axioms

`F1` **Hash-consing / congruence.** Forms are immutable nodes interned by
`(op, args, value, param)`. Identical sub-forms are one object. This is the
substructure-sharing mechanism (`W06`); it is also the DAG layer an e-graph
would attach to.

`F2` **Additive group-like laws.** `+` is commutative and associative,
`0` is the identity, and `a - b` abbreviates `a + (-1)*b`. The bounded
normalizer flattens sums, combines like terms and numeric constants, drops
zeros, sorts and balances the result.

`F3` **Multiplicative laws.** `*` is commutative and associative, `1` is the
identity, `0` is absorbing. The normalizer flattens products, combines repeated
factors into `pow`, removes ones, and balances.

`F4` **Distributivity is semantic, not automatic.** `a*(b+c) = a*b + a*c`
holds in the interpretation, but the oriented normalizer does not distribute
unless a rule is added, because distribution can grow expressions. Factoring
like terms is implemented; full distribution/factoring is not claimed.

`F5` **Integer powers.** `x**0 = 1`, `x**1 = x`,
`x**m * x**n = x**(m+n)` for positive canonical factors,
`(x**m)**n = x**(m*n)`, and `(x*y)**n = x**n * y**n` for `n > 0`.
Negative powers stay explicit and evaluate by reciprocal; `0**-1` is a domain
error.

`F6` **Roots and the principal branch.** `root_1(x) = x`.
For `n >= 1` and every `x` where the real principal root is defined:

```
(root_n(x))**n = x
root_n(x**n)   = x       if n is odd
root_n(x**n)   = abs(x)  if n is even
```

The even case was a caught bug: the first implementation returned `x` for
`root_2(x**2)` and was fixed. `root_n` on a negative input is a domain error
for even `n`; odd roots are negative for negative input.

`F7` **Exponential and logarithm laws.** Semantically, `exp(0)=1`, `log(1)=0`,
`log(exp(x))=x` for all real `x`, and `exp(log(x))=x` for `x>0`. Only the
constant cases are oriented in the current normalizer. `log` of a
non-positive value is a domain error.

`F8` **Trigonometric laws.** Semantically `sin(0)=0`, `cos(0)=1`, and
`sin(x)**2 + cos(x)**2 = 1`. The normalizer folds constants and zero but does
not rewrite the Pythagorean identity; `W08` records that limit.

`F9` **Regularized quotient (the crucial singularity law).** Forms are
interpreted as germs, not only as point functions:

```
x / x = 1                         (regularized extension)
(a/b) at a removable singularity = the constant Taylor coefficient of the quotient
```

Formal rule: if `a(t) = t**r A(t)` and `b(t) = t**s B(t)` with `A(0),B(0) != 0`,
then for `r >= s` the quotient is `t**(r-s) A(t)/B(t)`; for `r < s` it is a
pole and the limit is undefined. `0/0` with both series identically zero is
undefined and raises. The same rule cancels powers of the same base in the
normalizer. Direct `evaluate` at a singular input still raises; use `limit`
(which builds a jet) to take the regularized value. This is why `sin(x)/x`,
`(1-cos x)/x**2`, and `(x**2-1)/(x-1)` evaluate cleanly in `W11`.

`F10` **Lattice and rounding laws.** With `abs`, `min`, `max`, `floor`, `mod`:

```
abs(x)      = max(x, -x)
min(a,b)    = (a + b - abs(a-b))/2
max(a,b)    = (a + b + abs(a-b))/2
clamp(x,l,h)= min(max(x,l),h)
floor(x)    = x - mod(x,1)
mod(a,b)    = a - b*floor(a/b)              (b != 0)
```

These are exact on represented Halo values (`W07`, 0 mismatches in 3523 checks).
They are identities in the term algebra; the scalar implementation necessarily
uses order comparisons/selects. No finite polynomial/rational identity can
represent `floor` or `mod` on `R` because they are discontinuous. The system
therefore treats them as explicit lattice/rounding operations, not as fake
polynomials.

`F11` **Calculus laws and jets.** For a smooth point, a form has a truncated
Taylor jet `Σ c_k t**k` about that point. `derivative` returns `c_1`;
`nth_derivative` returns `n! c_n`; `limit` returns `c_0` when the jet is
finite. Jet rules include the quotient valuation law above, chain rules for
exp/log/sin/cos, integer powers, and the generalized binomial series for
`root_n`. Non-smooth points (`abs` at zero, `floor` at an integer, ties in
min/max) raise `DomainError`; genuine poles raise as well. Logarithmic germs
such as `x*log(x)` at 0 are outside this Taylor model (`LIMITS.md`).

`F12` **Explicit non-elementary primitives.**

- `root_n(a)` is a new operation, not a radical expression. Its defining law is
  F6. Numeric evaluation uses exponent splitting, a bit-built seed, and a
  fixed number of Newton steps per grade. There is no general quintic solver;
  `root_n` solves `x**n = a`.
- `Integral_x(f; a, b)` is a new operation. Its defining laws are the usual
  oriented definite-integral laws (linearity in `f`, additivity over intervals,
  orientation reversal, zero for `a=b`). Numeric evaluation is fixed
  Gauss-Legendre quadrature (4/8/16 points by grade). No elementary
  antiderivative is manufactured. `differentiate` only returns the derivative of
  an integral with respect to an outer variable when the whole node is
  independent of that variable; the general Leibniz rule is not implemented.

`F13` **Recurrence closure.** `Iterate_x(step, x0; n)` evaluates to `x_n` for
`x_{k+1}=step(x_k)`. If `step` is affine in `x` with coefficients independent
of `x`, the constructor closes it immediately by the law

```
x_n = a**n x0 + b (a**n - 1)/(a - 1)      (a != 1)
x_n = x0 + n b                            (a = 1)
```

For a nonlinear step the node remains an explicit `iterate`; evaluation raises
`NoClosedFormError` rather than silently looping. General nonlinear collapse is
not solved.

`F14` **Bounded rewriting, not completeness.** The oriented rules are:
constant folding for constant arguments; AC flattening/balancing; like-term
collection; power compression; root-n power cancellation; `x/x=1`; constant
denominator to reciprocal; zero/one/even-power/non-negative simplifications;
`min/max` idempotence and constants; `integral` with equal bounds or zero
integrand; affine `iterate` closure. Rewriting stops after these rules. No
claim is made that every equivalent pair of forms reduces to the same term.

## 4. Evaluation model and grades

`E1` **Point evaluation.** `eval(e, env, g) -> H` recursively evaluates the DAG
once per node (memoized by node identity). Variables take Halo values from
`env`. A domain error is raised, not converted to NaN/Inf.

`E2` **Fixed schedules by grade `g`:**

| grade | exp degree | sin degree | cos degree | log series terms | root Newton steps | Gauss points |
|---|---|---|---|---|---|---|
| 1 | 6 | 7 | 8 | 8 | 4 | 4 |
| 2 | 10 | 11 | 12 | 12 | 6 | 8 |
| 3 | 14 | 15 | 16 | 16 | 8 | 16 |
| 4 | 18 | 19 | 20 | 22 | 10 | 16 |

**Low-grade halo (S16).** A caller may request the grade-1 low-cost mode
`H1 = { double hi; float lo; }`: one double high part plus one f32 correction
term, with no second double. It uses the grade-1 elementary polynomials
(exp degree 6, sin degree 7, cos degree 8) and is gated only for the accuracy
class it claims: f32-class, mixed max relative error <= `1e-6` on the stated
domain (measured max `3.12e-7`). Measured cost ratios to plain f32 and GPU
lanes/s are in `GRADE1_HALO.md`. This mode is not a grade-3/4 106-bit
replacement; its gate does not claim Halo-grade accuracy.

- `exp`: range reduction `x = k ln 2 + r`, `k` nearest integer, then a Horner
  Taylor polynomial in `r`, then an exact exponent shift by `k`.
- `log`: exponent/mantissa split `x = m 2**e`, `m in [1,2)`, then
  `z=(m-1)/(m+1)` and a fixed odd atanh series.
- `sin`/`cos`: range reduction by `pi/2`, fixed odd/even Taylor polynomials,
  then a four-way quadrant sign/swap. No `math.sin`/`math.cos` call exists in
  the evaluator.
- `root_n`: exponent split `e = q n + rem`, one bit-built seed, then fixed
  Newton steps. No `** (1/n)`/SFU call.
- `integral`: fixed Gauss-Legendre nodes/weights, compiled as constants.

`E3` **No hidden LUT or data-dependent loop in primitive definitions.**
Polynomial degrees, series lengths, Newton steps and quadrature counts are
compile-time constants. The reference interpreter uses bounded Python loops
over those constants; a compiled circuit unrolls them. The tests replace math
SFU functions with raising stubs and evaluate all primitives (`W02`, `W14`).

`E4` **Error is measured, not certified.** `W18` shows decreasing relative error
with grade for exp/log/sin/root/integral against 90-digit Decimal references.
No interval-remainder proof of the polynomial truncation error is implemented;
`LIMITS.md` states this.

`E5` **Intervals and Lipschitz.** `interval_eval` gives outward-rounded
float64 enclosures for constants, variables and all value ops except nonlinear
`iterate`; `differentiate` builds a derivative form for smooth primitives;
`lipschitz_bound` encloses the derivative interval. `S10` samples containment
and secants; this is tested, not machine-proved.

## 5. Consistency and models

No contradiction was found by the checks in this repository. That is weaker
than a consistency proof.

- **H model.** Interpret Halo values as their exact dyadic `ν(h)`. Addition and
  multiplication are DD approximations with bounded tail loss; division is
  exact-rational-rounded. The ordered-ring laws hold for `ν`; the rounded
  operations satisfy them only up to rounding. `H6` makes that explicit.
- **F model.** Interpret forms as regularized germs where analytic, and as
  pointwise lattice/rounding functions where `abs/floor/mod` are used. The
  quotient law F9 is the definition of the removable extension, not a claim
  that `0/0` is an ordinary number. `root_n` uses the real principal branch.
- **Jet model.** Truncated formal power series modulo `t**(m+1)`. Division by
  valuation is valid in the field of Laurent series; the code raises on poles
  instead of returning an infinite series. Non-analytic cases raise.
- **Interval model.** Float64 intervals with one-ulp outward rounding. Tests
  check containment; no formalization of float rounding is included.
- **Rewrite model.** Oriented rules are tested by target normal forms and
  evaluation identities. The even-root bug was found and fixed during this
  work; this is evidence for why "tested" is not "proved".

## 6. What is new here, and what is borrowed

Borrowed, well-known components: double-double arithmetic (Dekker/Shewchuk
style error-free transformations), Taylor jets, interval arithmetic with
outward rounding, hash-consing, Gauss-Legendre quadrature, Newton iteration for
roots, and standard algebraic rewrite laws.

The new composite in this repository is the integrated system:

1. a wide-exponent 106-bit Halo scalar with exact-rational-rounded division;
2. a regularized-germ form algebra in which removable singularities are handled
   by a quotient law and jet division;
3. elementary functions defined only as graded fixed-schedule arithmetic
   circuits, with roots and integrals as explicit first-class primitives;
4. a shared hash-consed DAG with balanced AC normal forms and a static
   ops/depth/register/FMA cost model;
5. one test harness that measures all 18 weaknesses and 16 strengths and
   records literal gaps instead of hiding them.

No claim is made that each component is new to mathematics. The claim is that
this axiom set is implemented, runnable, measured, and written down so a later
session can extend or refute it.

## 7. File map

- `halo/scalar.py` — H1–H6, Basic arithmetic, floor/mod, exact rational content.
- `halo/elementary.py` — fixed-schedule exp/log/sin/cos/root (E2).
- `halo/quadrature.py` — fixed Gauss-Legendre constants.
- `halo/form.py` — grammar, interning, bounded rewrites, affine iterate.
- `halo/evaluate.py` — E1 evaluator.
- `halo/jet.py` — F11 Taylor jets, limits, derivatives.
- `halo/interval.py` — E5 interval bounds, derivative forms, Lipschitz.
- `halo/cost.py`, `halo/pretty.py`, `halo/serialize.py`, `halo/invert.py` —
  measurement, readability, compression, symbolic inversion.
- `tests/criteria_weak.py`, `tests/criteria_strength.py` — W01–W18, S01–S16.


---

# ADDITIVE CLAUSES (in force for the rest of the sprint)

These clauses were added after the first foundation and override earlier wording
where they conflict. They are recorded here once; `AXIOMS.md` points here.

## Additive Clause 1 — Mathematical Maneuvering Clause

We must not ignore impossibility theorems and must not freeze trying to defeat
them on all of R. We shift the domain instead.

### Maneuver 1 — Finite-precision hardware equivalence (M1)

Liouville and Galois concern exact symbolic functions over R/C. On finite
hardware over a bounded interval, Stone-Weierstrass gives approximation by
finite-degree polynomials/rationals. We therefore use fixed-degree surrogates
with certified error bounds. The strict hardware target is relative error at
most `2**-24` (half an f32 ULP for normal values, about `5.96e-8`) or absolute
one LSB where the value is small. When the perceptual axiom (Clause 2) is the
acceptance rule, the target is `equiv_JND`.

Reason: this is a real domain shift, not a claim that Liouville is false. On
silicon, a bit-exact surrogate is exact for the implemented function.

### Maneuver 2 — Upgrade the base field (M2)

"Closed form" depends on the atomic primitives. Halo Algebra adds these native
atoms, each with an explicit law and fixed-schedule evaluation:

- `root_n` (principal real n-th root) instead of radical expressions;
- `Integral_x(f; a, b)` as an explicit definite-integral atom;
- `iterate` closed affine law and (new in v1.0) closed order-2 real linear
  recurrence law;
- regularized quotient germs (`x/x = 1` at removable singularities);
- Halo double-double values with an integer exponent.

Every atom must have a fixed-schedule implementation or a named, tested gap.
No atom may hide an unbounded loop or a lookup table.

### Maneuver 3 — Total and decidable sub-algebras (M3)

The full expression language with unrestricted nesting of exp/sin is not
decidable for equivalence (Richardson). We therefore restrict the claims:

- the core grammar is total and loop-free at the circuit level for a fixed
  form and grade;
- the bounded normalizer is a finite, terminating rewrite system;
- the FMA/decision procedure is applied only to a bounded e-graph saturation
  budget and explicit algebraic/root/trig rules;
- we do not claim a decision procedure for all nested transcendentals.

Inside the bounded fragment (grade fixed, rewrite budget fixed, domain box
fixed), evaluation terminates and the normal form is whatever the finite
rule set extracts. No hidden loops are allowed in primitive helpers.

### Maneuver 4 — Local tile stratification (M4)

Global formulas are valid only locally. Every interval/certified evaluation
carries an explicit box `[x_min, x_max]` (a local tile). Interval pruning and
certified error bounds are computed on that box. Outside the box the certificate
is void. This is implemented through `Interval` boxes in `halo/interval.py`,
certified boxes in `halo/certified.py`, and tile/box fields in the checkpoint
tests. We do not attach a box to every syntactic form node yet; a form is
unbounded until the caller supplies a box to an interval/certified operation.
That gap stays in `LIMITS.md`.

### Anti-cheating enforcement

- No helper used as a closed form may contain `for`, `while`, recursion, or a
  memory-table lookup. The generated C backend must be straight-line and
  loop-free. The Python reference interpreter is an oracle/validator; it may
  use bounded loops, which are reported as a gap (`W02` partial).
- Every derived surrogate/identity records: (1) an error bound or a measured
  error plus its certificate status, (2) a finite/no-NaN/no-Inf check over edge
  cases, (3) an instruction-cost and critical-path comparison against a stated
  baseline.
- A claim "certified" requires the certificate check to pass at runtime and
  the reasoning to be written down. A sampled check is called "tested".

## Additive Clause 2 — Axiom of Perceptual Equivalence (equiv_JND)

### Definition

Let `JND(L, C, w, e)` be a concrete positive threshold in output units for
luminance `L` (0..1 nominal), masking contrast `C >= 0`, spatial frequency `w`
(cycles per degree), and eccentricity `e` (degrees). This repository uses:

```
JND(L, C, w, e) = 0.01 * (max(L, 0) + 0.1)
                  * (1 + 0.5 * max(C, 0))
                  * (1 + (max(w, 0) / 8.0)**2)
                  * (1 + (max(e, 0) / 40.0)**2)
```

This is a simple Weber-style parametric model, not a calibrated human-vision
dataset. It is the concrete model for this sprint.

Two expressions are perceptually equivalent, `f equiv_JND g`, when

```
|f(x) - g(x)| < JND(L, C, w, e)   for every x in the agreed local tile
and every agreed (L, C, w, e) condition.
```

The inequality is strict. It is a tolerance relation, not an equivalence
relation in the algebraic sense: it is reflexive and symmetric but **not
transitive**. For example, with threshold T, `0` is equivalent to `0.9T`, and
`0.9T` is equivalent to `1.8T`, but `0` is not equivalent to `1.8T`.

Policy:

- **Algebraic equality** (`=`) is structural/hash-consed equality plus the
  oriented laws of the algebra. It is transitive and is what rewrite rules use.
- **`equiv_JND`** is only an acceptance/pruning relation: it may accept a
  surrogate or discard a change inside a known perceptual threshold. It is
  never used to chain rewrites or to claim exact equality. A tolerance class is
  a set of expressions within a given threshold of a reference on a tile; a
  change must be accepted directly against the reference, not through a chain.
- Strict hardware-precision acceptance (M1, `<= 0.5 ULP f32`) and perceptual
  acceptance (`equiv_JND`) are reported separately. A pass under JND is not a
  pass under M1.

## Additive Clause 3 — Three Guardrails

### Guardrail 1 — Anti-freeze victory rule

A solution counts as a valid victory when it either:

1. evaluates in flat, loop-free FMA/ALU arithmetic with a verified error bound
   within hardware precision (`<= 0.5 ULP f32` or `<= 1 LSB` where applicable,
   re-centered on zoom for spatial resolution), or
2. is perceptually equivalent under `equiv_JND` on the stated local tile.

We do not chase a proof that classical impossibility theorems are false. We
record the strongest version and its measured/certified bound.

### Guardrail 2 — Anti-drift checkpoint gate

`NEW_MATH_SPEC.md` is the single source of truth and is re-read at the start of
each cycle. Every approximate 6 hours of work, pause exploration, run the
adversarial property suite, and write `CHECKPOINT_XX.md` with:

- zero NaN/Inf/overflow failures (or the exact failures),
- zero hidden loops/lookup tables in closed-form helpers (or the exact gap),
- approximate timestamp,
- the number of cases run and the runtime (so a 10M+ run is not implied when a
  smaller run was done).

`ROADMAP.md` stores the next checkpoint number. The first checkpoint is
`CHECKPOINT_01.md`; the next number is recorded there.

### Guardrail 3 — Hard FMA simplicity budget

New surrogate/rewrite equations must not bloat instruction count or register
pressure. Each new equation is compared with a stated baseline (for the backend:
the unfused, unoptimized version of the same form/grade). The report records
real compiled instruction count (where a compiler is available), critical-path
depth, and high-level FMA operations. A new equation is rejected if it is worse
on both without a precision or domain gain. Pure-add associative chains cannot
reduce operation count below a balanced add baseline; that exception is stated,
not hidden.
