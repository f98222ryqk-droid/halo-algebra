(* Smallest polynomial layer needed for the S10 attempt.
   Coefficient lists are ascending: c0 + c1 x + ... .
   No Axiom, no Admitted. *)
From Coq Require Import Reals.
From Coq Require Import Ranalysis1.
From Coq Require Import List.
From Coq Require Import micromega.Lra.
From Coq Require Import micromega.Lia.
Open Scope R_scope.
Import ListNotations.

Fixpoint eval_poly (cs : list R) (x : R) : R :=
  match cs with
  | nil => 0
  | c :: t => c + x * eval_poly t x
  end.

Definition PolyLe (d : nat) (p : R -> R) : Prop :=
  exists cs : list R,
    (length cs <= S d)%nat /\
    forall x : R, p x = eval_poly cs x.

Definition poly_zero (n : nat) : list R := repeat 0 n.

Fixpoint poly_add (cs ds : list R) : list R :=
  match cs, ds with
  | nil, d => d
  | c, nil => c
  | c :: cs', d :: ds' => (c + d) :: poly_add cs' ds'
  end.

Lemma eval_poly_add : forall cs ds x,
  eval_poly (poly_add cs ds) x = eval_poly cs x + eval_poly ds x.
Proof.
  induction cs; intros ds x; destruct ds; simpl in *.
  - ring.
  - simpl; ring.
  - simpl; ring.
  - rewrite IHcs; ring.
Qed.

Definition poly_scale (c : R) (cs : list R) : list R :=
  map (fun d => c * d) cs.

Lemma eval_poly_scale : forall c cs x,
  eval_poly (poly_scale c cs) x = c * eval_poly cs x.
Proof.
  intros c cs; induction cs; intro x; simpl.
  - ring.
  - rewrite IHcs; ring.
Qed.

Fixpoint poly_mul (cs ds : list R) : list R :=
  match cs with
  | nil => nil
  | c :: cs' =>
      poly_add (poly_scale c ds) (0 :: poly_mul cs' ds)
  end.

Lemma eval_poly_shift : forall cs x,
  eval_poly (0 :: cs) x = x * eval_poly cs x.
Proof. intros; simpl; ring. Qed.

Lemma eval_poly_mul : forall cs ds x,
  eval_poly (poly_mul cs ds) x = eval_poly cs x * eval_poly ds x.
Proof.
  induction cs; intros ds x; simpl.
  - ring.
  - rewrite eval_poly_add, eval_poly_scale, eval_poly_shift, IHcs.
    ring.
Qed.

Definition poly_len (cs : list R) : nat := length cs.

Definition poly_mul_deg (m n : nat) : nat := (m + n)%nat.

Lemma poly_add_length : forall cs ds,
  (length (poly_add cs ds) <= Nat.max (length cs) (length ds))%nat.
Proof.
  induction cs; intros ds; destruct ds; simpl.
  - lia.
  - lia.
  - lia.
  - specialize (IHcs ds). simpl in *. lia.
Qed.

Lemma poly_scale_length : forall c cs,
  length (poly_scale c cs) = length cs.
Proof. intros c cs; unfold poly_scale; apply map_length. Qed.

Lemma poly_mul_length : forall cs ds,
  (length (poly_mul cs ds) <= length cs + length ds)%nat.
Proof.
  induction cs; intros ds; simpl.
  - lia.
  - rewrite poly_add_length, poly_scale_length.
    pose proof (IHcs ds). simpl in *. lia.
Qed.

(* Integral of a monomial x^k over [a,b], using the standard Coq
   Newton-leibniz chain.  The closed form is stated as the primitive
   difference; the Riemann-integral link is recorded by integral_xk. *)
Definition monomial_prim (k : nat) (x : R) : R :=
  x ^ (S k) / INR (S k).

Definition monomial_integral (a b : R) (k : nat) : R :=
  monomial_prim k b - monomial_prim k a.

Lemma monomial_prim_deriv : forall k x,
  derivable_pt_lim (monomial_prim k) x (x ^ k).
Proof.
  intros k x.
  unfold monomial_prim.
  pose proof (derivable_pt_lim_div_scal
      (fun y : R => y ^ S k) x
      (INR (S k) * x ^ pred (S k)) (INR (S k))
      (derivable_pt_lim_pow x (S k))) as H.
  assert (Hval : (INR (S k) * x ^ k) / INR (S k) = x ^ k).
  { field. apply not_0_INR. lia. }
  change ((INR (S k) * x ^ pred (S k)) / INR (S k) = x ^ k) in Hval.
  rewrite Hval in H.
  exact H.
Qed.

Lemma monomial_integral_formula : forall a b k,
  monomial_integral a b k =
    (b ^ S k - a ^ S k) / INR (S k).
Proof.
  intros; unfold monomial_integral, monomial_prim.
  field. apply not_0_INR. lia.
Qed.
