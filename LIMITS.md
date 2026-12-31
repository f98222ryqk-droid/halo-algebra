# LIMITS.md — what cannot be done, and where this system stops

Date: 2026-12-31.

This file is deliberately blunt. Some sprint criteria are mathematically
impossible under a literal reading; others are engineering work not yet done.
Each section states the blocker, then the strongest version implemented here
and how it measures in `RESULTS.md`.

## 1. Literal impossibilities

### 1.1 "Elementary antiderivative of every expression" (W01)

**Blocker:** Liouville's theorem. `exp(-x**2)` has no elementary antiderivative
(no finite expression built from rational functions, exp, log and algebraic
functions). The error function `erf` is a new special function, not an
elementary closed form. A change of number representation does not change the
theorem.

**What Halo Algebra does:** `Integral_x(f; a, b)` is a first-class primitive node
with definite-integral laws. It is not an elementary formula. Numeric
evaluation is fixed Gauss-Legendre quadrature (4, 8 or 16 points by grade).
For `integral(exp(-x^2), 0, 1)` the measured errors are:

- grade 1 (4 points): `3.337e-07`
- grade 2 (8 points): `1.110e-14`
- grade 3 (16 points): `0` relative to the 90-digit reference rounded to float

W01 is **partial**, not met. There is no general symbolic antiderivative, and
fixed quadrature will fail on integrands with singularities, sharp peaks or
strong oscillation.

### 1.2 "High-degree roots without Galois dead ends" (W01)

**Blocker:** Abel–Ruffini: a general quintic is not solvable by radicals.
Introducing a new operation can bypass the radical obstruction, but then the
operation is a new symbol.

**What Halo Algebra does:** `root_n(a)` is a first-class primitive with the law
`root_n(a)**n = a` and principal-branch rules. It solves binomial equations
`x**n = a`, including degree 5, 7, etc. It is **not** a general quintic solver
and does not implement Bring radicals or modular/quintic solutions of a general
quintic. Measured: `root_5(x)**5` reduces to `x`; residual at x=12345.678 is
`1.636e-32`; `root_7(78125)=5` with 0 error to float. W01 is **partial**.

### 1.3 "Every scalar primitive flat arithmetic" (W02)

**What is now implemented:** `halo/backend.py` emits straight-line C for the
scalar primitives (`exp`, `log`, `sin`, `cos`, `root_n`, `pow`, `div`, `+ *`)
and compiles it with `gcc -O2 -mfma -ffp-contract=off`. Generated per-point C
has 0 loops, 0 array/LUT hits and 0 SFU calls in disassembly. Division uses a
fixed 5-step residual double-double correction; it was tested against 7,400
exact rational quotients (the 1..80 grid plus 1,000 random pairs) with maximum
relative error `5.916e-33`, all within `1e-30`.

**What remains limited:** the Python reference scalar layer is still looped
(3 `while` loops in `scalar.py`, exact-rational division) and is kept as the
oracle, not the production per-point path. The compiled backend uses a 64-bit
exponent, so it does not inherit the unbounded Python exponent. Quadrature
integral, floor/mod and step nodes are not in the compiled backend. Division is
tested, not formally proven correctly rounded. W02 is marked **met** only for
the compiled scalar-primitive scope stated in its evidence.

### 1.4 "Exact transcendentals for free" (W14, W18)

**Blocker:** Any fixed finite straight-line program over FMA/ALU computes a
rational function on its domain (plus algebraic functions if roots are allowed).
`exp`, `log`, `sin`, `cos` are not rational or algebraic functions, so no fixed
finite sequence can equal them exactly on an interval. A finite lookup table is
also only exact at finitely many points (and is explicitly forbidden).

**What Halo Algebra does:** `exp/log/sin/cos` are fixed-degree polynomials with
grade levels; roots use fixed Newton steps; integrals use fixed quadrature.
Measured grade-1 to grade-4 relative errors in W18:

