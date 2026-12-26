# CLI reference

## `fajrgate assess`
```
fajrgate assess --input examples/amman-dust-day.json --place Amman --date 2025-04-30
fajrgate assess --input day.json --activity school --html sheet.html
fajrgate assess --input day.json --json
fajrgate assess --input day.json --activity school --fail-on-action remote_day   # exit 2
```
Input JSON: daily forecast aggregates. Required-in-spirit fields (missing
ones are filled from training medians and reported): `lat, lon, elev,
doy_sin, doy_cos, tmax, tmin, rhmax, rhmin, spread_min, spread_mean, precip,
pressure, pressure_change, wind_max, wind_mean, gust_max, gust_dir_sin,
gust_dir_cos, cloud_mean, cloud_min, vpd_max, et0, precip_3d, precip_7d,
precip_14d, precip_30d, et0_14d, days_since_rain, dryness_memory,
sector_dryness_memory, prev_wind_max, prev_gust_max, prev_rhmax,
prev_spread_min, prev_precip, prev_dust, prev_fog, prev_rain`.
Units: temperatures/dewpoint spread in degC, wind/gust km/h, precip/ET0 mm,
pressure hPa, humidity/cloud %. See `examples/` for real filled inputs and
`docs/algorithms.md` for sector dryness memory computation from the
previous 14 days (`fajrgate.features.sector_dryness_memory`).

`--safety-odds K` overrides the calibrated MAFRAQ kappa; `--no-safety`
is pure cost-optimal mode (kappa=1, missed-dust rate rises - see
docs/algorithms.md).

Exit codes: 0 normal; 2 when `--fail-on-action` matches a decision;
3 when the aggregates are physically impossible (input contract, 0.2.0:
swapped max/min fields, out-of-range values, non-monotonic precip
windows — the offending fields are named on stderr) or the decision
inputs are impossible (decision contract, 0.3.0: unknown
`--fail-on-action` name, `--safety-odds` below 1 or non-finite,
non-object input JSON). Missing fields are still median-filled and
reported; in `batch`, empty cells count as missing and a contract
violation names its CSV row. Input-door contract (0.5.0): unknown
JSON keys are refused by name (`place`/`date` and `_`-prefixed metadata
allowed), `--date` must be a real `YYYY-MM-DD` date, `--safety-odds`
with `--no-safety` is refused instead of silently resolving to
kappa=1, and unreadable/invalid input files are named errors, not
tracebacks.

## `fajrgate batch`
```
fajrgate batch --input days.csv --activity school --out scored.csv
```
CSV columns as above plus optional `place,date`. Output adds
`p_dust,p_fog,p_rain,action,conflict,filled_count,filled_inputs`
(0.5.0: median-filled inputs are reported per row, so a row scored
mostly from medians cannot masquerade as a measured day). Unknown or
duplicate columns, extra/short row fields, empty/header-only files
and non-`YYYY-MM-DD` dates are refused by name/row (exit 3);
formula-leading `place`/`date` cells are quote-prefixed in the output.

## `fajrgate model-info`
Prints model version, training provenance, station list, physics/MAFRAQ
parameters, head sizes and the SHA-256 fingerprint of `model.json`.

## Python API
```python
from fajrgate import predict_causes, mafraq_decide
probs, filled = predict_causes({...aggregates...})
decision = mafraq_decide(probs, "school", safety_odds=5.2)  # kappa; 1.0 = cost-optimal
```
