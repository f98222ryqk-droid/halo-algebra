(* Gauss-Legendre chain for S10.

   PROVED in this file (no axioms, no Admitted):
     sum_n_add, sum_n_sub, sum_n_zero, sum_n_const_mul, sum_n_ext,
     prod_n_nonneg, rule_Q_add, rule_Q_sub, rule_Q_zero_on_nodes,
     gauss_legendre_exactness,
     hermite_to_quad_algebra, gauss_legendre_error_bound.

   DISCHARGED for the concrete Coq Riemann integral in
   coq/integral_lemmas.v (no axioms, no Admitted):
     integral_add, integral_ext, integral_const_mul, integral_mono,
     integral_abs  (aliases rint_add, rint_ext, rint_const_mul,
                    rint_mono, rint_abs).
   The abstract I in the theorems below still takes these facts as
   parameters; the concrete Riemann-integral lemmas prove each one.

   NAMED HYPOTHESES still OPEN (theorem premises, not axioms):
     legendre_orthogonality   : I (q * P_n) = 0 for every polynomial q of
                                degree < n.
     legendre_roots_are_nodes : P_n(nodes i) = 0 for i < n.
     legendre_division        : every polynomial of degree <= 2n-1 splits as
                                q * P_n + r with deg q, deg r < n.
     lagrange_exactness_lt_n  : I p = rule_Q p for every polynomial deg < n.
     hermite_remainder        : |f(x)-h(x)| <= M/(2n)! * prod (x-x_i)^2.
     node_product_integral    : I (prod (x-x_i)^2) equals the closed-form
                                GL node-product integral.
     hermite_to_quad_algebra  : the product of 1/(2n)! and the closed form
                                equals gl_coeff n (proved below).
   First open item: node_product_integral_identity.  It needs a concrete
   Legendre polynomial P_n, its real simple roots (nodes), and
   orthogonality; the stdlib has no polynomial or Legendre library.
   The rest of the Gauss-Legendre chain waits on that concrete theory.
   The theorem gauss_legendre_error_bound proves (c) from (a) and the
   remaining named premises.
*)
From Coq Require Import Reals.
From Coq Require Import List.
From Coq Require Import micromega.Lra.
From Coq Require Import micromega.Lia.
From Coq Require Import Arith.Factorial.
From CoqHalo Require Import interval_quad.
From CoqHalo Require Import integral_lemmas.
Open Scope R_scope.
Import ListNotations.

Fixpoint sum_n (n : nat) (g : nat -> R) : R :=
  match n with
  | O => 0
  | S k => sum_n k g + g k
  end.

Fixpoint prod_n (n : nat) (g : nat -> R) : R :=
  match n with
  | O => 1
  | S k => prod_n k g * g k
  end.

Fixpoint eval_poly (cs : list R) (x : R) : R :=
  match cs with
  | nil => 0
  | c :: t => c + x * eval_poly t x
  end.

Definition PolyLe (d : nat) (p : R -> R) : Prop :=
  exists cs : list R,
    (length cs <= S d)%nat /\ forall x : R, p x = eval_poly cs x.

Definition rule_Q (n : nat) (nodes weights : nat -> R) (f : R -> R) : R :=
  sum_n n (fun i => weights i * f (nodes i)).

Lemma sum_n_add : forall n f g,
  sum_n n (fun i => f i + g i) = sum_n n f + sum_n n g.
Proof.
  induction n; intros f g; simpl.
  - ring.
  - rewrite (IHn f g); ring.
Qed.

Lemma sum_n_sub : forall n f g,
  sum_n n (fun i => f i - g i) = sum_n n f - sum_n n g.
Proof.
  induction n; intros f g; simpl.
  - ring.
  - rewrite (IHn f g); ring.
Qed.

Lemma sum_n_zero : forall n f,
  (forall i, (i < n)%nat -> f i = 0) -> sum_n n f = 0.
Proof.
  induction n; intros f H; simpl.
  - reflexivity.
  - rewrite (IHn f); [|intros; apply H; lia].
    rewrite H; [ring|lia].
Qed.

Lemma sum_n_const_mul : forall n c f,
  sum_n n (fun i => c * f i) = c * sum_n n f.
Proof.
  induction n; intros c f; simpl.
  - ring.
  - rewrite (IHn c f); ring.
Qed.

Lemma sum_n_ext : forall n f g,
  (forall i, (i < n)%nat -> f i = g i) -> sum_n n f = sum_n n g.
Proof.
  induction n; intros f g H; simpl.
  - reflexivity.
  - rewrite (IHn f g); [|intros; apply H; lia].
    rewrite H; [reflexivity|lia].
Qed.

Lemma prod_n_nonneg : forall n g,
  (forall i, (i < n)%nat -> 0 <= g i) -> 0 <= prod_n n g.
