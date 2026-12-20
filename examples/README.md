# Examples

Each JSON file holds the real ERA5 daily aggregates (the same inputs the
model was trained on) for a real station-day whose METAR label is stated in
its `_note` field.  They are real inputs, chosen as clear illustrations (selection and
leave-one-station-out probabilities disclosed in each `_note`); hard days
and full skill are in docs/benchmarks.md.

```bash
fajrgate assess --input examples/amman-dust-day.json --place Amman --date 2025-04-30 --html sheet.html
fajrgate assess --input examples/amman-fog-day.json --place Amman
fajrgate assess --input examples/tunis-clear-day.json --place Tunis --date 2025-06-16
fajrgate assess --input examples/casablanca-rain-day.json --place Casablanca
```
