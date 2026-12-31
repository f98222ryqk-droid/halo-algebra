# Z3_IEEE_PROOFS.md

Bounded binary64 IEEE queries with `fpa2bv` / bit-blast, run with Z3 5.5.0. Engine: `SolverFor('QF_FPBV')` (Z3's floating-point-to-bitvector and bit-blast path). Every query has a 600 s wall-time budget.

| Query | Result | Wall time (s) | Budget (s) | Stated domain and property |
|---|---|---:|---:|---|
| `two_sum_full` | unknown (reason: timeout) | 600.596 | 600 | TwoSum exactness; binary64 finite normal a,b; exponent field [1022,1026] (|a|,|b| in [0.5,32)); all signs and gaps |
| `norm_bound_full` | unknown (reason: timeout) | 600.557 | 600 | TwoSum exactness AND |e| <= 0.5 ulp(s); exponents a,b in [1022,1026], s in [1022,1027]; all signs and gaps |
| `two_sum_case_same_pos_gap_le5` | unknown (reason: timeout) | 600.381 | 600 | Case split both positive, exponent-field gap 0..5: TwoSum exactness AND |e| <= 0.5 ulp(s); a,b exponent field [1022,1032] (|a|,|b| in [0.5,1024)), s field [1022,1033] |
| `two_sum_case_same_pos_gap_ge6` | unknown (reason: timeout) | 600.488 | 600 | Case split both positive, exponent-field gap 6..10: TwoSum exactness AND |e| <= 0.5 ulp(s); a,b exponent field [1022,1032] (|a|,|b| in [0.5,1024)), s field [1022,1033] |
| `two_sum_case_same_neg_gap_le5` | unknown (reason: timeout) | 600.208 | 600 | Case split both negative, exponent-field gap 0..5: TwoSum exactness AND |e| <= 0.5 ulp(s); a,b exponent field [1022,1032] (|a|,|b| in [0.5,1024)), s field [1022,1033] |
| `two_sum_case_same_neg_gap_ge6` | unknown (reason: timeout) | 600.427 | 600 | Case split both negative, exponent-field gap 6..10: TwoSum exactness AND |e| <= 0.5 ulp(s); a,b exponent field [1022,1032] (|a|,|b| in [0.5,1024)), s field [1022,1033] |
| `two_sum_case_opp_gap_le5` | unknown (reason: timeout) | 600.516 | 600 | Case split opposite signs, exponent-field gap 0..5: TwoSum exactness AND |e| <= 0.5 ulp(s); a,b exponent field [1022,1032] (|a|,|b| in [0.5,1024)), s field [1022,1033] |
| `two_sum_case_opp_gap_ge6` | unknown (reason: timeout) | 600.522 | 600 | Case split opposite signs, exponent-field gap 6..10: TwoSum exactness AND |e| <= 0.5 ulp(s); a,b exponent field [1022,1032] (|a|,|b| in [0.5,1024)), s field [1022,1033] |

## Honest reading

- A `proved` row means Z3 returned `unsat` for the negation on the stated bounded domain.
- An `unknown` row means the solver gave up at the stated budget (usually `timeout`); it is not a proof and not a counterexample.
- A `counterexample` row would mean Z3 returned `sat`; that would refute the statement on the stated domain.
- These queries use binary64 IEEE arithmetic with normal inputs in a bounded exponent range; they do not prove the default double-double path for all finite binary64 inputs unless a row is `proved` on a domain that covers it.
- Empirical results on 1e8 pairs are in `EXACT_1E8.md`; tests are not proofs and do not upgrade any partial verdict.

## Coq proof (Coq 8.18.0 + Flocq 4.1.3)

Coq 8.18.0 and Flocq 4.1.3 are installed in the project-local `.gpu/coqroot`.
`coqc -Q coq CoqHalo coq/Pff2FlocqTS.v` and `coqc -Q coq CoqHalo coq/twosum.v`
both exit 0.

Proved in `coq/twosum.v` (Part 2), with Flocq `binary64` (from
`Flocq.IEEE754.Bits`), `B2R`, `Bplus`/`B2R`, and `round`:

- `b64_format`: every finite `binary64` value is `generic_format radix2
  (FLT_exp (-1074) 53)` (from Flocq `generic_format_B2R`).
- `choice_sym_E`: round-to-nearest-even tie choice is symmetric.
- `binary64_twosum_error_identity`: for all finite `binary64` inputs `x, y`
  with no overflow (`|round(x+y)| < 2^1024`), the TwoSum values `a` and `b`
  satisfy `a + b = B2R x + B2R y`.  This uses Flocq
  `Pff2Flocq.TwoSum_correct`; the installed `Pff2Flocq.vo` needs a missing
  `Nat2Z_compat.vo`, so `coq/Pff2FlocqTS.v` is a local copy of that Flocq
  section with the two compatibility lemmas supplied and no change to the
  TwoSum proof.
- `binary64_twosum_residual_bound`: `|b| <= (1/2) * ulp(a)`, from Flocq
  `Core.Ulp.error_le_half_ulp_round`.

No lemma in Part 2 is left open or `Admitted`.  Part 1 keeps the earlier
reduced exact-real model (`twosum_error_identity`, `twosum_error_expanded`,
`normalization_value_identity`).

Scope note: the no-overflow hypothesis is included as the statement boundary;
the Flocq FLT_exp rounding identity itself does not need it.  Interval rules
and quadrature certificates in S10 are still computed certificates, not
proof-assistant proofs, so S10 stays partial with its Coq sub-goal now proved.

