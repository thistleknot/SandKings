# SPEC: Grains — the Useful-Work Currency (Round 16) — CU1–CU5

User intent: "the sandking can earn 'currency' for the human analogous
to bittensor and/or bitcoin. They try to produce an economic unit that
is useful to the human."

Design: not proof-of-waste (Bitcoin's hashing) but proof-of-USEFUL-WORK
(Bittensor's scored contributions). A colony's currency is minted in
proportion to how ACCURATE its forecasts prove - a colony that models
its world well produces valuable predictions, and the accumulated
"grains" are the terrarium's useful economic output the human harvests.

> Cross-ref (inbound): grains are the MEDIUM of the inter-colony economy —
> the wage market settles labor/license/goods contracts by transferring these
> grains (never minting outside the two declared mints below), and a colony's
> grain balance is a liquidity constraint on hiring. See `SPEC_WAGES.md` (WG8
> settlement, WG13 production income) and `SPEC_BARGAIN.md` (mode selection).
> Grains also feed native-tech research as the first SINK (`SPEC_TECH.md`
> TE9) and weigh into `composite_power` (`SPEC_LABOR.md` LV4).

**Conservation invariant (word-for-word identical in SPEC_WAGES WGA-7):** every
grain entering the world routes through a mint that credits `colony.currency`,
`sim.grains_minted`, and `sim.house_grains[house]` together, in the same call —
there are exactly two such mints, `_score_forecasts` (CU2/CU3) and
`_production_income` (SPEC_WAGES WG13) — and `sim.grains_minted` at all times
equals the sum of every mint credit ever issued. Outside those two mints, grains
are TRANSFERRED, never created.

## CU1 — The ledger
Per-colony `colony.currency` (float, grains earned in this maw's life)
and a sim-level `sim.grains_minted` (the running total produced for the
human). Both plain floats, pickled, getattr-guarded. A cadet branch
starts its own balance at 0 but the house total carries in
`sim.house_grains` (grains by house name, so a bloodline's lifetime
output is legible).

## CU2 — Earning by verifiable prediction
When a colony invokes the PREDICT tool (TL3, terminal value 4), it
records a FORECAST: (predicted_food, target_step = now +
TELEMETRY_INTERVAL). Later, when the sim passes target_step, the
forecast is SCORED against the colony's actual food then:
`error = |predicted - actual| / GRAIN_SCALE` (GRAIN_SCALE 60);
`reward = max(0, 1 - error) * GRAIN_MINT` (GRAIN_MINT 5). An accurate
forecast mints near GRAIN_MINT; a wild one mints ~0. The reward credits
`colony.currency`, `sim.grains_minted`, and `sim.house_grains[house]`.
A notable mint (reward >= GRAIN_MINT/2) is chronicled: "House X mints N
grains with a true forecast" (salience 5).

## CU3 — Scoring phase
`_score_forecasts()` runs on the telemetry cadence: for each colony with
a due `_forecast`, score and mint, then clear it. Only living colonies
score (a dead maw's pending forecast is dropped at collapse). This is
the Bittensor loop: contribute (forecast) -> validate (compare to
ground truth) -> reward (mint).

## CU4 — Surfacing (human harvest)
The dashboard `/api/state` header gains `grains_minted` (the terrarium's
total useful output) and each House card shows its `currency`. A
`GET /api/ledger` returns per-house lifetime grains (the bloodline
economy). The chronicle records notable mints. The human reads the
grains as the measure of how economically useful their sentient
terrarium has become.

## CU5 — Acceptance
tests/test_currency.py: an accurate forecast mints near GRAIN_MINT, a
wildly wrong one mints ~0; the ledger accumulates to sim.grains_minted
and house_grains; scoring only fires past target_step and only for
living colonies; the forecast clears after scoring; the ledger pickles;
the dashboard exposes grains; evolution sim inert.

## CU6 — The second mint: production-scaled income (2026-07-25)
Measured: `_score_forecasts` requires a colony to have invoked the PREDICT
terminal tool, which itself requires a built Machine-Age controller +
`TERMINAL_UNLOCK` ticks of uptime — over a 3000-step economy-arc playtest,
forecast-mint income was ZERO for every colony. An earlier fix (WG13, now
superseded) patched around this with a flat top-up that was an undeclared,
undocumented mint. `_production_income` (`SPEC_WAGES.md` WG13, gated
`WAGE_ENABLED`) is the DECLARED second mint: a living colony's net food
surplus since its last settlement mints at the SAME `GRAIN_SCALE`/`GRAIN_MINT`
conversion CU2 already defines. It credits `colony.currency`,
`sim.grains_minted`, and `sim.house_grains` through the identical call
pattern as `_score_forecasts`, so CU4's surfaced total counts it. Grains
minted this way are real (backed by measured food production), not assigned
from nothing — the useful-work principle (§ top of file) still holds: surplus
food IS the useful work a colony without a Machine-Age controller can still
prove.

## Status / Reconciliation
- Drafted + implemented 2026-07-09 (same session). Verified: a zero-error
  forecast mints full GRAIN_MINT, a wild one mints 0, a half-error one
  mints half; scoring waits for target_step and voids a dead colony's
  bet; the forecast clears after scoring; grains accumulate to
  sim.grains_minted and house_grains; the ledger pickles; the dashboard
  exposes grains_minted + /api/ledger; evolution sim inert. 18/18 suites
  green incl. tests/test_currency.py (6). Note: the currency is a SCORE
  of useful predictive work (Bittensor-style), not spendable in-sim yet;
  a sink (buy gifts/augments with grains) is a natural next step.
- 2026-07-11 — Economy-arc alignment: added the inbound cross-ref noting
  grains are the medium the wage/bargain economy transfers (SPEC_WAGES/
  BARGAIN), the tech-research sink (SPEC_TECH TE9), and a `composite_power`
  term (SPEC_LABOR LV4). No mechanic change at that time: `_score_forecasts`
  was still the only mint.
- 2026-07-25 — CU6: `_production_income` (SPEC_WAGES WG13, revised) is now a
  second, DECLARED mint, added because measurement showed `_score_forecasts`
  income is zero without deep Machine-Age progress. Superseded the flat
  `ECON_GRAIN_FLOOR` top-up (an undeclared mint that also zeroed marginal
  grain value below the floor). The conservation invariant is restated above
  to name both mints explicitly, word-for-word identical in SPEC_WAGES WGA-7.
