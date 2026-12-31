(* Interval, mean-value, and quadrature-bound lemmas for the halo certificates.

   Status after this file:
   PROVED: add_sound, mul_sound, map_inc_sound, map_dec_sound,
           rounded_interval_sound (conditional on outward monotone rounding),
           mean_value_enclosure (Coq MVT_abs), flocq_round_monotone,
           gl_coeff_pos, quad_bound_nonneg.
   OPEN: gauss_legendre_error_bound -- the analytic remainder theorem that
         the computed coefficient gl_coeff n times max |f^(2n)| bounds the
         n-point Gauss-Legendre quadrature error.  The implementation checks
         exactness/coefficients numerically; a complete proof needs the
         Hermite interpolation remainder and exactness of the n-point rule.
   OPEN: nextafter_to_flocq -- the bridge from Python math.nextafter outward
         endpoint padding to the rounded_interval_sound hypotheses.
*)
From Coq Require Import Reals.
From Coq Require Import Ranalysis1.
From Coq Require Import MVT.
From Coq Require Import micromega.Lra.
From Coq Require Import micromega.Lia.
From Coq Require Import Arith.Factorial.
From Flocq Require Import Core.Raux.
From Flocq Require Import Core.Generic_fmt.
Open Scope R_scope.

(* ---------- Interval semantics and rules ---------- *)
Record Ival := { lo : R; hi : R }.
Definition contains (x : R) (A : Ival) : Prop := lo A <= x <= hi A.

Definition add_iv (A B : Ival) : Ival :=
  {| lo := lo A + lo B; hi := hi A + hi B |}.

Lemma add_sound : forall x y A B,
  contains x A -> contains y B -> contains (x + y) (add_iv A B).
Proof.
  intros x y A B Hx Hy. destruct Hx as [Hxl Hxh], Hy as [Hyl Hyh].
  unfold contains, add_iv; simpl; split; lra.
Qed.

Definition mno (a b c d : R) := Rmin (Rmin (a*c) (a*d)) (Rmin (b*c) (b*d)).
Definition mxi (a b c d : R) := Rmax (Rmax (a*c) (a*d)) (Rmax (b*c) (b*d)).
Lemma convex_corners : forall x y a b c d t s : R,
 x = (1-t)*a + t*b -> y = (1-s)*c + s*d ->
 0 <= t <= 1 -> 0 <= s <= 1 ->
 mno a b c d <= x*y <= mxi a b c d.
