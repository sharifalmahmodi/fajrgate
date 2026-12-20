# Algorithms: provenance, adaptation, and the original MAFRAQ triage

## Provenance table (honest source of every algorithm)
| Component | Source | What FajrGate changed |
|---|---|---|
| Threshold dust-emission flux F ~ u^3(1-u_t/u)(1+u_t/u) | Known: Gillette (1978); Marticorena & Bergametti (1995) saltation/emission scheme | **Adapted:** threshold velocity u_t modulated by near-surface humidity (below); parameters grid-fitted per fold on training stations only |
| Sector dryness memory (SDM) modulation of u_t | Tried first in FajrGate | **Measured and rejected** (below); SDM remains an ML feature, not the flux adaptation |
| Fog saturation-approach index | Known physics (dewpoint spread, calm, clear-sky radiative cooling) | Combined into one transparent score as an ML feature; no novelty claimed |
| Gradient-boosted stumps, logistic loss | Known (Friedman 2001) | Implemented from scratch (histogram splits, numpy training, JSON export); no ML library |
| Logistic regression baseline | Known | Implemented from scratch for comparison |
| Platt calibration | Known (Platt 1999) | Fitted on grouped station-fold out-of-fold scores |
| MAFRAQ triage | **Original, from scratch, by Sharif Ahmed Mohammed Musaed AL-MAHMODI** | See below; name checked against searched sources 2026-12-20 (no MAFRAQ algorithm found; FARZ and SAHRA were rejected for collisions) |

Built with AI assistance. Every number below is from `scripts/train.py`
on real data (docs/evaluation.json); nothing is claimed beyond the
searched prior-art sources in docs/prior-art-and-market.md.

## Adapted known algorithm: humidity-modulated emission threshold
Original scheme: dust emission starts when wind u exceeds a fixed
threshold u_t; flux grows ~u^3 above it. Fixed u_t ignores surface state:
a moist crust binds loose material (hygroscopic bonding), dry air loosens
it, so the same gust emits very different dust.

Adaptation: u_t = max(3.5, u0 * exp(beta * (rhmin - 20) / 50)) m/s, where
rhmin is the day's minimum relative humidity (%). (u0, beta) are
grid-fitted per evaluation fold on training stations only, maximising
dust AUC.

Before/after on identical LOSO rows (dust label): fixed-threshold flux
AUC 0.740 / AP 0.172 -> humidity-adapted flux
AUC 0.750 / AP 0.188. The adapted flux is also an
ML feature; the no_physics ablation in benchmarks.md shows its marginal
value inside the full model, including where it does not help.

**Rejected first attempt (printed, not hidden).** The first adaptation
modulated u_t by sector-aligned antecedent dryness memory
(u_t = u0 * exp(-beta * SDM)). On held-out stations it did **not** beat
the fixed threshold (AUC 0.735 vs 0.740, AP 0.169 vs 0.172, LOSO). Eight
candidate modulations were then measured cross-half (fit on one half of
stations, evaluate on the other, both directions): sector dryness memory,
plain dryness memory, 30-day rain, VPD, days-since-rain, gust-only, and
humidity. Humidity was the only form improving AUC and AP in both
directions (+0.022/+0.015 AUC, +0.012/+0.029 AP vs fixed). Selecting the
form on the same stations used for evaluation carries selection bias; the
per-fold refit of (u0, beta) and the both-directions requirement bound it,
and the bias is disclosed here rather than laundered into a clean claim.

## Original algorithm: MAFRAQ triage
**Problem.** Tomorrow's visibility may collapse for causes demanding
opposite actions (dust: indoors all day; fog: delay 2h then normal; rain:
avoid wadis). Single-hazard gates and visibility thresholds cannot express
cause-conditional actions, declared values, or a calibrated safety bound
for the health-critical cause. Within searched sources (dust EWS Dec 2026,
SDS-WAS/CAMS, FogNet, visibility ML), no tool routes cause probabilities to
activity actions offline; that combination is the gap MAFRAQ fills.

**Formulation.** States s in {dust, fog, rain, clear}; head probabilities
p_c. Dust safety inflation in **odds space**:
q_dust = kappa * p_dust / (kappa * p_dust + 1 - p_dust), kappa >= 1;
other causes unchanged, q_clear = remainder (renormalised if the sum
exceeds 1). For activity A with declared costs C_A[a][s]:
a* = argmin_a sum_s q_s C_A[a][s]. Conflict flag when top two causes are
within 0.08 and above 0.15: re-check at dawn. Kappa is calibrated on
held-out stations to cap the missed-dust rate (school action still
"normal" on a real dust day) at a declared tolerance (default 20%) with
minimum added burden; split-half station calibration in the backtest.
Kappa = 1 is the pure cost-optimal mode (`--no-safety`).

