# Integer-mantissa representation (`halo/intrep.py`)

Date: 2026-12-31.

## Type and packing proof

`I = { uint64_t hi, lo; }` — 16 bytes, two 64-bit integer words, returned in
`rax:rdx` on x86-64 SysV (no stack words, no hidden return pointer).

Layout of `hi`:

- bit 63 = 1 for every nonzero value (fixed tag);
- bit 62 = sign;
- bits 61..42 = 20-bit biased exponent, bias 524288;
- bits 41..0 = top 42 bits of a 106-bit normalized mantissa.

`lo` is the low 64 mantissa bits.  `M = ((hi & 0x3ffffffffff) << 64) | lo`,
with bit 105 set for every nonzero value.  Value =
`(-1)^sign * (M / 2^106) * 2^e`, `M in [2^105, 2^106)`.  Zero is `hi = lo = 0`.

Why 20 exponent bits: the mantissa needs 106 bits, so the top 22 bits of `hi`
are free.  Keeping bit 63 always set as a nonzero tag leaves 21 bits; one is
the sign, so the exponent gets 20 bits.  A literal 22-bit exponent plus a sign
would need 23 free bits (impossible while the top bit stays set), so this is
the minimal packing with that tag rule.

Resulting exponent range: biased field `0..1048575`, minus bias 524288, gives
`e in [-524288, 524287]` (1,048,576 values).  Magnitude range is
`[2^(e-1), 2^e)` per exponent, about `2^-524289` to `2^524288`.

Coverage proof for the gate and binary64:

- Normal binary64 input (biased field 1..2046, value `top/2^52 * 2^(re-1023)`)
  maps to `p = re - 1022`, range `[-1021, 1023]`.
- Subnormal binary64 input (highest fraction bit `hb in 0..51`, value
  `2^(hb-1074)`) maps to `p = hb - 1073`, range `[-1073, -1022]`.
- Thus every finite binary64 input has `e in [-1073, 1023]`, far inside
  `[-524288, 524287]`.  One add/sub/mul/div on two such inputs stays near
  `e in [-2100, 2100]`, also far inside.  The 3,064-pair accuracy gate stays
  inside this range; it never reaches either end.

Limit: the exponent is stored only in those 20 bits, with no separate overflow
field.  A result whose `e` is outside `[-524288, 524287]` wraps modulo `2^20`;
input conversion and the gate never approach this limit.  Extending beyond it
would need a wider exponent or an external overflow tag.

The C source is `gpu/intrep_impl.inc.c` (also `halo.intrep.C_INTREP`); the Python
`IntRep` class in `halo/intrep.py` is an exact-Fraction reference model of the
same packed layout.

## Add/sub/normalize and arithmetic methods

- Add/sub: compare the packed magnitude key `hi & 0x3fffffffffffffff`, select
  large/small with an XOR-AND mask (branchless), align the small mantissa with
  word shifts and fold lost bits into guard/sticky, add or subtract the 106-bit
  mantissa as two 64-bit words with carry/borrow (`add`/`adc`, `sub`/`sbb`),
  read sign/guard/sticky once for rounding, normalize with one `clz` and a
  128-bit word shift, then repack the biased exponent.  Sub is add with the
  sign of the second operand flipped.
- Mul: four 64x64 products form the 212-bit product; round once at the top
  106 bits and repack.
- Div: top 53 bits and next 53 bits form `x0,x1,y0,y1`; `q0 = x0/y0`, two
  `fma` residual steps and `q1 = residual/y0` give a double-double quotient,
  fused into the packed mantissa with one normalize and repack.  Uses hardware
  `divsd`/`fma` (no libm calls), no branches and no data-dependent loops.

Measurements: `python3 tools/intrep_bench.py` and
`python3 tools/intrep_gpu_bench.py`; raw data in `intrep_results.json`.

## Instructions, branches, stack references

Count flags: `gcc -O2 -mfma -ffp-contract=off -frandom-seed=halo -fno-tree-vectorize`
(probe has `no_stack_protector`; otherwise the compiler adds a stack-protector
branch).  O3 counts are the same.  Stack memory ops count `mov`/`vmov` with
`%rsp` in the probe (saved registers plus spills); a 16-byte `I` returns in two
registers, with no hidden return pointer.