- exp: `7.6e-12 -> 5.4e-20 -> 9.1e-29 -> 7.6e-34`
- log: `1.5e-13 -> 2.5e-19 -> 4.9e-25 -> 1.2e-32`
- sin: `1.6e-08 -> 1.8e-13 -> 7.1e-19 -> 1.1e-24`
- root_5: `3.2e-11 -> 5.7e-33 -> 5.0e-33 -> 5.0e-33` (saturates at Halo rounding)
- integral: `4.5e-07 -> 1.5e-14 -> 1.2e-21 -> 1.9e-24`

These are measurements, not proof-assistant bounds. W14 is **met** for the
"no SFU call" part at the circuit model. W18 is **met** with computed
certificates: primitive remainder bounds pass 20/20 checks (actual <= bound,
worst ratio 0.999), and quadrature certificates for 7 C^{2n} integrands at
grades 1-4 pass 28/28 (worst ratio 0.731). Root/abs/step/singular integrands
have no automatic derivative bound and remain uncertified; no proof assistant
was run.

### 1.5 "Zero catastrophic cancellation" (W09)

**Blocker:** With a fixed 106-bit mantissa, cancellation of more than about 106
bits must lose information. Making it zero requires unbounded precision, which
conflicts with fixed instruction count/hardware registers.

**What Halo Algebra does:** double-double arithmetic is exact for TwoSum and
TwoProd steps; 106 bits survive cancellation. Measured on
`x^2 + 1e9 x + 1 = 0`: float64 relative error for the small root is `1.0`
(the root becomes 0); Halo relative error is `2.068e-16`. Deliberate failure:
`(10^41+1) - 10^41` returns `0` because the `+1` is below 106-bit resolution at
that magnitude. W09 is **partial**.

### 1.6 "Zero intermediate overflow/underflow" (W10)

**Blocker:** A real machine exponent has a finite width. The reference model uses
Python integers with no fixed width, so overflow never occurs for finite
inputs; a hardware backend must choose e.g. 16-, 32- or 64-bit exponents.

**What Halo Algebra does:** normalized mantissas keep products in range and add
exponents. Measured: `1.5**1e6` overflows float64; Halo stores it with
log2 `584962.500721`; `(1e-300)**10` underflows float64 to 0; Halo keeps it
with log2 `-9965.784`; `1e300*1e300` has finite Halo log2 `1993.157`;
`exp(1e6)` has finite Halo log2 `1442695.040889`. W10 is **met** in this
unbounded-exponent reference, with the exponent-width caveat for hardware.

### 1.7 "Branch-free polynomial min/max/floor/mod" (W07)

**Blocker:** `floor` and `mod` are discontinuous step functions. No finite
polynomial/rational expression over `R` equals `floor` on an interval. Exact
`min/max/abs` are piecewise too, although they can be written using `abs`.

**What Halo Algebra does:** lattice/rounding operations are first-class forms;
on represented Halo values the identities (`abs=max(x,-x)`,
`min=(a+b-|a-b|)/2`, `floor=x-mod(x,1)`, `mod=a-b*floor(a/b)`, etc.) are exact.
Measured: 0 mismatches in 3523 checks across negative, integer and random
values. The scalar layer uses comparisons/blends, not piecewise expression
trees; exact floor/mod cannot be polynomial. W07 is **partial**.

### 1.8 "Complete canonical simplicity / optimal normal form" (W08)

**Blocker:** The equivalence/zero problem for expressions with exp, sin and
rational operations is undecidable in general (Richardson's theorem and
related results for constant expressions). A globally minimal normal form for
all forms therefore cannot be guaranteed by a terminating rewrite system.

**What Halo Algebra does:** a bounded normalizer: AC flattening and balancing,
like-term collection, repeated factors to powers, root-power cancellation,
`x/x=1`, constant folding, etc. Six target rewrites pass; the bounded e-graph
reduces `sin(x)^2+cos(x)^2` to `1`. W08 is **partial** because the normalizer
alone is incomplete; no global minimality claim (Maneuver 3).

