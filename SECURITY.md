# Security

FajrGate runs fully offline with zero runtime dependencies and reads only
the input files you give it. It makes no network calls at runtime.

- Report vulnerabilities via GitHub Security Advisories on this repository.
- The exported model (`src/fajrgate/data/model.json`) is plain JSON; verify
  it with `fajrgate model-info` (SHA-256 fingerprint) before operational use.
- Input JSON/CSV is parsed with the standard library only; no code in inputs
  is ever executed.