Proof.
  induction n; intros g H; simpl.
  - lra.
  - apply Rmult_le_pos; [apply IHn; intros; apply H; lia|apply H; lia].
Qed.

Lemma rule_Q_add : forall n nodes weights f g,
  rule_Q n nodes weights (fun x => f x + g x) =
    rule_Q n nodes weights f + rule_Q n nodes weights g.
Proof.
  intros n nodes weights f g.
  unfold rule_Q.
  rewrite <- (sum_n_add n (fun i => weights i * f (nodes i))
                          (fun i => weights i * g (nodes i))).
  apply sum_n_ext; intros i Hi; ring.
Qed.

Lemma rule_Q_sub : forall n nodes weights f g,
  rule_Q n nodes weights (fun x => f x - g x) =
    rule_Q n nodes weights f - rule_Q n nodes weights g.
Proof.
  intros n nodes weights f g.
  unfold rule_Q.
  rewrite <- (sum_n_sub n (fun i => weights i * f (nodes i))
                          (fun i => weights i * g (nodes i))).
  apply sum_n_ext; intros i Hi; ring.
Qed.

Lemma rule_Q_zero_on_nodes : forall n nodes weights f,
  (forall i, (i < n)%nat -> f (nodes i) = 0) ->
  rule_Q n nodes weights f = 0.
Proof.
  intros n nodes weights f H.
  unfold rule_Q.
  apply sum_n_zero; intros i Hi.
  rewrite H; auto; ring.
Qed.


Lemma rule_Q_ext : forall n nodes weights f g,
  (forall x : R, f x = g x) ->
  rule_Q n nodes weights f = rule_Q n nodes weights g.
Proof.
  intros n nodes weights f g H.
  unfold rule_Q.
  apply sum_n_ext; intros i Hi.
  rewrite H; reflexivity.
Qed.

(* ---------- (a) Exactness from the named polynomial facts ---------- *)
Theorem gauss_legendre_exactness :
  forall (n : nat) (a b : R) (nodes weights : nat -> R)
         (P : R -> R) (I : (R -> R) -> R),
    (forall q, PolyLe (n - 1)%nat q -> I (fun x => q x * P x) = 0) ->
    (forall i, (i < n)%nat -> P (nodes i) = 0) ->
    (forall p, PolyLe (2 * n - 1)%nat p ->
       exists q r : R -> R,
         PolyLe (n - 1)%nat q /\ PolyLe (n - 1)%nat r /\
         (forall x, p x = q x * P x + r x)) ->
    (forall p, PolyLe (n - 1)%nat p -> I p = rule_Q n nodes weights p) ->
    (forall f g, (forall x, f x = g x) -> I f = I g) ->
    (forall f g, I (fun x => f x + g x) = I f + I g) ->
    forall p, PolyLe (2 * n - 1)%nat p ->
      I p = rule_Q n nodes weights p.
Proof.
  intros n a b nodes weights P I Horth Hroots Hdiv Hlt Hext HIadd p Hp.
  destruct (Hdiv p Hp) as [q [r [Hq [Hr Hdec]]]].
  assert (HIeq : I p = I (fun x => q x * P x + r x)).
  { apply Hext; intro x; apply Hdec. }
  assert (HIqP : I (fun x => q x * P x) = 0) by (apply Horth; exact Hq).
  assert (HIr : I (fun x => r x) = rule_Q n nodes weights r) by (apply Hlt; exact Hr).
  assert (HIplus : I (fun x => q x * P x + r x) =
                    I (fun x => q x * P x) + I (fun x => r x)).
  { apply HIadd. }
  assert (HQqP : rule_Q n nodes weights (fun x => q x * P x) = 0).
  { apply rule_Q_zero_on_nodes; intros i Hi.
    rewrite Hroots; auto; ring. }
  assert (HQplus : rule_Q n nodes weights (fun x => q x * P x + r x) =
                    rule_Q n nodes weights (fun x => q x * P x) +
                    rule_Q n nodes weights (fun x => r x)).
  { apply rule_Q_add. }
  assert (HQeta : rule_Q n nodes weights (fun x : R => r x) = rule_Q n nodes weights r).
  { reflexivity. }
  assert (HQeq : rule_Q n nodes weights p = rule_Q n nodes weights r).
  { rewrite (rule_Q_ext n nodes weights p (fun x => q x * P x + r x) Hdec).
    eapply eq_trans; [exact HQplus|].
    rewrite HQqP, HQeta; ring. }
  rewrite HIeq, HIplus, HIqP, HIr, HQeq.
  lra.
Qed.

(* ---------- (b) Named Hermite remainder hypothesis ---------- *)
Definition hermite_remainder (n : nat) (nodes : nat -> R) (f h : R -> R) (M : R) : Prop :=
  (forall x : R,
     Rabs (f x - h x) <=
       M / INR (fact (2 * n)) * prod_n n (fun i => (x - nodes i) ^ 2)).

