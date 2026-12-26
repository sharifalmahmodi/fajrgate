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


def _num(value, default: float) -> float:
    """Numeric value or default when missing.  0 is a real measurement
    (calm wind, dry air, clear sky), never a missing marker: the 0.1.0
    ``or`` defaults silently replaced wind_max=0 with 15 km/h and
    rhmax=0 with 50% inside the fog index (docs/input-contract.json)."""
    return default if value is None else float(value)


def derive(row: dict, u0: float = 6.0, beta: float = 0.45) -> dict:
    """Add derived physics features to a raw aggregate row (in place copy)."""
    out = dict(row)
    if out.get("trange") is None and out.get("tmax") is not None \
            and out.get("tmin") is not None:
        out["trange"] = out["tmax"] - out["tmin"]
    out["emission_flux_adapted"] = emission_flux(
        _num(out.get("gust_max"), 0.0),
        adapted_threshold_ms(_num(out.get("rhmin"), 20.0), u0, beta))
    out["fog_saturation_index"] = fog_saturation_index(
        _num(out.get("spread_min"), 5.0),
        _num(out.get("rhmax"), 50.0),
        _num(out.get("wind_max"), 15.0),
        _num(out.get("cloud_mean"), 50.0))
    return out


class InputContractError(ValueError):
    """Raised when forecast aggregates are physically impossible.

    A swapped max/min field pair, a fraction where a percent belongs, or
    non-monotonic antecedent windows must fail loudly with the field
    named, not silently change a dawn decision.  Missing/NaN fields are
    NOT contract violations: they are filled from training medians and
    reported, as before.
    """


# (field, low, high) hard physical ranges; tolerances sized so every one
# of the 94,579 real training rows passes (scripts/input_contract_benchmark.py).
_RANGES = {
    "lat": (-90.0, 90.0), "lon": (-180.0, 180.0),
    "rhmax": (0.0, 100.0), "rhmin": (0.0, 100.0), "prev_rhmax": (0.0, 100.0),
    "cloud_mean": (0.0, 100.0), "cloud_min": (0.0, 100.0),
    "pressure": (870.0, 1085.0), "days_since_rain": (0.0, 366.0),
    "spread_min": (-2.0, 60.0), "spread_mean": (-2.0, 60.0),
    "prev_spread_min": (-2.0, 60.0), "trange": (-0.1, 60.0),
}
_NONNEGATIVE = (
    "precip", "precip_3d", "precip_7d", "precip_14d", "precip_30d",
    "prev_precip", "wind_max", "wind_mean", "gust_max",
    "prev_wind_max", "prev_gust_max", "et0", "et0_14d", "vpd_max",
    "dryness_memory", "sector_dryness_memory",
)
# (smaller, larger, tolerance): ordering every real aggregate day obeys.
# gust tolerance 0.5 covers 2 real ERA5 rows where gust < wind_max by
# <=0.3 km/h; the rest is rounding slack for hand-entered forecasts.
_ORDER = (
    ("tmin", "tmax", 0.1), ("rhmin", "rhmax", 0.1),
    ("wind_mean", "wind_max", 0.5), ("wind_max", "gust_max", 0.5),
    ("cloud_min", "cloud_mean", 0.1), ("spread_min", "spread_mean", 0.1),
    ("precip_3d", "precip_7d", 0.1), ("precip_7d", "precip_14d", 0.1),
    ("precip_14d", "precip_30d", 0.1),
    ("sector_dryness_memory", "dryness_memory", 0.1),
)


def validate_row(row: dict) -> list[str]:
    """Return contract violations for a raw aggregate row ([] = valid).

    Only present, finite, numeric fields are judged; missing/NaN fields
    are the median-fill path's business.  Non-numeric values are
    violations (they used to crash deep inside float()).

    Unknown keys are violations too (0.5.0 input-door contract): a typo'd
    ``rhmx`` used to be ignored while ``rhmax`` was silently median-filled,
    and in ``batch`` the fill was not even reported.  ``place``/``date``
    metadata and underscore-prefixed notes (``_note`` in examples/) are
    allowed and ignored by scoring.
    """
    vals: dict[str, float] = {}
    problems: list[str] = []
    for key in row:
        if key not in FEATURES and key not in ("place", "date") \
                and not (isinstance(key, str) and key.startswith("_")):
            problems.append(
                f"unknown field {key!r} (typo? expected forecast "
                f"aggregates, place/date, or _-prefixed metadata)")
    for name in FEATURES:
        v = row.get(name)
        if v is None:
            continue
        if isinstance(v, bool):
            v = float(v)
        try:
            fv = float(v)
        except (TypeError, ValueError):
            problems.append(f"{name}={v!r} is not numeric")
            continue
        if math.isnan(fv) or math.isinf(fv):
            continue
        vals[name] = fv
    for name, (lo, hi) in _RANGES.items():
        if name in vals and not lo <= vals[name] <= hi:
            problems.append(f"{name}={vals[name]} outside [{lo}, {hi}]")
    for name in _NONNEGATIVE:
        if name in vals and vals[name] < -0.01:
            problems.append(f"{name}={vals[name]} is negative")
    for small, big, tol in _ORDER:
        if small in vals and big in vals and vals[small] > vals[big] + tol:
            problems.append(
                f"{small}={vals[small]} > {big}={vals[big]} "
                f"(swapped fields?)")
    if {"trange", "tmax", "tmin"} <= vals.keys() and \
            abs(vals["trange"] - (vals["tmax"] - vals["tmin"])) > 0.6:
        problems.append(
            f"trange={vals['trange']} != tmax-tmin="
            f"{vals['tmax'] - vals['tmin']:.2f}")
    for a, b in (("doy_sin", "doy_cos"), ("gust_dir_sin", "gust_dir_cos")):
        if a in vals and b in vals and \
                abs(vals[a] ** 2 + vals[b] ** 2 - 1.0) > 0.02:
            problems.append(f"{a}/{b} are not a unit sin/cos pair")
    for name in ("prev_dust", "prev_fog", "prev_rain"):
        if name in vals and vals[name] not in (0.0, 1.0):
            problems.append(f"{name}={vals[name]} is not 0/1")
    return problems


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
        dry = max(0.0, _num(day.get("et0"), 0.0) - _num(day.get("precip"), 0.0))
        # gust_dir=0 is north, a real sector, not a missing marker.
        align = 0.5 + 0.5 * math.cos(math.radians(
            gust_dir_deg - _num(day.get("gust_dir"), gust_dir_deg)))
        w = decay ** k
        dm += w * dry
        sdm += w * dry * align
    return dm, sdm
