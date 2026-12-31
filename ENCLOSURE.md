# Enclosure Report (W04)
Mean-value interval for one smooth map step: f(X) is enclosed by f(m) + f'(X) (X - m), with m the midpoint of X. All interval endpoints are outward-rounded float64 values. For the logistic map the rule is also wired into `halo.interval.interval_eval` for `iterate` nodes.
## Validation against exact rationals
- Logistic map x_(k+1)=3.7 x_k (1-x_k), x0=1/5: exact Fraction orbit over 16 steps is inside the mean-value enclosure at every step: **True**. Step-16 width 1.69642e-13.
- Damped Duffing oscillator (symplectic Euler h=1/100, c=1/10, a=1/2, x0=1/5, v0=0): exact Fraction orbit over 10 steps is inside the vector mean-value enclosure at every step: **True**.

## Logistic map widths (start interval = float 0.2 point)
| step | enclosure width |
|---:|---:|
| 1 | 3.33067e-16 |
| 2 | 6.66134e-16 |
| 4 | 2.66454e-15 |
| 8 | 5.88418e-15 |
| 16 | 1.69642e-13 |

Failure: first step with width >= 1 (enclosure no longer local) is **N=88** with width 3.04132; from exact-rational start N=88, width 3.04132. Geometric mean width growth over steps 1..N-1: **1.506x per step** (ln = 0.4097). At/after N the interval covers the full unit range and grows to pinf. Caller action: refuse the enclosure claim for n >= N, or fall back to a validated high-precision path (exact rationals for small n; arbitrary-precision decimal with an explicit error budget beyond that).
- Width at step 1: 3.33067e-16; step 16: 1.69642e-13.

## Damped nonlinear oscillator widths (1000 steps)
State (x,v): x'=x+h v, v'=v+h(-x-c v-a x^3). Start interval: rational 1/5 for x (one ulp), point 0 for v.
| step | width x | width v | max width |
|---:|---:|---:|---:|
| 1 | 2.77556e-17 | 1.30104e-18 | 2.77556e-17 |
| 10 | 7.77156e-16 | 7.63278e-17 | 7.77156e-16 |
| 100 | 8.74301e-15 | 7.79932e-15 | 8.74301e-15 |
| 500 | 6.01401e-13 | 5.78287e-13 | 6.01401e-13 |
| 1000 | 7.19063e-11 | 6.91615e-11 | 7.19063e-11 |

The oscillator enclosure stays finite and narrow through 1000 steps (max width 7.19063e-11); growth from step 1 to 1000 is **40.12x per checkpoint interval** (1.015x per step). The damping keeps the variational growth slow; no refusal boundary is reached in 1000 steps.

## Scope and limits
- The one-step rule needs a differentiable step; non-smooth steps still raise `IntervalError` through `differentiate`.
- The enclosure is a computed interval certificate in float64 with outward rounding; it is not a proof-assistant theorem.
- Chaotic maps amplify width; the logistic enclosure is valid only while finite/narrow. The failure boundary above is the caller's stop/fallback point.
