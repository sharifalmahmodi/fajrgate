"""Feature contract and physics indices for FajrGate.

Inputs are *daily forecast aggregates* for the target day (what a school,
road authority or employer can read from any weather forecast the evening
before) plus antecedent aggregates from the previous days.  The same
aggregates were computed from ERA5 reanalysis for training; that proxy is
disclosed in docs/benchmarks.md and README honest limits.
"""
from __future__ import annotations

import math

# Ordered feature list used by every model head.  The exported model.json
# carries the same list; inference refuses a mismatch.
FEATURES = [
    "lat", "lon", "elev", "doy_sin", "doy_cos",
    "tmax", "tmin", "trange", "rhmax", "rhmin",
    "spread_min", "spread_mean", "precip", "pressure", "pressure_change",
    "wind_max", "wind_mean", "gust_max", "gust_dir_sin", "gust_dir_cos",
    "cloud_mean", "cloud_min", "vpd_max", "et0",
    "precip_3d", "precip_7d", "precip_14d", "precip_30d", "et0_14d",
    "days_since_rain", "dryness_memory", "sector_dryness_memory",
    "prev_wind_max", "prev_gust_max", "prev_rhmax", "prev_spread_min",
    "prev_precip", "prev_dust", "prev_fog", "prev_rain",
    "emission_flux_adapted", "fog_saturation_index",
]

CAUSES = ("dust", "fog", "rain")


def emission_flux(gust_kmh: float, threshold_ms: float) -> float:
    """Gillette/Marticorena-Bergametti style threshold emission flux.

    F ~ u^3 (1 - u_t/u) (1 + u_t/u) for u > u_t, else 0.  This is the
    *known* algorithm; FajrGate adapts it by letting the threshold velocity
    rise with near-surface humidity (a moist crust binds loose material;
    see adapted_threshold_ms).  An earlier sector-dryness-memory modulation
    was measured and rejected: it did not beat the fixed threshold on
    held-out stations (docs/algorithms.md).
    """
    u = max(gust_kmh, 0.0) / 3.6
    if u <= threshold_ms or u <= 0:
        return 0.0
    return u ** 3 * (1.0 - threshold_ms / u) * (1.0 + threshold_ms / u)


def adapted_threshold_ms(rhmin: float, u0: float = 6.0,
                         beta: float = 0.45) -> float:
    """Threshold velocity modulated by minimum relative humidity (%).

    u_t = u0 * exp(beta * (rhmin - 20) / 50), floored at 3.5 m/s.  Humid
    air binds the surface crust (hygroscopic bonding), so the same gust
    emits less dust; dry air loosens it.  Among eight candidate modulations
    measured cross-half on held-out stations (sector dryness memory,
    antecedent dryness, 30-day rain, VPD, days-since-rain, humidity), the
    humidity form was the only one improving AUC and AP in both directions;
    u0/beta are then grid-fitted per fold on training stations only in
    scripts/train.py.  Selection bias from that variant search is disclosed
    in docs/algorithms.md.
    """
    rh = min(max(float(rhmin), 0.0), 100.0)
    return max(3.5, u0 * math.exp(beta * (rh - 20.0) / 50.0))


def fog_saturation_index(spread_min: float, rhmax: float, wind_max_kmh: float,
                         cloud_mean: float) -> float:
    """Saturation-approach index: small dewpoint spread + calm + clear sky.

    A transparent physics score in [0, ~1]; the ML head learns corrections
    on top of it.  Radiation fog needs near-saturation, weak mixing and
    radiative cooling (low cloud).
    """
    sat = math.exp(-max(spread_min, 0.0) / 2.0)
    calm = math.exp(-max(wind_max_kmh, 0.0) / 25.0)
    clear = 1.0 - min(max(cloud_mean, 0.0), 100.0) / 200.0
    return sat * (0.5 + 0.5 * calm) * clear * (min(max(rhmax, 0.0), 100.0) / 100.0)


def derive(row: dict, u0: float = 6.0, beta: float = 0.45) -> dict:
    """Add derived physics features to a raw aggregate row (in place copy)."""
    out = dict(row)
    if "trange" not in out and "tmax" in out and "tmin" in out:
        out["trange"] = out["tmax"] - out["tmin"]
    rhmin = out.get("rhmin")
    rhmin = 20.0 if rhmin is None else float(rhmin)
    out["emission_flux_adapted"] = emission_flux(
        float(out.get("gust_max", 0.0) or 0.0), adapted_threshold_ms(rhmin, u0, beta))
    out["fog_saturation_index"] = fog_saturation_index(
        float(out.get("spread_min", 5.0) if out.get("spread_min") is not None else 5.0),
        float(out.get("rhmax", 50.0) or 50.0),
        float(out.get("wind_max", 15.0) or 15.0),
        float(out.get("cloud_mean", 50.0) if out.get("cloud_mean") is not None else 50.0))
    return out


def sector_dryness_memory(daily: list[dict], gust_dir_deg: float,
                          decay: float = 0.85, horizon: int = 14) -> tuple[float, float]:
    """Antecedent dryness memory, plain and sector-aligned.

    ``daily`` is oldest..newest *previous* days, each with ``et0``,
    ``precip`` and ``gust_dir`` (degrees).  Dryness of a day is
    max(0, ET0 - precip); alignment weights days whose wind came from the
    same sector as tomorrow's forecast gust direction, because that is the
    surface the wind will actually sweep.
    """
    dm = 0.0
    sdm = 0.0
    prev = list(reversed(daily))[:horizon]
    for k, day in enumerate(prev, start=1):
        dry = max(0.0, float(day.get("et0", 0.0) or 0.0) - float(day.get("precip", 0.0) or 0.0))
        align = 0.5 + 0.5 * math.cos(math.radians(gust_dir_deg - float(day.get("gust_dir", gust_dir_deg) or gust_dir_deg)))
        w = decay ** k
        dm += w * dry
        sdm += w * dry * align
    return dm, sdm
