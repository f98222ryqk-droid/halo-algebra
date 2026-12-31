# Z3_PROOF.md

Machine-checked SMT checks, not a proof-assistant development. Solver: Z3 5.5.0. Command: `python3 tools/z3_proof.py`.

| Statement | Result | Solver time (s) | Model / scope |
|---|---|---:|---|
| full binary64 FPA TwoSum (finite a,b; no underflow constraint modeled) | unknown | 3.0479 | Z3 FPA did not finish inside the time cap; not used as a proved result. |
| TwoSum error term exact (exact rationals, exact intermediate subtractions) | proved | 0.0008 | domain: bv=s-a, t1=s-bv, t2=a-t1, t3=b-bv, e=t2+t3 are exact; no-underflow assumption is explicit. |
| Normalized pair: hi+lo == exact and |lo| <= 0.5 ulp(hi) (p=8 dyadic model) | proved | 0.0019 | domain: N in [0,65535], E in [-4,4], round-to-nearest-even to p=8; u=2^(E-p)>0 symbolic. Not full binary64. |
| Branchless add equals branchy add (bounded 64-bit mask/select control-flow model) | proved | 0.3848 | domain: 64-bit hi/lo words, signed exponents in [-4,4]; full 64-bit masks checked against branch choices. Arithmetic after selection is a shared symbolic norm output; IEEE rounding is not modeled here. |

## Honest reading

- The unbounded binary64 FPA attempt returned **unknown** inside the time cap; no full binary64 proof is claimed.
- The three bounded-domain statements are **proved** (Z3 returned `unsat` for the negation) on the exact models stated in the table.
- The TwoSum proof assumes the intermediate subtractions are exact; that is the no-underflow/Sterbenz domain assumption.
- The normalized-pair proof uses a p=8 dyadic model with exponents in [-4,4]; it is a bounded model, not 53-bit binary64.
- The branchless-add proof checks the mask/select control-flow rewrite against the branch logic on bounded exponents with shared symbolic arithmetic; it does not model IEEE rounding.

## S10 effect

S10 stays **partial**. The SMT checks prove the core TwoSum error identity, the bounded normalization identity/bound, and branchy/branchless add control equivalence. Interval enclosures, quadrature certificates, non-smooth bounds and full 53-bit IEEE behavior are not proved by these SMT checks.
