# Changelog

## 0.4.0 - 2026-12-25
- Artifact integrity: load_model/predict_causes now validate the whole
  model artifact (heads/stumps/Platt a>0/medians/physics/mafraq
  safety_odds>=1/provenance, no unknown keys) and verify an embedded
  sha256 over the canonical artifact; ModelContractError names the
  field, CLI exit 3. Model values unchanged (sha256 field added).
- Dawn sheet (text + HTML) carries model fingerprint and explicit
  valid-for date; undated sheets declare the date was not supplied.
- Measured on the real Amman dust example (docs/artifact-integrity.json):
  22/26 one-field mutations scored silently under 0.3.0, 5 harmful;
  schema refuses 22/26 and checksum the remaining 4 schema-valid cases.
  Clean probabilities identical; headline LOSO unchanged, not re-run.
- 38 tests (3 new).

## 0.3.0 - 2026-12-25
- Decision contract: MAFRAQ inputs are now validated like the forecast
  aggregates. Missing/typo'd/unknown causes, percent-scale, NaN/inf,
  negative, boolean or string probabilities, kappa < 1 or non-finite,
  delta_dust/conflict_margin outside [0, 1], unknown activity/action,
  and incomplete/NaN/negative custom cost matrices raise
  DecisionContractError naming the fields; CLI exit 3. Nothing is
  defaulted or reinterpreted (percent-scale is refused, not rescaled;
  kappa=1 remains the explicit cost-optimal mode).
- CLI: unknown --fail-on-action is refused before scoring (exit 3)
  instead of silently never tripping the CI gate; non-object assess
  JSON is refused with a named error instead of a traceback.
- Measured on 9,458 sampled real days (docs/decision-contract.json):
  dropped dust key flipped 30.8% of school actions (all dangerous
  downgrades), kappa=NaN 24.8% (all downgrades), percent-scale probs
  and NaN dust 72.4% each under 0.2.0; clean decisions unchanged (0),
  headline LOSO metrics unchanged, model artifact unchanged.
- 35 tests (5 new).

## 0.2.0 - 2026-12-24
- Input contract: physically impossible forecast aggregates (swapped
  max/min fields, out-of-range humidity/cloud/pressure/lat-lon,
  non-monotonic precip windows, non-unit sin/cos pairs, non-binary
  prev_* flags, non-numeric values) now raise InputContractError naming
  the fields; CLI `assess`/`batch` exit 3. Missing/NaN fields are still
  median-filled and reported; empty batch CSV cells count as missing.
- Zero is a measurement: derive() no longer replaces wind_max=0/rhmax=0
  with defaults in the fog index, and sector_dryness_memory treats
  gust_dir=0 (north) as a real sector.
- Measured on real rows (docs/input-contract.json): rhmax/rhmin swap
  flipped the school action on 18.9% of sampled days (18.5% less
  protective) under 0.1.0; all 94,579 clean real rows pass the contract
  and clean predictions are unchanged. Model artifact unchanged.
- 30 tests (4 new).

## 0.1.0 - 2026-12-20
- First release. Three cause heads (dust/fog/rain low-visibility) trained on
  94,579 station-days from 27 Arab/North-Africa stations (2016-2025), real
  METAR labels, ERA5 forecast-aggregate inputs.
- Adapted Gillette/Marticorena-Bergametti emission flux with
  humidity-modulated threshold (sector-dryness modulation measured and
  rejected, documented); MAFRAQ cause-conditional action routing with
  odds-space dust safety inflation calibrated on held-out stations
  (additive inflation measured as ablation).
- CLI (`assess`, `batch`, `model-info`), Arabic RTL dawn sheet, GitHub
  Action gate, zero runtime dependencies.
