# FajrGate — dawn low-visibility cause triage: dust vs fog vs rain

**The same visibility number demands opposite actions by cause. Dust: keep
children and asthmatics indoors all day. Fog: delay the start two hours,
then a normal day. Rain: avoid wadis and underpasses. FajrGate predicts
tomorrow's low-visibility *cause* probabilities from forecast aggregates a
school secretary can read, routes them to activity actions with MAFRAQ —
an original cause-conditional triage algorithm — and prints an Arabic RTL
dawn sheet. Offline, zero dependencies.**

![CI](https://github.com/sharifalmahmodi/fajrgate/actions/workflows/ci.yml/badge.svg)
![License: MIT](https://img.shields.io/badge/license-MIT-green)

Sand and dust storms affect ~330 million people in more than 150 countries
(WMO Airborne Dust Bulletin 2025); Middle East & North Africa losses are
~US$150 billion/year, ~2.5% of regional GDP (UN ESCWA via UN News, 2025).
One Iraq dust storm in April 2025 sent ~3,700–4,000 people to hospital and
closed airports and schools (NASA Earth Observatory; AFP). Fog kills
differently: >38,700 fog crashes/year in the US, >600 killed (FHWA).
Governments already close schools for dust and delay travel for fog — the
decision exists every dawn. What is missing at the last mile is a
cause-specific, offline, Arabic decision aid with measured skill at places
it has never seen. That is the gap FajrGate fills; the searched prior art
(SDS-WAS/CAMS dust concentration, Dec 2026 dust-warning preprint, FogNet,
visibility regression) is mapped in
[docs/prior-art-and-market.md](docs/prior-art-and-market.md), and the claim
is only that combination.

## Measured result (real METAR labels, station never seen)

Leave-one-station-out over **27 Arab/North-Africa stations, 94,579
station-days (2016–2025)**. Labels: METAR present-weather codes with
visibility < 5 km (IEM ASOS archive). Inputs: Open-Meteo ERA5 daily
aggregates as the forecast proxy (disclosed limit below).

| Cause (base rate) | FajrGate AUC | AP | Logistic AUC | Persistence AUC/AP | Climatology AP |
|---|---:|---:|---:|---:|---:|
| Dust (6.1%) | 0.817 | 0.302 | 0.831 | 0.643 / 0.155 | 0.061 |
| Fog (9.1%) | 0.910 | 0.586 | 0.905 | 0.729 / 0.372 | 0.091 |
| Rain (3.4%) | 0.953 | 0.532 | 0.948 | 0.676 / 0.200 | 0.034 |

Median per-station AUC: dust 0.832, fog 0.921, rain
0.943. Temporal holdout (train ≤2022, test 2023+): dust
0.843, fog 0.932, rain 0.963. Calibration (LOSO
ECE): dust 0.007, fog 0.009, rain 0.004. Full
per-station tables, ablations and error analysis:
[docs/benchmarks.md](docs/benchmarks.md); raw numbers:
[docs/evaluation.json](docs/evaluation.json).

**MAFRAQ policy backtest** (LOSO probabilities, safety calibrated on one
half of stations, evaluated on the other, both ways; declared default
costs, cost per 1,000 days): pure cost-optimal MAFRAQ beats the
single-visibility-threshold policy in every activity in both directions
(e.g. school 881 vs 1071), because a fog
morning and a dust day need opposite actions. Safety mode trades cost for
a missed-dust cap: at the declared 20% tolerance it cuts missed dust days
from ~63% (cost-optimal) and ~70% (single threshold) to
15-27% on held-out stations — and its odds-space inflation
realises lower cost than the obvious additive inflation at the same
tolerance in every activity. The trade is printed, not spun:
[docs/algorithms.md](docs/algorithms.md).

![CLI dawn sheet on a real Amman dust day](docs/screenshots/01-cli-assess.png)
![Leave-one-station-out cause skill vs baselines](docs/screenshots/02-loso-skill.png)
![MAFRAQ policy backtest: cost and missed dust](docs/screenshots/03-policy-backtest.png)

**0.2.0 input contract.** 0.1.0 accepted physically impossible forecast
aggregates silently, and treated real zeros (calm `wind_max=0`, `rhmax=0`)
as missing inside the fog index. Measured on the real rows (9,458-row
sample, school activity): swapping `rhmax`/`rhmin` flipped the dawn action
on 18.9% of days — 18.5% to a *less* protective action — and
`wind_max`/`gust_max` on 14.9%; the fog index at calm wind carried a 22.6%
relative error. 0.2.0 refuses impossible aggregates by field name
(`InputContractError`, CLI exit 3), treats 0 as a measurement, and accepts
all 94,579 real training rows with clean predictions unchanged. Equal-value
swaps are undetectable in principle and declared; the precip-window family
moved nothing (no shipped stump splits on those features) and is printed
as the null it is. Numbers: [docs/input-contract.json](docs/input-contract.json),
reproduce with `scripts/input_contract_benchmark.py`.

![Input-contract benchmark on real rows](docs/screenshots/04-input-contract.png)

**0.3.0 decision contract.** 0.2.0 contracted the forecast aggregates;
the MAFRAQ decision layer was never contracted. A missing or typo'd
cause probability defaulted to 0 (empty probs = a confident clear day),
percent-scale probabilities were clamped into equal thirds, NaN dust
became 1.0, `kappa=NaN`/negative silently switched the calibrated
safety inflation off, NaN costs made the unprotected action win at
p_dust=0.9, and a typo'd `--fail-on-action` CI gate never tripped.
Measured on 9,458 sampled real days (school, calibrated κ=5.196,
shipped-model probabilities — decision-layer corruption, not model
skill): dropping the dust key upstream flipped **30.8%** of school
actions, every one a dangerous downgrade; κ=NaN flipped **24.8%**, all
downgrades; percent-scale probs and NaN dust each flipped **72.4%**;
the typo gate tripped on 0 of 2,608 remote_day days; 21 of 25 declared
invalid decision inputs were silently accepted. 0.3.0 refuses all of
them by name (`DecisionContractError`, CLI exit 3; unknown
`--fail-on-action` refused before scoring, correct name still exits 2),
never reinterprets percent-scale input, and changes **0** clean
decisions. Declared limit: percent-scale rows where every p ≤ 0.01
stay inside [0, 1] and are undetectable in principle (72 of 9,458).
Numbers: [docs/decision-contract.json](docs/decision-contract.json),
reproduce with `scripts/decision_contract_benchmark.py`.

![Decision-contract benchmark on real rows](docs/screenshots/05-decision-contract.png)

**0.4.0 artifact integrity.** 0.3.0 checked only the artifact's feature
list, and `predict_causes` accepted any model dict: heads, stumps, Platt
calibration, medians, physics and the calibrated safety odds were
unvalidated and there was no checksum. Measured on the real Amman dust
example (clean p_dust 0.7786, school `remote_day`) with a declared
26-case one-field mutation grid (legacy = labelled 0.3.0 reproduction):
**22/26 mutations scored silently**, 5 of them harmful (p_dust drop
>= 0.3 or a less protective school action; e.g. swapped stump
left/right: p_dust 0.0063, action `normal`). 0.4.0 validates the whole
artifact by field name (`ModelContractError`) and verifies an embedded
sha256: schema refuses 22/26, the checksum catches the 4
schema-valid-but-wrong cases -- neither layer is claimed to do the
other's job. Clean probabilities are identical, model values unchanged
(only the `sha256` field was added), and the dawn sheet now carries the
model fingerprint and an explicit valid-for date (undated sheets say
so). Numbers: [docs/artifact-integrity.json](docs/artifact-integrity.json),
reproduce with `scripts/artifact_integrity_benchmark.py`.

![Artifact-integrity benchmark on the real dust example](docs/screenshots/06-artifact-integrity.png)

**0.5.0 input-door contract.** Values, decisions and the artifact were
contracted; the doors were not. A typo'd JSON key or CSV column silently
became a median fill, and batch output never reported filled inputs —
measured live on unmodified 0.4.0, a place/date-only batch CSV scored
p_dust 0.0198 / `normal` from medians with no warning (clean Amman dust
example: 0.7786 / `remote_day`), duplicate headers kept the last column,
extra/short row fields and empty files exited 0, echoed place cells
passed spreadsheet formulas verbatim, `--date next-tuesday` printed as
the sheet's valid-for date, and `--safety-odds 5 --no-safety` silently
resolved to kappa=1. 0.5.0 refuses unknown keys/columns by name
(`place`/`date` and `_`-prefixed metadata allowed), duplicate headers,
extra/short rows, empty batch files and non-date dates (exit 3);
batch now reports `filled_count`/`filled_inputs` per row and
neutralises formula-leading cells. Clean probabilities and decisions
are identical. Declared residual: a place/date-only row still scores
from medians by design, now labelled `filled_count=40`. Numbers:
[docs/input-door.json](docs/input-door.json), reproduce with
`scripts/input_door_benchmark.py`.

![Input-door benchmark on the real dust example](docs/screenshots/07-input-door.png)

## Quick start

Zero runtime dependencies. Python ≥ 3.10.

```bash
pip install git+https://github.com/sharifalmahmodi/fajrgate
fajrgate assess --input examples/amman-dust-day.json --place Amman --date 2025-04-30 --html sheet.html
fajrgate assess --input examples/amman-fog-day.json --place Amman
fajrgate assess --input examples/tunis-clear-day.json --place Tunis --no-safety
fajrgate batch --input days.csv --activity school --out scored.csv
fajrgate model-info
```

Examples are real ERA5 aggregates for real station-days whose METAR label
is stated in each file. `--fail-on-action remote_day` exits 2 for CI
gates; a composite GitHub Action ships in `action.yml`.

## How it works

- **Adapted known algorithm:** Gillette (1978) / Marticorena &
  Bergametti (1995) threshold dust-emission flux, with the threshold
  velocity modulated by near-surface humidity — a moist crust binds loose
  material, so the same gust emits less. Before/after on identical LOSO
  rows: fixed threshold AUC 0.740 → humidity-adapted
  0.750 (AP 0.172 → 0.188). A
  sector-dryness-memory modulation was measured first and *rejected*: it
  did not beat the fixed threshold on held-out stations. Both results are
  documented in [docs/algorithms.md](docs/algorithms.md).
- **Model:** three cause heads of gradient-boosted stumps implemented from
  scratch (histogram splits, logistic loss), Platt-calibrated, exported as
  auditable JSON. No ML library at training or runtime; every split can be
  read by a human.
- **Original algorithm — MAFRAQ** (Arabic مفرق, "crossroads"), by Sharif
  Ahmed Mohammed Musaed AL-MAHMODI: cause probabilities pass a dust safety
  inflation in odds space (κ, calibrated on held-out stations to a declared
  missed-dust tolerance), then each activity (school / road / outdoor
  work) chooses the minimum-expected-cost action under a cost matrix the
  decision owner declares — costs are policy, never learned. A conflict
  flag fires when two causes are close: plan the reversible action tonight,
  re-check at dawn. Formulation, pseudocode, complexity, ablations and a
  defense explanation: [docs/algorithms.md](docs/algorithms.md).

## Honest limits (read before use)

- **Decision aid, not an official warning.** Official meteorological
  warnings and eyes on the road override this sheet — printed on every
  output in English and Arabic.
- **ERA5 proxy:** training inputs are reanalysis aggregates; real forecast
  error will degrade skill somewhat. Temporal holdout bounds expectations;
  local outcome logging is the calibration path.
- **Yemen is a pilot, not a validated claim:** Yemeni stations were too
  sparse in the IEM archive to train on (excluded, printed in benchmarks).
  LOSO transfer is the evidence offered; first-season Yemeni use needs
  outcome logging.
- **Safety costs burden:** meeting a 20% missed-dust cap means many
  protective-action days. `--no-safety` is the pure cost-optimal mode; the
  owner chooses the trade explicitly.
- Dust is the hardest head (AUC 0.817): convective outflows and
  station coding practice limit daily-aggregate skill. Per-station results
  are printed so a weak station is visible, not averaged away.

## Who it is for

School districts / education ministries (remote-day vs delay decisions),
road authorities and fleet operators (hold / slow-convoy), construction
and outdoor-work employers (respirators / stop, duty of care). Open core
(MIT); the paid layer is local calibration packs — station fitting,
cost-matrix workshops, outcome-log review, alert integration. No customers
or revenue are claimed yet.

## Documentation

[Algorithms & provenance](docs/algorithms.md) ·
[Benchmarks & error analysis](docs/benchmarks.md) ·
[Prior art & market](docs/prior-art-and-market.md) ·
[Architecture](docs/architecture.md) ·
[CLI reference](docs/cli-reference.md) ·
[Operations & safety](docs/operations-and-safety.md) ·
[FAQ](docs/faq.md) · [ADRs](docs/adr/) ·
[Scorecard & harsh-judge review](docs/scorecard-and-harsh-judge.md)

## Reproduce

```bash
python scripts/fetch_data.py --workdir data-work   # IEM METAR + Open-Meteo ERA5
python scripts/train.py --workdir data-work --export-model
python -m pytest tests -q
```

Raw data is never bundled (IEM METAR is public operational data,
attribution required; Open-Meteo ERA5 is CC BY 4.0).

## Algorithm provenance

| Component | Source |
|---|---|
| Threshold emission flux | Known: Gillette 1978; Marticorena & Bergametti 1995 — **adapted** (humidity-modulated threshold, measured before/after) |
| Fog saturation index, sector dryness memory | Known physics / feature engineering, no novelty claimed |
| Boosted stumps, logistic baseline, Platt calibration | Known (Friedman 2001; Platt 1999), implemented from scratch |
| MAFRAQ triage (odds safety inflation + declared-cost routing + conflict flag) | **Original, from scratch, by Sharif Ahmed Mohammed Musaed AL-MAHMODI** |

Built with AI assistance. Every number above comes from
`scripts/train.py` on real data; novelty is claimed only as the documented
gap within the searched sources. MIT license. Citation: `CITATION.cff`.
