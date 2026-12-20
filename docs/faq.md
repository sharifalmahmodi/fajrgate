# FAQ

**Why causes, not a visibility forecast?**
Because the right action depends on the cause. Dust: stay indoors all day.
Fog: delay two hours, then normal. Rain: avoid wadis/underpasses. One
visibility number cannot choose between those; cause probabilities plus a
declared cost matrix (MAFRAQ) can.

**Is this a dust forecast like CAMS/SDS-WAS?**
No. Those model dust concentration with full atmospheric physics and are
stronger for that job. FajrGate is the offline last mile: tomorrow's
cause probabilities from forecast aggregates a school secretary can read,
converted to actions, in Arabic, with no connectivity. It complements
official products; it never replaces them.

**Why ERA5 aggregates in training if I will use a forecast?**
ERA5 is the honest, reproducible proxy available for 2016-2025 at 27
stations. Real forecast error will degrade skill somewhat; the temporal
holdout and per-station tables bound expectations, and local outcome
logging is the calibration path. This limit is printed, not buried.

**My city is not a training station. Can I use it?**
That is exactly what leave-one-station-out evaluation measures: every
reported number is for a station the model never saw. Yemen stations were
too sparse in the IEM archive to train on, so Yemeni use is a pilot with
outcome logging, not a validated claim.

**Can I change the action costs?**
Yes - they are policy. Edit `COSTS` in `src/fajrgate/triage.py` or pass
your matrix to `mafraq_decide(..., costs=...)`. Document your ratios; the
backtest sensitivity in benchmarks shows how decisions move.

**What does the conflict flag mean?**
Top two causes are within 0.08 probability: the atmosphere has not decided
yet. Plan the reversible action tonight, re-check observations at dawn.

**Does it need internet or an API key?**
No. Zero runtime dependencies, fully offline. Fetching training data
(scripts/) uses public IEM/Open-Meteo endpoints; running the tool does not.