Definition hermite_matches (n : nat) (nodes : nat -> R) (f h : R -> R) : Prop :=
  (forall i, (i < n)%nat -> h (nodes i) = f (nodes i)).

Definition node_product_integral_identity
    (a b : R) (n : nat) (nodes : nat -> R) (I : (R -> R) -> R) : Prop :=
  I (fun x => prod_n n (fun i => (x - nodes i) ^ 2)) =
    (b - a) ^ (2 * n + 1) * (INR (fact n)) ^ 4 /
      (INR (2 * n + 1) * (INR (fact (2 * n))) ^ 2).

Lemma hermite_to_quad_algebra :
  forall a b M : R, forall n : nat,
    M / INR (fact (2 * n)) *
      ((b - a) ^ (2 * n + 1) * (INR (fact n)) ^ 4 /
       (INR (2 * n + 1) * (INR (fact (2 * n))) ^ 2)) =
    quad_bound a b n M 0.
Proof.
  intros a b M n.
  unfold quad_bound, gl_coeff.
  assert (Hf2 : INR (fact (2 * n)) <> 0) by apply INR_fact_neq_0.
  assert (Hn : INR (fact n) <> 0) by apply INR_fact_neq_0.
  assert (H2n1 : INR (2 * n + 1) <> 0).
  { assert (Hpos : 0 < INR (2 * n + 1)) by (apply lt_0_INR; lia).
    lra. }
  field; auto.
Qed.

(* ---------- (c) Error bound from (a), (b) and named integral facts ---------- *)
Theorem gauss_legendre_error_bound :
  forall (a b : R) (n : nat) (nodes weights : nat -> R)
         (f h : R -> R) (M : R) (I : (R -> R) -> R),
    PolyLe (2 * n - 1)%nat h ->
    hermite_matches n nodes f h ->
    hermite_remainder n nodes f h M ->
    (forall p, PolyLe (2 * n - 1)%nat p -> I p = rule_Q n nodes weights p) ->
    (forall p q, (forall x, p x = q x) -> I p = I q) ->
    (forall p q, I (fun x => p x + q x) = I p + I q) ->
    (forall g c, I (fun x => c * g x) = c * I g) ->
    (forall p q, (forall x, p x <= q x) -> I p <= I q) ->
    (forall g, Rabs (I g) <= I (fun x => Rabs (g x))) ->
    node_product_integral_identity a b n nodes I ->
    0 <= M ->
    Rabs (I f - rule_Q n nodes weights f) <= quad_bound a b n M 0.
Proof.
  intros a b n nodes weights f h M I Hhpoly Hmatch Hrem Hexact Hext Hadd
         Hcmul Hmono Habs Hprodint HM.
  assert (HIh : I h = rule_Q n nodes weights h) by (apply Hexact; exact Hhpoly).
  assert (HQsub : rule_Q n nodes weights (fun x => f x - h x) =
                   rule_Q n nodes weights f - rule_Q n nodes weights h).
  { apply rule_Q_sub. }
  assert (HQzero : rule_Q n nodes weights (fun x => f x - h x) = 0).
  { apply rule_Q_zero_on_nodes; intros i Hi.
    rewrite Hmatch; [ring|exact Hi]. }
  assert (HQfh : rule_Q n nodes weights f - rule_Q n nodes weights h = 0) by lra.
  assert (Hdiff : I (fun x => f x - h x) = I f - I h).
  { assert (Hlin : I (fun x => f x - h x) = I f + I (fun x => (-1) * h x)).
    { eapply eq_trans with (y := I (fun x => f x + (-1) * h x)).
      - apply Hext; intro x; ring.
      - apply Hadd. }
    rewrite Hlin, Hcmul; ring. }
  assert (Herr : I f - rule_Q n nodes weights f = I (fun x => f x - h x)).
  { lra. }
  rewrite Herr.
  pose proof (Habs (fun x => f x - h x)) as H1.
  assert (H2 : I (fun x => Rabs (f x - h x)) <=
               I (fun x => M / INR (fact (2 * n)) *
                            prod_n n (fun i => (x - nodes i) ^ 2))).
  { apply Hmono; intro x; apply Hrem. }
  assert (H3 : I (fun x => M / INR (fact (2 * n)) *
                            prod_n n (fun i => (x - nodes i) ^ 2)) =
                M / INR (fact (2 * n)) *
                  I (fun x => prod_n n (fun i => (x - nodes i) ^ 2))).
  { apply Hcmul. }
  rewrite Hprodint in H3.
  rewrite <- (hermite_to_quad_algebra a b M n).
  eapply Rle_trans; [exact H1|].
  eapply Rle_trans; [exact H2|].
  rewrite <- H3; apply Rle_refl.
Qed.
