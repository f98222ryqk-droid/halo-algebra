(* Self-contained Riemann-integral lemmas for S10.
   No axioms and no Admitted.  These discharge the integral premises of
   coq/gauss_legendre.v by using the Coq standard Riemann integral. *)
From Coq Require Import Reals.
From Coq Require Import Integration.
From Coq Require Import micromega.Lra.
Open Scope R_scope.

Lemma rint_ext : forall (a b : R) (f g : R -> R)
    (Hf : Riemann_integrable f a b) (Hg : Riemann_integrable g a b),
    a <= b ->
    (forall x : R, f x = g x) ->
    RiemannInt Hf = RiemannInt Hg.
Proof.
  intros a b f g Hf Hg Hab Heq.
  apply RiemannInt_P18; auto.
Qed.

Lemma rint_add : forall (a b : R) (f g : R -> R)
    (Hf : Riemann_integrable f a b) (Hg : Riemann_integrable g a b)
    (Hfg : Riemann_integrable (fun x => f x + g x) a b),
    a <= b ->
    RiemannInt Hfg =
    RiemannInt Hf + RiemannInt Hg.
Proof.
  intros a b f g Hf Hg Hfg Hab.
  assert (Hfg' : Riemann_integrable (fun x => f x + 1 * g x) a b).
  { refine (@Riemann_integrable_ext
        (fun x => f x + g x) (fun x => f x + 1 * g x) a b _ Hfg).
    intros x _; ring. }
  (* rewrite the integrand proof to the linear-combination proof *)
  assert (Hsame : RiemannInt Hfg =
                  RiemannInt Hfg').
  { apply rint_ext; auto; intro x; ring. }
  rewrite Hsame.
  pose proof (@RiemannInt_P13 f g a b 1 Hf Hg Hfg') as HP.
  rewrite HP; ring.
Qed.

Lemma rint_const_mul : forall (a b c : R) (g : R -> R)
    (Hg : Riemann_integrable g a b)
    (Hcg : Riemann_integrable (fun x => c * g x) a b),
    a <= b ->
    RiemannInt Hcg = c * RiemannInt Hg.
Proof.
  intros a b c g Hg Hcg Hab.
  assert (Hlin : Riemann_integrable (fun x => 0 + c * g x) a b).
  { refine (@Riemann_integrable_ext
        (fun x => c * g x) (fun x => 0 + c * g x) a b _ Hcg).
    intros x _; ring. }
  assert (Hsame : RiemannInt Hcg =
                  RiemannInt Hlin).
  { apply rint_ext; auto; intro x; ring. }
  pose proof (@RiemannInt_P13 (fct_cte 0) g a b c
      (RiemannInt_P14 a b 0) Hg Hlin) as HP.
  pose proof (@RiemannInt_P15 a b 0 (RiemannInt_P14 a b 0)) as H0.
  eapply eq_trans; [exact Hsame|].
  transitivity (RiemannInt (RiemannInt_P14 a b 0) + c * RiemannInt Hg).
  { exact HP. }
  rewrite H0; ring.
Qed.

Lemma rint_mono : forall (a b : R) (f g : R -> R)
    (Hf : Riemann_integrable f a b) (Hg : Riemann_integrable g a b),
    a <= b ->
    (forall x : R, f x <= g x) ->
    RiemannInt Hf <= RiemannInt Hg.
Proof.
  intros a b f g Hf Hg Hab Hle.
  apply RiemannInt_P19; auto.
Qed.

Lemma rint_abs : forall (a b : R) (g : R -> R)
    (Hg : Riemann_integrable g a b),
    a <= b ->
    Rabs (RiemannInt Hg) <=
      RiemannInt (@RiemannInt_P16 g a b Hg).
Proof.
  intros a b g Hg Hab.
  apply RiemannInt_P17; auto.
Qed.

(* Aliases matching the named hypotheses of coq/gauss_legendre.v. *)
Definition integral_add := rint_add.
Definition integral_ext := rint_ext.
Definition integral_const_mul := rint_const_mul.
Definition integral_mono := rint_mono.
Definition integral_abs := rint_abs.