Proof.
 intros x y a b c d t s Hx Hy Ht Hs.
 subst x y.
 unfold mno, mxi.
 set (w1 := (1-t)*(1-s)); set (w2 := (1-t)*s);
 set (w3 := t*(1-s)); set (w4 := t*s).
 assert (Hw1 : 0 <= w1) by (unfold w1; nra).
 assert (Hw2 : 0 <= w2) by (unfold w2; nra).
 assert (Hw3 : 0 <= w3) by (unfold w3; nra).
 assert (Hw4 : 0 <= w4) by (unfold w4; nra).
 assert (Hsum : w1 + w2 + w3 + w4 = 1) by (unfold w1,w2,w3,w4; ring).
 assert (Hlo1 : Rmin (Rmin (a*c) (a*d)) (Rmin (b*c) (b*d)) <= a*c).
 { eapply Rle_trans; [apply Rmin_l|apply Rmin_l]. }
 assert (Hlo2 : Rmin (Rmin (a*c) (a*d)) (Rmin (b*c) (b*d)) <= a*d).
 { eapply Rle_trans; [apply Rmin_l|apply Rmin_r]. }
 assert (Hlo3 : Rmin (Rmin (a*c) (a*d)) (Rmin (b*c) (b*d)) <= b*c).
 { eapply Rle_trans; [apply Rmin_r|apply Rmin_l]. }
 assert (Hlo4 : Rmin (Rmin (a*c) (a*d)) (Rmin (b*c) (b*d)) <= b*d).
 { eapply Rle_trans; [apply Rmin_r|apply Rmin_r]. }
 assert (Hhi1 : a*c <= Rmax (Rmax (a*c) (a*d)) (Rmax (b*c) (b*d))).
 { eapply Rle_trans; [apply Rmax_l|apply Rmax_l]. }
 assert (Hhi2 : a*d <= Rmax (Rmax (a*c) (a*d)) (Rmax (b*c) (b*d))).
 { eapply Rle_trans; [apply Rmax_r|apply Rmax_l]. }
 assert (Hhi3 : b*c <= Rmax (Rmax (a*c) (a*d)) (Rmax (b*c) (b*d))).
 { eapply Rle_trans; [apply Rmax_l|apply Rmax_r]. }
 assert (Hhi4 : b*d <= Rmax (Rmax (a*c) (a*d)) (Rmax (b*c) (b*d))).
 { eapply Rle_trans; [apply Rmax_r|apply Rmax_r]. }
 split.
 - set (mn := Rmin (Rmin (a*c) (a*d)) (Rmin (b*c) (b*d))).
   assert (T1 : w1*mn <= w1*(a*c)) by (apply Rmult_le_compat_l; auto).
   assert (T2 : w2*mn <= w2*(a*d)) by (apply Rmult_le_compat_l; auto).
   assert (T3 : w3*mn <= w3*(b*c)) by (apply Rmult_le_compat_l; auto).
   assert (T4 : w4*mn <= w4*(b*d)) by (apply Rmult_le_compat_l; auto).
   assert (Hws : mn*(w1+w2+w3+w4) <= w1*(a*c)+w2*(a*d)+w3*(b*c)+w4*(b*d)) by nra.
   assert (He : w1*(a*c)+w2*(a*d)+w3*(b*c)+w4*(b*d) = (((1-t)*a + t*b) * ((1-s)*c + s*d))).
   { unfold w1,w2,w3,w4; ring. }
   assert (Emn : mn = mn*(w1+w2+w3+w4)) by (rewrite Hsum; ring).
   rewrite Emn. eapply Rle_trans; [exact Hws|rewrite He; apply Rle_refl].
 - set (mx := Rmax (Rmax (a*c) (a*d)) (Rmax (b*c) (b*d))).
   assert (T1 : w1*(a*c) <= w1*mx) by (apply Rmult_le_compat_l; auto).
   assert (T2 : w2*(a*d) <= w2*mx) by (apply Rmult_le_compat_l; auto).
   assert (T3 : w3*(b*c) <= w3*mx) by (apply Rmult_le_compat_l; auto).
   assert (T4 : w4*(b*d) <= w4*mx) by (apply Rmult_le_compat_l; auto).
   assert (Hws : w1*(a*c)+w2*(a*d)+w3*(b*c)+w4*(b*d) <= mx*(w1+w2+w3+w4)) by nra.
   assert (He : w1*(a*c)+w2*(a*d)+w3*(b*c)+w4*(b*d) = (((1-t)*a + t*b) * ((1-s)*c + s*d))).
   { unfold w1,w2,w3,w4; ring. }
   assert (Emx : mx = mx*(w1+w2+w3+w4)) by (rewrite Hsum; ring).
   rewrite Emx. eapply Rle_trans; [|exact Hws]. rewrite He; apply Rle_refl.
Qed.
Lemma seg_comb : forall x a b : R, a <= x <= b ->
 exists t : R, 0 <= t <= 1 /\ x = (1-t)*a + t*b.
Proof.
 intros x a b [Hxa Hxb].
 destruct (Req_dec b a) as [Hba|Hba].
 - subst b. assert (x=a) by lra. subst x. exists 0; split; [lra|ring].
 - exists ((x-a)/(b-a)); split.
   + split.
     * unfold Rdiv. apply Rmult_le_pos; [lra|apply Rlt_le, Rinv_0_lt_compat; lra].
     * apply Rmult_le_reg_l with (b-a); [lra|].
       replace ((b-a) * ((x-a)/(b-a))) with (x-a) by (field; lra).
       replace ((b-a) * 1) with (b-a) by ring.
       assert (Htmp : x - a <= b - a) by lra.
       exact Htmp.
   + field; lra.
Qed.
Lemma convex_corners' : forall x y a b c d : R,
 a<=x<=b -> c<=y<=d -> mno a b c d <= x*y <= mxi a b c d.
Proof.
 intros x y a b c d Hx Hy.
 destruct (seg_comb x a b Hx) as [t [Ht Hxe]].
 destruct (seg_comb y c d Hy) as [s [Hsr Hye]].
 exact (convex_corners x y a b c d t s Hxe Hye Ht Hsr).
Qed.
Lemma mul_lower : forall x y a b c d : R,
 a <= x <= b -> c <= y <= d -> mno a b c d <= x*y.
