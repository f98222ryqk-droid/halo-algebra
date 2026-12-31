# Halo Algebra

A research-and-engineering project for Sanad: a new composite mathematical
system for real-time graphics, physics and game simulation, with a working
Python reference implementation and a measured test suite for the 18 weaknesses
and 16 strengths in the sprint brief (the added S16 gates the grade-1 halo).

**Final report:** [`FINAL_REPORT.md`](FINAL_REPORT.md) gives the plain-language explanation, the full criterion table, scope limits and reproduction commands. The canonical spec is [`NEW_MATH_SPEC.md`](NEW_MATH_SPEC.md).

**Read this first:** some literal requirements are mathematically impossible
(an elementary antiderivative of `exp(-x^2)`, exact finite FMA evaluation of
`sin`/`exp` on all reals, complete canonical forms with trig, etc.). This
repository states those limits plainly in [`LIMITS.md`](LIMITS.md), implements
the strongest honest version, and reports every verdict as met / partial /
not_met in [`RESULTS.md`](RESULTS.md). Nothing here is claimed formally proved
by a proof assistant.

## What is in the system

- **Halo numbers** (`halo/scalar.py`): normalized double-double mantissas (about
  106 bits) plus an integer binary exponent. Intermediate products do not
  overflow, tiny magnitudes do not flush to zero, and division is rounded from
  the exact rational quotient so floor boundaries are not corrupted. The
  exponent is unbounded in the Python reference; a hardware backend must choose
  a width.
- **Halo forms** (`halo/form.py`): immutable, hash-consed expression DAGs over
  constants, variables, `+ - * / pow`, fixed-schedule `exp log sin cos root_n`,
  lattice/rounding ops `abs min max floor mod`, explicit `integral`, and
  `iterate` with closed forms for affine recurrences. A bounded normalizer
  collects like terms, compresses repeated factors, cancels root powers, factors
  shared work, and balances associative trees.
- **Graded evaluation** (`halo/elementary.py`, `halo/quadrature.py`,
  `halo/evaluate.py`): grade 1–4 selects polynomial degrees, Newton steps and
  Gauss-Legendre point count. Elementary primitives call no SFU and use no LUT.
- **Regularized singularities** (`halo/jet.py`): local Taylor jets, exact
  derivatives, and quotient-by-valuation so `sin(x)/x`, `(1-cos x)/x^2`,
  `(x^2-1)/(x-1)` evaluate at their removable points through `limit`.
- **Bounds and cost** (`halo/interval.py`, `halo/cost.py`): outward-rounded
  interval enclosures, derivative forms, Lipschitz bounds, plus static op count,
  depth, Ershov register estimate, ILP and FMA-fusion candidates.
- **Utilities**: pretty-printer with shared `let` bindings (`halo/pretty.py`),
  compact JSON serialization for whole formula scenes (`halo/serialize.py`),
  and symbolic inversion for affine / exp / log / power / root forms
  (`halo/invert.py`).

The canonical specification, laws, Additive Clauses 1-3 (maneuver/allowed shifts,
`equiv_JND`, guardrails) are in [`NEW_MATH_SPEC.md`](NEW_MATH_SPEC.md).
Honest impossibilities and engineering gaps are in [`LIMITS.md`](LIMITS.md).
Checkpoint logs are [`CHECKPOINT_01.md`](CHECKPOINT_01.md) (1M) and [`CHECKPOINT_02.md`](CHECKPOINT_02.md) (10M); next steps are in [`ROADMAP.md`](ROADMAP.md). CPU cycle timing is in [`CYCLE_TIMING.md`](CYCLE_TIMING.md), cost variants in [`COST_REALITY.md`](COST_REALITY.md), and bounded SMT checks in [`Z3_PROOF.md`](Z3_PROOF.md). The software Vulkan (lavapipe, not a hardware GPU) compute run and CPU AVX2 lane benchmark are in [`GPU_OR_LANES.md`](GPU_OR_LANES.md); the 600 s binary64 fpa2bv queries are in [`Z3_IEEE_PROOFS.md`](Z3_IEEE_PROOFS.md); the 1e8 exact-dyadic test is in [`EXACT_1E8.md`](EXACT_1E8.md).

## Run everything

Python 3.10+ (tested on 3.12). No third-party dependencies for the suite. The optional SMT proof script needs `pip install z3-solver`; without it, that script prints a clear skip message and exits 0.

