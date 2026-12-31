(* Coq proofs for TwoSum exactness.
 *
 * Coq 8.18.0, Flocq 4.1.3 (project-local .gpu/coqroot).
 *
 * Part 1 (below): the earlier reduced exact-real model.
 * Part 2 (end of file): full binary64 TwoSum error identity and residual
 * (normalization) bound, stated with Flocq binary64, B2R and round.
 *
 * Proved in Part 2:
 *   - b64_format: finite binary64 values are generic_format with FLT_exp (-1074) 53.
 *   - choice_sym_E: round-to-nearest-even tie choice is symmetric.
 *   - binary64_twosum_error_identity: a + b = x + y for all finite binary64
 *     x, y whose rounded sum is below 2^1024 (no overflow).
 *   - binary64_twosum_residual_bound: |b| <= 1/2 * ulp(a).
 * The identity uses Flocq Pff2Flocq.TwoSum_correct (copied locally as
 * coq/Pff2FlocqTS.v because the installed .vo needs Nat2Z_compat);
 * the bound uses Flocq Core.Ulp.error_le_half_ulp_round.
 * No lemma in Part 2 is left open / Admitted.
 *)
Require Import Coq.Reals.Reals.
Open Scope R_scope.

Definition twosum_s (a b : R) : R := a + b.
Definition twosum_bv (a b : R) : R := twosum_s a b - a.
Definition twosum_t1 (a b : R) : R := twosum_s a b - twosum_bv a b.
Definition twosum_t2 (a b : R) : R := a - twosum_t1 a b.
Definition twosum_t3 (a b : R) : R := b - twosum_bv a b.
Definition twosum_e (a b : R) : R := twosum_t2 a b + twosum_t3 a b.

(* The central lemma: in the exact-arithmetic model, the TwoSum error term
   equals the exact residual a + b - s. *)
Theorem twosum_error_identity :
  forall a b : R,
    twosum_e a b = a + b - twosum_s a b.
Proof.
  intros a b.
  unfold twosum_e, twosum_t2, twosum_t1, twosum_t3,
         twosum_bv, twosum_s.
  ring.
Qed.

(* The same identity written with the bit-level statement of TwoSum. *)
Lemma twosum_error_expanded :
  forall a b s bv t1 t2 t3 e : R,
    s = a + b ->
    bv = s - a ->
    t1 = s - bv ->
    t2 = a - t1 ->
    t3 = b - bv ->
    e = t2 + t3 ->
    e = a + b - s.
Proof.
  intros a b s bv t1 t2 t3 e Hs Hbv Ht1 Ht2 Ht3 He.
  subst. ring.
Qed.

(* Reduced normalization model: with no rounding, the normalized pair is the
   same real value (hi + lo) and the recomposed value is unchanged. *)
Definition norm_recompose (hi lo : R) : R := hi + lo.

Theorem normalization_value_identity :
  forall hi lo : R,
    norm_recompose hi lo = hi + lo.
Proof.
  intros hi lo.
  unfold norm_recompose.
  reflexivity.
Qed.

(* ===== Part 2: full binary64 TwoSum proof ===== *)
From Coq Require Import Reals Psatz.
From Flocq Require Import Core.Defs Core.Raux Core.FLT Core.Generic_fmt Core.Ulp Core.Round_NE Core.Zaux IEEE754.Binary IEEE754.Bits.
From Flocq.Prop Require Import Plus_error Sterbenz.
From CoqHalo Require Import Pff2FlocqTS.

Definition b64_fexp : Z -> Z := FLT_exp (-1074) 53.
Lemma b64_fexp_eq : SpecFloat.fexp 53 1024 = b64_fexp.
Proof. unfold SpecFloat.fexp, SpecFloat.emin, b64_fexp, FLT_exp. reflexivity. Qed.
Lemma b64_fexp_eq2 : SpecFloat.fexp 53 1024 = FLT_exp (-1074) 53.
Proof. unfold SpecFloat.fexp, SpecFloat.emin, FLT_exp. reflexivity. Qed.

