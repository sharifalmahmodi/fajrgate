# ADR 0002: Daily forecast aggregates, offline zero-dependency runtime

Status: accepted (2026-12-20)

Context: target users (school districts, road crews, employers in arid
regions) decide the evening before, often with weak connectivity and no
NWP infrastructure. Hourly gridded inputs (CAMS/ECMWF) would improve raw
skill and exclude these users; the Dec 2026 dust-EWS preprint already
serves the CAMS-equipped user.

Decision: inputs are daily aggregates readable from any forecast;
training uses ERA5 aggregates as a disclosed proxy; runtime is pure
standard-library Python with an auditable JSON stump model.

Consequences: skill ceiling below NWP-postprocessing systems; adoption
floor near zero. Forecast-error degradation is a printed limit and the
reason for the dawn re-check procedure.