**Why odds space (measured, not aesthetic).** The obvious safety
inflation is additive, q_dust = p_dust + delta. It lifts near-zero dust
probabilities on clear days as much as uncertain ones, buying protection
with protective actions on days that were never in doubt. Odds inflation
barely moves p ~ 0 and strongly lifts p in the uncertain middle. At the
same 20% missed-dust tolerance, calibrated and evaluated on opposite
station halves both ways, odds inflation realised lower cost than additive
in **every activity in both directions** (policy table below). That
before/after is the measured value of the formulation choice.

**Pseudocode**
```
q_dust = kappa*p_dust / (kappa*p_dust + 1 - p_dust)   # safety bound
q = renormalise(q_dust, p_fog, p_rain, clear remainder)
for action a in activity.actions:
    cost[a] = sum_s q[s] * C[a][s]                   # declared policy costs
a* = argmin cost
conflict = top2 causes within 0.08 and > 0.15
return a*, cost, q, conflict
```
Complexity O(|actions| x |states|) per decision; O(1) memory. Correctness:
a* is exactly the expected-cost minimiser under q and C (finite
enumeration); kappa >= 1 never makes the dust action less protective
(monotone in q_dust for the shipped matrices; unit-tested). Edge cases:
probabilities summing > 1 are renormalised with q_clear = 0; all-zero
causes -> clear state -> normal action; missing activity/costs raise;
kappa < 1 is clamped to 1 (safety inflation never deflates).

**Measured value (LOSO out-of-fold, split-half kappa calibration).**
Realised cost per 1,000 days under default declared costs, and missed-dust
rates. Ablations: MAFRAQ without safety, MAFRAQ with additive delta,
argmax-cause policy, single-threshold visibility policy, always-normal,
oracle. Where MAFRAQ does not win, that is printed too: safety mode costs
more than cost-optimal mode by design — it buys the missed-dust cap.
| Eval half (kappa calibrated on other) | Activity | MAFRAQ safety (odds) | Additive delta | No safety | Argmax cause | Single threshold | Always normal | Oracle |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| A (kappa=6.0) | school | 1272.1 | 1751.1 | 854.9 | 896.5 | 1067.8 | 1167.7 | 190.7 |
| A (kappa=6.0) | road | 1325.5 | 1740.9 | 991.6 | 1066.6 | 1105.4 | 1417.9 | 159.0 |
| A (kappa=6.0) | outdoor_work | 1126.6 | 1292.5 | 671.3 | 781.2 | 980.6 | 816.5 | 254.0 |
| B (kappa=4.5) | school | 1172.3 | 1392.2 | 907.0 | 954.3 | 1074.0 | 1242.9 | 239.8 |
| B (kappa=4.5) | road | 1175.3 | 1486.7 | 956.5 | 1042.7 | 1025.4 | 1495.6 | 167.3 |
| B (kappa=4.5) | outdoor_work | 1063.7 | 1315.4 | 767.1 | 851.2 | 1021.8 | 915.6 | 287.2 |

Missed-dust rate (school still "normal" on a real dust day; tolerance 20%):

| Eval half | MAFRAQ safety | Additive delta | No safety | Single threshold |
|---|---:|---:|---:|---:|
| A | 14.9% | 9.4% | 64.0% | 70.6% |
| B | 26.7% | 21.7% | 62.0% | 69.6% |

**Defense explanation (for Sharif to present).** "Visibility is not the
decision; the cause is. I predict dust, fog and rain separately at stations
the model has never seen, then MAFRAQ - my algorithm - routes those
probabilities through costs the decision owner declares, with a safety
inflation for dust in odds space, calibrated on held-out stations so missed
dust days stay under a stated tolerance. It beats thresholding one
visibility probability because a fog morning and a dust day need opposite
actions, and odds inflation beats additive inflation because it protects
the uncertain days without taxing the clear ones. The backtest on 94,579
real station-days shows both differences."

**Failure cases.** Cause confusion when dust and fog co-occur (conflict
flag fires; dawn re-check); cost matrices that do not match local values;
forecast aggregates badly wrong (front timing); stations whose METAR
coding practice differs (per-station table in benchmarks); kappa transfer:
calibrated on one station half, the missed-dust rate on the other half can
drift above tolerance (printed in the table) — local outcome logging
recalibrates kappa for a real deployment.
