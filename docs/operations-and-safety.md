# Operations and safety

## What FajrGate is / is not
A dawn **decision aid** that sorts tomorrow's low-visibility risk by cause
and maps it to activity actions. It is **not** an official warning system,
not a substitute for meteorological services, and never overrides official
warnings or direct observation. Every sheet prints that disclaimer in
English and Arabic.

## Operating procedure (suggested)
1. **Evening before (~20:00 local):** fill forecast aggregates for tomorrow
   from your national forecast / Open-Meteo; run `fajrgate assess`.
2. **Decide** school/road/work actions from the sheet; if the conflict flag
   fires, plan a dawn re-check before committing to irreversible actions.
3. **Dawn re-check:** compare observed visibility/cause with the sheet;
   official warnings and eyes on the road win, always.
4. **Log the outcome** (cause, min visibility, action taken) - these logs
   are the calibration data for your local pack and for future versions.

## Failure modes and mitigations
- **Forecast aggregates wrong** (front arrives early/late): probabilities
  degrade gracefully; conflict flag + dawn re-check are the mitigation.
- **Station transfer gap:** a city with no nearby training station (e.g.
  much of Yemen, whose IEM METAR coverage was too sparse to train on) gets
  regional-transfer probabilities, not local truth. Treat first-season use
  as a pilot with outcome logging.
- **Cause confusion dust vs haze/fog:** METAR present-weather coding varies
  by station practice; per-station results are printed in benchmarks so a
  weak station is visible, not averaged away.
- **Cost-matrix mismatch:** defaults are starting points. If your real cost
  of a remote day or a missed dust day differs, change the matrix and
  re-run the backtest logic on your logged outcomes.
- **Automation misuse:** `--fail-on-action` exists for workflow gates
  (e.g. pre-positioning respirators), not for unattended school closures.
  A human owns the closure decision.

## Privacy / security
Offline, zero dependencies, no telemetry, no personal data. Inputs are
weather aggregates only.
