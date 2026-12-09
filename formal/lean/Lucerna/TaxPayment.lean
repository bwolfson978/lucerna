/-
Who pays the conversion tax: the year step and the plan's value in
backend/app/engine/cashflow.py (`Plan.step`, `Plan.value_of`), which the
search steps (search/steps.py) and the dynamic programming search
(search/dp.py) both use.

A small world: one traditional balance `B`, one conversion `c` today, one flat
tax rate `a / b` on every traditional dollar, now or later. By the end of the
plan an invested dollar has become `G` dollars, and a dollar at the end of the
plan is worth `1 / D` today (so `D` is the discount factor over the same years).
Amounts are whole dollars; every value below is `b` times the dollar figure so
the flat rate needs no division.

With one flat rate the tax is the same share of the same money whenever it is
paid, so moving money between the accounts gains nothing by itself. What can
differ is what pays the tax. The scenario says which
(`ScenarioInput.conversion_tax_source`):

* `accounts_neutral`: tax taken out of the retirement accounts shows no gain,
  whatever the return.
* `savings_gain`: tax paid from savings outside the accounts shows a gain of
  exactly `a * c * (G - H)`, where a dollar of savings would have become `H`
  dollars by the end of the plan. Savings grow no faster than the accounts
  (`H ≤ G`: their returns are taxed each year, the engine's
  `OUTSIDE_TAX_DRAG`), so the gain is the growth of the tax payment that is
  sheltered by moving it into the accounts, and nothing else.
* `savings_neutral`: if savings grew like the accounts (`H = G`) there would be
  no gain either.
* `savings_never_loses`, `savings_beats_accounts`: paying from savings is never
  worse than not converting or than paying from the accounts, and
  `savings_minus_accounts` says by exactly how much.
* `old_gain`: the earlier engine subtracted the tax at today's value while the
  converted money grew, so a conversion showed a gain of `a * c * (G - D)`:
  positive whenever the return beats the discount rate (`old_breaks_neutrality`).
  That is `savings_gain` with savings that do not grow at all, which no
  household's savings do.

Then the yearly withdrawal that nets the budget after tax:

* `net_strict_mono`: when a dollar withdrawn never costs a dollar or more in
  tax and penalty, a larger withdrawal always leaves more to spend, so
* `gross_up_unique`: there is at most one withdrawal that meets a budget, and
  every engine path that finds one finds the same one.
-/

namespace Lucerna.TaxPayment

/-- After-tax wealth at the end of the plan, times `b`: the traditional balance
    left is taxed at `a / b`, the Roth balance is not. -/
def endWealth (a b G trad roth : Int) : Int := (b - a) * (trad * G) + b * (roth * G)

/-- The earlier engine, times `b * D`: end wealth with the whole conversion in the
    Roth account, less the tax `a * c / b` at today's value. -/
def oldValue (a b G D B c : Int) : Int := endWealth a b G (B - c) c - a * c * D

/-- Tax paid from savings outside the accounts, times `b`. The whole conversion
    stays in the Roth account, and the savings that paid the tax `a * c / b`
    would have become `H` dollars per dollar by the end of the plan. -/
def savingsValue (a b G H B c : Int) : Int := endWealth a b G (B - c) c - a * c * H

/-- Tax taken out of the converted money: the Roth account receives `c - a * c / b`.
    Times `b`, so the Roth term is `(b - a) * c` before the outer `b` is divided out. -/
def accountsValue (a b G B c : Int) : Int := (b - a) * ((B - c) * G) + (b - a) * (c * G)

theorem old_gain (a b G D B c : Int) :
    oldValue a b G D B c - oldValue a b G D B 0 = a * c * (G - D) := by
  unfold oldValue endWealth; grind

/-- The earlier engine showed a gain from any conversion at a flat rate whenever
    the return beat the discount rate. -/
theorem old_breaks_neutrality (a b G D B c : Int) (ha : 0 < a) (hc : 0 < c) (h : D < G) :
    oldValue a b G D B 0 < oldValue a b G D B c := by
  have hg := old_gain a b G D B c
  have hpos : 0 < a * c * (G - D) :=
    Int.mul_pos (Int.mul_pos ha hc) (by omega)
  omega

