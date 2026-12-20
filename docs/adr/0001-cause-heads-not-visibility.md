# ADR 0001: Predict causes, not visibility

Status: accepted (2026-12-20)

Context: low-visibility mornings demand opposite actions by cause
(dust = indoors all day; fog = delay then normal; rain = avoid wadis).
Visibility regression (the crowded literature) outputs a number that
still leaves the action undecided and hides cause confusion.

Decision: three binary cause heads (dust/fog/rain low-visibility day,
METAR present-weather + visibility < 5 km) plus MAFRAQ expected-cost
routing. Multi-cause days are allowed (multi-label), realised cost
charges the worst realised cause.

Consequences: evaluation is per-cause AUC/AP + policy cost, not
visibility MAE. Cause-label noise from station coding practice is a
known limit, exposed per station.