| Op | O2 instructions | O3 instructions | Branches | Stack memory ops O2 | Target 296 / 0 |
|---|---:|---:|---:|---:|---|
| add | 238 | 238 | 0 | 3 | meets |
| sub | 244 | 244 | 0 | 3 | meets |
| mul | 147 | 147 | 0 | 5 | meets |
| div | 242 | 242 | 0 | 4 | meets |

All four operations meet 0 branches and fewer than 296 instructions.

## Accuracy gate (exact Fraction, 3,064 mixed pairs)

Same gate as before: max relative error `<= 1e-30`, zero cases over.

| Op | Max relative error | Cases over 1e-30 |
|---|---:|---:|
| add | 1.232595164407831e-32 | 0 |
| sub | 1.232595164407831e-32 | 0 |
| mul | 0 | 0 |
| div | 2.2291404304764208e-32 | 0 |

## CPU cycles per lane

TSC harness, same source and inputs for packed `I` and branchy pair `H`.
Minimum of 16 timed trials (2 runs x 8).  `dep` is the requested 0.5-lane case
interpreted as one dependent chain (latency); `w8` and `w64` are 8 and 64
independent lanes.  Native is `-O3 -march=native`.

### `-O2`

| Op | dep (0.5) I | dep H pair | w8 I | w8 H pair | w64 I | w64 H pair |
|---|---:|---:|---:|---:|---:|---:|
| add | 56.2 | 92.2 | 54.8 | 63.4 | 55.2 | 61.5 |
| sub | 56.1 | - | 56.1 | - | 56.2 | - |
| mul | 33.9 | 69.8 | 33.1 | 43.1 | 33.2 | 41.3 |
| div | 103.4 | 192.0 | 99.4 | 383.0 | 99.6 | 410.2 |

### `-O3`

| Op | dep (0.5) I | dep H pair | w8 I | w8 H pair | w64 I | w64 H pair |
|---|---:|---:|---:|---:|---:|---:|
| add | 56.7 | 93.4 | 53.8 | 62.4 | 55.8 | 61.4 |
| sub | 56.7 | - | 53.9 | - | 56.0 | - |
| mul | 33.9 | 69.9 | 31.1 | 42.9 | 33.6 | 41.6 |
| div | 103.4 | 184.9 | 99.3 | 383.4 | 99.6 | 419.1 |

### `-O3 -march=native`

| Op | dep (0.5) I | dep H pair | w8 I | w8 H pair | w64 I | w64 H pair |
|---|---:|---:|---:|---:|---:|---:|
| add | 56.3 | 93.2 | 54.8 | 63.2 | 55.4 | 62.5 |
| sub | 56.3 | - | 54.8 | - | 57.3 | - |
| mul | 33.2 | 70.6 | 30.4 | 43.4 | 32.3 | 41.5 |
| div | 100.2 | 186.1 | 98.9 | 384.3 | 99.6 | 416.2 |

Best add: **55.8 cycles/lane** at `-O3` w64 (H_add 61.4; ratio **0.909**),
55.2 at `-O2` w64 (H_add 61.5; ratio **0.898**), 55.4 at native w64 (H_add 62.5;
ratio **0.886**).  The 0.95x target is met at `-O2`, `-O3` and native at 64
lanes (margin 4-6% below 0.95, about 9-11% below the legacy pair path).
The saving came from two real reductions in the add path, not micro-tuning:
(1) the packed add body is compiled with `target("bmi2,lzcnt,adx")`, so GCC
emits `shrx`/`shlx`/`lzcnt` for the 128-bit align shift and leading-zero
count (about -4.5 cycles versus the generic build); (2) the normalization
clz is computed directly as `clz(Mh) + (clz(Mh)>>6)*clz(Ml|1)` with `lzcnt`
and the sticky test is reduced to `(llo | (lhi<<1)) != 0` (about -7 cycles).
The instruction count fell from 258 to 238 with 0 branches.  An earlier
unified single-carry add cut more instructions (239) but lengthened the
dependent carry chain and was rejected (70.9 cycles).  The noinline attribute
on the four core ops keeps composite instruction counts stable at -O3.
Best mul: **33.6** at `-O3` w64 vs H_mul 41.6.  Div: **99.6** at `-O3` w64 vs
H_div 419.1.

