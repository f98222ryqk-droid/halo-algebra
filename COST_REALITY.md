# COST_REALITY.md

Compiled with `gcc -O2 -mfma -ffp-contract=off -frandom-seed=halo`. The baseline double-double path is the
same form and grade compiled with `baseline=True`: unfused multiply/add and FMA nodes expanded to separate
multiply and add. The optimized path applies the guardrail-3 gate; when the gate rejects fusion, the reported
optimized count equals the baseline count.

## Before / after per primitive

| Primitive form | Before opt | Before baseline DD | After opt | After baseline DD | Opt/base after | FMA accepted after |
|---|---:|---:|---:|---:|---:|---|
| `add` | 178 | 178 | 178 | 178 | 1.00x | False |
| `mul` | 135 | 135 | 135 | 135 | 1.00x | False |
| `fma` | 413 | 413 | 413 | 413 | 1.00x | False |
| `div` | 2065 | 2065 | 963 | 963 | 1.00x | False |
| `exp` | 986 | 1311 | 986 | 1311 | 0.75x | True |
| `log` | 3938 | 4006 | 2202 | 2202 | 1.00x | False |
| `sin` | 1507 | 2318 | 1507 | 2318 | 0.65x | True |
| `cos` | 1528 | 2319 | 1528 | 2319 | 0.66x | True |
| `root_5` | 2680 | 2680 | 1833 | 1833 | 1.00x | False |

The forms are the same as `PERF_ACCOUNTING.md`: `add` is `x+2`, `mul` is `x*1.5`, `fma` is `x*x+3`,
`div` is `1/(x+2)`, and `log` is `log(x+2)`.

## Are any primitives above 3x the baseline?

No. Every after opt/base ratio is at most 1.00x; the optimized path is never more than the same-form
baseline double-double path. Relative to the smallest core DD helper (`h_mul`, 135 instructions), the
expensive helpers are div, log, root_5, sin, cos and exp. The two named expensive primitives (`div`, `log`)
were selected for cheaper variants below.

## Cheaper variants tried and kept

### Division: fewer residual steps

- Why it was expensive: `h_div` repeated the residual correction sequence five times. Each step calls
  `h_sub`, `h_mul`, `h_norm`, `h_add` and contains `h_mul`/`h_norm` inlining, so the steps dominate the
  1861 instructions and 258 branches.
- Variant: keep the initial double quotient and **one** exact residual correction.
- Result: `h_div` **1861 -> 849 instructions**, **258 -> 127 branches**; `h_root2` 2781 -> 2054, `h_root5` 2673 -> 1826 (they call `h_div`). `h_log` also drops through its `h_div` call.
- Error gate: 7400 exact rational quotients, max relative error 5.916e-33, within 1e-30: 7400/7400 (gate is < 1e-30). Kept: instruction count strictly lowered under guardrail 3 and the error gate passes.
- Scope: this is the measured exact-quotient test set, not a universal rounding proof.

### Logarithm: shorter series at grade 3 (rejected)

- Why it was expensive: `h_log` evaluates the atanh series with unrolled `h_mul`/`h_fma` terms;
  16 terms at grade 3 plus its internal `h_div` dominated the count.
- Variant tried: grade 3 `_LOG_TERMS` 16 -> 12, 13, 14 or 15 (grade 1: 8, grade 2: 12, grade 4: 22 unchanged).
- Result: all shorter variants were rejected, so the default stays at 16 terms. 12 terms lowered compiled
  instructions (for example `log(x)` 2066 vs 2225 at 16 terms) and passed W18, but it failed the S09
  inverse round-trip gate (`worst < 1e-25`) because grade-3 log error rose to 2.537e-19. Variants 14 and 15
  raised the `log(x+2)` form count above the 16-term count (2264 and 2320 vs 2202) after the `h_div` change.
- Default result after reverting the series length: `h_log` **3808 -> 2250 instructions**, **439 -> 223 branches** (all
  from the `h_div` residual-step change); compiled `log(x+2)` 3938 -> 2202 instructions.

## Primitive cheaper than the baseline double-double path

- Cheaper (strictly fewer instructions than same-form baseline): **exp, sin, cos** (FMA accepted).
- Equal to baseline (gate rejected fusion or no FMA rewrite): **add, mul, fma, div, log, root_5**.
  Here `log` is the `log(x+2)` form; its fusion was rejected after the changes, so it equals its 2202 baseline
  (still below its before count 3938). The direct `log(x)` form is 2225 vs 3301 baseline and is accepted.
- No primitive is more expensive than its same-form baseline.

## Helper instruction / branch counts

| Helper | Before (instr, branches) | After (instr, branches) |
|---|---:|---:|
| `h_div` | 1861, 258 | 849, 127 |
| `h_log` | 3808, 439 | 2250, 223 |
| `h_root2` | 2781, 307 | 2054, 218 |
| `h_root5` | 2673, 247 | 1826, 138 |

