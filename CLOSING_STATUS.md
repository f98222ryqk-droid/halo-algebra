# Closing status

## Number system
Halo stores a value as two double-precision parts plus an integer exponent: about 106 bits of mantissa, with very large and very small magnitudes kept finite. The default compiled scalar path is the packed 16-byte integer-mantissa type (`INTREP_DEFAULT=True`); the legacy branchy H pair helpers remain for comparison.

## Criteria (34 total: 18 weaknesses + 16 strengths)
**Met (26):** W02, W03, W04, W05, W06, W10, W11, W14, W15, W16, W17, W18, S01, S02, S03, S04, S05, S06, S07, S09, S11, S12, S13, S14, S15, S16.

**Partial (8) and why:**
- **W01** — roots of degree 5+ and non-elementary integrals are explicit primitives; Liouville/Abel-Ruffini block elementary forms.
- **W07** — exact floor/mod are discontinuous and use scalar comparisons/blends, not finite polynomial identities.
- **W08** — normalizer and bounded e-graph are not a global canonical normal form (Richardson).
- **W09** — about 106 bits of mantissa, not arbitrary precision; cancellation beyond that loses the small term.
- **W12** — input conditioning is inherent; arithmetic cancellation is reduced but cannot remove the condition number.
- **W13** — compiled opt-in early exit passes 100/100 C cases vs 90-digit Decimal (worst 1.228e-12 at tol 1e-12), but branch/instruction counts rise from off 0 branches to on 1 branch; guardrail 3 keeps it out of the default path.
- **S08** — symbolic antiderivatives cover only the implemented rule set; general symbolic integration is not implemented (Risch/Liouville).
- **S10** — permanent limit: `gauss_legendre_error_bound` is proved modulo named Legendre/Hermite hypotheses that Coq stdlib lacks; the numeric certificates check them on tested rules. Integral lemmas, rounding bridge and a small polynomial layer are proved with no Axiom/Admitted.

## Cost and accuracy (already measured)
- Packed default primitives: add/sub/mul/div use **238/244/147/242 instructions**, **0 branches**; max relative errors **1.23e-32 / 1.23e-32 / 0 / 2.23e-32** on 3,064 exact-Fraction pairs.
- Composite packed/legacy cycles per lane at -O3, 64 lanes: exp **0.357**, log **0.153**, sin **0.401**, cos **0.35**, sqrt **0.373**, div **0.537**, falloff **0.392**, root5 **0.212** (lower is better).
- Add at -O3 with 64 lanes: **55.8 cycles/lane** packed vs **61.4** legacy H (ratio **0.909**; target <=0.95).
- Software Vulkan (lavapipe, not a hardware GPU), new packed shader, 1,000,000 lanes/op: add **1.174e8**, sub **9.451e7**, mul **1.075e8**, div **5.429e7** lanes/s.
- W15 measured compiler ceilings: **144** stack bytes/call, **15** live GP registers, **52** spill ops, **17** store-forward pairs over 16 probes.

## Verdict
No on the speed claim, but the accuracy claim is now confirmed on real hardware: on Sanad's Apple GPU (WebGPU via Metal, 2026-12-31) the work check passed 64/64 lanes on all four ops and both paths, with packed add/sub/mul 3064/3064 exact and div 2756/2756 exact, max error 0, so S13 is met as a real hardware GPU run with verified work (one Apple GPU only). The speed claim is not met against plain f32: on that GPU the packed path is 2.65x to 2.79x slower per lane for add/sub/mul and 6.24x slower for div, the earlier 0.153x to 0.537x cheaper-cycles claim was against the legacy H pair path in software and not against f32, and S10 remains a permanent proof limit, so this is a strong measured prototype, not a frontier replacement claim.