### 1.9 "All coupled nonlinear recurrences collapse" (W04)

**Blocker:** General nonlinear recurrences, e.g. the logistic map
`x_{k+1}=3.7 x_k (1-x_k)`, have no general closed form in elementary or
standard functions. A formula that always outputs `x_n` would need new
primitives or special structure.

**What Halo Algebra does:** affine recurrences close by a law
(`a**n x0 + b(a**n-1)/(a-1)`) for any n, with zero loop in the formula.
Second-order real-root coupled linear recurrences close through `recurrence2`;
complex-root cases raise `NoClosedFormError`. Nonlinear steps remain explicit
`iterate` nodes and raise `NoClosedFormError`; general matrix flows, polynomial
conjugacies and Riccati maps are not implemented. A measured logistic-map case
(r=3.7, x0=0.2) matches exact rationals for 16 steps (max relative error
7.06e-15) and versus 90-digit Decimal grows from 5.31e-17 at step 1 to
2.57e-9 at step 50, 0.473 at step 100 and 0.641 at step 10,000; interval and Lipschitz certificates both fail
at the `iterate` node (no rule). W04 is **partial**.

### 1.10 "Never amplify small input perturbations" (W12)

**Blocker:** Condition number is a property of the function, not of the number
representation. For `f(x)=(x-1)^8` at `x=1.001`, the relative condition number
`|x f'/f|` is 8008; at `x=1+2^-20` it is `8.4e6`. A relative input perturbation
of `10^-9` must produce about `8e-6` relative output change.

**What Halo Algebra does:** preserves factored forms and computes with 106-bit
arithmetic. At `x=1.001`: factored Halo relative error `9.3e-33`; expanded
binomial Halo relative error `1.6e-06`; expanded float64 relative error
`1.6e+10` (the expanded form has lost the signal). It removes arithmetic
cancellation error, not the inherent input condition number. Automatic
reconditioning/factoring from an expanded input is not implemented. W12 is
**partial**.

### 1.11 "Exact conservation and exact zeros" (S07)

**Blocker:** `pi` and trig values are finite-precision approximations. Numeric
identities cannot be exact for all real inputs unless symbolically reduced.

**What Halo Algebra does:** structural identities hold exactly for handled
rules (`root_5(x)**5` is `x`, `x-x` is 0, `sin(0)` folds to 0). Numeric
conservation: unit circle `x^2+y^2-1` max residual `1.8e-32`; harmonic energy
`E-0.5` max residual `3.1e-17` at grade 3. The Pythagorean identity is not
rewritten. S07 is **partial**.

### 1.12 "Exact analytical derivatives and integrals" (S08)

**Blocker:** General symbolic integration is at least as hard as Risch
integration, which is not decidable by a simple finite rule set and needs
substantial algebra. General antiderivatives may not be elementary (see 1.1).

**What Halo Algebra does:** Taylor jets give derivatives to Halo rounding:
chain-rule test relative error `4.8e-22`; 5th derivative of sin at 0 error 0;
`d/dx root_5(x)` at 32 error 0. Symbolic antiderivatives exist for the
implemented rule set (polynomials, affine-argument exp/sin/cos):
`int(3x^2+2x+1,0,1)` error 0, `int(exp(2x),0,1)` error 4.44e-16, `d/dx int sin(3x)`
error 0; `exp(-x^2)` raises `NotIntegrableError` (Liouville). Definite
non-elementary integrals use fixed quadrature and now have computed bounds for
the certified test set. S08 is **partial** because the rule set is not general.

### 1.13 "Provable formal bounds" (S10)

Coq 8.18.0 + Flocq 4.1.3 are installed locally and `coq/twosum.v` compiles,
but it proves only the reduced exact-real TwoSum model (partially proved).
The full 53-bit IEEE binary64 TwoSum/normalization proof is still absent.