Proof. intros; apply (convex_corners' x y a b c d); auto. Qed.
Lemma mul_upper : forall x y a b c d : R,
 a <= x <= b -> c <= y <= d -> x*y <= mxi a b c d.
Proof. intros; apply (convex_corners' x y a b c d); auto. Qed.

Definition mul_iv (A B : Ival) : Ival :=
  {| lo := mno (lo A) (hi A) (lo B) (hi B);
     hi := mxi (lo A) (hi A) (lo B) (hi B) |}.

Lemma mul_sound : forall x y A B,
  contains x A -> contains y B -> contains (x * y) (mul_iv A B).
Proof.
  intros x y A B Hx Hy. unfold contains, mul_iv; simpl; split.
  - exact (mul_lower x y (lo A) (hi A) (lo B) (hi B) Hx Hy).
  - exact (mul_upper x y (lo A) (hi A) (lo B) (hi B) Hx Hy).
Qed.

Definition map_inc (f : R -> R) (A : Ival) : Ival :=
  {| lo := f (lo A); hi := f (hi A) |}.
Definition map_dec (f : R -> R) (A : Ival) : Ival :=
  {| lo := f (hi A); hi := f (lo A) |}.

Lemma map_inc_sound : forall f A x,
  (forall u v, u <= v -> f u <= f v) ->
  contains x A -> contains (f x) (map_inc f A).
Proof.
  intros f A x Hmon [Hxl Hxh]. unfold contains, map_inc; simpl; split.
  - apply Hmon; exact Hxl.
  - apply Hmon; exact Hxh.
Qed.

Lemma map_dec_sound : forall f A x,
  (forall u v, u <= v -> f v <= f u) ->
  contains x A -> contains (f x) (map_dec f A).
Proof.
  intros f A x Hmon [Hxl Hxh]. unfold contains, map_dec; simpl; split.
  - apply Hmon; exact Hxh.
  - apply Hmon; exact Hxl.
Qed.

(* ---------- Outward rounding bridge, with Flocq monotonicity ---------- *)
Lemma flocq_round_monotone :
  forall (beta : Zaux.radix) (fexp : Z -> Z) (rnd : R -> Z),
  Valid_exp fexp -> Valid_rnd rnd ->
  forall x y : R, x <= y -> (round beta fexp rnd x <= round beta fexp rnd y)%R.
Proof. intros beta fexp rnd Hf Hr x y Hxy. apply round_le; auto. Qed.

Definition round_iv (rdn rup : R -> R) (A : Ival) : Ival :=
  {| lo := rdn (lo A); hi := rup (hi A) |}.

Lemma rounded_interval_sound : forall rdn rup A x,
  (forall u v, u <= v -> rdn u <= rdn v) ->
  (forall u v, u <= v -> rup u <= rup v) ->
  (forall u, rdn u <= u) ->
  (forall u, u <= rup u) ->
  contains x A -> contains x (round_iv rdn rup A).
Proof.
  intros rdn rup A x Hmn Hmx Hdn Hup [Hxl Hxh].
  unfold contains, round_iv; simpl; split.
  - assert (H1 : rdn (lo A) <= lo A) by apply Hdn.
    assert (H2 : rdn (lo A) <= rdn x) by (apply Hmn; exact Hxl).
    lra.
  - assert (H1 : rup x <= rup (hi A)) by (apply Hmx; exact Hxh).
    assert (H2 : rup (hi A) <= rup (hi A)) by apply Rle_refl.
    (* outward upper endpoint *)
    assert (H3 : hi A <= rup (hi A)) by apply Hup.
    eapply Rle_trans; [exact Hxh|exact H3].
Qed.

(* ---------- Mean-value / Taylor enclosure step ---------- *)
Definition mean_enclosure (f : R -> R) (m d l h : R) : Ival :=
  let r := Rmax (m - l) (h - m) in
  {| lo := f m - d * r; hi := f m + d * r |}.

Lemma mean_value_enclosure : forall f f' l h m d,
  l <= m <= h ->
  (forall x, l <= x <= h -> derivable_pt_lim f x (f' x)) ->
  (forall x, l <= x <= h -> Rabs (f' x) <= d) ->
  forall x, l <= x <= h ->
    contains (f x) (mean_enclosure f m d l h).
Proof.
  intros f f' l h m d Hm Hder Hbd x Hx.
  destruct Hm as [Hlm Hmh], Hx as [Hlx Hxh].
  assert (Hd : 0 <= d).
  { assert (Hmrange : l <= m <= h) by lra.
    assert (Hbm := Hbd m Hmrange).
    eapply Rle_trans; [apply Rabs_pos|exact Hbm]. }
  set (r := Rmax (m - l) (h - m)).
  assert (Hrm : m - l <= r) by apply Rmax_l.
  assert (Hrh : h - m <= r) by apply Rmax_r.
  assert (Hminlo : l <= Rmin m x) by (apply Rmin_glb; lra).
  assert (Hmaxhi : Rmax m x <= h) by (apply Rmax_lub; lra).
  assert (Hderiv : forall z, Rmin m x <= z <= Rmax m x -> derivable_pt_lim f z (f' z)).
  { intros z Hz. apply Hder. split.
    - eapply Rle_trans; [exact Hminlo|apply Hz].
    - eapply Rle_trans; [apply Hz|exact Hmaxhi]. }
  destruct (MVT_abs f f' m x Hderiv) as [c [Heq Hc]].
  assert (Hcbd : Rabs (f' c) <= d).
  { apply Hbd. split.
    - eapply Rle_trans; [exact Hminlo|apply Hc].
    - eapply Rle_trans; [apply Hc|exact Hmaxhi]. }
  assert (Habsx : Rabs (x - m) <= r).
  { apply Rabs_le; split; lra. }
  assert (Herr : Rabs (f x - f m) <= d * r).
  { rewrite Heq. apply Rmult_le_compat; auto; apply Rabs_pos. }
  assert (Hrpos : 0 <= r) by lra.
  assert (Hlo : -(d * r) <= f x - f m).
  { destruct (Rle_dec 0 (f x - f m)) as [Hpos|Hneg].
    - assert (Hdr : 0 <= d * r) by (apply Rmult_le_pos; lra).
      lra.
    - assert (Hlt : f x - f m < 0) by lra.
      rewrite (Rabs_left (f x - f m) Hlt) in Herr.
      lra. }
  assert (Hhi : f x - f m <= d * r).
  { destruct (Rle_dec 0 (f x - f m)) as [Hpos|Hneg].
    - rewrite (Rabs_pos_eq (f x - f m) Hpos) in Herr. exact Herr.
    - assert (Hdr : 0 <= d * r) by (apply Rmult_le_pos; lra).
      lra. }
  unfold contains, mean_enclosure; simpl.
  change (f m - d * r <= f x /\ f x <= f m + d * r).
  split; lra.
Qed.

(* ---------- Quadrature coefficient and bound non-negativity ---------- *)
Definition gl_coeff (n : nat) : R :=
  (INR (fact n)) ^ 4 / (INR (2 * n + 1) * (INR (fact (2 * n))) ^ 3).

Lemma gl_coeff_pos : forall n : nat, 0 < gl_coeff n.
Proof.
  intros n. unfold gl_coeff.
  assert (Hn : 0 < INR (fact n)) by apply INR_fact_lt_0.
  assert (H2n : 0 < INR (fact (2 * n))) by apply INR_fact_lt_0.
  assert (Hnum : 0 < (INR (fact n)) ^ 4) by (apply pow_lt; exact Hn).
  assert (H3 : 0 < (INR (fact (2 * n))) ^ 3) by (apply pow_lt; exact H2n).
  assert (Hden : 0 < INR (2 * n + 1) * (INR (fact (2 * n))) ^ 3).
  { apply Rmult_lt_0_compat; [apply lt_0_INR; lia|exact H3]. }
  apply Rmult_lt_0_compat; [exact Hnum|].
  apply Rinv_0_lt_compat; exact Hden.
Qed.

Definition quad_bound (a b : R) (n : nat) (M pad : R) : R :=
  (b - a) ^ (2 * n + 1) * gl_coeff n * M + pad.

Lemma quad_bound_nonneg : forall a b (n : nat) M pad,
  a <= b -> 0 <= M -> 0 <= pad -> 0 <= quad_bound a b n M pad.
Proof.
  intros a b n M pad Hab HM Hpad. unfold quad_bound.
  assert (Hpow : 0 <= (b - a) ^ (2 * n + 1)).
  { apply pow_le; lra. }
  assert (Hc := gl_coeff_pos n).
  assert (Hc0 : 0 <= gl_coeff n) by lra.
  assert (Hp1 : 0 <= (b - a) ^ (2 * n + 1) * gl_coeff n).
  { apply Rmult_le_pos; auto. }
  assert (Hprod : 0 <= (b - a) ^ (2 * n + 1) * gl_coeff n * M).
  { apply Rmult_le_pos; auto. }
  lra.
Qed.

(* The code's certified_quad formula is definitionally quad_bound:
   trunc = (b-a)^(2n+1) * (n!)^4 / ((2n+1)*((2n)!)^3) * M, bound = trunc + pad. *)

(* OPEN: gauss_legendre_error_bound.  Need the analytic theorem
   |integral_a^b f - sum_{i=1}^n w_i f(x_i)| <= quad_bound a b n M pad
   when |f^(2n)| <= M on [a,b], by proving exactness of the n-point rule
   and the Hermite interpolation remainder inside Coq/Flocq.  The numerical
   test suite checks exactness only on sampled polynomials/rules. *)