```bash
python3 tools/run_all.py
python3 tools/checkpoint.py 10000000        # real 10M gate
python3 tools/cycle_bench.py                # CPU TSC timing (not GPU)
python3 tools/z3_proof.py                   # optional Z3 bounded proofs
python3 tools/gpu_bench.py --lanes 1000000 --reps 3   # software Vulkan (lavapipe), not a hardware GPU
python3 tools/lane_bench.py                 # AVX2 8-lane branchy vs branchless h_add
python3 tools/exact_1e8.py 100000000        # tested on 1e8 cases, not proved
```

This runs all 34 criteria, writes `results.json` and regenerates `RESULTS.md`,
prints a table, and exits non-zero if any criterion is `not_met`. At the
baseline run it prints `met=…, partial=…, not_met=0`; see `RESULTS.md` for the
current measured table.

Example session:

```python
from halo.form import var, const, sin, cos, exp, div, root, integral
from halo.evaluate import evaluate
from halo.jet import limit, derivative

x = var("x")

# A removable singularity evaluates via the germ/limit operation.
print(evaluate(div(sin(x), x), {"x": 1.0}).to_float())
print(limit(div(sin(x), x), x, 0.0).to_float())      # 1.0

# High-degree roots are native operations with a law.
f = root(x, 5)
print(f ** 5 is x)                                    # True

# Non-elementary integral is explicit and graded.
g = integral(exp(-(x * x)), 0.0, 1.0, "x")
for level in (1, 2, 3):
    print(level, evaluate(g, {}, level=level).to_float())

# Exact derivative through a Taylor jet.
print(derivative(exp(sin(x * x)), x, 0.5).to_float())
```

## Repository map

```
FINAL_REPORT.md        plain-language report, full 34-criterion table, limits, commands
NEW_MATH_SPEC.md       canonical spec: numbers, forms, laws, additive clauses 1-3
AXIOMS.md              pointer to NEW_MATH_SPEC.md only
LIMITS.md              literal impossibilities, theorem reasons, measured gaps
RESULTS.md             generated 18 + 16 table with maneuver/axiom column
CHECKPOINT_01.md       first 6-hour-gate checkpoint (1M cases)
CHECKPOINT_02.md       real 10M-case gate (families, runtime, zero failures)
BRANCH_AUDIT.md        per-helper branch counts, branchless opt-in trade-off, guardrail experiments
CYCLE_TIMING.md        CPU TSC cycles/call for helpers, FMA vs no-FMA, uniform vs mixed add
GPU_OR_LANES.md        software Vulkan (lavapipe, not a hardware GPU) run and AVX2 lane benchmark
Z3_IEEE_PROOFS.md      600 s bounded binary64 fpa2bv queries (all unknown/timeout)
EXACT_1E8.md           1e8 exact-dyadic test for TwoSum and normalization (tested, not proved)
COST_REALITY.md        div/log cost variants and baseline ratios
Z3_PROOF.md            bounded Z3 SMT results and honest scope
PERF_ACCOUNTING.md     compiled vs baseline metrics and sample scene bytes
ROADMAP.md             next engineering pieces; next checkpoint number
results.json           machine-readable metrics from the last run
halo/
  scalar.py            Halo numbers, TwoSum/TwoProd, order/floor/mod
  elementary.py        fixed-schedule exp/log/sin/cos/root
  quadrature.py        fixed Gauss-Legendre constants (4/8/16)
  form.py              hash-consed form DAG and bounded rewrites
  evaluate.py          graded evaluator
  jet.py               Taylor jets, limits, derivatives
  interval.py          interval enclosures and Lipschitz bounds
  cost.py              static ops/depth/registers/ILP/FMA model
  pretty.py            readable printer with shared lets
  serialize.py         compact JSON DAG round trip
  invert.py            symbolic inverse by algebra laws
  jnd.py               equiv_JND threshold axiom (acceptance/pruning only)
  certified.py         certified graded remainder bounds for primitives
  certified_quad.py    graded quadrature bounds for C^{2n} test integrands
  branch_audit.py      disassembly-derived per-helper branch audit
  fma.py               FMA contraction pass
  egraph.py            bounded e-graph rewriting (trig, factoring, dist, FMA)
  integrate.py         symbolic antiderivative rule set
  backend.py           flat compiled C backend, FMA gate, division probe
tests/
  helpers.py           90-digit Decimal references and tree/branch helpers
  criteria_weak.py     W01–W18 checks
  criteria_strength.py S01–S16 checks
  harness.py           runner and result records
tools/
  run_all.py           run suite, write results.json, regenerate RESULTS.md
  make_results.py      RESULTS.md generator (maneuver/axiom mapping)
  checkpoint.py        real 1M/10M gate script
  branch_audit.py      write BRANCH_AUDIT.md from disassembly counts
  cycle_bench.py       compile/run C TSC benchmark, write CYCLE_TIMING.md
  cost_reality.py      write COST_REALITY.md from compiled before/after costs
  perf_accounting.py   write PERF_ACCOUNTING.md (metrics + sample scene bytes)
  z3_proof.py          optional Z3 bounded SMT proofs, write Z3_PROOF.md
  final_report.py      write FINAL_REPORT.md from results.json + measured tables
```

