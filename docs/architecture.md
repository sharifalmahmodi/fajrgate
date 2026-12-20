# Architecture

```
forecast aggregates (JSON/CSV)          antecedent aggregates (14d)
            \                                      /
             v                                    v
        features.derive()  -- physics: adapted emission flux,
                              fog saturation index, sector dryness memory
                          |
                          v
        model.predict_causes()  -- 3 stump-ensemble heads (dust/fog/rain),
                                   Platt-calibrated, exported JSON, zero deps
                          |
                          v
        triage.mafraq_decide()    -- MAFRAQ: expected-cost action per activity
                                   (school / road / outdoor_work), dust safety
                                   inflation kappa (odds), conflict flag
                          |
                          v
        report.text_sheet() / html_sheet()  -- English + Arabic RTL dawn sheet
```

## Design decisions
- **Daily aggregates, not hourly series.** The decision (close school?
  delay? hold travel?) is made the evening before from a forecast anyone can
  read. Hourly NWP fields would raise accuracy and destroy adoption in
  exactly the low-connectivity places that need this.
- **Cause heads, not visibility regression.** Actions differ by cause, so
  the model predicts causes. A visibility number is an intermediate nobody
  can act on directly.
- **Stump ensembles exported as JSON.** Every split is auditable by a human;
  inference is ~40 lines of standard-library Python. No pickle, no ML
  runtime, no network.
- **Costs are declared policy, never learned.** A ministry's cost of a
  missed dust day vs a lost school day is a values decision. MAFRAQ makes it
  explicit and sensitivity-tested instead of hiding it in a threshold.
- **Missing inputs are filled from training medians and reported**, never
  silently. The sheet names how many inputs were filled.

## Data flow (training)
`scripts/fetch_data.py` (IEM METAR + Open-Meteo ERA5) ->
`scripts/train.py` prepare (station-days, labels, antecedent memory) ->
LOSO/temporal/ablation evaluation -> `docs/evaluation.json` +
`src/fajrgate/data/model.json`. Raw data is never bundled.