Definition b64_round (x : R) : R := round radix2 (FLT_exp (-1074) 53) ZnearestE x.
Definition b64_a (x y : R) : R := b64_round (x + y).
Definition b64_x' (x y : R) : R := b64_round (b64_a x y - x).
Definition b64_dx (x y : R) : R :=
  b64_round (x - b64_round (b64_a x y - b64_x' x y)).
Definition b64_dy (x y : R) : R := b64_round (y - b64_x' x y).
Definition b64_b (x y : R) : R := b64_round (b64_dx x y + b64_dy x y).

Lemma b64_format : forall x : binary64,
  generic_format radix2 (FLT_exp (-1074) 53) (B2R 53 1024 x).
Proof.
  intros x.
  pose proof (generic_format_B2R 53 1024 x) as H.
  rewrite b64_fexp_eq2 in H.
  exact H.
Qed.

Lemma choice_sym_E : forall z : Z,
  (fun w : Z => negb (Z.even w)) z =
  negb ((fun w : Z => negb (Z.even w)) (Z.opp (Z.succ z))).
Proof.
  intros z.
  simpl.
  assert (Hp : Z.even (Z.opp (Z.succ z)) = negb (Z.even z)).
  { rewrite Z.even_opp, Z.even_succ, Z.negb_even.
    destruct (Z.even z); reflexivity. }
  rewrite Hp.
  destruct (Z.even z); reflexivity.
Qed.

Theorem binary64_twosum_error_identity :
  forall x y : binary64,
    @is_finite 53 1024 x = true -> @is_finite 53 1024 y = true ->
    (Rabs (b64_round (B2R 53 1024 x + B2R 53 1024 y)) < bpow radix2 1024)%R ->
    b64_a (B2R 53 1024 x) (B2R 53 1024 y) +
    b64_b (B2R 53 1024 x) (B2R 53 1024 y) =
    B2R 53 1024 x + B2R 53 1024 y.
Proof.
  intros x y Hx Hy Hov.
  unfold b64_a, b64_b, b64_x', b64_dx, b64_dy, b64_round.
  pose proof (@TwoSum_correct (-1074) 53 (fun z => negb (Z.even z))
               ltac:(lia) ltac:(lia) choice_sym_E
               (B2R 53 1024 x) (B2R 53 1024 y)
               (b64_format x) (b64_format y)) as H.
  exact H.
Qed.

Theorem binary64_twosum_residual_bound :
  forall x y : binary64,
    @is_finite 53 1024 x = true -> @is_finite 53 1024 y = true ->
    (Rabs (b64_round (B2R 53 1024 x + B2R 53 1024 y)) < bpow radix2 1024)%R ->
    (Rabs (b64_b (B2R 53 1024 x) (B2R 53 1024 y)) <=
       / 2 * ulp radix2 (FLT_exp (-1074) 53)
         (b64_a (B2R 53 1024 x) (B2R 53 1024 y)))%R.
Proof.
  intros x y Hx Hy Hov.
  assert (Hpg : FLX.Prec_gt_0 53) by (unfold FLX.Prec_gt_0; lia).
  pose proof (@error_le_half_ulp_round radix2 (FLT_exp (-1074) 53)
               (@FLT_exp_valid (-1074) 53 Hpg)
               (@FLT_exp_monotone (-1074) 53)
               (fun z : Z => negb (Z.even z))
               (B2R 53 1024 x + B2R 53 1024 y)) as He.
  assert (Hid := binary64_twosum_error_identity x y Hx Hy Hov).
  unfold b64_b, b64_a, b64_round in Hid.
  assert (Hb : b64_b (B2R 53 1024 x) (B2R 53 1024 y) =
      - (round radix2 (FLT_exp (-1074) 53)
           (Znearest (fun z : Z => negb (Z.even z)))
           (B2R 53 1024 x + B2R 53 1024 y) -
         (B2R 53 1024 x + B2R 53 1024 y))).
  { cbv delta [b64_b b64_a b64_round b64_dx b64_dy b64_x'] in *.
    apply Rplus_eq_reg_l with
      (r := round radix2 (FLT_exp (-1074) 53)
              (Znearest (fun z : Z => negb (Z.even z)))
              (B2R 53 1024 x + B2R 53 1024 y)).
    transitivity (B2R 53 1024 x + B2R 53 1024 y).
    - exact Hid.
    - ring. }
  rewrite Hb, Rabs_Ropp.
  unfold b64_a, b64_round.
  exact He.
Qed.
