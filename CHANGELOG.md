# Changelog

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
