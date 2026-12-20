# Contributing

Thanks for helping make dawn decisions safer.

- **Data contributions are the most valuable.** If your station/city has
  METAR or visibility observations (especially Yemen, Libya, Kuwait, or
  non-airport road-weather stations), open an issue with the source and
  licence so it can join the leave-one-station-out evaluation.
- **Cost matrices are policy.** If your school district, road authority or
  employer uses different action costs, share them in an issue; defaults in
  `src/fajrgate/triage.py` are documented starting points, not universal.
- Code: zero runtime dependencies, Python >= 3.10, tests must not need the
  network. Run `python -m pytest tests -q` before a PR.
- Every claimed number must come from `scripts/train.py` on real data.
  Do not hand-edit `docs/evaluation.json`.
- Safety wording matters: FajrGate is a decision aid, never an official
  warning. PRs that weaken that framing will not be merged.