theorem accounts_neutral (a b G B c : Int) :
    accountsValue a b G B c = accountsValue a b G B 0 := by
  unfold accountsValue; grind

/-- Paying from savings gains the growth of the tax payment that the accounts
    shelter and savings would not have had. -/
theorem savings_gain (a b G H B c : Int) :
    savingsValue a b G H B c - savingsValue a b G H B 0 = a * c * (G - H) := by
  unfold savingsValue endWealth; grind

/-- If savings grew like the accounts, paying from them would gain nothing. -/
theorem savings_neutral (a b G B c : Int) :
    savingsValue a b G G B c = savingsValue a b G G B 0 := by
  unfold savingsValue endWealth; grind

/-- Paying from savings is the same as paying from the accounts plus that growth. -/
theorem savings_minus_accounts (a b G H B c : Int) :
    savingsValue a b G H B c - accountsValue a b G B c = a * c * (G - H) := by
  unfold savingsValue accountsValue endWealth; grind

/-- Savings grow no faster than the accounts, so paying from them never loses. -/
theorem savings_never_loses (a b G H B c : Int) (ha : 0 ≤ a) (hc : 0 ≤ c) (h : H ≤ G) :
    savingsValue a b G H B 0 ≤ savingsValue a b G H B c := by
  have hg := savings_gain a b G H B c
  have hpos : 0 ≤ a * c * (G - H) :=
    Int.mul_nonneg (Int.mul_nonneg ha hc) (by omega)
  omega

theorem savings_beats_accounts (a b G H B c : Int) (ha : 0 ≤ a) (hc : 0 ≤ c) (h : H ≤ G) :
    accountsValue a b G B c ≤ savingsValue a b G H B c := by
  have hg := savings_minus_accounts a b G H B c
  have hpos : 0 ≤ a * c * (G - H) :=
    Int.mul_nonneg (Int.mul_nonneg ha hc) (by omega)
  omega

/-- The earlier engine is the savings rule with savings that never grow past
    today's value. -/
theorem old_is_savings_at_discount (a b G D B c : Int) :
    oldValue a b G D B c = savingsValue a b G D B c := by
  unfold oldValue savingsValue; rfl

/-- What a withdrawal `w` on top of income `base` leaves to spend, times 100:
    the withdrawal less its tax and a penalty of `p` percent. -/
def net (T : Int → Int) (p base w : Int) : Int :=
  100 * w - 100 * (T (base + w) - T base) - p * w

/-- If one more dollar of income never adds more than `k` cents of tax, and `k`
    plus the penalty rate is under 100, a larger withdrawal leaves more to spend. -/
theorem net_strict_mono (T : Int → Int) (k p base w w' : Int)
    (hT : ∀ x y, x ≤ y → 100 * (T y - T x) ≤ k * (y - x))
    (hk : k + p < 100) (hw : w < w') :
    net T p base w < net T p base w' := by
  have h := hT (base + w) (base + w') (by omega)
  unfold net
  have e : base + w' - (base + w) = w' - w := by omega
  rw [e] at h
  have hd : 0 < w' - w := by omega
  have hk' : k * (w' - w) + p * (w' - w) < 100 * (w' - w) := by
    have := Int.mul_lt_mul_of_pos_right hk hd
    rw [Int.add_mul] at this
    exact this
  have e2 : p * w' - p * w = p * (w' - w) := by rw [Int.mul_sub]
  omega

/-- At most one withdrawal meets a budget. -/
theorem gross_up_unique (T : Int → Int) (k p base w w' need : Int)
    (hT : ∀ x y, x ≤ y → 100 * (T y - T x) ≤ k * (y - x))
    (hk : k + p < 100)
    (h1 : net T p base w = need) (h2 : net T p base w' = need) : w = w' := by
  rcases Int.lt_trichotomy w w' with h | h | h
  · have := net_strict_mono T k p base w w' hT hk h; omega
  · exact h
  · have := net_strict_mono T k p base w' w hT hk h; omega

end Lucerna.TaxPayment
