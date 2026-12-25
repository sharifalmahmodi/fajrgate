"""Zero-dependency inference for the exported FajrGate model.

The model is three gradient-boosted-stump heads (dust / fog / rain),
implemented from scratch in scripts/train.py and exported as auditable
JSON: every stump is {feature, threshold, left, right}.  Platt calibration
parameters travel with each head.
"""
from __future__ import annotations

import hashlib
import json
import math
import os

from .features import CAUSES, FEATURES, InputContractError, derive, validate_row

_MODEL_PATH = os.path.join(os.path.dirname(__file__), "data", "model.json")
_cache: dict | None = None
_validated_ids: set[int] = set()


class ModelContractError(ValueError):
    """Raised when a model artifact fails schema/checksum validation (0.4.0)."""


_TOP_KEYS = {"version", "features", "medians", "heads", "physics", "mafraq",
             "trained_on", "stations", "days", "sha256"}


def _finite(v) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)


def artifact_sha256(model: dict) -> str:
    body = {k: v for k, v in model.items() if k != "sha256"}
    return hashlib.sha256(
        json.dumps(body, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def validate_model(model, *, check_checksum: bool = True) -> dict:
    """Validate the exported artifact; refuse by field name (0.4.0).

    0.3.0 checked only the feature list, so a negated Platt slope, empty
    stumps, a NaN median or kappa<1 inside the artifact scored silently.
    Schema catches structural/physical nonsense; the embedded sha256
    catches schema-valid-but-wrong values.  Neither is claimed to do the
    other's job (counts printed in docs/artifact-integrity.json).
    """
    problems: list[str] = []
    if not isinstance(model, dict):
        raise ModelContractError(f"model: expected object, got {type(model).__name__}")
    unknown = sorted(set(model) - _TOP_KEYS)
    if unknown:
        problems.append(f"unknown top-level keys {unknown}")
    missing = sorted(_TOP_KEYS - set(model))
    if missing:
        problems.append(f"missing top-level keys {missing}")
    if model.get("features") != FEATURES:
        problems.append("features: does not match fajrgate.features.FEATURES exactly")
    medians = model.get("medians")
    if not isinstance(medians, dict) or set(medians) != set(FEATURES):
        problems.append("medians: must cover exactly the feature list")
    elif not all(_finite(v) for v in medians.values()):
        bad = [k for k, v in medians.items() if not _finite(v)]
        problems.append(f"medians: non-finite/non-numeric values for {bad}")
    heads = model.get("heads")
    if not isinstance(heads, dict) or set(heads) != set(CAUSES):
        problems.append(f"heads: must be exactly {sorted(CAUSES)}")
    else:
        for cause in CAUSES:
            head = heads[cause]
            if not isinstance(head, dict) or set(head) != {"init", "stumps", "platt"}:
                problems.append(f"heads.{cause}: keys must be init/stumps/platt")
                continue
            if not _finite(head["init"]):
                problems.append(f"heads.{cause}.init: not a finite number")
            stumps = head["stumps"]
            if not isinstance(stumps, list) or not stumps:
                problems.append(f"heads.{cause}.stumps: must be a non-empty list")
            else:
                for i, st in enumerate(stumps):
                    if (not isinstance(st, dict)
                            or set(st) != {"feature", "threshold", "left", "right"}
                            or st.get("feature") not in FEATURES
                            or not all(_finite(st.get(k)) for k in ("threshold", "left", "right"))):
                        problems.append(f"heads.{cause}.stumps[{i}]: invalid stump")
                        break
            platt = head["platt"]
            if (not isinstance(platt, dict) or set(platt) != {"a", "b"}
                    or not _finite(platt.get("a")) or not _finite(platt.get("b"))
                    or platt.get("a", 0) <= 0):
                problems.append(f"heads.{cause}.platt: need finite a>0 and finite b")
    phys = model.get("physics")
    if (not isinstance(phys, dict) or set(phys) != {"u0", "beta"}
            or not _finite(phys.get("u0")) or phys.get("u0", 0) <= 0
            or not _finite(phys.get("beta")) or phys.get("beta", -1) < 0):
        problems.append("physics: need finite u0>0 and beta>=0")
    maf = model.get("mafraq")
    if (not isinstance(maf, dict)
            or set(maf) != {"safety_odds", "tolerance_missed_dust"}
            or not _finite(maf.get("safety_odds")) or maf.get("safety_odds", 0) < 1
            or not _finite(maf.get("tolerance_missed_dust"))
            or not 0 <= maf.get("tolerance_missed_dust", -1) <= 1):
        problems.append("mafraq: need safety_odds>=1 and tolerance in [0,1]")
    if not isinstance(model.get("version"), str) or not model.get("version"):
        problems.append("version: must be a non-empty string")
    if not isinstance(model.get("trained_on"), str) or not model.get("trained_on"):
        problems.append("trained_on: must be a non-empty string")
    if (not isinstance(model.get("stations"), list) or not model["stations"]
            or not all(isinstance(x, str) and x for x in model["stations"])):
        problems.append("stations: must be a non-empty list of names")
    if not isinstance(model.get("days"), int) or isinstance(model.get("days"), bool) \
            or model.get("days", 0) <= 0:
        problems.append("days: must be a positive integer")
    if problems:
        raise ModelContractError("invalid model artifact: " + "; ".join(problems))
    if check_checksum and model.get("sha256") != artifact_sha256(model):
        raise ModelContractError(
            "sha256: artifact checksum mismatch (schema-valid but not the shipped model)")
    return model


def load_model(path: str | None = None) -> dict:
    global _cache
    if path is None and _cache is not None:
        return _cache
    with open(path or _MODEL_PATH, encoding="utf-8") as fh:
        model = json.load(fh)
    validate_model(model)
    _validated_ids.add(id(model))
    if path is None:
        _cache = model
    return model


def model_fingerprint(model: dict) -> str:
    blob = json.dumps(model, sort_keys=True).encode()
    return hashlib.sha256(blob).hexdigest()[:16]


def _sigmoid(z: float) -> float:
    if z < -35:
        return 0.0
    if z > 35:
        return 1.0
    return 1.0 / (1.0 + math.exp(-z))


def predict_causes(row: dict, model: dict | None = None,
                   validate: bool = True) -> tuple[dict, list[str]]:
    """Return ({cause: probability}, [features filled from medians]).

    Physically impossible aggregates raise InputContractError naming the
    fields (0.2.0 input contract; ``validate=False`` reproduces the 0.1.0
    silent behaviour for the benchmark only).  Missing/NaN fields are
    still filled from medians and reported.
    """
    if validate:
        problems = validate_row(row)
        if problems:
            raise InputContractError(
                "impossible forecast aggregates: " + "; ".join(problems))
    model = model or load_model()
    if id(model) not in _validated_ids:
        validate_model(model)
        _validated_ids.add(id(model))
    phys = model.get("physics", {})
    full = derive(row, u0=phys.get("u0", 9.0), beta=phys.get("beta", 0.055))
    medians = model["medians"]
    filled: list[str] = []
    values: dict[str, float] = {}
    for name in FEATURES:
        v = full.get(name)
        if v is None or (isinstance(v, float) and (math.isnan(v) or math.isinf(v))):
            values[name] = float(medians[name])
            filled.append(name)
        else:
            values[name] = float(v)
    probs: dict[str, float] = {}
    for cause in CAUSES:
        head = model["heads"][cause]
        score = float(head["init"])
        for stump in head["stumps"]:
            score += stump["left"] if values[stump["feature"]] <= stump["threshold"] else stump["right"]
        platt = head["platt"]
        probs[cause] = _sigmoid(platt["a"] * score + platt["b"])
    return probs, filled
