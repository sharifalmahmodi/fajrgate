# Changelog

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
