# ADR 0003: Declared cost matrices + calibrated dust safety inflation

Status: accepted (2026-12-20)

Context: a single probability threshold hides the value judgement
(missed dust day vs lost school day) and treats all causes alike.

Decision: MAFRAQ minimises expected cost under a cost matrix declared by
the decision owner per activity, with a dust safety inflation in
odds space (kappa multiplies the dust odds), calibrated on held-out
stations to cap the missed-dust rate (default tolerance 20% of real dust
days still choosing "normal") at minimum added burden. Kappa is calibrated
split-half by station in the backtest so reported costs never tune on
their own test stations. Additive inflation (p + delta) was measured at
the same tolerance and realised higher cost in every activity in both
directions, because it taxes clear days as much as uncertain ones; it is
kept only as a documented ablation.

Consequences: defaults must be localised; sensitivity to the dust-miss
cost is reported. The algorithm is O(actions x states) and fully
inspectable by the decision owner.