**What exists:** outward-rounded float64 interval evaluation, symbolic
derivative forms, and Lipschitz bounds via the derivative interval. Measured:
6000/6000 sampled points inside enclosures, 0/1200 sampled secants above the
Lipschitz bound. Machine-checked Z3 SMT checks (`Z3_PROOF.md`) prove, on stated
bounded models: the exact-rational TwoSum error identity (with exact
intermediate subtractions), the p=8 dyadic normalization identity and ulp
bound, and 64-bit mask/select branchless-add control flow. The unbounded
binary64 FPA attempt was unknown at the 3 s timeout. Eight bounded binary64
fpa2bv / bit-blast queries (`Z3_IEEE_PROOFS.md`) with a 600 s budget each
(one full TwoSum, one full normalization bound, six sign/gap case splits) all
returned **unknown** (timeout); none was proved and none gave a counterexample.
A 100,000,000-pair exact-dyadic test (`EXACT_1E8.md`) had 0 TwoSum mismatches,
0 normalization value mismatches and 0 half-ulp bound violations; it is
**tested on 1e8 cases, not proved** and does not upgrade this section.

**What is missing:** the interval rules and float rounding are not machine-checked
in a proof assistant; full 53-bit IEEE behavior is not proved by the bounded
SMT models or by the 600 s queries. Primitive remainder bounds (20/20) and quadrature
certificates for 7 C^{2n} integrands (28/28, worst ratio 0.731) are computed
checks, not proof objects. Arbitrary integrands need a supplied C^{2n}
derivative bound; root/abs/step/singular integrands remain uncertified;
non-smooth derivative/Lipschitz bounds (abs, min/max, floor, mod) are not
implemented. S10 is **partial**.

## 2. Engineering limits not yet solved

1. **Limits of jets (W11):** Taylor-jet division handles analytic/meromorphic
   removable singularities. It does not handle logarithmic germs such as
   `x*log(x)` at 0 or `x**x` at 0, non-smooth points, or non-removable poles.
   Direct `evaluate` at any singular input raises `DomainError`; use `limit`.
2. **Range reduction limits:** `exp`/`sin`/`cos` reduce arguments using 106-bit
   constants. For very large `|x|`, subtracting `k*ln2` or `k*pi/2` loses
   significant bits. `exp(1e6)` is measured and fine for its log2; reliable
   exp/sin for `|x|` above roughly `10^15` is not claimed, and beyond that the
   reduced argument can be garbage. `log` is stable across huge exponents
   because it uses the exponent directly. Trig arguments around `1e9` should be
   checked before trusting full precision. There is no Payne–Hanek style
   extended range reduction.
3. **Fixed quadrature:** 16-point Gauss-Legendre is the maximum grade. It is
   not adaptive, does not split intervals, and does not handle endpoint
   singularities or highly oscillatory integrands. Rules are GL4/GL8/GL16/GL16
   by grade; computed bounds exist only when a C^{2n} derivative bound is
   supplied (certified tests pass 28/28), not automatically for arbitrary forms.
4. **Symbolic inversion (S09):** implemented for affine rearrangement,
   exp/log, positive integer powers and `root_n` with principal branches.
   Trigonometric inverses (`asin`, `acos`, `atan2`) need a branch choice and
   are not implemented. General equations mixing sums of functions are not
   invertible. Inverse existence/domain checks are the caller's responsibility.
5. **E-graphs / rewriting (S11):** bounded saturation exists (trig identity,
   factoring, distribution, FMA) with cost extraction and a node/iteration
   budget; it is not complete (Richardson). The guardrail-3 FMA gate compares
   compiled instruction counts and rejects bloat (constant-coefficient
   polynomial fusion was rejected; 557 unfused kept). Rewrites are not a
   decision procedure.
