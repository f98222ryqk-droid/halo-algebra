# EXACT_1E8.md

**Result label: tested on 1e8 cases, not proved.** This file reports an exact
empirical test. It does not upgrade any partial verdict and it is not a proof.

## Command

```bash
python3 tools/exact_1e8.py 100000000
```

The tool builds and runs `gpu/exact_1e8.c` (generated from `halo/backend.py`'s
`C_COMMON + C_BRANCHLESS` plus `gpu/exact_1e8_tail.c`) with
`gcc -O3 -mavx2 -mfma -ffp-contract=off -frandom-seed=halo`.

## Raw numbers

- Pairs tested: **100,000,000**
- Wall time: **76.786 s**
- Throughput: **1,302,320 pairs/s**
- Category count: 8 categories x 12,500,000 pairs
- `TwoSum` exact identity mismatches: **0**
- Normalization exact-value mismatches: **0**
- Normalization bound `|lo| <= 0.5 ulp(hi)` violations: **0**
- Non-finite outputs: **0**
- Non-representable exact-reference cases: **0**

| Category | Pairs | TwoSum bad | Norm bad | Bound bad |
|---|---:|---:|---:|---:|
| 0 random normal, exponent [-500,500] | 12,500,000 | 0 | 0 | 0 |
| 1 zero + random normal | 12,500,000 | 0 | 0 | 0 |
| 2 random normal + zero | 12,500,000 | 0 | 0 | 0 |
| 3 zero + zero | 12,500,000 | 0 | 0 | 0 |
| 4 equal exponents, random signs | 12,500,000 | 0 | 0 | 0 |
| 5 far-gap A bigger, gap 54..950 | 12,500,000 | 0 | 0 | 0 |
| 6 far-gap B bigger, gap 54..950 | 12,500,000 | 0 | 0 | 0 |
| 7 opposite signs, equal exponent | 12,500,000 | 0 | 0 | 0 |

## What is checked

For each pair `(a, b)`:

1. `TwoSum`: `two_sum(a, b, &s, &e)`; exact check `a + b == s + e` in exact dyadic arithmetic.
2. Normalization: `h_norm_bl(a, b, 0)`; exact check `(r.hi + r.lo) * 2^r.e == a + b`,
   and bound check `|r.lo| <= 0.5 ulp(r.hi)` (zero result requires `r.lo == 0`).

Domain: finite normal binary64 values (or zero) with unbiased exponent in
[-500, 500], plus the structured categories above; no NaN, infinity or
underflow. A separate exploratory 1,000,000-case run with raw double gaps
1023..1522 had 0 TwoSum mismatches but normalization lost the scaled low term
when it underflowed double; those far pairs are outside the stated no-underflow
normalization domain and are not part of the 1e8 result above.

## Exact reference and `fractions.Fraction`

The 1e8 loop uses exact signed big-integer arithmetic at a fixed binary scale
(2^-1200, 40 x 64-bit limbs). For dyadic values this is the same exact rational
arithmetic as `fractions.Fraction`; it is compiled so that 1e8 cases are
feasible. The first 5,000 emitted cases were re-checked independently with
Python `fractions.Fraction` (`tools/exact_fraction_check.py`):

```
FRACTION_CHECK 5000 0
```

0 mismatches in that 5,000-case `fractions.Fraction` re-check.
