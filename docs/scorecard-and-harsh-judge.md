# Scorecard vs previous flagship, and harsh-judge review

Internal 100-point scorecard (impact 20, novelty 15, depth 20,
measurement 15, production/security 10, presentation/adoption/livelihood/
reach 10, acceptance impression 10). Previous flagship: WadiShield 85
(impact 18, novelty 12, depth 16, measurement 14, production 8,
presentation 8, impression 9). A new flagship must exceed the total and
win at least two major dimensions without a large regression in
depth/measurement/security.

| Dimension | WadiShield | FajrGate | Evidence |
|---|---:|---:|---|
| Impact (20) | 18 | 18 | 330M people dust-affected (WMO 2025); MENA ~$150B/yr; fog road deaths; daily school/road/work decisions |
| Novelty (15) | 12 | 13 | Cause-triage combination gap in searched sources; MAFRAQ odds inflation measured vs additive |
| Depth (20) | 16 | 17 | 3 cause heads, adapted flux with rejected-variant trail, original triage, cost backtest, ADRs |
| Measurement (15) | 14 | 14 | LOSO 27 stations/94,579 days, temporal holdout, ablations, per-station, split-half policy |
| Production/security (10) | 8 | 8 | Zero deps, offline, auditable JSON model, CI matrix, Action gate, disclaimer discipline |
| Presentation/adoption/livelihood/reach (10) | 8 | 8 | Arabic RTL sheet, real examples/screenshots, named payers, calibration-pack model |
| Acceptance impression (10) | 9 | 9 | 10-second cause story; honest limits printed |
| **Total** | **85** | **87** | |

## Harsh-judge review (strongest objections, answered honestly)
1. *"ERA5 is not a forecast; live skill will drop."* True and disclosed in
   README/benchmarks. Mitigation is outcome logging + kappa recalibration,
   not a claim. Temporal holdout bounds the drop only partially.
2. *"Dust AUC ~0.82 is not operational-grade."* Correct for concentration
   forecasting - that is CAMS/SDS-WAS territory and FajrGate does not
   compete there. The claim is last-mile cause triage beating persistence,
   climatology, logistic and single-threshold policies on held-out
   stations, which the tables show.
3. *"Safety mode closes schools constantly."* At 20% missed-dust tolerance,
   yes, protective actions are frequent - that is the declared trade,
   quantified per activity. `--no-safety` and cost-matrix localisation are
   the owner's levers. A judge who rejects the trade should reject the
   tolerance, not the arithmetic.
4. *"Humidity-flux selection bias."* Disclosed in algorithms.md: form
   selected cross-half among eight candidates; per-fold refit after that.
   The rejected SDM result is printed with numbers.
5. *"No Yemen validation for a Yemeni author."* Correct; IEM coverage was
   too sparse. LOSO transfer is the evidence; Yemen is labelled pilot
   everywhere. Fabricating local validation would be worse.
6. *"Costs are invented."* They are declared policy defaults with ratios
   documented, sensitivity via the backtest, and a one-line override.
   Learned costs would hide a values decision inside a model.
