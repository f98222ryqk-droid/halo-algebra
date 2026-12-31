(* Directed-rounding bridge from the exact-real nextafter rule used by
   halo/rounding.py to Flocq directed rounding.

   PROVED: nextafter_up_ge, nextafter_down_le,
           nextafter_up_to_flocq_binary64, nextafter_down_to_flocq_binary64,
           binary64_zero_generic, binary64_subnormal_generic.
   No axioms and no Admitted.

   Case coverage:
   - exact real result already a float: round_generic, exact endpoint, no nextafter.
   - normal y >= 0 and candidate r in (y, succ y]: round_UP_plus_eps.
   - normal y < 0 and candidate r in (y, succ y]: round_UP_plus_eps plus
     pred_plus_ulp (distance to succ is one ulp of pred(-y)).
   - zero/subnormal: Flocq FLT format with emin=-1074, precision 53 includes
     zero and gradual underflow.  Zero is generic_format_0; any binary64
     subnormal is FLT_format and therefore generic_format_FLT.  succ/pred
     move to the smallest positive/negative subnormal and pred(0)=0, so the
     same theorems cover these cases.  No case remains open.
*)
From Coq Require Import Reals.
From Coq Require Import micromega.Lra.
From Coq Require Import micromega.Lia.
From Flocq Require Import Core.Zaux Core.Raux Core.Generic_fmt Core.Ulp Core.FLT.
Open Scope R_scope.

Lemma nextafter_up_ge :
  forall (beta : Zaux.radix) (fexp : Z -> Z) (y r : R),
    Valid_exp fexp ->
    generic_format beta fexp y ->
    y <= r ->
    r <= succ beta fexp y ->
    (r = y -> round beta fexp Zceil r = y) /\
    (y < r -> round beta fexp Zceil r = succ beta fexp y).
Proof.
  intros beta fexp y r Hf Hy Hyr Hrs.
  split.
  - intros Hry. subst r.
    apply round_generic; auto with typeclass_instances.
  - intros Hlt.
    set (eps := r - y).
    assert (Heps0 : 0 < eps) by (unfold eps; lra).
    assert (Hbound : eps <=
      (if Rle_bool 0 y then ulp beta fexp y
       else ulp beta fexp (pred beta fexp (- y)))).
    { destruct (Rle_or_lt 0 y) as [Hpos|Hneg].
      - rewrite Rle_bool_true; auto.
        rewrite succ_eq_pos in Hrs; auto.
        unfold eps; lra.
      - rewrite Rle_bool_false; auto.
        assert (Hsy : succ beta fexp y = - pred beta fexp (- y)).
        { pose proof (succ_opp beta fexp (- y)) as Hso.
          rewrite Ropp_involutive in Hso. exact Hso. }
        assert (Hzpos : 0 < - y) by lra.
        assert (Hgen : generic_format beta fexp (- y)).
        { apply generic_format_opp; exact Hy. }
        assert (Hpu := pred_plus_ulp beta fexp (- y) Hzpos Hgen).
        rewrite Hsy in Hrs.
        unfold eps; lra. }
    assert (Hround := round_UP_plus_eps beta fexp y Hy eps (conj Heps0 Hbound)).
    replace r with (y + eps) by (unfold eps; ring).
    exact Hround.
Qed.

Lemma nextafter_down_le :
  forall (beta : Zaux.radix) (fexp : Z -> Z) (y r : R),
    Valid_exp fexp ->
    generic_format beta fexp y ->
    pred beta fexp y <= r ->
    r <= y ->
    (r = y -> round beta fexp Zfloor r = y) /\
    (r < y -> round beta fexp Zfloor r = pred beta fexp y).
Proof.
  intros beta fexp y r Hf Hy Hpr Hry.
  assert (Hyneg : generic_format beta fexp (- y)).
  { apply generic_format_opp; exact Hy. }
  assert (Hcond1 : - y <= - r) by lra.
  assert (Hcond2 : - r <= succ beta fexp (- y)).
  { pose proof (succ_opp beta fexp y) as Hso.
    rewrite Hso; lra. }
  assert (Hup := nextafter_up_ge beta fexp (- y) (- r) Hf Hyneg Hcond1 Hcond2).
  split.
  - intros Hry'. subst r.
    apply round_generic; auto with typeclass_instances.
  - intros Hlt.
    destruct Hup as [_ Hup'].
    assert (Hlt' : - y < - r) by lra.
    assert (Hdn := round_DN_opp beta fexp (- r)).
    rewrite Ropp_involutive in Hdn.
    rewrite Hdn, Hup'; auto.
Qed.

Definition binary64_fexp : Z -> Z := FLT_exp (-1074) 53.

Theorem nextafter_up_to_flocq_binary64 :
  forall r y : R,
    generic_format radix2 binary64_fexp y ->
    y <= r ->
    r <= succ radix2 binary64_fexp y ->
    (r = y -> round radix2 binary64_fexp Zceil r = y) /\
    (y < r -> round radix2 binary64_fexp Zceil r = succ radix2 binary64_fexp y).
Proof.
  intros r y Hy Hyr Hrs.
  assert (Hv : Valid_exp binary64_fexp) by (apply FLT_exp_valid; unfold FLX.Prec_gt_0; lia).
  exact (nextafter_up_ge radix2 binary64_fexp y r Hv Hy Hyr Hrs).
Qed.

Theorem nextafter_down_to_flocq_binary64 :
  forall r y : R,
    generic_format radix2 binary64_fexp y ->
    pred radix2 binary64_fexp y <= r ->
    r <= y ->
    (r = y -> round radix2 binary64_fexp Zfloor r = y) /\
    (r < y -> round radix2 binary64_fexp Zfloor r = pred radix2 binary64_fexp y).
Proof.
  intros r y Hy Hpr Hry.
  assert (Hv : Valid_exp binary64_fexp) by (apply FLT_exp_valid; unfold FLX.Prec_gt_0; lia).
  exact (nextafter_down_le radix2 binary64_fexp y r Hv Hy Hpr Hry).
Qed.

Lemma binary64_zero_generic :
  generic_format radix2 binary64_fexp 0.
Proof. apply generic_format_0. Qed.

Lemma binary64_subnormal_generic :
  forall x : R,
    FLT_format radix2 (-1074) 53 x ->
    generic_format radix2 binary64_fexp x.
Proof.
  intros x Hx. unfold binary64_fexp.
  now apply generic_format_FLT.
Qed.