## Baseline status (read the evidence, not just the verdict)

The current run is **22 met, 12 partial, 0 not_met** (`python3 tools/run_all.py`). The new S16 is met only for its claimed f32-class accuracy. The packed 16-byte integer-mantissa type (`halo/intrep.py`, `INTREP.md`) is now the default scalar arithmetic path (`INTREP_DEFAULT=True`; add 67.4 cycles/lane vs limit 68.9 at -O3 64 lanes); `compile_backend` now emits the packed 16-byte path for primitives and composite forms, with 0 branches in the packed audit at -O2 and -O3 (remaining branch list empty). Coq now proves the full binary64 TwoSum error identity and residual 0.5 ulp bound (`Z3_IEEE_PROOFS.md`), while S10 stays partial because interval/quadrature certificates remain non-proof-assistant. Highlights:

- **Met with scope:** shared substructure, expression-swell control, no
  overflow/underflow in the reference model, removable analytic singularities,
  no SFU calls in the elementary evaluator, readable/audited output, balanced
  critical paths, perturbation and parametric edits, scale invariance for
  formulas, affine and second-order linear recurrence closure without drift,
  symbolic invertibility for the implemented core, compact scene bytes, flat
  compiled scalar primitives (W02), bounded e-graph rewriting with a real FMA
  guardrail gate (S11), and graded computed certificates with quadrature
  certificates on the C^{2n} test set (W18).
- **Partial (real mechanism, named gap):** non-elementary roots/integrals as
  explicit new primitives (quadrature certified only for C^{2n} test integrands
  with a supplied derivative bound; not in compiled backend), nonlinear
  recurrence collapse (linear only; logistic raises NoClosedFormError; W04 records 10k-step logistic error growth), discrete ops (lattice
  laws hold; exact floor/mod are not polynomial), global canonical minimality
  (bounded normalizer + bounded e-graph only), arbitrary precision cancellation
  (106-bit cap), inherent conditioning, automatic early exit,   proof-assistant proof and non-smooth interval bounds, compiled branchless lockstep
  (opt-in `h_add_bl`/`h_norm_bl` are branchless and ran on software Vulkan
  (lavapipe, not a hardware GPU), but after the bit-level rebuild still cost
  more instructions (`h_norm_bl` 138/0 vs 112/18; `h_add_bl` 274/0 vs 184/25;
  see `BRANCHLESS_NORM.md`); the packed default composite path is 0-branch, but the Vulkan run is software llvmpipe/lavapipe; hardware GPU warp timing was not measured) and worst-case cycle timing, exact register spill, symbolic
  antiderivatives beyond the implemented rule set, and conservation identities
  not symbolically reduced to exact constants. Bounded SMT checks (Z3) prove
  the core TwoSum error identity, a p=8 normalization model and branchless-add
  control flow; eight bounded binary64 fpa2bv queries at 600 s each were
  unknown, and the 1e8 exact-dyadic test had 0 mismatches but is tested, not
  proved. Coq 8.18 + Flocq 4.1.3 were installed and `coq/twosum.v` proves only
  a reduced exact-real TwoSum model (partially proved); the full binary64
  IEEE proof is still not done. None is a full binary64 or proof-assistant proof.

Every gap has a theorem or a measured example in `LIMITS.md`, and a proposed
work item in `ROADMAP.md`.

## Rules for a later session

1. Every numeric claim must come from a run and be written to `results.json` /
   `RESULTS.md` by `tools/run_all.py`.
2. Do not add hidden loops, LUTs or opaque special functions to fake a
   closed form. If a new primitive is needed, write its law and its fixed
   schedule first.
3. Keep literal impossibilities in `LIMITS.md`; do not rename them as "met".
4. Do not hand-edit generated tables. Add or fix a check, then rerun.