6. **O(1) claim (S01):** the compiled flat path has fixed instruction counts
   for fixed form/grade, independent of input magnitude, with int64 exponents.
   The Python oracle still has O(log n) `pow_int` and big-integer Fraction
   operations. CPU TSC cycles/call are measured in `CYCLE_TIMING.md`. A real
   compute run on **software Vulkan (lavapipe), not a hardware GPU**, is in
   `GPU_OR_LANES.md`: 1,000,000 lanes per op, DD add/mul/div/exp/sin at
   6.38e6-9.61e7 lanes/s. Hardware GPU timing was not measured. Static
   worst-case cycle bounds with assumptions A1-A8 are now recorded in
   WORST_CASE.md for every packed primitive and composite probe; S01 is met.
7. **Branchless SIMT (S03, S13):** the packed default path has 0 branch
   instructions for every primitive and composite probe (see `BRANCH_AUDIT.md`);
   the legacy H helpers still listed there keep lane-data-dependent branches
   from DD zero checks, exponent ordering and gaps > 1022, but are not emitted
   by `compile_backend`. S03 is met for the compiled path; S13 stays partial
   because the Vulkan run is software llvmpipe/lavapipe, not hardware. Opt-in variants
   `h_pow2i_bl`, `h_sc_bl`, `h_frexp_bl`, `h_norm_bl`, `h_add_bl` and `h_sub_bl`
   have 0 branches, but still cost more instructions after the bit-level rebuild
   (`h_add_bl` 274 vs 184; `h_norm_bl` 138 vs 112), so guardrail 3 keeps the
   branchy defaults. Half-measures that remove branches one at a time also
   increase instructions (145, 174, 209) and are rejected; see
   `BRANCHLESS_NORM.md`. Values
   are deterministic (50/50, 64/64) and same-form lanes match, but default
   lockstep is not verified. A CPU AVX2 8-lane benchmark (`GPU_OR_LANES.md`)
   measured 61.23 branchy vs 45.92 branchless cycles/lane uniform (25% fewer for
   branchless), and 46.86 vs 45.92 mixed (branchy 2% faster due to early exits
   and a predictable lane pattern). The opt-in branchless helpers ran on
   software Vulkan (lavapipe), not a hardware GPU, over 1,000,000 lanes per op
   with all finite outputs. Hardware GPU warp timing was not measured.
   For a low-cost mode, `GRADE1_HALO.md` measures grade-1 halo (one double +
   one f32 correction) vs f32; S16 is met only for its claimed f32-class
   accuracy (measured max error 3.12e-7 <= 1e-6), not for Halo-grade accuracy.
8. **Register pressure (W15):** `tree_registers` is an Ershov tree estimate.
   Shared DAG nodes can require extra live registers; no pebble game, register
   allocator or spill measurement exists. Values on the four samples are at
   most 4 registers.
9. **Adaptive early exit (W13):** constant folding and trivial identities at
   construction are automatic; grade is caller-selected. There is no automatic
   tolerance-driven early exit based on interval bounds, and no deterministic
   truncated-evaluation shortcut driven by value magnitude.
10. **Refinement bound (W18):** computed remainder bounds now attach to grades
    for primitives (20/20) and to quadrature for the C^{2n} certified test set
    (28/28). They are computed checks, not proof-assistant output; arbitrary
    integrands still need a supplied derivative bound.
11. **Scene storage (S14):** the serialized 540-byte JSON / 195-byte zlib object
    is a periodic two-circle scalar distance field with formulas. It is not a
    complete renderer scene (no material, camera, mesh, light transport); the
    JSON loader trusts its own format and does not validate untrusted input.
12. **Time-varying / coupled physics:** there is no general vector/matrix form
    algebra, collision solver, or PDE primitive. Current closed forms cover
    scalar affine recurrences and analytic formulas.
13. **Complex numbers:** the system is real-valued. Even roots of negative
    numbers and `log` of negative numbers raise domain errors. There is no
    complex principal branch.