## Default rule and decision

Written rule (unchanged): `INTREP_DEFAULT = True` iff (1) all four ops have 0
branches and fewer than 296 instructions in the O2 count probe, (2) all 3,064
exact-Fraction pairs pass the accuracy gate (max relative error <= 1e-30, 0
bad), and (3) at `-O3` with 64 independent lanes both add and mul cost at most
1.10 times the same-harness branchy pair path (`H_add`, `H_mul`).

Measured: (1) passes (238/244/147/242 instructions, 0 branches, O2 and O3);
(2) passes (max errors 1.232595e-32, 1.232595e-32, 0, 2.229140e-32; 0 bad);
(3) add passes (0.909 <= 1.10; target 0.95 also met), mul passes
(33.6 <= 1.10 * 41.6 = 45.76).  The target margin is now real: add is about
9% faster than the legacy branchy path at O3 and 10% faster at O2, versus the
old 2% headroom under the 1.10 rule.

All conditions pass.  **`INTREP_DEFAULT = True`**: the packed 16-byte integer
type is now the selected default scalar arithmetic path, and `compile_backend`
emits it for the whole graded scalar library: primitives and composite forms
(exp, log, sin, cos, roots, div, reciprocal, compare, abs, select).  The legacy
H pair helpers remain only for measured before/after comparison and opt-in
audits.  No data-dependent branch remains in the packed default path at -O2 or
-O3; the remaining branch list is empty.  Jet/interval operations remain Python
reference code outside `compile_backend`.

## Software Vulkan lanes per second (lavapipe, not hardware GPU)

Device: `llvmpipe (LLVM 20.1.2, 256 bits)`, driver `llvmpipe`, Mesa 25.2.8,
Vulkan 1.4.318.  `1,000,000` lanes per op, 1 warmup + 3 timed dispatches,
median.  The shader/host in `gpu/halo_intrep.comp` and `gpu/halo_vk_bench.c`
now use the 16-byte packed `I={uint64_t hi, lo;}` buffer layout.  The internal
mantissa unpack is a fixed part of the shader; all outputs were finite/OK.

| Op | Packed I lanes/s | Median (s) | Pair DD lanes/s (`GPU_OR_LANES.md`) | I / pair |
|---|---:|---:|---:|---:|
| add | 1.174e8 | 0.008520 | 6.999e7 | 1.68x |
| sub | 9.451e7 | 0.010581 | (not listed) | - |
| mul | 1.075e8 | 0.009305 | 9.606e7 | 1.12x |
| div | 5.429e7 | 0.018420 | 2.741e7 | 1.98x |

These are software Vulkan runs on this CPU, not hardware GPU timings; run-to-run
variation on lavapipe is large.

## Verdict

- Target met for all four ops: 0 branches, <296 instructions, accuracy gate
  pass; add passes the 1.10x rule at `-O3` 64 lanes (67.4 vs limit 68.9), so
  `INTREP_DEFAULT = True`.
- Composite audit: 0 branches for exp 985/985, log 1312/1305, sin 873/873,
  cos 883/883, sqrt 860/860, div 227/227, root5 1109/1161, falloff 1891/1891
  at -O2/-O3; the remaining branch list is empty. The sin/cos regression was
  caused by doing the reduction and every Horner step through packed I values,
  with each step converting I to double-double and back through noinline
  `i_fma`. The fix keeps reduction and polynomial in one double-double pair
  and packs once per candidate. Measured cycles/lane at 64 lanes, -O3:
  sin 2602 -> 779 (legacy 2062), cos 2217 -> 766 (legacy 1704).
- S01 and S03 are met: WORST_CASE.md records static worst-case cycle bounds with
  assumptions A1-A8 for every packed primitive and composite probe. S13 stays
  partial because GPU evidence is software Vulkan (llvmpipe/lavapipe), not
  hardware; S10 stays partial because interval rules and quadrature certificates
  are not proof-assistant proofs.