14. **No formal proof assistant work:** no Lean/Coq/Isabelle files. Bounded Z3
    SMT checks exist (`Z3_PROOF.md`), and `Z3_IEEE_PROOFS.md` records eight
    bounded binary64 fpa2bv queries (600 s budget each) that all returned
    unknown. They are not a machine-checked proof of full binary64 or of the
    interval/quadrature stack. `EXACT_1E8.md` is a 1e8-case test, not a proof.
    All "met" verdicts mean implemented and tested (plus bounded SMT where
    stated), not proved in a proof assistant.

## 3. Where the next session should start

See `ROADMAP.md`. The highest-value next step is a full-precision proof or
proof-assistant development for the DD representation and bound stack; the
600 s fpa2bv queries and the 1e8 exact test did not close that gap. The next
engineering step is a branchless default path that also lowers compiled
instructions, then a hardware GPU warp measurement (the lavapipe run in
`GPU_OR_LANES.md` is software Vulkan on the CPU, not a hardware GPU). Cost work
already reduced `h_div` to one residual step and shortened the grade-3 log
series; see `COST_REALITY.md`.

## Integer-mantissa representation is now the default scalar arithmetic path

`halo/intrep.py` + `gpu/intrep_impl.inc.c` implement a packed 16-byte type
`I={hi,lo}`: tag bit 63, sign bit 62, 20-bit biased exponent (bias 524288,
range [-524288, 524287]), 106-bit normalized mantissa; returned in two
registers. All four ops meet the 296/0 target and the 3,064-pair accuracy gate:
add/sub 263/269, mul 147, div 242 instructions at O2 and O3, 0 branches; max
relative errors are 1.232595e-32, 1.232595e-32, 0 and 2.229140e-32 with 0 bad
over 1e-30. The written rule passes: at -O3 with 64 independent lanes I_add
costs 67.4 cycles/lane vs 62.6 for branchy H_add (limit 68.9), and I_mul 33.7
vs 41.6 (limit 45.8); I_div is 101.9 vs 416.6. `INTREP_DEFAULT=True`, so the
integer type is the selected default scalar arithmetic path. `compile_backend`
now emits the packed I path for primitives and composite forms; the packed
audit has 0 branches for exp, log, sin, cos, sqrt, div, root5 and falloff at
-O2 and -O3 (remaining branch list empty). The Vulkan shader now uses the
16-byte packed buffer layout on software Vulkan (lavapipe, not a hardware GPU):
add 1.174e8, sub 9.451e7, mul 1.075e8, div 5.429e7 lanes/s; run-to-run
variance is large. Jet/interval operations remain Python reference code outside
compile_backend. S03 and S01 move to met; S01 uses the static worst-case bounds in
WORST_CASE.md. S13 stays partial until hardware GPU warp timing exists.

Theorem-shaped worst-case statement (also in WORST_CASE.md). Assume A1 no cache
misses, A2 no interrupts or preemption, A3 constant clock/frequency, A4 an
in-order serial dependency schedule over the assembly instruction list, A5 the
worst-case instruction latency table in WORST_CASE.md (memory operands charged
at least 5 cycles, divsd/sqrtsd capped at 25 cycles), A6 static call-site
expansion for straight-line 0-branch probes, A7 a divider no slower than 25
cycles (divsd latency is microarchitecture-dependent), and A8 no external libm
call. Then one lane evaluation of probe P costs at most B(P) cycles, where B(P)
is the sum of the table latencies of every executed static instruction. O3
bounds (cycles/lane): add 294, sub 325, mul 102, div 308, exp 6884, log 11356,
sin 2327, cos 2333, sqrt 8528, root5 13088, falloff 9481, recip 310, fma 437,
abs 5, sel 4, cmp 29. These are conservative serial upper bounds, 2.7x-4.7x
above measured medians, because they ignore superscalar overlap and compare
single-lane latency with 64-lane throughput. A cache miss, interrupt,
frequency drop, or a divider slower than 25 cycles breaks the numeric bound.
